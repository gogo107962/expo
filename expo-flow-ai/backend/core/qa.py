"""근거 기반 업무 Q&A.

1) 행사 필터를 걸어 관련 청크를 검색한다.
2) 근거가 충분하면 답한다. 여기서는 근거 문장을 골라 '답 먼저' 꼴로 만든다(추출형).
   LLM 키가 있으면 service.ask가 이 근거로 LLM 정리를 덧입힌다(backend/core/llm.py).
3) 근거가 부족하면 지어내지 않고 '확인 필요'로 답하고 사무국 질문함에 넣는다.
4) 질문이 마감일 충돌 항목과 관련되면 경고를 붙인다.
"""
import json
import os
import re

from . import compose, glossary
from .text import SYNONYMS, split_sentences, tokenize

STOP = {"어떻게", "무엇", "뭐", "누가", "누구", "되나요", "하나요", "있나요", "인가요", "알려", "주세요", "해야", "하나",
        "어디", "언제", "얼마", "까지", "우리", "저희", "회사", "제가", "어떤", "무슨", "어느", "무엇인가요", "가능한가요", "부스", "신청", "전시", "참가", "업체", "필요", "경우", "되는", "하는",
        # 구어체 질문에 붙는 말(문서에 없다고 해서 답을 보류할 이유가 아니다)
        "궁금", "궁금해", "궁금한", "궁금한데", "아무", "아무나", "뭐가", "뭘", "뭐야", "그냥", "대해", "대해서", "알려줘", "알고", "싶어", "싶은데", "싶어요", "연락처", "전화", "전화번호", "번호",
        "있어", "있어요", "있나", "있는지", "없어", "있음", "나요", "해요", "돼요", "써요", "뭐", "어떡해"}
_COLLOQ_TAIL = ("이랑", "랑", "하고", "한테", "이요", "인데", "는데")   # '문의랑', '계약이랑' — 조사 사전에 없는 구어 꼬리

MIN_SCORE = float(os.environ.get("QA_MIN_SCORE", "15.0"))        # 청크가 1,000자로 커져 점수대가 올라감(2026-11-09 재조정)
MIN_COVERAGE = float(os.environ.get("QA_MIN_COVERAGE", "0.45"))  # 상위 2개 청크 기준
DIRECT_MIN = float(os.environ.get("QA_DIRECT_MIN", "0.5"))   # 이 점수 미만이면 '직접 답'이라 하지 않고 '가장 가까운 내용'으로 보여준다
DIRECT_MIN_COVERAGE = float(os.environ.get("QA_DIRECT_MIN_COVERAGE", "0.6"))   # 직접 답 문장(+소제목·윗줄)이 담아야 하는 질문 핵심어 비율 — 핵심어 둘 중 하나만 맞으면 직접 답이 아니다
RELAXED = os.environ.get("QA_RELAXED", "on").lower() not in ("off", "0", "false", "no")   # 구어체 질문 구제(느슨한 판정) — 임베딩이 켜져 있을 때만 동작
SEM_CONFIRM_FRAC = float(os.environ.get("QA_SEM_CONFIRM_FRAC", "0.5"))   # 느슨한 판정으로 고른 청크가 임베딩 순위에서 아래쪽 절반이면 보류(뜻이 먼 청크를 키워드만 보고 내놓지 않게)
RELATED_WIDE_K = int(os.environ.get("QA_RELATED_WIDE_K", "12"))   # 느슨한 판정에서 처음 고른 조각이 주제에서 벗어났을 때 다시 찾아볼 검색 상위 개수
RELATED_MIN_COVERAGE = float(os.environ.get("QA_RELATED_MIN_COVERAGE", "0.4"))     # 느슨한 판정에서 보여 줄 조각 하나가 담아야 하는 질문 핵심어 비율
NEAR_MIN_SEM = float(os.environ.get("QA_NEAR_MIN_SEM", "0.83"))   # 보류한 질문에 '참고로 볼 만한 문서'를 붙이는 코사인 문턱(표시용)
MIN_COVERAGE_TOP1 = float(os.environ.get("QA_MIN_COVERAGE_TOP1", "0.4"))  # 1위 청크만으로도 핵심어 40%는 있어야 답한다


_JOSA1 = set("은는이가을를에의도와과로만")


def _content_words(q, known=None):
    """질문의 핵심어(주로 명사). known(낱말)→문서에 있는가 를 주면, 문서에 없는 낱말 중 서술어("깔아", "맡겨도")·부사("갑자기")·
    한 글자 명사+조사("불에", "돈이")는 핵심어에서 뺀다 — 이런 말이 문서에 없다고 답을 보류할 이유는 아니다."""
    sp = glossary.spans(q) if known else []
    out = []
    for m in re.finditer(r"[가-힣a-zA-Z0-9]+", q):
        w = m.group(0)
        if any(a <= m.start() < b for a, b in sp):
            continue                                   # "밤새", "외국에서 들여온"처럼 사전의 여러-낱말 표현에 걸린 말은 문서 용어로 대신 센다
        for tail in _COLLOQ_TAIL:
            if len(w) > len(tail) + 1 and w.endswith(tail):
                w = w[: -len(tail)]
                break
        if w in STOP or (known and w in glossary.FUNCTION_WORDS) or compose._ASK_FORM.match(w):
            continue                                   # '얼마예요'·'어디예요'·'언제인가요' — 묻는 말에 어미가 붙은 꼴은 핵심어가 아니다
        if known:
            noun = glossary.hada_noun(w, known)        # '등록하는' → '등록'
            if noun:
                w = noun
        t = tokenize(w)
        if not (t and t[0] not in STOP and len(t[0]) >= 2):
            continue
        base = t[0]
        if known and base in glossary.FUNCTION_WORDS:
            continue
        if known:
            if glossary.is_alias(w) or glossary.is_alias(base):
                continue                               # 구어 낱말("명찰")은 그것이 가리키는 문서 용어("출입증")로 대신 센다(_coverage의 groups)
            if not known(base) and not SYNONYMS.get(base) and not SYNONYMS.get(w):
                if glossary.is_predicate(w) or (len(w) == 2 and w[1] in _JOSA1 and w[0] in glossary.ONE_CHAR_NOUNS):
                    continue                           # '불이'·'돈을' = 한 글자 명사 + 조사(아래 _missing_terms가 따로 본다). '주가'·'대가'는 명사 하나로 남긴다
        out.append(base)
    return out


