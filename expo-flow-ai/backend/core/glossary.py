"""질문 전처리 — 구어 표현을 공식 문서 용어로 잇고, 질문 낱말 중 '핵심 명사'만 가려낸다.

왜 필요한가: 참가기업은 "명찰", "랜선 깔아 달라", "부스 뜯는 건"처럼 묻는데 문서에는 "출입증", "유선 LAN 설치", "철거"로 적혀 있다.
형태소 분석기 없이 돌아야 해서(무료 서버 메모리) 다음 세 가지를 데이터 파일(data/glossary/colloquial.json)로 둔다.

  1) aliases   낱말 하나짜리 구어 → 문서 용어      ("명찰" → 출입증)            → text.SYNONYMS에 합쳐 검색·근거 판정에 함께 쓰인다
  2) patterns  여러 낱말에 걸친 표현 → 문서 용어    ("불이 다 꺼지면" → 정전)     → expand()가 돌려준다
  3) verb_stems / function_words  흔한 동사·형용사 어간과 부사·의존명사
       → 문서에 없는 낱말이 나왔을 때 그것이 '없는 주제(명사)'인지 '그냥 서술어("깔아", "맡겨")'인지 가른다(is_predicate).

여기서 하는 일은 '어느 문서를 찾을지'와 '질문의 핵심어가 무엇인지'까지다. 답 문장은 여전히 문서 원문에서만 나온다.
"""
import json
import os
import re

from . import text as _text

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.environ.get("GLOSSARY_PATH") or os.path.join(ROOT, "data", "glossary", "colloquial.json")

ENTRIES = []            # [{'terms': [...], 'aliases': [...], 'patterns': [compiled…]}]
ALIASES = {}            # 구어 낱말 → 항목 번호들. text.SYNONYMS에는 섞지 않는다(엄격한 판정은 예전 사전만 쓰게 하려고)
FUNCTION_WORDS = set()
ONE_CHAR_NOUNS = set()  # 조사와 붙어 두 글자로 보이는 한 글자 명사("불이", "돈을")
VERB_STEMS = []
_FORMS = {}             # 활용 앞부분 → (어간, 어간 그대로인가)

# 어간 뒤에 올 수 있는 어미 글자(느슨하게). 어간이 맞고 나머지가 전부 이 글자들이면 서술어로 본다.
_ENDING_CHARS = set("아어여와워서고면며는은을지만니까요다게도록려러나죠네군데자던든거라야세시습입았었였겠음기냐래으수있없잖더구봐줘주달안해했한할함합하되돼됐된될말까")
_AFTER_CONS = set("아어으는은을고지게다나자습겠었았기던든더네죠잖")          # 받침 있는 어간 바로 뒤
_AFTER_VOWEL = set("고지게다나자면며서는니려러도야요겠었았기던든더네죠잖세시")   # 받침 없는 어간 바로 뒤('주가', '사무국'을 서술어로 보지 않게 좁게)


def _dec(ch):
    c = ord(ch) - 0xAC00
    return c // 588, (c % 588) // 28, c % 28


def _com(cho, jung, jong=0):
    return chr(0xAC00 + cho * 588 + jung * 28 + jong)


def _hangul(ch):
    return "가" <= ch <= "힣"


def _stem_forms(stem):
    """어간 → 활용할 때 나타나는 앞부분들. 예) 맡기 → 맡기·맡겨·맡겼·맡긴·맡길, 깎 → 깎, 짓 → 짓·지, 무겁 → 무겁·무거우·무거워·무거운, 모르 → 모르·몰라·몰랐"""
    out = {stem}
    last = stem[-1]
    if not _hangul(last):
        return out
    cho, jung, jong = _dec(last)
    head = stem[:-1]
    if jong == 0:
        for j in (4, 8, 16, 17):                                   # -ㄴ, -ㄹ, -ㅁ, -ㅂ니다
            out.add(head + _com(cho, jung, j))
        contracted = {20: [6], 13: [14], 8: [9], 18: [4, 0], 11: [10]}.get(jung, [])     # ㅣ→ㅕ, ㅜ→ㅝ, ㅗ→ㅘ, ㅡ→ㅓ·ㅏ, ㅚ→ㅙ
        if last == "하":
            contracted = [1]                                       # 하 → 해
        if jung in (0, 1, 4, 5):
            contracted = contracted + [jung]                       # 가+아 → 가(갔), 내+어 → 내(냈)
        for nj in contracted:
            out.add(head + _com(cho, nj))
            out.add(head + _com(cho, nj, 20))                      # 과거 -ㅆ
        if last == "르" and head and _hangul(head[-1]) and _dec(head[-1])[2] == 0:       # 르 불규칙: 모르 → 몰라
            c2, j2, _ = _dec(head[-1])
            for tail in ("라", "러", "랐", "렀"):
                out.add(head[:-1] + _com(c2, j2, 8) + tail)
    else:
        base = _com(cho, jung)
        if jong == 8:                                              # ㄹ 탈락: 팔 → 파는·판·팝니다
            out.update({head + base, head + _com(cho, jung, 4), head + _com(cho, jung, 17)})
        elif jong == 17:                                           # ㅂ 불규칙: 무겁 → 무거운
            out.update({head + base + x for x in ("우", "워", "운", "웠", "울")})
        elif jong == 7:                                            # ㄷ 불규칙: 싣 → 실어
            out.add(head + _com(cho, jung, 8))
        elif jong == 19:                                           # ㅅ 불규칙: 짓 → 지어
            out.add(head + base)
        elif jong == 27:                                           # ㅎ 불규칙: 어떻 → 어때·어떤
            out.update({head + _com(cho, 1), head + _com(cho, jung, 4), head + _com(cho, 1, 20)})
    return out


