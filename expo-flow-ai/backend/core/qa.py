"""근거 기반 업무 Q&A.

1) 행사 필터를 걸어 관련 청크를 검색한다.
2) 근거가 충분하면 답한다. 여기서는 근거 문장을 골라 '답 먼저' 꼴로 만든다(추출형).
   LLM 키가 있으면 service.ask가 이 근거로 LLM 정리를 덧입힌다(backend/core/llm.py).
3) 근거가 부족하면 지어내지 않고 '확인 필요'로 답하고 사무국 질문함에 넣는다.
4) 질문이 마감일 충돌 항목과 관련되면 경고를 붙인다.
"""
import os
import re

from . import compose
from .text import split_sentences, tokenize

STOP = {"어떻게", "무엇", "뭐", "되나요", "하나요", "있나요", "인가요", "알려", "주세요", "해야", "하나",
        "어디", "언제", "얼마", "까지", "우리", "저희", "회사", "제가", "어떤", "무슨", "어느", "무엇인가요", "가능한가요", "부스", "신청", "전시", "참가", "업체", "필요", "경우", "되는", "하는",
        # 구어체 질문에 붙는 말(문서에 없다고 해서 답을 보류할 이유가 아니다)
        "궁금", "궁금해", "궁금한", "궁금한데", "아무", "아무나", "뭐가", "뭘", "뭐야", "그냥", "대해", "대해서", "알려줘", "알고", "싶어", "싶은데", "싶어요", "연락처", "전화", "전화번호", "번호",
        "있어", "있어요", "있나", "있는지", "없어", "있음", "나요", "해요", "돼요", "써요", "뭐", "어떡해"}
_COLLOQ_TAIL = ("이랑", "랑", "하고", "한테", "이요", "인데", "는데")   # '문의랑', '계약이랑' — 조사 사전에 없는 구어 꼬리

MIN_SCORE = float(os.environ.get("QA_MIN_SCORE", "15.0"))        # 청크가 1,000자로 커져 점수대가 올라감(2026-11-09 재조정)
MIN_COVERAGE = float(os.environ.get("QA_MIN_COVERAGE", "0.45"))  # 상위 2개 청크 기준
DIRECT_MIN = float(os.environ.get("QA_DIRECT_MIN", "0.5"))   # 이 점수 미만이면 '직접 답'이라 하지 않고 '가장 가까운 내용'으로 보여준다
NEAR_MIN_SEM = float(os.environ.get("QA_NEAR_MIN_SEM", "0.83"))   # 보류한 질문에 '참고로 볼 만한 문서'를 붙이는 코사인 문턱(표시용)
MIN_COVERAGE_TOP1 = float(os.environ.get("QA_MIN_COVERAGE_TOP1", "0.4"))  # 1위 청크만으로도 핵심어 40%는 있어야 답한다


def _content_words(q):
    words = [w for w in re.findall(r"[가-힣a-zA-Z0-9]+", q)]
    out = []
    for w in words:
        for tail in _COLLOQ_TAIL:
            if len(w) > len(tail) + 1 and w.endswith(tail):
                w = w[: -len(tail)]
                break
        if w in STOP:
            continue
        t = tokenize(w)
        if t and t[0] not in STOP and len(t[0]) >= 2:
            out.append(t[0])
    return out


