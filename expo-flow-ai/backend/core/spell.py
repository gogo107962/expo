"""오타 고치기 — 문서에 한 번도 나오지 않는 낱말이 문서 낱말과 자모 하나 차이일 때만 바꿔 준다("츌입증" → "출입증").

- 답을 만드는 데 쓰지 않는다. '어느 낱말로 찾을지'만 바꾸고, 바꾼 사실을 화면에 그대로 보여 준다(service.ask의 corrected).
- 조심스럽게: 세 글자 이상인 한글 낱말만, 글자 수가 같은 낱말끼리만, 자모 하나(여섯 글자 이상은 둘) 차이까지만, 후보가 하나로 좁혀질 때만.
  두 글자 낱말('전기'·'전시')은 서로 자모 하나 차이인 다른 낱말이 흔해서 다루지 않는다.
"""
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def jamo(word):
    out = []
    for ch in word:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out.append(_CHO[c // 588] + _JUNG[(c % 588) // 28] + _JONG[c % 28])
        else:
            out.append(ch)
    return "".join(out)


def distance(a, b, limit):
    """편집 거리(넣기·빼기·바꾸기). limit를 넘으면 limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def is_hangul(word):
    return bool(word) and all("가" <= ch <= "힣" for ch in word)


def suggest(word, vocab, min_df=3):
    """vocab = {낱말: 문서빈도}. 고칠 낱말이 하나로 정해지면 그 낱말, 아니면 None."""
    if not is_hangul(word) or len(word) < 3 or vocab.get(word):
        return None
    limit = 2 if len(word) >= 6 else 1
    jw = jamo(word)
    best = []
    for cand, df in vocab.items():
        if df < min_df or len(cand) != len(word) or not is_hangul(cand):
            continue
        d = distance(jw, jamo(cand), limit)
        if d <= limit:
            best.append((d, -df, cand))
    if not best:
        return None
    best.sort()
    if len(best) > 1 and best[0][0] == best[1][0] and best[1][1] <= best[0][1] * 0.5:
        return None          # 같은 거리의 후보가 둘 이상이고 빈도도 비슷하면 고르지 않는다
    return best[0][2]
