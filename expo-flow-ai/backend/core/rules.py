"""조건식 평가기 + 조건 추출 (② 조건별 필수 판정의 계산 부분).

허용 문법 5가지만 (파이썬 eval 금지, 직접 파싱):
    always
    <key>                     참/거짓 조건
    <key> == '값'
    <key> in ['a', 'b']
    <key> > 숫자  (>=, <, <=, != 도 허용)
그리고 and / or 로 연결.

평가 결과는 세 값 중 하나:
    "적용"   조건이 참 → 항목 해당
    "미적용" 조건이 거짓 → 해당 없음
    "미정"   필요한 조건 값을 사용자가 주지 않음 → 추가 질문으로 돌려준다 (필수로 짐작하지 않는다)
"""
import re

_TOK = re.compile(r"\s*(\(|\)|\[|\]|,|==|!=|>=|<=|>|<|'[^']*'|\"[^\"]*\"|\b(?:and|or|in|always)\b|[A-Za-z_][A-Za-z0-9_]*|-?\d+(?:\.\d+)?)")

# 자연어 계획 문장 → 조건 키 (LLM 없을 때 쓰는 키워드 사전). 행사 규칙의 conditions 키 기준.
KEYWORDS = {
    "refrigeration": ["냉장", "냉동", "24시간", "밤새", "야간 전기", "상시 전원"],
    "power_kw": ["kw", "킬로와트", "추가 전기", "전력"],
    "water": ["급배수", "급수", "배수", "수도", "물 사용", "싱크"],
    "lan": ["유선", "랜", "lan", "인터넷 회선", "유선 인터넷"],
    "hazardous": ["위험물", "가스", "인화", "폭발", "LPG", "알코올"],
    "heavy": ["중량물", "지게차", "무거운", "톤", "크레인"],
    "bonded": ["보세", "해외 반입", "수입 통관", "통관", "해외에서 들여"],
    "self_build": ["자체 시공", "직접 시공", "자체시공", "장치업체"],
    "double_deck": ["복층", "2층 부스", "이층"],
    "overtime": ["야간 작업", "연장 작업", "야간작업", "시간 외 작업"],
    "invite": ["초청장", "초대장"],
    "business": ["상담회", "바이어 매칭", "MD 상담"],
    "sponsor": ["경품", "협찬"],
    "showcase": ["쇼케이스", "시연"],
    "event": ["체험", "이벤트", "시식"],
}
BOOTH_WORDS = {"독립": ["독립부스", "독립 부스", "독립"], "조립": ["조립부스", "조립 부스", "기본부스", "조립"], "알파": ["알파부스", "알파"],
               "프리미엄": ["프리미엄부스", "프리미엄"], "픽셀": ["픽셀마켓", "픽셀"]}


class ExprError(ValueError):
    pass


def _tokens(expr):
    pos, out = 0, []
    s = expr.strip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m:
            raise ExprError(f"조건식을 읽을 수 없음: {expr!r} (위치 {pos})")
        out.append(m.group(1))
        pos = m.end()
    return out


def _lit(tok):
    if tok[0] in "'\"":
        return tok[1:-1]
    try:
        return float(tok) if "." in tok else int(tok)
    except ValueError:
        raise ExprError(f"값이 아님: {tok}")


def _tri_and(a, b):
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def _tri_or(a, b):
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


class _Parser:
    def __init__(self, toks, values, known):
        self.t, self.i, self.v, self.known = toks, 0, values, known
        self.used = set()

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self, want=None):
        tok = self.peek()
        if tok is None or (want and tok != want):
            raise ExprError(f"'{want}' 가 와야 함, 실제 {tok!r}")
        self.i += 1
        return tok

    def parse(self):
        v = self.expr_or()
        if self.peek() is not None:
            raise ExprError(f"남은 토큰 {self.peek()!r}")
        return v

    def expr_or(self):
        v = self.expr_and()
        while self.peek() == "or":
            self.take(); v = _tri_or(v, self.expr_and())
        return v

    def expr_and(self):
        v = self.atom()
        while self.peek() == "and":
            self.take(); v = _tri_and(v, self.atom())
        return v

    def atom(self):
        tok = self.take()
        if tok == "(":
            v = self.expr_or(); self.take(")"); return v
        if tok == "always":
            return True
        if not re.match(r"[A-Za-z_]", tok):
            raise ExprError(f"조건 키가 와야 함: {tok!r}")
        key = tok
        if self.known is not None and key not in self.known:
            raise ExprError(f"정의되지 않은 조건 키: {key}")
        self.used.add(key)
        val = self.v.get(key)
        op = self.peek()
        if op in ("==", "!=", ">", ">=", "<", "<="):
            self.take()
            lit = _lit(self.take())
            if val is None:
                return None
            if op in (">", ">=", "<", "<="):
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    return None
            return {"==": val == lit, "!=": val != lit, ">": val > lit, ">=": val >= lit, "<": val < lit, "<=": val <= lit}[op]
        if op == "in":
            self.take(); self.take("[")
            opts = []
            while self.peek() != "]":
                opts.append(_lit(self.take()))
                if self.peek() == ",":
                    self.take()
            self.take("]")
            return None if val is None else val in opts
        if val is None:
            return None
        return bool(val)