def _coverage(question, text):
    cw = _content_words(question)
    if not cw:
        return 0.0
    tt = set(tokenize(text, expand=False))
    hit = 0
    for w in cw:
        syn = set(tokenize(w, expand=True))
        bigrams = {w[i:i + 2] for i in range(len(w) - 1)} or {w}
        if w in tt or (syn & tt) or (len(bigrams & tt) >= max(1, len(bigrams) // 2)):
            hit += 1
    return hit / len(cw)


_VERBISH = ("는", "은", "던", "요", "까", "나", "도", "면", "고", "서", "게", "지", "니", "려", "데", "해", "줘", "죠", "어", "야", "돼", "됨", "됐", "함")


def _ends_with_rieul(w):
    """'올릴', '넣을'처럼 ㄹ받침으로 끝나는 관형형(동사)은 핵심 명사로 보지 않는다."""
    ch = w[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8


def _missing_terms(index, question, event_id=None):
    """질문의 핵심 명사 중 (선택한 행사 + 코엑스 공통) 문서에 어절로 한 번도 나오지 않는 단어.
    - '점심'처럼 어디에도 없는 단어 → ('점심', None)
    - '푸드위크'처럼 다른 행사 자료에만 있는 단어 → ('푸드위크', '다른 행사')
    이런 단어가 있으면 비슷한 단어만 걸린 것이므로 답하지 않는다.
    어절 단위로 세므로 '비자'가 '소비자'의 조각으로 잡히지 않는다."""
    missing = []
    for w in _content_words(question):
        if w.endswith(_VERBISH) or len(w) < 2 or _ends_with_rieul(w):
            continue
        own = index.word_df(w, event_id, include_platform=False) if event_id else index.word_df(w)
        glob = index.word_df(w)
        if own:
            continue
        # 선택한 행사 자료에는 없고, 코엑스 공통 문서에 예시로 한두 번 스칠 뿐 다른 행사 자료에 주로 나오는 단어(예: '푸드위크')
        if index.word_df(w, event_id) and not (glob >= 5 and index.word_df(w, event_id) <= max(1, glob // 10)):
            continue
        # 동의어(가격→금액, 날짜→일자 등)가 문서에 있으면 없는 단어로 보지 않는다
        syns = tokenize(w, expand=True)[len(tokenize(w)):]
        if any(index.word_df(s, event_id) for s in syns if len(s) >= 2):
            continue
        # 복합어는 구성 어절 bigram이 어절로 존재하면 통과시키지 않는다(엄격) — 단, 3자 이상 접두 어절이 있으면 통과('참가업체'→'참가')
        if len(w) >= 4 and any(index.word_df(w[:i], event_id) for i in range(3, len(w))):
            continue
        # 두 낱말을 붙여 쓴 복합어('야간작업' = 야간 + 작업): 두 조각이 모두 문서에 있으면 없는 단어가 아니다
        if len(w) >= 4 and any(index.word_df(w[:i], event_id) and index.word_df(w[i:], event_id) for i in range(2, len(w) - 1)):
            continue
        missing.append((w, "다른 행사" if glob else None))
    return missing


_PRICE_Q = ("얼마", "비용", "가격", "단가", "금액", "요금", "수수료")
_NUM_WON = re.compile(r"\d[\d,]*\s*(원|만원|천원|%|㎡|m|kw|kW|톤|t\b)")


def _pick_sentences(question, chunks, limit=3):
    qset = set(tokenize(question, expand=True))
    wants_number = any(w in question for w in _PRICE_Q) or re.search(r"몇|언제|기간|시간|높이|규격|크기", question)
    cands = []
    for rank, c in enumerate(chunks):
        for s in split_sentences(c["text"]):
            st = set(tokenize(s))
            overlap = len(qset & st)
            if not overlap:
                continue
            score = overlap / (1 + len(st) ** 0.5) + (0.3 if rank == 0 else 0)
            if len(s) < 12 or re.fullmatch(r"[\s\d.()가-힣A-Za-z·]{0,14}", s):
                score *= 0.3  # 제목·번호 조각("유선 LAN 설치 1.")은 근거 문장이 아니다
            if wants_number and _NUM_WON.search(s):
                score *= 1.6  # 수치를 묻는 질문엔 수치가 있는 문장을 우선
            cands.append((score, s, c))
    cands.sort(key=lambda x: -x[0])
    chosen, seen = [], set()
    top = cands[0][0] if cands else 0
    for sc, s, c in cands:
        if chosen and sc < top * 0.45:  # 첫 근거보다 훨씬 약한 문장은 군더더기라 뺀다
            break
        key = s[:40]
        if key in seen:
            continue
        seen.add(key)
        chosen.append((s, c))
        if len(chosen) == limit:
            break
    return chosen


def _label(c):
    name = c.get("short") or c["title"]
    if c["doc_id"].startswith(("notice-", "approved-faq-")):   # 공지·승인 FAQ는 쪽이 아니라 글 번호
        return f"{name} #{c['page']}"
    if c.get("page") is None:
        return f"{name}" + (f" · {c['heading_path']}" if c.get("heading_path") else "")
    return f"{name} {c['page']}쪽"


def _cite(c):
    return {"doc_id": c["doc_id"], "title": c["title"], "page": c.get("page"), "page_to": c.get("page_to"), "loc": c.get("loc"),
            "heading_path": c.get("heading_path"), "event_id": c["event_id"], "approved_by": c.get("approved_by"), "chunk_id": c["id"],
            "content_type": c.get("content_type"), "human_transcribed": c.get("human_transcribed", False),
            "review_status": c.get("review_status"), "source_url": c.get("source_url"), "quote": (c.get("text") or "")[:240]}


def _ctx(chunks, seen):
    """LLM에 줄 근거: [(출처 번호, 라벨, 본문)] 번호 순. 같은 문서·쪽(=같은 번호)의 청크는 본문을 이어 붙인다."""
    by = {}
    for c in chunks:
        key = (c["doc_id"], c["page"])
        if key not in seen:
            continue
        n = seen[key]
        ent = by.setdefault(n, {"label": _label(c), "ids": set(), "text": []})
        if c["id"] not in ent["ids"]:
            ent["ids"].add(c["id"])
            ent["text"].append(c.get("text") or "")
    return [(n, by[n]["label"], "\n".join(by[n]["text"])[:2600]) for n in sorted(by)]


OPINION = ("추천", "어떤 게 좋", "뭐가 좋", "괜찮은", "제일 좋", "가장 좋", "어디가 좋")
# 코엑스가 아닌 전시장: 이 서비스 자료(코엑스 행사·코엑스 공통 규정)에는 그 전시장 규정이 없다.
OTHER_VENUES = ("킨텍스", "kintex", "벡스코", "bexco", "엑스코", "exco", "송도컨벤시아", "김대중컨벤션", "aT센터", "at센터", "세텍", "setec", "수원메쎄", "대전컨벤션", "dcc")


def answer(index, question, event_id, conflicts=None, topics=None, k=5, include_archive=False, hybrid=None):
    if any(w in question for w in OPINION):
        # 공식 문서는 업체·제품을 추천하지 않는다. 판단을 대신하지 않고 목록으로 안내한다.
        return {"status": "확인 필요", "mode": "none",
                "answer": "공식 문서는 특정 업체나 방법을 추천하지 않습니다. 코엑스 등록 서비스협력업체 목록(협력업체 탭)에서 분야별 업체를 확인하시고, "
                          "선택은 참가기업이 직접 하셔야 합니다.",
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "추천·의견 질문"}, "candidates": []}
    low = question.lower()
    venue = next((v for v in OTHER_VENUES if v.lower() in low), None)
    if venue and event_id != "none":
        return {"status": "확인 필요", "mode": "none",
                "answer": f"'{venue}'은(는) 이 서비스가 담고 있는 코엑스 행사·코엑스 전시장 규정 범위 밖입니다. 해당 전시장 또는 그 행사 사무국 자료를 확인하세요.",
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "다른 전시장"}, "candidates": []}
    # 검색은 두 번: (1) 키워드(BM25)만 — '답할 근거가 있는가'는 이것으로만 판정한다. (2) 하이브리드(BM25 + 임베딩) — 답에 쓸 청크 순서.
    # 임베딩 유사도는 답이 없는 질문에서도 높게 나와(실측: 보류해야 할 질문 0.77~0.88, 답할 질문 0.80~0.94로 겹침) 보류 판정에는 쓰지 않는다.
    # → 임베딩을 켜도 '답한다/보류한다'는 켜기 전과 똑같고, 달라지는 것은 어느 청크를 먼저 보여주느냐뿐이다.
    lex = index.search(question, event_id=event_id, k=k, include_archive=include_archive, hybrid=False)
    hits = index.search(question, event_id=event_id, k=k, include_archive=include_archive, hybrid=hybrid)
    retrieval = hits[0].get("retrieval", "bm25") if hits else "bm25"
    if retrieval != "hybrid":
        hits = lex
    conflicts = conflicts or []
    related = []
    for t in topics or []:
        if any(a in question for a in t["aliases"]):
            related.extend(c for c in conflicts if c["topic"] == t["name"])

    top = lex[0] if lex else None
    coverage = _coverage(question, " ".join(h["text"] for h in lex[:2])) if lex else 0.0
    coverage1 = _coverage(question, top["text"]) if top else 0.0
    missing = _missing_terms(index, question, event_id)
    # 핵심어가 하나뿐인 짧은 질문('AED는 어디 있어?')은 검색 점수 자체가 낮게 나온다 → 그 한 낱말이 1위 청크에 있으면 문턱을 절반으로
    one_word = len(_content_words(question)) <= 1
    min_score = MIN_SCORE * 0.5 if (one_word and coverage1 >= 1.0) else MIN_SCORE
    grounded = bool(top) and top["score"] >= min_score and coverage >= MIN_COVERAGE and coverage1 >= MIN_COVERAGE_TOP1 and not missing

    if not grounded:
        other = [w for w, kind in missing if kind == "다른 행사"]
        none_ = [w for w, kind in missing if kind is None]
        why = ""
        if none_:
            why += f" (문서에 없는 표현: {', '.join(none_)})"
        if other:
            why += f" ('{', '.join(other)}'은(는) 선택한 행사 자료가 아니라 다른 행사 자료에만 나옵니다 — 행사 선택을 확인해 주세요)"
        return {"status": "확인 필요", "mode": "none",
                "answer": "등록된 공식 문서에서 이 질문의 근거를 찾지 못했습니다" + why
                          + ". 추측해서 답하지 않고 사무국 질문함에 전달합니다.",
                "evidence": [], "citations": [], "conflicts": related,
                "debug": {"top_score": top["score"] if top else 0, "coverage": round(coverage, 2), "coverage_top1": round(coverage1, 2), "missing": missing,
                          "retrieval": retrieval},
                # 답은 아니지만 가장 가까운 문서(화면에 '참고로 볼 문서'로만 보여준다). 다른 행사 낱말이 낀 질문에는 붙이지 않는다(이 행사 문서를 답처럼 보이게 하지 않으려고).
                "candidates": [] if other else [_cite(h) | {"score": h["score"]} | ({"sem": h["sem"]} if "sem" in h else {}) for h in hits[:3]],
                # 화면에 '참고로 볼 만한 문서'로 보여줄 것: 임베딩 검색일 때만, 질문과 뜻이 어느 정도 가까운 것만(날씨·주식 같은 무관한 질문에 문서를 들이밀지 않으려고).
                # 0.83은 표시용 문턱일 뿐 정답 판정이 아니다(무관한 질문 0.77~0.82, 말만 바꾼 질문 0.80~0.89로 겹친다).
                "near": [] if other else [_cite(h) | {"sem": h["sem"]} for h in hits[:3] if h.get("sem", 0) >= NEAR_MIN_SEM]}

    used = hits[:3]
    # 수치를 묻는데 상위 3개에 수치 문장이 없으면, 4~5위 중 수치가 있는 청크(가격표 등)를 끌어올린다
    if any(w in question for w in _PRICE_Q) and not any(_NUM_WON.search(h["text"]) for h in used):
        extra = next((h for h in hits[3:] if _NUM_WON.search(h["text"])), None)
        if extra:
            used = hits[:2] + [extra]
    text, mode = None, "extractive"   # LLM 정리는 service.ask가 규칙·충돌 정보를 붙인 뒤에 한다(backend/core/llm.py)

    # 답 먼저: 질문 유형에 맞는 문장·표 행·FAQ 답을 맨 위에 올리고, 나머지는 '함께 볼 내용'으로 붙인다(문장은 원문 그대로).
    # 답 문장은 검색 상위 5개 청크에서 고르고, 출처 번호는 실제로 인용한 청크부터 매긴다
    pool = used + [h for h in hits[:5] if h not in used]
    intent, picked = compose.pick(question, pool, index, event_id)
    citations, seen = [], {}
    for c in [c for _, c, _ in picked] + used:
        key = (c["doc_id"], c["page"])
        if key not in seen and len(citations) < 4:
            seen[key] = len(citations) + 1
            citations.append(_cite(c) | {"score": c["score"]})

    def num(c):
        return seen.get((c["doc_id"], c["page"]), 1)

    evidence = [{"sentence": u["text"], "display": compose.render(u, c, question, intent), "cite": num(c), **_cite(c)} for u, c, _ in picked]
    direct = None
    if picked and picked[0][2] >= DIRECT_MIN:
        direct = evidence[0]["display"]
    if text is None:
        if direct:
            first, _, rest = direct.partition("\n")
            text = f"{first} [{evidence[0]['cite']}]" + ("\n" + rest if rest else "")
            more = evidence[1:]
            if more:
                text += "\n\n함께 확인할 내용\n" + "\n".join(f"• {e['display'].replace(chr(10) + '• ', ' / ').replace(chr(10), ' ')} [{e['cite']}]" for e in more)
        elif evidence:
            text = "질문에 딱 맞는 문장은 찾지 못했어요. 가장 가까운 공식 문서 내용은 아래와 같습니다.\n" + "\n".join(
                f"• {e['display'].replace(chr(10) + '• ', ' / ').replace(chr(10), ' ')} [{e['cite']}]" for e in evidence)
        else:
            text = "관련 문서는 찾았지만 질문에 답하는 문장을 고르지 못했어요. 아래 근거 문서를 열어 확인해 주세요."
        if related:
            text += "\n\n⚠ 이 항목은 문서 안에서 날짜가 서로 다르게 적혀 있습니다. 어느 쪽이 맞는지 임의로 고르지 않으니 사무국에 확인하세요."

    status = "사무국 확인 필요" if related else "근거 있음"
    return {"status": status, "mode": mode, "answer": text, "evidence": evidence, "citations": citations,
            "direct": direct, "intent": intent,
            "_ctx": _ctx([c for _, c, _ in picked] + used, seen),
            "conflicts": related, "debug": {"top_score": top["score"], "coverage": round(coverage, 2), "coverage_top1": round(coverage1, 2), "retrieval": retrieval,
                                            "pick_score": round(picked[0][2], 2) if picked else 0}}
