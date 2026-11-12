"""행사 기본 정보 질문("전시회 언제 열려요?", "전시장이 어디예요?", "주최가 어디예요?")에 그 행사 문서의 '행사 정보' 표에서 해당 행을 그대로 꺼내 답한다.

왜 따로 두나: 이런 질문은 낱말이 너무 흔해서(전시회·언제·어디) 검색이 엉뚱한 문장(조기신청 마감, 부스 배치 안내)을 고르거나 보류했다(2026-11-12 실측).
- 값은 문서 표의 칸 그대로다(지어내지 않는다). 표가 없는 행사에서는 아무것도 하지 않고 평소 검색으로 넘어간다.
- 입장료·개최규모처럼 문서마다 값이 다른 행은 여기서 다루지 않는다(기존 '문서마다 다른 값' 안내가 맡는다).
- 질문에 다른 주제어(출입증·철거·부스 설치…)가 하나라도 있으면 행사 기본 정보 질문이 아니다.
"""
import re

ROW_KEYS = ("기간", "장소", "주최")
_ROW = re.compile(r"\|\s*(기간|장소|주최)\s*\|\s*([^|]+?)\s*(?=\|)")
_TAILS = ("이에요", "인가요", "입니까", "습니까", "에서는", "예요", "에요", "에서", "이요", "은요", "는요", "이야", "인지", "나요", "까요", "어요", "아요",
          "은", "는", "이", "가", "을", "를", "에", "의", "도", "로", "요", "야", "죠", "지", "니", "나")
# 행사 자체를 가리키거나 질문을 이루는 말 — 이것만으로 된 질문이어야 '행사 기본 정보' 질문이다
_GENERIC = {"전시회", "전시", "행사", "박람회", "개최", "기간", "일정", "날짜", "장소", "위치", "전시장", "주최", "주관", "주최사", "주최자", "주관사", "이번", "올해", "시작",
            "며칠", "몇", "일", "월", "어디", "어디서", "언제", "언제부터", "언제까지", "누가", "누구", "어느", "홀", "층", "곳", "열려", "열리", "열어", "열림", "열리는", "여는",
            "하", "해", "하는", "되", "돼", "있", "어떻게", "알려", "알려줘", "주세요", "줘", "좀", "뭐", "뭐야", "건가", "거", "때", "부터", "까지", "동안", "진행", "진행되", "진행돼"}
_WHEN = re.compile(r"언제|며칠|기간|날짜|일정|몇 ?월")
_WHERE = re.compile(r"어디|장소|위치|몇 ?층|어느 ?(홀|곳)")
_WHO = re.compile(r"주최|주관")


def _base(w):
    for _ in range(2):
        for t in _TAILS:
            if len(w) > len(t) and w.endswith(t):
                w = w[: -len(t)]
                break
    if len(w) > 2:
        w = re.sub(r"(해도|하면|하는|했|해|하|할)$", "", w) or w      # '설치해(요)' → '설치'
    return w


# '부스 설치는 언제부터 해요?'처럼 준비(설치) 기간을 묻는 말 — 이 말이 있을 때만 '부스·할·수·있' 같은 말을 함께 허용하고, 언제를 물을 때만 답한다
_PHASE = {"설치", "세팅", "셋업", "준비"}
_WITH_PHASE = {"부스", "할", "수", "있", "가능", "가능한", "시작", "들어가", "들어갈"}


def asked(question, event_name=None):
    """질문이 행사 기본 정보를 묻는가 → 묻는 행 이름 목록(없으면 []). event_name의 낱말(소싱인마켓·2026…)은 행사 자체를 가리키는 말로 본다."""
    names = {w.lower() for w in re.findall(r"[가-힣A-Za-z0-9]+", event_name or "")}
    compact = "".join(sorted(names, key=len, reverse=True)[:1])
    words = [(w.lower(), _base(w.lower())) for w in re.findall(r"[가-힣A-Za-z0-9]+", question)]
    phase = any(lw in _PHASE or b in _PHASE for lw, b in words)
    for lw, b in words:
        if lw in _GENERIC or b in _GENERIC or lw in names or b in names or (len(b) >= 2 and compact.startswith(b)):
            continue
        if phase and (lw in _PHASE or b in _PHASE or lw in _WITH_PHASE or b in _WITH_PHASE):
            continue
        return []
    if words and all(lw in names or b in names or (len(b) >= 2 and compact.startswith(b)) for lw, b in words):
        return ["기간", "장소"]          # 행사 이름만 던진 말("소싱인마켓", "소싱인마켓 2026?"): 언제·어디서 하는지부터 보여 준다
    if phase:
        return ["기간"] if _WHEN.search(question) and not _WHERE.search(question) else []
    if _WHO.search(question):
        return ["주최"]
    if _WHERE.search(question):
        return ["장소", "기간"]
    if _WHEN.search(question):
        return ["기간", "장소"]
    return []


def overview(chunks, event_id):
    """그 행사 청크에서 '행사 정보' 표(기간·장소 행이 함께 있는 표)를 찾아 {행 이름: (값, 청크)}. 없으면 {}."""
    for c in chunks:
        if c.get("event_id") != event_id or not c.get("searchable", True):
            continue
        rows = {}
        for m in _ROW.finditer(c.get("text") or ""):      # 색인의 본문은 줄바꿈이 공백으로 눌려 있어 줄 단위가 아니라 칸 단위로 찾는다
            if m.group(1) not in rows:
                rows[m.group(1)] = m.group(2).strip()
        if "기간" in rows and "장소" in rows:
            return {k: (v, c) for k, v in rows.items()}
    return {}


def parts(value):
    """'* 준비: … * 전시: … * 철거: …'처럼 한 칸에 눌린 값을 항목별로 나눈다(글자는 그대로)."""
    return [p.strip() for p in re.split(r"\s*\*\s+", value) if p.strip()]


def answer(rows, keys, short_name):
    """→ (답 글, 쓴 행 이름들). 값은 표의 칸 그대로."""
    keys = [k for k in keys if k in rows]
    if not keys:
        return None, []
    first = keys[0]
    lines = []
    if first == "기간":
        head = f"{short_name}의 일정은 이렇게 적혀 있어요. [1]"
        lines += [f"• {p}" for p in parts(rows["기간"][0])]
        if "장소" in keys:
            lines.append(f"• 장소: {rows['장소'][0]}")
    elif first == "장소":
        head = f"{short_name}의 장소는 이렇게 적혀 있어요. [1]"
        lines.append(f"• {rows['장소'][0]}")
        if "기간" in keys:
            lines += [f"• {p}" for p in parts(rows["기간"][0]) if p.startswith("전시")]
    else:
        head = f"{short_name}의 주최는 이렇게 적혀 있어요. [1]"
        lines.append(f"• {rows['주최'][0]}")
    return head + ("\n" + "\n".join(lines) if lines else ""), keys
