"""한국어 텍스트 처리: 정규화, 토큰화, 문장 분리, 날짜 추출.

형태소 분석기 없이 동작하도록 '어절 + 한글 2글자 묶음(bigram)'을 함께 쓴다.
조사가 붙어도(예: '출입증은', '출입증을') 2글자 묶음이 겹치므로 검색이 된다.
"""
import re
import unicodedata

_JOSA = ("에서는", "으로는", "에서", "으로", "에게", "까지", "부터", "에는", "이나",
         "은", "는", "이", "가", "을", "를", "에", "의", "도", "와", "과", "로", "만")

# 행사 업무에서 같은 뜻으로 쓰이는 표현(도메인 사전). 검색 질의를 넓히는 데만 쓴다.
SYNONYMS = {
    "전력": ["전기"], "전원": ["전기"], "콘센트": ["전기"],
    "인터넷": ["유선", "lan"], "와이파이": ["무선공유기", "lan"], "lan": ["유선"],
    "냉장고": ["냉장", "냉동", "24시간"], "냉동고": ["냉장", "냉동", "24시간"],
    "명찰": ["출입증"], "패스": ["출입증"], "배지": ["출입증"],
    "간판": ["상호간판", "간판명"], "회사명": ["간판명"],
    "수도": ["급배수"], "물": ["급배수"], "배수": ["급배수"],
    "에어": ["압축공기"], "컴프레서": ["압축공기"],
    "위약금": ["해지", "취소"], "취소": ["위약금", "해지"],
    "디렉토리": ["디렉토리"], "홍보": ["디렉토리", "쇼케이스"],
    "마감": ["까지", "기한"], "언제": ["까지", "마감", "기한"], "기한": ["까지", "마감"],
    "비용": ["금액", "원", "단가"], "요금": ["금액", "원", "단가"], "단가": ["금액", "원"],
    "회선": ["port", "인터넷", "lan"], "인터넷": ["lan", "port"], "랜": ["lan", "인터넷"], "날짜": ["일자", "개최"], "일정": ["일자", "개최"], "장소": ["개최", "홀"], "기간": ["개최"], "어디": ["개최", "홀"],
    "초대": ["초청장"], "초대장": ["초청장"], "직접": ["자체시공"], "환불": ["취소", "위약금"], "얼마": ["금액", "원"], "가격": ["금액", "원"],
    "시공": ["장치공사", "지정협력업체"], "부스공사": ["장치공사"],
    "무거운": ["중량물"], "위험한": ["위험물"], "가스": ["위험물", "가스"],
    "해외": ["보세"], "수입": ["보세"],
    "상담회": ["비즈니스", "상담회"], "바이어": ["상담회", "빅바이어"],
    "서식": ["양식", "신청양식"], "폼": ["양식"], "와이파": ["무선공유기", "lan", "무선"], "wifi": ["무선공유기", "lan", "무선"],
    "골드": ["gold"], "플래티넘": ["platinum"], "다이아몬드": ["diamond"], "실버": ["silver"], "스폰서": ["스폰서십"], "후원": ["스폰서십"],
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip()


def _strip_josa(word: str) -> str:
    for j in _JOSA:
        if len(word) > len(j) + 1 and word.endswith(j):
            return word[: -len(j)]
    return word


# 질문 기능어: 색인·검색 점수에서 제외 (동의어 확장에는 그대로 쓰인다 — '언제'→'마감·기한', '얼마'→'금액·원').
STOPWORDS = {
    "언제", "어디", "어디서", "어떻게", "무엇", "뭐", "뭔가요", "얼마", "얼마나", "몇", "어떤", "어느", "왜",
    "하나요", "되나요", "있나요", "인가요", "하면", "해야", "받나요", "주나요", "가능한가요", "되나", "있나", "하는", "하고",
    "그리고", "또는", "및", "등", "수", "것", "때", "경우", "해주세요", "알려주세요", "주세요", "좀", "혹시", "만약",
    "제가", "저희", "우리", "요", "네", "있는", "없는", "대한", "위한", "관련", "해당", "이", "그", "저", "더",
    # 구어체 질문 꼬리(검색 점수에 끼어들면 엉뚱한 문서가 올라온다): 'AED는 어디 있어?', '뭐가 포함돼?'
    "있어", "있어요", "없어", "없어요", "해요", "돼요", "되요", "알려줘", "알려줘요", "뭐야", "뭐예요", "궁금", "궁금해", "궁금한데", "싶어", "싶어요",
}
ONE_CHAR_OK = {"홀", "층", "관", "동", "원"}  # 한 글자지만 뜻이 있는 말(C홀, 1층, 전시관, 동관, 150,000 원)

# 용언 어미: 어절 끝에서 떼어낸다 ('신청해야'→'신청', '열리나요'→'열리').
_ENDINGS = sorted(["가능한가요", "하려면", "하려고", "합니다", "입니다", "됩니다", "하세요", "주세요", "하나요", "인가요", "되나요", "있나요",
                   "해야", "하면", "해서", "하고", "나요", "되면", "이면", "에서는", "으로는"], key=len, reverse=True)


def _strip_ending(word: str) -> str:
    for e in _ENDINGS:
        if len(word) > len(e) + 1 and word.endswith(e):
            return word[: -len(e)]
    return word


def word_tokens(text: str) -> list:
    """어절 단위 토큰만(bigram 없음): 조사·어미 제거, 기능어 제외. 문서빈도 계산용."""
    text = normalize(text).lower()
    out = []
    for w in re.findall(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)?", text):
        if re.match(r"[가-힣]", w):
            if w in STOPWORDS:
                continue
            base = _strip_ending(_strip_josa(w))
            if base and base not in STOPWORDS:
                out.append(base)
        else:
            out.append(w)
    return out


def tokenize(text: str, expand: bool = False) -> list:
    """검색용 토큰: 어절(조사·어미 제거, 기능어 제외) + 한글 bigram + 영문/숫자 단어."""
    text = normalize(text).lower()
    words = re.findall(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)?", text)
    tokens = []
    for w in words:
        if re.match(r"[가-힣]", w):
            if w in STOPWORDS:
                continue
            base = _strip_ending(_strip_josa(w))
            if base in STOPWORDS or not base or (len(base) == 1 and base not in ONE_CHAR_OK):
                continue
            tokens.append(base)
            if len(base) >= 2:
                tokens.extend(base[i:i + 2] for i in range(len(base) - 1))
        else:
            tokens.append(w)
    if expand:
        extra = []
        for w in words:
            base = _strip_josa(w)
            for key in {w, base, _strip_ending(base)}:
                for syn in SYNONYMS.get(key, []):
                    extra.extend(tokenize(syn))
        tokens.extend(extra)
    return tokens


def _table_rows(text: str):
    """마크다운 표는 행마다 한 '문장'으로 떼어 낸다(표 전체가 한 덩어리로 인용되는 것을 막음). 행 앞에 바로 위 소제목을 붙여
    '반입(전시) | 120 cm 미만 | ~ 10kg | 7,900원' 처럼 맥락이 보이게 한다. 파이프(|)는 그대로 둔다 — 충돌 인용문 대조가 파이프 포함 원문으로 되기 때문.
    색인 본문은 줄바꿈이 공백으로 눌려 있으므로('| a | b | | c | d |') 파이프 사이 공백도 행 경계로 본다."""
    if "|" not in (text or ""):
        return [], text or ""
    lines = text.split("\n") if "\n" in text else re.split(r"(?<=\|)\s+(?=\|)", text)
    rows, rest, ctx = [], [], None

    def note_ctx(st):
        nonlocal ctx
        if st and not st.startswith("[") and (st.startswith(("#", "**", "■", "•", "●", "▶")) or len(st) <= 30):
            ctx = re.sub(r"[*#■•●▶]+", "", st).split(" — ")[0].split("—")[0].split(":")[0].strip()[:24] or None

    for ln in lines:
        st = ln.strip()
        if not st.startswith("|") and st.count("|") >= 2:   # 산문 뒤에 표 머리행이 붙은 경우: '소제목 | 가 | 나 |'
            i = st.index("|")
            rest.append(st[:i]); note_ctx(st[:i].strip()); st = st[i:]
        if st.startswith("|"):
            tail = ""
            if not st.endswith("|") and st.count("|") >= 2:  # 마지막 행 뒤에 산문이 붙은 경우
                j = st.rindex("|"); tail = st[j + 1:].strip(); st = st[:j + 1]
            if not re.fullmatch(r"\|[\s\-:|]+\|", st):
                cells = [c.strip() for c in st.strip("|").split("|")]
                cur = []

                def flush():
                    if any(cur):
                        row = " | ".join(c for c in cur if c)
                        rows.append(f"{ctx} | {row}" if ctx else row)
                    cur.clear()
                for c in cells:
                    if c and (len(c) > 40 or c.startswith("**") or c.endswith(("다.", "니다", "요."))):   # 표 사이에 낀 산문·소제목
                        flush(); rest.append(c.replace("**", "")); note_ctx(c)
                    else:
                        cur.append(c)
                flush()
            if tail:
                rest.append(tail); note_ctx(tail)
            continue
        rest.append(ln); note_ctx(st)
    return rows, "\n".join(rest)


def split_sentences(text: str) -> list:
    rows, text = _table_rows(text)
    text = normalize(text)
    # '2026. 08. 28', '11. 4(수)' 같은 날짜의 점에서 문장이 끊기지 않게 붙여 둔다
    text = re.sub(r"(\d{4})\.\s+(\d{1,2})\.\s+(\d{1,2})", r"\1.\2.\3", text)
    text = re.sub(r"(?<!\d)(\d{1,2})\.\s+(\d{1,2})(?=\s?\()", r"\1.\2", text)
    parts = re.split(r"(?<=[.!?])\s+|(?<=다\.)\s*|\s(?=\d{1,2}\.\s?\[)|\s(?=※)|\s(?=\* )|\s(?=- )", text)
    merged = []
    for p in parts:      # 'T. 02-6000-1119', 'Tel. …', 'E-mail. …'처럼 약어의 점에서 끊긴 조각은 다시 붙인다
        if merged and p and re.search(r"(?:\bT|Tel|TEL|E-mail|Email|Fax|FAX|No|Ext)\.$", merged[-1].strip()):
            merged[-1] = merged[-1].rstrip() + " " + p
        elif p:
            merged.append(p)
    return [p.strip(" -*•·●▶") for p in merged if p and len(p.strip()) > 3] + [normalize(r) for r in rows if len(r) > 3]


_DATE_RANGE = re.compile(
    r"(?<![\d.])(?:(\d{4})\s*[.\-/]\s*)?(\d{1,2})\s*[./]\s*(\d{1,2})\s*(?:\([월화수목금토일]\))?\s*[~\-–]\s*"
    r"(?:(\d{4})\s*[.\-/]\s*)?(\d{1,2})\s*[./]\s*(\d{1,2})")
_DATE = re.compile(
    r"(?<![\d.])(?:(\d{4})\s*[.\-/]\s*)?(\d{1,2})\s*[./]\s*(\d{1,2})(?!\d)(?!\s*(?:kw|kW|시|m|%|MB))"
    r"|(\d{1,2})월\s*(\d{1,2})일")


def extract_dates(sentence: str) -> list:
    """문장에서 (월, 일) 날짜를 뽑는다. 'A ~ B' 기간은 하나의 기간 값으로 묶는다."""
    found = []
    s = sentence
    for m in _DATE_RANGE.finditer(s):
        a = (int(m.group(2)), int(m.group(3)))
        b = (int(m.group(5)), int(m.group(6)))
        if _valid(a) and _valid(b):
            found.append(("range", a, b, m.span()))
    taken = [f[3] for f in found]
    for m in _DATE.finditer(s):
        if any(t[0] <= m.start() < t[1] for t in taken):
            continue
        if m.group(4):
            md = (int(m.group(4)), int(m.group(5)))
        else:
            md = (int(m.group(2)), int(m.group(3)))
        if _valid(md):
            found.append(("date", md, None, m.span()))
    found.sort(key=lambda f: f[3][0])
    return found


def _valid(md) -> bool:
    return 1 <= md[0] <= 12 and 1 <= md[1] <= 31


def fmt_md(md) -> str:
    return f"{md[0]}/{md[1]}"