def _coverage(question, text, known=None, groups=()):
    """핵심어 중 본문에 있는 비율. groups = 구어 표현이 가리키는 문서 용어 묶음(glossary.groups) — 묶음 하나를 핵심어 하나로 세고,
    묶음 안의 용어 중 하나라도 본문에 있으면 맞은 것으로 본다(맞는 문서면 있고, 엉뚱한 문서면 없어서 점수가 내려간다)."""
    cw = _content_words(question, known)
    total = len(cw) + len(groups)
    if not total:
        return 0.0
    tt = set(tokenize(text, expand=False))

    def has(w):
        syn = set(tokenize(w, expand=True))
        bigrams = {w[i:i + 2] for i in range(len(w) - 1)} or {w}
        return w in tt or bool(syn & tt) or (len(bigrams & tt) >= max(1, len(bigrams) // 2))

    hit = sum(1 for w in cw if has(w)) + sum(1 for g in groups if any(has(t) for t in g))
    return hit / total


def _direct_cover(question, around, known):
    """직접 답 후보 문장(+소제목·윗줄)에 질문 핵심어가 글자 그대로(또는 사전·말 바꿈으로) 들어 있는 비율.
    _coverage와 달리 글자 절반만 겹쳐도 맞다고 보지 않는다('참가비'를 '참가기업'의 '참가'로 맞히지 않는다). 서술어는 빼고, 구어 표현은 문서 용어 묶음으로 센다."""
    # '끝난'·'쓰는'·'있는데' 같은 서술어, '얼마야'·'어디예요' 같은 묻는 말, '시까지'·'개까지'(몇 시까지·몇 개까지) 같은 단위+조사는 세지 않는다
    cw = [w for w in _content_words(question, known)
          if not glossary.is_predicate(w) and not compose._ASK_FORM.match(w) and w not in compose.ASK_WORDS and not re.fullmatch(r"[가-힣]{1,2}(까지|부터)", w)]
    gs = glossary.groups(question)
    if not cw and not gs:
        return 1.0
    hay = re.sub(r"\s+", "", around.lower())

    def has(w):
        w = w.lower().replace(" ", "")
        return w in hay or any(v.lower().replace(" ", "") in hay for v in compose._variants(w))

    return (sum(1 for w in cw if has(w)) + sum(1 for g in gs if any(has(t) for t in g))) / (len(cw) + len(gs))


_LIST_KINDS = re.compile(r"종류|뭐가 ?있|뭐뭐|어떤 ?것들|무엇이 ?있|어떤 ?게 ?있")


def _prefer_key_noun(question, picked, index, event_id):
    """첫 문장이 질문의 가장 드문 핵심 명사(주제어)를 담지 않았는데 같은 조각의 다른 문장은 그 말을 담고 있으면, 그 문장은 조각 안의 다른 이야기다
    → 고른 문장들 가운데 주제어가 든 문장을 맨 앞으로 올린다.
    (예: "전기는 어떻게 신청해요?"에 FAQ '인터넷과 전기는 언제부터…'의 첫 문장 "인터넷은 LAN사용을 신청한 업체에게만…"을 직접 답으로 내던 것 — 2026-11-12 실측)
    FAQ처럼 답 문장이 주제어를 되풀이하지 않는 조각("네, 가능합니다")은 건드리지 않는다: 조각의 답 본문 어디에도 주제어가 없으면 그대로 둔다."""
    cw = [w for w in _content_words(question, index.word_df)
          if len(w) >= 2 and not glossary.is_predicate(w) and not compose._ASK_FORM.match(w) and w not in compose.ASK_WORDS]
    df = {w: index.word_df(w, event_id) for w in cw}
    cw = [w for w in cw if df[w] > 0]
    if not cw:
        return picked
    key = min(cw, key=lambda w: df[w])
    if sum(1 for w in cw if df[w] == df[key]) > 1:
        return picked                                       # 가장 드문 말이 하나로 정해지지 않으면 하지 않는다
    flat = lambda t: re.sub(r"\s+", "", t or "")
    u0, c0 = picked[0][0], picked[0][1]
    body = (c0.get("text") or "")
    body = body.split("A.", 1)[1] if body.lstrip().startswith("Q.") and "A." in body else body      # FAQ 조각은 질문 줄을 빼고 답 본문만 본다
    first = flat(u0.get("text"))
    if key not in flat(body) or any(w in first for w in cw) or any(flat(t).lower() in first.lower() for g in glossary.groups(question) for t in g):
        return picked                                       # 첫 문장에 질문의 명사(또는 사전이 이어 준 문서 용어)가 하나라도 있으면 그대로 둔다
    for i in range(1, len(picked)):
        if key in flat(picked[i][0].get("text")) and picked[i][2] >= DIRECT_MIN:
            return [picked[i]] + picked[:i] + picked[i + 1:]
    return picked


_VERBISH = ("는", "은", "던", "요", "까", "나", "도", "면", "고", "서", "게", "지", "니", "려", "데", "해", "줘", "죠", "어", "야", "돼", "됨", "됐", "함")


def _ends_with_rieul(w):
    """'올릴', '넣을'처럼 ㄹ받침으로 끝나는 관형형(동사)은 핵심 명사로 보지 않는다."""
    ch = w[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8


def _missing_terms(index, question, event_id=None, relaxed=False):
    """질문의 핵심 명사 중 (선택한 행사 + 코엑스 공통) 문서에 어절로 한 번도 나오지 않는 단어.
    - '점심'처럼 어디에도 없는 단어 → ('점심', None)
    - '푸드위크'처럼 다른 행사 자료에만 있는 단어 → ('푸드위크', '다른 행사')
    이런 단어가 있으면 비슷한 단어만 걸린 것이므로 답하지 않는다.
    어절 단위로 세므로 '비자'가 '소비자'의 조각으로 잡히지 않는다."""
    missing = []
    if relaxed:
        # 한 글자 명사 + 조사('밥은', '술을'): 핵심어 계산에서는 빠지지만, 문서에도 없고 사전에도 없는 말이면 '없는 주제'다
        sp = glossary.spans(question)
        for m in re.finditer(r"(?<![가-힣])([가-힣])(은|는|이|가|을|를|도|만|이랑|랑)(?![가-힣])", question):
            x = m.group(1)
            if x not in glossary.ONE_CHAR_NOUNS or SYNONYMS.get(x) or glossary.is_alias(x) or any(a <= m.start() < b for a, b in sp):
                continue
            if not index.word_df(x, event_id):
                missing.append((x, None))
    for w in _content_words(question, index.word_df if relaxed else None):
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
        # '…비' ↔ '…비용'은 같은 말이다('손상비' ↔ 문서의 '손상비용', '철거비용' ↔ '철거비') — 한쪽 표기가 문서에 있으면 없는 단어가 아니다
        if (len(w) >= 3 and w.endswith("비") and index.word_df(w + "용", event_id)) or (len(w) >= 4 and w.endswith("비용") and index.word_df(w[:-1], event_id)):
            continue
        # 복합어는 구성 어절 bigram이 어절로 존재하면 통과시키지 않는다(엄격) — 단, 3자 이상 접두 어절이 있으면 통과('참가업체'→'참가')
        if len(w) >= 4 and any(index.word_df(w[:i], event_id) for i in range(3, len(w))):
            continue
        # 문서에는 붙여 쓴 꼴로만 나오는 말('용접' ↔ 문서의 '용접작업등'·'용접기'): 그 말로 시작하는 어절이 둘 이상 있고, 남은 부분이 문서 낱말로 시작하면 없는 단어가 아니다(2026-11-23)
        if len(w) >= 2:
            vocab = index.vocabulary(event_id) if event_id else {}
            longer = [k for k in vocab if len(k) > len(w) and k.startswith(w) and any(index.word_df(k[len(w):len(w) + j], event_id) for j in (2, 3) if len(k) >= len(w) + j)]
            if longer:
                continue
        # 두 낱말을 붙여 쓴 복합어('야간작업' = 야간 + 작업): 두 조각이 모두 문서에 있으면 없는 단어가 아니다
        if len(w) >= 4 and any(index.word_df(w[:i], event_id) and index.word_df(w[i:], event_id) for i in range(2, len(w) - 1)):
            continue
        missing.append((w, "다른 행사" if glob else None))
    return missing


RARE_KEY_MAX_DF = 6      # 가장 드문 핵심어가 이 수 이하의 조각에만 나오면 그 조각을 모두 답 문장 후보에 넣는다
_PRICE_Q = ("얼마", "비용", "가격", "단가", "금액", "요금", "수수료")

_HALL = re.compile(r"(?:Hall\s*([A-D])(?![A-Za-z])|(?<![A-Za-z])([A-D])\s*홀)", re.I)


def _halls(t):
    return {(a or b).upper() for a, b in _HALL.findall(t or "")}


def hall_focus(question, hits):
    """질문이 특정 홀(A홀·Hall B…)을 물으면, 절 제목이 '다른 홀만' 가리키는 조각을 뒤로 보낸다(순서만 바꾸고 빼지는 않는다).
    예: "미디어 게이트 A홀 영상 해상도" → 'Hall C 제작 규격'(5248 x 2112)이 'Hall A 제작 규격'(7168 x 1664)보다 앞에 오던 것.
    본문이 아니라 절 제목만 본다(소싱인마켓 문서 본문에는 개최 장소 'C홀'이 자주 나와 본문으로 판단하면 엉뚱하게 밀린다)."""
    asked = _halls(question)
    if not asked or not hits:
        return hits
    def other_hall_only(h):
        hs = _halls(h.get("heading_path") or "")
        if not hs:      # 절 제목에 홀이 없으면 문서가 어느 홀 것인지 본다(홀별 평면도: …-dwg-hall-c-floor-…)
            m = re.search(r"hall-([a-d])(?:-|$)", h.get("doc_id") or "")
            hs = {m.group(1).upper()} if m else set()
        return bool(hs) and not (hs & asked)
    # 다른 홀만 가리키는 조각에는 표시를 남긴다 — 답 문장을 고를 때(compose.pick) 그 조각의 줄이 직접 답이 되지 않게 한다
    # ("Hall C 도우미 휴게실 면적은?"에 'Hall A' 절의 같은 이름 행 14.4·18.6㎡이 답으로 나오던 것). 검색 결과 사전을 고치지 않도록 복사본에 표시한다
    return sorted((dict(h, other_hall=True) if other_hall_only(h) else h for h in hits), key=lambda h: bool(h.get("other_hall")))      # 안정 정렬: 같은 그룹 안의 검색 순위는 그대로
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


# 수집한 사람이 붙인 해설('- (참고) …로 보임(추론)', '- (정정) …', '- → …로 추정')은 공식 문서 내용이 아니다 → LLM에 주는 근거에서 뺀다.
# — 2026-11-16 배포본: "전기는 얼마예요?" 덧붙임이 팀 수집본의 '(참고) 24시간 전기는 … 대체 품목으로 보임(화면 구조 기준 추론)'을 사실처럼 옮겼다(지시문 7번만으로는 막히지 않음).
_COLLECTOR_NOTE = re.compile(r"(?:^|\s)-\s*(?:\((?:참고|정정)\)|→)\s.*?(?=\s-\s|$)", re.S)


# 소싱인마켓 2026 조립부스 매뉴얼(공식 PDF)의 쪽마다 다른 전시회('AI Summit Seoul & Expo') 사무국 연락처가 꼬리말로 찍혀 있다(시공사 양식의 흔적으로 보임).
# LLM이 이것을 "사무국 연락처"로 옮겨 적었다(2026-11-17 배포본 답 2건에서 확인) → LLM에 주는 근거에서 이 꼬리말을 뺀다. 원문·Library 표시는 그대로 둔다.
_FOREIGN_FOOTER = re.compile(r"AI Summit Seoul\s*&\s*Expo 사무국[\s/|TEH]*[\d\-/ ]{8,}[\s/|]*\S+@\S+[\s/|]*(?:aisummit\.co\.kr)?")


def strip_collector_notes(text):
    return _COLLECTOR_NOTE.sub("", _FOREIGN_FOOTER.sub(" ", text or "")).strip()


# 장소 표현(홀·층·입구·데스크…): "어디" 질문에서 근거에 장소가 적혀 있는지 볼 때 쓴다
_PLACE_CUE = re.compile(r"[A-D]\s?홀|Hall\s?[A-D]|\d\s?층|입구|데스크|로비|게이트|주차장|하역장|로딩독|\d{3}\s?호")


def _where_lines(question, ctx_chunks, seen, index, event_id):
    """장소를 묻는 질문("어디")인데 LLM에 줄 근거에 '핵심 낱말 + 장소 표현'이 함께 든 줄이 없으면,
    이미 인용한 문서(같은 출처 번호)의 다른 조각에서 그런 줄을 찾아 돌려준다(최대 3줄, 없으면 None).
    — 2026-11-18 배포본: "출입증은 언제 어디서 받아요?"의 답이 "발급대의 구체적인 위치는 확인하지 못했어요"라고 했다.
      인용한 「전시회 주요일정」의 다른 조각에 '출입증 배포 | 11.24(화) 14:00 ~ | 전시장 C홀 등록입구 발급' 줄이 있었는데 근거에 들어가지 않았다.
    검색 순위·추출형 답·출처 번호는 바꾸지 않는다(LLM이 읽는 근거에 줄만 더한다)."""
    if "어디" not in question or not ctx_chunks:
        return None
    try:
        words = [w for w in compose._stem(compose.qwords(question), index, event_id) if len(w) >= 2 and index.word_df(w, event_id) > 0]
    except Exception:  # noqa: BLE001 — 근거 보충은 실패해도 답은 그대로 만든다
        return None
    if not words:
        return None
    key = min(words, key=lambda w: index.word_df(w, event_id))      # 문서에 가장 드물게 나오는 낱말이 질문의 주제

    def lines_of(text):
        """핵심 낱말에서 60자 안에 장소 표현이 있는 곳을, 표의 한 행(또는 앞뒤 문장) 단위로 잘라 돌려준다. 조각 본문은 줄바꿈 없이 이어져 있다."""
        text, out = re.sub(r"\s+", " ", text or ""), []
        for m in re.finditer(re.escape(key), text):
            cue = next((c for c in _PLACE_CUE.finditer(text, max(0, m.start() - 60), min(len(text), m.end() + 60))), None)
            if not cue:
                continue
            lo, hi = min(m.start(), cue.start()), max(m.end(), cue.end())
            a0 = max(text.rfind("| |", max(0, lo - 150), lo), text.rfind(". ", max(0, lo - 150), lo), text.rfind("• ", max(0, lo - 150), lo) - 2 if "|" not in text[max(0, lo - 150):lo] else -1)
            b0 = min([x for x in (text.find("| |", hi, hi + 200), text.find(". ", hi, hi + 200)) if x >= 0] or [min(len(text), hi + 80)])
            seg = text[(a0 + 3 if a0 >= 0 else max(0, lo - 40)):b0].strip(" |")
            if seg and seg not in out:
                out.append(seg)
        return out
    if any(lines_of(strip_collector_notes(c.get("text") or "")) for c in ctx_chunks):
        return None                                                 # 이미 장소가 적힌 줄이 근거에 있다
    have = {c["id"] for c in ctx_chunks}
    for base in ctx_chunks:
        k = (base["doc_id"], base["page"])
        if k not in seen:
            continue
        found = []
        for c in index.chunks:
            if c.get("doc_id") != base["doc_id"] or c.get("page") != base["page"] or c["id"] in have or not c.get("searchable", True):
                continue
            found += [ln[:300] for ln in lines_of(strip_collector_notes(c.get("text") or ""))]
        if found:
            return {**base, "id": base["id"] + "+where", "text": "(같은 문서의 다른 부분)\n" + "\n".join(list(dict.fromkeys(found))[:3])}
    return None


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
            ent["text"].append(strip_collector_notes(c.get("text") or ""))
    return [(n, by[n]["label"], "\n".join(by[n]["text"])[:2600]) for n in sorted(by)]


OPINION = ("추천", "어떤 게 좋", "뭐가 좋", "괜찮은", "제일 좋", "가장 좋", "어디가 좋")
# 코엑스가 아닌 전시장: 이 서비스 자료(코엑스 행사·코엑스 공통 규정)에는 그 전시장 규정이 없다.
OTHER_VENUES = ("킨텍스", "kintex", "벡스코", "bexco", "엑스코", "exco", "송도컨벤시아", "김대중컨벤션", "aT센터", "at센터", "세텍", "setec", "수원메쎄", "대전컨벤션", "dcc")


# 흔해서 주제를 가르지 못하는 사전 용어(이 말만으로는 '관련 있다'고 보지 않는다)
_GROUP_GENERIC = {"금액", "비용", "연락처", "전화", "위치", "층", "마감", "기한", "기간", "일정", "필수", "수량", "인원", "매수", "물품", "전시품", "담당자", "변경",
                  "참가업체", "참가기업", "현장", "해외", "규격", "높이", "m", "공급", "납부", "할인", "준비", "배포", "표기", "첨부", "업로드", "반입", "시공", "장치공사"}


def related_lead(question):
    """느슨한 판정으로 찾은 답의 첫 줄: 질문을 어떤 문서 용어로 이해했는지 밝힌다(사전이 이어 준 말). 답이 아니라 관련 내용임을 적는다."""
    names = []
    for g in glossary.groups(question):
        t = next((x for x in g if re.search(r"[가-힣]", x)), g[0])
        if t not in names:
            names.append(t)
    how = f"질문을 ‘{' · '.join(names[:4])}’(으)로 이해하고 찾았어요. " if names else ""
    return how + "문서와 표현이 달라 확정 답은 아니에요 — 관련된 공식 문서 내용이니 근거 문서를 함께 확인해 주세요."


_SCOPE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "config", "out_of_scope.json")
_SCOPE = None


def out_of_scope(question):
    """질문이 '다루지 않는 주제' 목록(data/config/out_of_scope.json)에 걸리면 그 항목, 아니면 None. 파일이 없으면 아무것도 걸리지 않는다."""
    global _SCOPE
    if _SCOPE is None:
        try:
            with open(_SCOPE_PATH, encoding="utf-8") as f:
                _SCOPE = [{**t, "_re": [re.compile(p) for p in t.get("patterns", [])]} for t in json.load(f).get("topics", [])]
        except (OSError, ValueError):
            _SCOPE = []
    for t in _SCOPE:
        if any(p.search(question) for p in t["_re"]):
            return t
    return None


_GAPS_PATH = os.path.join(os.path.dirname(_SCOPE_PATH), "known_gaps.json")
_GAPS = None


def known_gap(question, event_id):
    """질문이 '문서에 없다고 확인한 주제'(data/config/known_gaps.json)에 걸리면 그 항목, 아니면 None. 파일이 없으면 아무것도 걸리지 않는다."""
    global _GAPS
    if _GAPS is None:
        try:
            with open(_GAPS_PATH, encoding="utf-8") as f:
                _GAPS = [{**g, "_re": [re.compile(p) for p in g.get("patterns", [])]} for g in json.load(f).get("gaps", [])]
        except (OSError, ValueError):
            _GAPS = []
    for g in _GAPS:
        if event_id in (g.get("events") or []) and not any(x in question for x in g.get("except") or []) and any(p.search(question) for p in g["_re"]):
            return g
    return None


_COMPARE = re.compile(r"([가-힣A-Za-z0-9]{2,12}?)\s*(?:이랑|하고|랑|와|과|,|vs\.?)\s*([가-힣A-Za-z0-9]{2,12}?)(?:은|는|의|을|를|이|가)?\s*(?:간의\s*)?(?:차이|비교|다른\s*점|뭐가\s*달라|어떻게\s*달라|뭐가\s*다르|어떻게\s*다르|중에)")


def compare_entities(question):
    """둘을 비교해 달라는 질문이면 비교 대상 두 개를 돌려준다. 아니면 빈 목록."""
    m = _COMPARE.search(question or "")
    if not m:
        return []
    a, b = m.group(1).strip(), m.group(2).strip()
    return [a, b] if a and b and a != b else []


def answer(index, question, event_id, conflicts=None, topics=None, k=5, include_archive=False, hybrid=None, force_relaxed=False):
    if any(w in question for w in OPINION):
        # 공식 문서는 업체·제품을 추천하지 않는다. 판단을 대신하지 않고 목록으로 안내한다.
        return {"status": "확인 필요", "mode": "none",
                "answer": "공식 문서는 특정 업체나 방법을 추천하지 않아요. 코엑스 등록 서비스협력업체 목록(협력업체 탭)에서 분야별 업체를 확인하시고, "
                          "선택은 참가기업이 직접 하셔야 해요.",
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "추천·의견 질문"}, "candidates": []}
    topic = out_of_scope(question)
    if topic:
        return {"status": "확인 필요", "mode": "none",
                "answer": f"'{topic['name']}'은(는) 제가 다루는 범위(전시 참가 준비 규정·절차) 밖이에요. {topic.get('advice', '')}".strip(),
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "범위 밖 주제", "topic": topic["name"]}, "candidates": []}
    gap = known_gap(question, event_id)
    if gap:
        note = (gap.get("note") or {}).get(event_id)
        return {"status": "확인 필요", "mode": "none",
                "answer": f"'{gap['name']}'은 이 행사의 공식 문서에 없는 내용이에요(등록된 문서를 모두 찾아 확인했어요). 추측해서 답하지 않고, 질문을 사무국 질문함에 전달해 둘게요."
                          + (f"\n참고: {note}" if note else ""),
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "문서에 없는 주제(확인됨)", "topic": gap["name"]}, "candidates": []}
    low = question.lower()
    venue = next((v for v in OTHER_VENUES if v.lower() in low), None)
    if venue and event_id != "none":
        return {"status": "확인 필요", "mode": "none",
                "answer": f"'{venue}'은(는) 제가 가진 자료(코엑스 행사·코엑스 전시장 규정) 범위 밖이에요. 해당 전시장이나 그 행사 사무국 자료를 확인해 주세요.",
                "evidence": [], "citations": [], "conflicts": [], "debug": {"reason": "다른 전시장"}, "candidates": []}
    # 판정은 두 단계다.
    #  엄격(strict): 키워드(BM25) 검색 결과에 질문의 모든 핵심어(서술어 포함)를 맞춰 본다 — 2026-11-10까지의 판정 그대로. 통과하면 '직접 답'을 만든다.
    #  느슨(relaxed): 엄격에서 떨어진 구어체 질문 구제. 구어 사전으로 문서 용어를 잇고(glossary), 문서에 없는 서술어·부사는 핵심어에서 뺀 뒤 다시 본다.
    #    통과해도 '직접 답'이라고 하지 않고 '관련 문서 내용'으로만 보여준다(추출형은 말이 다른 질문에서 엉뚱한 문장을 고르는 일이 잦다 — 2026-11-11 실측).
    #    임베딩이 켜져 있을 때만 쓰고, 고른 청크가 임베딩 순위에서 아래쪽 절반이면(SEM_CONFIRM_FRAC) 보류한다.
    # 임베딩 유사도 값 자체는 답이 없는 질문에서도 높게 나와(0.77~0.88 vs 0.80~0.94) 판정 문턱으로 쓰지 않는다.
    def gate(lex, relaxed):
        top = lex[0] if lex else None
        known = index.word_df if relaxed else None
        extra = glossary.groups(question) if relaxed else []
        cov = _coverage(question, " ".join(h["text"] for h in lex[:2]), known, extra) if lex else 0.0
        cov1 = _coverage(question, top["text"], known, extra) if top else 0.0
        miss = _missing_terms(index, question, event_id, relaxed)
        # 핵심어가 하나뿐인 짧은 질문('AED는 어디 있어?')은 검색 점수 자체가 낮게 나온다 → 그 한 낱말이 1위 청크에 있으면 문턱을 절반으로
        one_word = len(set(_content_words(question, known))) + len(extra) <= 1
        min_score = MIN_SCORE * 0.5 if (one_word and cov1 >= 1.0) else MIN_SCORE
        ok = bool(top) and top["score"] >= min_score and cov >= MIN_COVERAGE and cov1 >= MIN_COVERAGE_TOP1 and not miss
        return ok, cov, cov1, miss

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

    grounded, coverage, coverage1, missing = gate(lex, False)
    top = lex[0] if lex else None
    tier = "strict" if grounded else None
    if force_relaxed:        # 엄격 판정은 통과했지만 직접 답을 못 만든 구어 질문: 사전이 이어 준 용어로 다시 고른다(service.ask가 부른다)
        grounded, tier = False, None
    if not grounded and retrieval == "hybrid" and RELAXED:
        lex2 = index.search(question, event_id=event_id, k=k, include_archive=include_archive, hybrid=False, expand=True)
        ok2, cov2, cov12, miss2 = gate(lex2, True)
        missing = miss2          # 보류 안내문에는 서술어("깔아")가 아니라 진짜 없는 명사만 보여준다
        if ok2:
            grounded, coverage, coverage1, tier = True, cov2, cov12, "relaxed"
            top = lex2[0]
            hits = index.search(question, event_id=event_id, k=k, include_archive=include_archive, hybrid=hybrid, expand=True)
        else:
            # 질문의 낱말은 문서와 거의 안 겹치지만("남은 짐을 본국으로 돌려보내려면") 사전이 문서 용어 묶음을 둘 이상 이어 줬고(반송·재반출 + 해외)
            # 그 묶음을 모두 담은 조각이 있으면, 그 조각을 근거로 '관련 문서 내용'을 낸다(묶음 하나만으로는 하지 않는다 — 낱말 하나 겹침으로 답하지 않으려고).
            gs = glossary.groups(question)
            if len(gs) >= 2 and any(not all(t in _GROUP_GENERIC for t in g) for g in gs):      # 묶음 둘 이상, 그중 하나는 넓은 말(금액·위치·해외…)이 아닌 것
                lex3 = index.search(" ".join(t for g in gs for t in g), event_id=event_id, k=RELATED_WIDE_K, include_archive=include_archive, hybrid=False)
                flat = lambda h: re.sub(r"\s+", "", ((h.get("heading_path") or "") + h["text"]).lower())
                both = [h for h in lex3 if all(any(t.lower().replace(" ", "") in flat(h) for t in g) for g in gs)]
                if both and not miss2:
                    grounded, tier, top, hits = True, "relaxed", both[0], both[:k]

    def hold(reason=None):
        """보류 답(근거 부족): 지어내지 않고 사무국 질문함으로."""
        other = [w for w, kind in missing if kind == "다른 행사"]
        none_ = [w for w, kind in missing if kind is None]
        why = ""
        if none_:
            why += f" (문서에 없는 표현: {', '.join(none_)})"
        if other:
            why += f" ('{', '.join(other)}'은(는) 선택한 행사 자료가 아니라 다른 행사 자료에만 나옵니다 — 행사 선택을 확인해 주세요)"
        return {"status": "확인 필요", "mode": "none",
                "answer": "이 내용은 등록된 공식 문서에서 찾지 못했어요" + why
                          + ". 추측해서 답하지 않고, 질문을 사무국 질문함에 전달해 둘게요.",
                "evidence": [], "citations": [], "conflicts": related,
                "debug": {"top_score": top["score"] if top else 0, "coverage": round(coverage, 2), "coverage_top1": round(coverage1, 2), "missing": missing,
                          "retrieval": retrieval, "tier": tier, "held_because": reason},
                # 답은 아니지만 가장 가까운 문서(화면에 '참고로 볼 문서'로만 보여준다). 다른 행사 낱말이 낀 질문에는 붙이지 않는다(이 행사 문서를 답처럼 보이게 하지 않으려고).
                "candidates": [] if other else [_cite(h) | {"score": h["score"]} | ({"sem": h["sem"]} if "sem" in h else {}) for h in hits[:3]],
                # 화면에 '참고로 볼 만한 문서'로 보여줄 것: 임베딩 검색일 때만, 질문과 뜻이 어느 정도 가까운 것만(날씨·주식 같은 무관한 질문에 문서를 들이밀지 않으려고).
                # 0.83은 표시용 문턱일 뿐 정답 판정이 아니다(무관한 질문 0.77~0.82, 말만 바꾼 질문 0.80~0.89로 겹친다).
                "near": [] if other else [_cite(h) | {"sem": h["sem"]} for h in hits[:3] if h.get("sem", 0) >= NEAR_MIN_SEM]}


    if not grounded:
        return hold()

    hits = hall_focus(question, hits)
    used = hits[:3]
    # 수치를 묻는데 상위 3개에 수치 문장이 없으면, 4~5위 중 수치가 있는 청크(가격표 등)를 끌어올린다
    if any(w in question for w in _PRICE_Q) and not any(_NUM_WON.search(h["text"]) for h in used):
        extra = next((h for h in hits[3:] if _NUM_WON.search(h["text"])), None)
        if extra:
            used = hits[:2] + [extra]
    # 비교 질문("알파부스랑 프리미엄부스는 뭐가 달라요?"): 질문 전체로 찾으면 한쪽 문서만 올라오는 일이 있어,
    # 비교 대상마다 따로 찾은 조각을 근거에 더한다(대상별 2개까지). 답할지 말지(grounded) 판단은 위에서 원래 검색으로 이미 끝났다.
    for ent in compare_entities(question):
        have = {h["id"] for h in used}
        used = used + [h for h in index.search(ent, event_id=event_id, k=4, include_archive=include_archive, hybrid=hybrid) if h["id"] not in have][:2]
    text, mode = None, "extractive"   # LLM 정리는 service.ask가 규칙·충돌 정보를 붙인 뒤에 한다(backend/core/llm.py)

    # 답 먼저: 질문 유형에 맞는 문장·표 행·FAQ 답을 맨 위에 올리고, 나머지는 '함께 볼 내용'으로 붙인다(문장은 원문 그대로).
    # 답 문장은 검색 상위 5개 청크에서 고르고, 출처 번호는 실제로 인용한 청크부터 매긴다
    pool = used + [h for h in hits[:5] if h not in used]
    q_pick = question + (" " + " ".join(glossary.expand(question)) if glossary.expand(question) else "")   # 구어 표현이 가리키는 문서 용어를 붙여 문장을 고른다
    intent, picked = compose.pick(q_pick, pool, index, event_id)
    # 질문에서 가장 드문 명사(예: '조기신청')가 문서 전체에서 몇 조각에만 나오는데 고른 첫 문장에 그 말이 없으면,
    # 그 말이 든 조각에서 더 잘 맞는 문장을 찾아 맨 앞에 올린다. ("조기신청 할인은 어떻게 받아요?" — '할인' 때문에 주차 할인 문장이 맨 위에 오고,
    # 조기신청 단가표 조각은 검색 6위 밖이라 후보에 없었다.) 다른 문장을 더 붙이지는 않는다. 답할지 말지 판단은 위에서 이미 끝났다.
    if tier == "strict" and picked:
        kw = compose._stem(compose.qwords(question), index, event_id)
        kww = compose._weights(kw, index, event_id)
        rk = sorted((t for t in kw if kww[t] > 0.12), key=lambda t: -kww[t])
        nospace = lambda t: re.sub(r"\s+", "", t or "")
        if (len(rk) >= 2 and kww[rk[0]] >= 1.3 * kww[rk[1]] and len(rk[0]) >= 3 and not rk[0].endswith(_VERBISH) and not _ends_with_rieul(rk[0])
                and 0 < index.word_df(rk[0], event_id) <= RARE_KEY_MAX_DF and rk[0] not in nospace(picked[0][0]["text"])):
            have = {h["id"] for h in pool}
            more = [h for h in index.search(rk[0], event_id=event_id, k=RARE_KEY_MAX_DF, include_archive=include_archive, hybrid=False)
                    if h["id"] not in have and rk[0] in nospace(h["text"])]
            cand = [x for x in compose.pick(q_pick, more, index, event_id)[1] if rk[0] in nospace(x[0]["text"])] if more else []
            if cand and cand[0][2] >= picked[0][2]:
                picked = [cand[0]] + [x for x in picked if rk[0] in nospace(x[0]["text"])][:2]      # 그 말이 없는 문장(주차 할인)은 함께 내보내지 않는다
    def strong_first(picked, ok=lambda c: True, anchor_terms=None):
        """"현수막 달아도 돼요?"처럼 되는지 묻는데 고른 문장에 금지·가능 표현이 없으면, 검색 상위 12개 조각에서 질문 핵심어와 금지·가능 표현이 함께 있는 문장을 찾아 맨 앞에 둔다.
        (그 문장: '전단지 / 깃발 / 현수막 등 … 원칙적으로 금지됩니다' — 7위 조각이라 처음 다섯 조각에 없었다)"""
        if intent != "yesno" or any(compose.STRONG.search(u["text"]) for u, _, _ in picked):
            return picked
        have = {c["id"] for _, c, _ in picked}
        more = [h for h in index.search(question, event_id=event_id, k=RELATED_WIDE_K, include_archive=include_archive, hybrid=hybrid, expand=tier == "relaxed")
                if h["id"] not in have and ok(h)]
        extra = [x for x in compose.pick(q_pick, more, index, event_id, anchor_terms=anchor_terms)[1]
                 if compose.STRONG.search(x[0]["text"]) and x[0].get("has_anchor")] if more else []
        return extra[:1] + picked[:2] if extra else picked

    if tier == "strict" and (not picked or picked[0][2] < DIRECT_MIN):      # 이미 직접 답이 될 만큼 잘 맞는 문장을 골랐으면 바꾸지 않는다("조립부스에 뭐가 포함돼?")
        picked = strong_first(picked)
    citations, seen = [], {}
    for c in [c for _, c, _ in picked] + used:
        key = (c["doc_id"], c["page"])
        if key not in seen and len(citations) < 4:
            seen[key] = len(citations) + 1
            citations.append(_cite(c) | {"score": c["score"]})

    def num(c):
        return seen.get((c["doc_id"], c["page"]), 1)

    first_chunk = picked[0][1] if picked else (used[0] if used else None)
    sem = None
    if tier == "relaxed":
        # 구어 질문을 사전으로 이어 찾은 경우: 보여 줄 문서 조각마다 (1) 사전이 이어 준 주제어가 있고 (2) 질문의 핵심어를 일정 비율 이상 담고 있어야 한다.
        # (예: "참가비를 냈는데 못 나가게 되면 돈을 돌려받나요?" → '환불'로 이해했는데 고른 것이 세금계산서 안내·주차 할인권 환불)
        groups_all = glossary.groups(question)
        specific = [g for g in groups_all if not all(t in _GROUP_GENERIC for t in g)]

        def has_group(c, g):
            raw = re.sub(r"(?<=\d)\s?dB\b", " ", (c.get("heading_path") or "") + " " + c["text"]).lower()      # '85dB'(데시벨)는 'db'(명단)가 아니다
            body = re.sub(r"\s+", "", raw)
            for t in g:
                t = t.lower()
                if t.isascii():      # 영문 용어는 다른 영문 낱말의 일부로는 맞히지 않는다(숫자 뒤 단위 '1kw'는 인정)
                    if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", raw):
                        return True
                elif t.replace(" ", "") in body:
                    return True
            return False

        def on_topic(c, groups=None):
            if any(not has_group(c, g) for g in (specific if groups is None else groups)):
                return False
            return _coverage(question, (c.get("heading_path") or "") + " " + c["text"], index.word_df, groups_all) >= RELATED_MIN_COVERAGE

        def confirmed(c, strong):
            """임베딩 확인: 그 조각(또는 같은 문서의 바로 앞뒤 조각)이 의미 순위 위쪽 절반에 든다.
            사전이 이어 준 주제어 묶음 둘 이상을 한 조각이 모두 담고 있으면(strong) 낱말 근거가 충분하다고 보고 임베딩 확인을 건너뛴다
            — 영문 양식이 섞인 조각은 임베딩 순위가 크게 밀린다(예: '박스 MARKING' 조각 545위/671)."""
            r = index.semantic_rank(question, c["id"], event_id)
            if r is not None and r[0] <= SEM_CONFIRM_FRAC * r[2]:
                return r
            if strong:
                return r or (0, 0.0, 0)
            for nid in index.neighbors(c["id"]):
                rn = index.semantic_rank(question, nid, event_id)
                if rn is not None and rn[0] <= SEM_CONFIRM_FRAC * rn[2]:
                    return rn
            return None

        anchor_terms = [t for g in specific for t in g]
        if specific:
            # 검색 범위를 넓혀(상위 RELATED_WIDE_K) 주제어를 모두 담은 조각만 모아 그 안에서 고른다.
            # (처음 다섯 조각만 보면 '화물 출입구 : 6M × 5M' 같은 짧은 조각이 6위 밖으로 밀려 빠진다)
            wide = index.search(question, event_id=event_id, k=RELATED_WIDE_K, include_archive=include_archive, hybrid=hybrid, expand=True)
            cand = [h for h in wide if on_topic(h)]
            kept = []
            if cand:
                _, kept = compose.pick(q_pick, cand[:6], index, event_id, anchor_terms=anchor_terms)
                used = cand[:3]
            if not kept:
                kept = [p for p in picked if on_topic(p[1])]
            if not kept and len(specific) >= 2:
                if True:
                    # 주제가 둘인 질문("무거운 기계 + 바닥이 버티나" → 중량물·하중): 한 조각에 다 없으면 주제마다 위쪽 조각 둘에서 따로 골라 합친다(모든 주제가 채워질 때만)
                    per = [[h for h in wide if has_group(h, g)][:2] for g in specific]
                    if all(per):
                        parts, seen_txt = [], set()
                        for hs, g in zip(per, specific):
                            got = [x for x in compose.pick(q_pick, hs, index, event_id, anchor_terms=g)[1] if x[0]["text"] not in seen_txt][:2]
                            seen_txt.update(x[0]["text"] for x in got)
                            parts.append(got)
                        if all(parts):
                            kept = [x for i in range(2) for got in parts for x in got[i:i + 1]]     # 주제별 첫 조각을 먼저, 둘째 조각을 뒤에
                            used = [x[1] for x in kept]
            if not kept:
                return hold("관련 문서 조각에 질문의 주제어(" + " / ".join("·".join(g) for g in specific) + ")가 없음")
            picked = kept
            first_chunk = picked[0][1]
            citations, seen = [], {}                    # 뺀 조각의 출처 카드가 남지 않게 출처 번호를 다시 매긴다
            for c in [c for _, c, _ in picked] + [u for u in used if on_topic(u) or any(u["id"] == p[1]["id"] for p in picked)]:
                key = (c["doc_id"], c["page"])
                if key not in seen and len(citations) < 4:
                    seen[key] = len(citations) + 1
                    citations.append(_cite(c) | {"score": c["score"]})
        n0 = len(picked)
        picked = strong_first(picked, on_topic if specific else (lambda c: True), anchor_terms or None)
        if picked and (len(picked) != n0 or picked[0][1] is not first_chunk):
            first_chunk = picked[0][1]
            citations, seen = [], {}
            for c in [c for _, c, _ in picked] + used:
                key = (c["doc_id"], c["page"])
                if key not in seen and len(citations) < 4:
                    seen[key] = len(citations) + 1
                    citations.append(_cite(c) | {"score": c["score"]})
        if not specific and picked and [w for w in _content_words(question, index.word_df) if not glossary.is_predicate(w)]:
            # 사전이 이어 준 주제어가 없는 구어 질문: 보여 줄 조각에 질문의 명사가 글자 그대로 하나는 있어야 한다
            # ("부스에서 사진 찍어도 돼요?"에 '사진'이 없는 부스 유형 설명을 관련 내용으로 내놓지 않는다)
            if not any(_direct_cover(question, (p[1].get("heading_path") or "") + " " + p[1]["text"], index.word_df) > 0 for p in picked):
                return hold("관련 문서 조각에 질문의 낱말이 없음")
        strong = len(specific) >= 2 and bool(first_chunk) and all(has_group(first_chunk, g) for g in specific)
        if not strong and picked and compose.intent_of(question)[0] in ("yesno", "must"):
            # "토치 써도 돼요?"처럼 해도 되는지 묻는 말: 고른 문장 자체에 질문의 명사가 글자 그대로 있고 금지·허용을 말하는 문장이면
            # 낱말 근거가 충분하다고 본다(목록식 금지 문장 '용접기, 토치, 인화성물질 등…'은 임베딩 순위가 크게 밀린다 — 의미 순위 982).
            nouns = [w for w in _content_words(question, index.word_df) if len(w) >= 2 and not glossary.is_predicate(w) and w not in compose.ASK_WORDS]
            alts = [[w] for w in nouns] + [g for g in glossary.groups(question) if any(t in question for t in g)]      # 사전의 문서 용어를 질문이 그대로 쓴 경우('토치'): 같은 묶음의 말(화기)이 문장에 있으면 된다
            rule = re.compile(r"사용할 수 없|할 수 없다|금지|불가")
            for n_, p_ in enumerate(picked[:3]):
                t_ = p_[0].get("text") or ""
                if alts and all(any(w.replace(" ", "") in re.sub(r"\s+", "", t_) for w in alt) for alt in alts) and (compose.STRONG.search(t_) or rule.search(t_)):
                    picked = [p_] + picked[:n_] + picked[n_ + 1:]      # 금지·허용을 말하는 문장을 맨 앞으로
                    first_chunk, strong = p_[1], True
                    break
        sem = confirmed(first_chunk, strong) if first_chunk else None
        if sem is None:
            r0 = index.semantic_rank(question, first_chunk["id"], event_id) if first_chunk else None
            return hold("키워드로 찾은 청크를 임베딩이 확인해 주지 않음" + (f" (의미 순위 {r0[0]})" if r0 else ""))
    if tier != "relaxed" and len(picked) >= 2:
        picked = _prefer_key_noun(question, picked, index, event_id)
    # 질문 맨 앞의 두 낱말("부스 위치")이 이 행사 FAQ의 질문 문장에 그대로 있으면, 그 FAQ의 답을 맨 앞에 둔다.
    # ("부스 위치는 누가 정하나요?"에 FAQ '원하는 부스 위치를 선택할 수 있나요?'의 답 대신 독립부스 시공 문장이 나오던 것 — 2026-11-12)
    lead2 = compose.qwords(question)[:2]
    if picked and len(lead2) == 2 and all(len(w) >= 2 for w in lead2) and re.search(re.escape(lead2[0]) + r"\s?" + re.escape(lead2[1]) + r"(은|는|이|가|을|를|도)(\s|$)", question):      # 그 두 낱말이 질문의 주제('부스 위치는')일 때만
        for c_ in index.chunks:
            if c_.get("event_id") != event_id or not c_.get("searchable", True) or not str(c_.get("doc_id", "")).startswith("faq-"):
                continue
            m_ = re.search(r"Q\.\s*(.+?)\s*A\.", c_["text"], re.S)
            if m_ and (lead2[0] + lead2[1]) in re.sub(r"\s+", "", m_.group(1)) and picked[0][1]["id"] != c_["id"]:
                _, fp = compose.pick(question, [c_], index, event_id)
                if fp:
                    picked = [fp[0]] + [p for p in picked if p[1]["id"] != c_["id"]][:2]
                break
    # 표에서 이름 칸만 남은 줄("[앞 행의 글 조각] 독립부스 장치공사 신고서")은 내용이 없는 이름표다 → 다른 문장이 있으면 뺀다
    # (2026-11-12 전수 대조: "장치공사 신고서는 누가 제출하나요?"의 첫 줄이 이 이름표였다)
    named = [p for p in picked if not re.fullmatch(r"\[[^\]\n]+\] [^—\n]{2,45}", compose.render(p[0], p[1], question, intent))]
    if named:
        picked = named
    evidence = [{"sentence": u["text"], "display": compose.render(u, c, question, intent), "cite": num(c), **_cite(c)} for u, c, _ in picked]
    direct = None
    if picked and picked[0][2] >= DIRECT_MIN and tier != "relaxed":      # 느슨한 판정에서는 '직접 답'이라고 하지 않는다
        # 직접 답이라고 하려면 그 문장이 든 문서 조각(소제목 포함)이 질문 핵심어를 충분히 담고 있어야 한다.
        # ("참가비 환불 되나요?"에 '구매하신 할인권은 환불 가능합니다'(주차 할인권)를 답이라고 내놓지 않는다 — '가장 가까운 내용'으로만 보여 준다)
        u0, c0 = picked[0][0], picked[0][1]
        around = " ".join(str(x or "") for x in (u0.get("text"), u0.get("q"), u0.get("ctx"), u0.get("prev"), c0.get("heading_path"), c0.get("title"), c0.get("text")))      # 문장이 든 조각 전체가 맥락
        if _direct_cover(question, around, index.word_df) >= DIRECT_MIN_COVERAGE:
            direct = evidence[0]["display"]
    if text is None:
        if direct:
            first, _, rest = direct.partition("\n")
            text = f"{first} [{evidence[0]['cite']}]" + ("\n" + rest if rest else "")
            more = evidence[1:]
            if more:
                text += "\n\n함께 확인할 내용\n" + "\n".join(f"• {e['display'].replace(chr(10) + '• ', ' / ').replace(chr(10), ' ')} [{e['cite']}]" for e in more)
        elif evidence:
            text = (related_lead(question) + "\n"
                    if tier == "relaxed" else "질문에 딱 맞는 문장은 찾지 못했어요. 가장 가까운 공식 문서 내용은 아래와 같습니다.\n") + "\n".join(
                f"• {e['display'].replace(chr(10) + '• ', ' / ').replace(chr(10), ' ')} [{e['cite']}]" for e in evidence)
        else:
            text = "관련 문서는 찾았지만 질문에 답하는 문장을 고르지 못했어요. 아래 근거 문서를 열어 확인해 주세요."
        if related:
            text += "\n\n⚠ 이 항목은 문서 안에서 날짜가 서로 다르게 적혀 있습니다. 어느 쪽이 맞는지 임의로 고르지 않으니 사무국에 확인하세요."

    status = "사무국 확인 필요" if related else "근거 있음"
    _ctx_chunks = [c for _, c, _ in picked] + used + (hits[3:5] if _LIST_KINDS.search(question) else [])
    _where = _where_lines(question, [c for c in _ctx_chunks if (c["doc_id"], c["page"]) in seen], seen, index, event_id)
    return {"status": status, "mode": mode, "answer": text, "evidence": evidence, "citations": citations,
            "direct": direct, "intent": intent, "tier": tier,
            # LLM에 줄 근거: 고른 문장의 조각 + 검색 상위 3개. "어떤 종류가 있어요?"처럼 목록을 묻는 말은 상위 5개까지 준다
            # (상담회 4종을 모두 적은 조각이 4~6위에 있어 LLM이 3종만 답하던 것 — 2026-11-12 문서 대조)
            "_ctx": _ctx(_ctx_chunks + ([_where] if _where else []), seen),
            "conflicts": related, "debug": {"top_score": top["score"], "coverage": round(coverage, 2), "coverage_top1": round(coverage1, 2), "retrieval": retrieval, "tier": tier, "sem_rank": sem[0] if sem else None, "sem_cos": sem[1] if sem else None,
                                            "pick_score": round(picked[0][2], 2) if picked else 0}}