def evaluate(expr, values, known_keys=None):
    """expr를 values(dict, 없는 키는 미정)로 평가 → ("적용"|"미적용"|"미정", 쓰인 키 집합)."""
    p = _Parser(_tokens(expr or "always"), values or {}, set(known_keys) if known_keys is not None else None)
    v = p.parse()
    return ("적용" if v is True else "미적용" if v is False else "미정"), p.used


def validate(expr, known_keys):
    """빌드·테스트용: 문법과 키만 검사."""
    _Parser(_tokens(expr or "always"), {}, set(known_keys)).parse()
    return True


_TRUE = {"true", "1", "yes", "y", "예", "네", "있음", "필요", "사용", "on"}
_FALSE = {"false", "0", "no", "n", "아니오", "아니요", "없음", "불필요", "미사용", "off", ""}


def coerce_conditions(values, condition_defs):
    """사용자가 보낸 조건 값을 정의(type: bool/number/enum)에 맞게 바꾼다.
    돌려주는 값: (정리된 dict, 오류 목록[{key, value, reason}]). 정의에 없는 키·형식이 틀린 값은 오류로 보고 버린다.
    None은 '아직 모름'으로 그대로 둔다(→ 판정에서 추가 질문)."""
    defs = {c["cond_key"]: c for c in condition_defs}
    clean, errors = {}, []
    for k, v in (values or {}).items():
        d = defs.get(k)
        if not d:
            errors.append({"key": k, "value": v, "reason": "정의되지 않은 조건 키"}); continue
        if v is None:
            clean[k] = None; continue
        t = d["type"]
        if t == "bool":
            if isinstance(v, bool):
                clean[k] = v
            elif isinstance(v, (int, float)):
                clean[k] = bool(v)
            elif isinstance(v, str) and v.strip().lower() in _TRUE | _FALSE:
                clean[k] = v.strip().lower() in _TRUE
            else:
                errors.append({"key": k, "value": v, "reason": "참/거짓 값이어야 함"})
        elif t == "number":
            try:
                n = float(str(v).replace(",", "").replace("kw", "").replace("kW", "").strip())
                if n < 0:
                    raise ValueError
                clean[k] = n
            except (TypeError, ValueError):
                errors.append({"key": k, "value": v, "reason": "0 이상의 숫자여야 함"})
        elif t == "enum":
            opts = d.get("options") or []
            if isinstance(v, str) and v.strip() in opts:
                clean[k] = v.strip()
            else:
                errors.append({"key": k, "value": v, "reason": f"다음 중 하나여야 함: {', '.join(opts)}"})
        else:
            clean[k] = v
    return clean, errors


def extract_conditions(text, condition_defs):
    """계획 문장 → 조건 값 (키워드 사전). LLM이 있으면 서비스 계층에서 그 결과로 덮어쓴다.
    돌려주는 값: {key: value}, 그리고 어떤 단어 때문에 그렇게 봤는지 {key: 단어}."""
    low = text.lower()
    out, why = {}, {}
    keys = {c["cond_key"]: c for c in condition_defs}
    for key, words in KEYWORDS.items():
        if key not in keys:
            continue
        for w in words:
            if w.lower() in low:
                if keys[key]["type"] == "number":
                    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:kw|킬로와트)", low)
                    out[key] = float(m.group(1)) if m else None
                    if m:
                        why[key] = m.group(0)
                else:
                    out[key] = True; why[key] = w
                break
    if "booth" in keys:
        for val, words in BOOTH_WORDS.items():
            if any(w in text for w in words) and val in (keys["booth"].get("options") or []):
                out["booth"] = val; why["booth"] = next(w for w in words if w in text)
                break
    # 부정어 처리: "냉장고 없음/필요 없음" → False
    for key in list(out):
        w = why.get(key)
        if w and re.search(re.escape(w) + r"[^.。\n]{0,8}(없|안 |않|불필요|미사용)", text):
            out[key] = False
    return out, why
