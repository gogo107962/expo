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
    "비용": ["금액", "원"], "날짜": ["일자", "개최"], "일정": ["일자", "개최"], "장소": ["개최", "홀"], "기간": ["개최"], "어디": ["개최", "홀"],
    "초대": ["초청장"], "초대장": ["초청장"], "직접": ["자체시공"], "환불": ["취소", "위약금"], "얼마": ["금액", "원"], "가격": ["금액", "원"],
    "시공": ["장치공사", "지정협력업체"], "부스공사": ["장치공사"],
    "무거운": ["중량물"], "위험한": ["위험물"], "가스": ["위험물", "가스"],
    "해외": ["보세"], "수입": ["보세"],
    "상담회": ["비즈니스", "상담회"], "바이어": ["상담회", "빅바이어"],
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


def tokenize(text: str, expand: bool = False) -> list:
    """검색용 토큰: 어절(조사 제거) + 한글 bigram + 영문/숫자 단어."""
    text = normalize(text).lower()
    words = re.findall(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)?", text)
    tokens = []
    for w in words:
        if re.match(r"[가-힣]", w):
            base = _strip_josa(w)
            tokens.append(base)
            if len(base) >= 2:
                tokens.extend(base[i:i + 2] for i in range(len(base) - 1))
        else:
            tokens.append(w)
    if expand:
        extra = []
        for w in words:
            base = _strip_josa(w)
            for key in (w, base):
                for syn in SYNONYMS.get(key, []):
                    extra.extend(tokenize(syn))
        tokens.extend(extra)
    return tokens


def split_sentences(text: str) -> list:
    text = normalize(text)
    # '2026. 08. 28', '11. 4(수)' 같은 날짜의 점에서 문장이 끊기지 않게 붙여 둔다
    text = re.sub(r"(\d{4})\.\s+(\d{1,2})\.\s+(\d{1,2})", r"\1.\2.\3", text)
    text = re.sub(r"(?<!\d)(\d{1,2})\.\s+(\d{1,2})(?=\s?\()", r"\1.\2", text)
    parts = re.split(r"(?<=[.!?])\s+|(?<=다\.)\s*|\s(?=\d{1,2}\.\s?\[)|\s(?=※)|\s(?=\* )|\s(?=- )", text)
    return [p.strip(" -*") for p in parts if p and len(p.strip()) > 3]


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
