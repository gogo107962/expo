"""근거 기반 업무 Q&A.

1) 행사 필터를 걸어 관련 청크를 검색한다.
2) 근거가 충분하면 답한다. LLM 키가 있으면 LLM이 근거만으로 답을 쓰고,
   키가 없으면 근거 문장을 그대로 골라 보여준다(추출형).
3) 근거가 부족하면 지어내지 않고 '확인 필요'로 답하고 사무국 질문함에 넣는다.
4) 질문이 마감일 충돌 항목과 관련되면 경고를 붙인다.
"""
import json
import os
import re
import urllib.request

from .text import split_sentences, tokenize

STOP = {"어떻게", "무엇", "뭐", "되나요", "하나요", "있나요", "인가요", "알려", "주세요", "해야", "하나",
        "어디", "언제", "얼마", "까지", "우리", "저희", "회사", "제가", "어떤", "무슨", "어느", "무엇인가요", "가능한가요", "부스", "신청", "전시", "참가", "업체", "필요", "경우", "되는", "하는"}

MIN_SCORE = float(os.environ.get("QA_MIN_SCORE", "6.0"))
MIN_COVERAGE = float(os.environ.get("QA_MIN_COVERAGE", "0.45"))


def _content_words(q):
    words = [w for w in re.findall(r"[가-힣a-zA-Z0-9]+", q)]
    out = []
    for w in words:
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


_VERBISH = ("는", "은", "던", "요", "까", "나", "도", "면", "고", "서", "게", "지", "니", "려", "데", "해", "줘", "죠", "어", "야")


def _ends_with_rieul(w):
    """'올릴', '넣을'처럼 ㄹ받침으로 끝나는 관형형(동사)은 핵심 명사로 보지 않는다."""
    ch = w[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8


def _missing_terms(index, question):
    """질문의 핵심 명사 중 문서 전체에 한 번도 나오지 않는 단어(예: '점심').
    이런 단어가 있으면 비슷한 단어만 걸린 것이므로 답하지 않는다."""
    missing = []
    for w in _content_words(question):
        if w.endswith(_VERBISH) or len(w) < 2 or _ends_with_rieul(w):
            continue
        bigrams = [w[i:i + 2] for i in range(len(w) - 1)]
        if index._df.get(w, 0) or any(index._df.get(b, 0) for b in bigrams):
            continue
        # 동의어(가격→금액, 날짜→일자 등)가 문서에 있으면 없는 단어로 보지 않는다
        if any(index._df.get(s, 0) for s in tokenize(w, expand=True)[len(tokenize(w)):]):
            continue
        missing.append(w)
    return missing


def _pick_sentences(question, chunks, limit=3):
    qset = set(tokenize(question, expand=True))
    cands = []
    for rank, c in enumerate(chunks):
        for s in split_sentences(c["text"]):
            st = set(tokenize(s))
            overlap = len(qset & st)
            if overlap:
                cands.append((overlap / (1 + len(st) ** 0.5) + (0.3 if rank == 0 else 0), s, c))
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
            "review_status": c.get("review_status"), "source_url": c.get("source_url")}


def _llm_answer(question, chunks):
    """LLM 키가 있을 때만 사용. 근거 밖 내용 금지, [번호]로 출처 표시."""
    ctx = "\n\n".join(f"[{i + 1}] ({_label(c)})\n{c['text']}" for i, c in enumerate(chunks))
    system = ("너는 전시 참가기업과 사무국을 돕는 업무지식 Assistant다. 아래 근거에 있는 내용만으로 한국어로 답하라. "
              "문장마다 근거 번호를 [1]처럼 붙여라. 근거에 없는 내용은 추측하지 말고 '확인 필요'라고 써라. "
              "근거끼리 날짜나 금액이 다르면 둘 다 출처와 함께 적고 '사무국 확인 필요'라고 써라.")
    user = f"근거:\n{ctx}\n\n질문: {question}"
    if os.environ.get("ANTHROPIC_API_KEY"):
        body = {"model": os.environ.get("LLM_MODEL", "claude-sonnet-4-5"), "max_tokens": 700, "system": system,
                "messages": [{"role": "user", "content": user}]}
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                              "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
        return "".join(b.get("text", "") for b in data.get("content", []))
    if os.environ.get("OPENAI_API_KEY"):
        body = {"model": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
                                              "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
        return data["choices"][0]["message"]["content"]
    return None


def _foreign_numbers(text, chunks):
    """LLM 답변 속 숫자(3자리 이상) 중 근거 청크 원문에 없는 것. 하나라도 있으면 답변을 버린다."""
    src = re.sub(r"[\s,]", "", " ".join(c["text"] for c in chunks))
    out = []
    for n in set(re.findall(r"\d[\d,]{2,}", text)):
        if n.replace(",", "") not in src and n not in ("[1]", "[2]", "[3]"):
            out.append(n)
    return out


def answer(index, question, event_id, conflicts=None, topics=None, k=5):
    hits = index.search(question, event_id=event_id, k=k)
    conflicts = conflicts or []
    related = []
    for t in topics or []:
        if any(a in question for a in t["aliases"]):
            related.extend(c for c in conflicts if c["topic"] == t["name"])

    top = hits[0] if hits else None
    coverage = _coverage(question, " ".join(h["text"] for h in hits[:2])) if hits else 0.0
    missing = _missing_terms(index, question)
    grounded = bool(top) and top["score"] >= MIN_SCORE and coverage >= MIN_COVERAGE and not missing

    if not grounded:
        why = f" (문서에 없는 표현: {', '.join(missing)})" if missing else ""
        return {"status": "확인 필요", "mode": "none",
                "answer": "등록된 공식 문서에서 이 질문의 근거를 찾지 못했습니다" + why
                          + ". 추측해서 답하지 않고 사무국 질문함에 전달합니다.",
                "evidence": [], "citations": [], "conflicts": related,
                "debug": {"top_score": top["score"] if top else 0, "coverage": round(coverage, 2), "missing": missing},
                "candidates": [_cite(h) | {"score": h["score"]} for h in hits[:3]]}

    used = hits[:3]
    text, mode = None, "extractive"
    try:
        text = _llm_answer(question, used)
        if text:
            mode = "llm"
            bad = _foreign_numbers(text, used)
            if bad or "[" not in text:
                text, mode = None, f"extractive (LLM 답변 폐기: {'근거에 없는 숫자 ' + ','.join(bad) if bad else '출처 번호 없음'})"
    except Exception as e:  # 네트워크·키 오류 시 추출형으로 대체
        text, mode = None, f"extractive (LLM 오류: {type(e).__name__})"

    picked = _pick_sentences(question, used)
    evidence = [{"sentence": s, **_cite(c)} for s, c in picked]
    if text is None:
        text = "공식 문서에서 찾은 내용입니다.\n" + "\n".join(f"• {s} [{_label(c)}]" for s, c in picked)
        if related:
            text += "\n\n⚠ 이 항목은 문서 안에서 날짜가 서로 다르게 적혀 있습니다. 어느 쪽이 맞는지 임의로 고르지 않으니 사무국에 확인하세요."

    status = "사무국 확인 필요" if related else "근거 있음"
    citations, seen = [], set()
    for c in used:
        key = (c["doc_id"], c["page"])
        if key not in seen:
            seen.add(key)
            citations.append(_cite(c) | {"score": c["score"]})
    return {"status": status, "mode": mode, "answer": text, "evidence": evidence, "citations": citations,
            "conflicts": related, "debug": {"top_score": top["score"], "coverage": round(coverage, 2)}}