def load(path=None):
    """사전 파일을 읽어 모듈 상태를 채운다(여러 번 불러도 된다). 파일이 없으면 빈 사전."""
    ENTRIES.clear(); ALIASES.clear(); FUNCTION_WORDS.clear(); ONE_CHAR_NOUNS.clear(); VERB_STEMS.clear(); _FORMS.clear()
    try:
        with open(path or PATH, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        return 0
    for n, e in enumerate(data.get("entries", [])):
        terms = [t for t in e.get("terms", []) if t]
        ENTRIES.append({"terms": terms, "aliases": list(e.get("aliases", [])), "patterns": [re.compile(p) for p in e.get("patterns", [])]})
        for a in e.get("aliases", []):
            ALIASES.setdefault(a.lower(), []).append(n)
    FUNCTION_WORDS.update(data.get("function_words", []))
    ONE_CHAR_NOUNS.update(data.get("one_char_nouns", []))
    VERB_STEMS.extend(data.get("verb_stems", []))
    for stem in VERB_STEMS:
        for f in _stem_forms(stem):
            if f not in _FORMS or f == stem:
                _FORMS[f] = (stem, f == stem)
    return len(ENTRIES)


def _words(question):
    """질문 낱말(조사 뗀 꼴도 함께): 사전의 낱말형 구어(aliases)와 맞춰 볼 후보."""
    out = []
    for w in re.findall(r"[가-힣a-zA-Z0-9]+", question.lower()):
        out.append(w)
        b = _text._strip_josa(w)
        if b != w:
            out.append(b)
        for tail in ("이랑", "랑", "한테", "하고", "당"):
            if len(w) > len(tail) + 1 and w.endswith(tail):
                out.append(w[: -len(tail)])
    return out


def is_alias(word):
    return word.lower() in ALIASES


def groups(question):
    """질문에 걸린 사전 항목별 문서 용어 묶음. 예) '명찰은 언제 받아요' → [['출입증']], '방문객 정보 목록' → [['참관객','관람객'], ['db']]
    묶음 하나 = 구어 표현 하나. 근거 판정에서는 묶음 안의 용어 중 하나만 본문에 있으면 맞은 것으로 센다."""
    hit = []
    for w in _words(question):
        for n in ALIASES.get(w, []):
            if n not in hit:
                hit.append(n)
    for n, e in enumerate(ENTRIES):
        if n not in hit and any(p.search(question) for p in e["patterns"]):
            hit.append(n)
    return [list(ENTRIES[n]["terms"]) for n in sorted(hit)]


def expand(question):
    """질문의 구어 표현이 가리키는 문서 용어 전부(검색어에 보탤 것). 예) '부스 뜯는 건 몇 시부터' → ['철거']"""
    out = []
    for g in groups(question):
        for t in g:
            if t not in out:
                out.append(t)
    return out


def spans(question):
    """patterns가 걸린 글자 구간 목록 [(시작, 끝)] — 그 안의 낱말은 이미 문서 용어로 이어졌으므로 '문서에 없는 말'로 치지 않는다."""
    out = []
    for e in ENTRIES:
        for p in e["patterns"]:
            out.extend(m.span() for m in p.finditer(question))
    return out


def is_predicate(word):
    """'깔아', '맡겨도', '올리는', '쓰러졌을'처럼 흔한 동사·형용사의 활용형인가(사전에 있는 어간 + 어미 글자).
    문서에 없는 낱말을 '없는 주제'로 볼지 판단할 때만 쓴다 — 문서에 있는 낱말에는 묻지 않는다."""
    if not word or not all(_hangul(c) for c in word):
        return False
    for n in range(min(len(word), 5), 0, -1):
        hit = _FORMS.get(word[:n])
        if not hit:
            continue
        stem, plain = hit
        rest = word[n:]
        if any(c not in _ENDING_CHARS for c in rest):
            continue
        if plain:                                   # 어간 그대로 → 뒤에 어미가 꼭 와야 한다
            if not rest:
                continue
            if rest[0] not in (_AFTER_CONS if _dec(stem[-1])[2] else _AFTER_VOWEL):
                continue
        return True
    return False


_HADA = re.compile(r"^([가-힣]{2,}?)(하|해|했|한|할|함|합|되|돼|됐|된|될)([가-힣]*)$")


def hada_noun(word, known):
    """'등록하는'·'연결해도'·'첨부해야' → '등록'·'연결'·'첨부'. 앞부분이 문서에 있는 낱말일 때만(known). 아니면 None."""
    m = _HADA.match(word or "")
    if not m or any(c not in _ENDING_CHARS for c in m.group(3)):
        return None
    noun = m.group(1)
    return noun if known(noun) else None


load()
