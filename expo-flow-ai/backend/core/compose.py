"""추출형 답변 구성기 — LLM 없이 '질문에 대한 답'을 먼저 내놓는다.

근거 청크에서 문장·표 행·FAQ 답을 단위로 떼어 내고, 질문 유형(연락처·기한·금액·규격·가능 여부…)에 맞는 단위를 골라
맨 위에 '직접 답'으로 올린다. 문장을 새로 지어내지 않는다:
  - 산문 문장은 원문 그대로 쓴다.
  - 표 행은 머리행 이름을 붙여 '항목 — 열이름 값' 꼴로 풀어 쓴다(값은 원문 그대로).
  - 연락처 표 행만 '○○ 문의는 △△(전화)로 하시면 됩니다' 틀에 넣는다(칸 값은 원문 그대로).
맞는 단위가 없으면 직접 답을 만들지 않고 '가장 가까운 내용'이라고 밝히고 보여준다.
"""
import math
import re

from .text import SYNONYMS, _table_rows, normalize, split_sentences, word_tokens

# 질문에서 '무엇을 묻는지'만 나타내는 말 — 문장 고르기(겹침 계산)에서는 뺀다.
ASK_WORDS = {"언제", "어디", "어디서", "어디에", "어디로", "얼마", "얼마나", "몇", "뭐", "뭘", "뭐가", "무엇", "어떻게", "어떤", "누구", "누가", "누구가", "왜",
             "알려", "알려줘", "알려주세요", "궁금", "궁금해", "문의", "연락처", "전화", "전화번호", "번호", "해야", "되나요", "하나요",
             "인가요", "있나요", "가능", "경우", "관련", "대해", "대해서", "좀", "혹시", "그냥", "아무", "우리", "저희", "제가", "필요", "방법",
             "하려면", "싶어", "싶은데", "받나요", "되나", "하나", "하면", "할", "수", "있어", "돼", "되는지", "인지",
             "받을", "받는", "받고", "받아", "쓸", "써도", "쓰면", "살", "사려면", "먹어", "나면", "해도", "내야", "낼", "내는", "하는", "되는", "있는", "없는", "뒤", "후"}

PHONE = re.compile(r"(?:\(?0\d{1,2}\)?[\s\-)]*)?\d{3,4}\s?[-~]\s?\d{4}(?:\s?[~,/]\s?\d{1,4})*")
DATEISH = re.compile(r"\d{1,2}\s?[./월]\s?\d{1,2}|\d{1,2}\s?시|\d{1,2}:\d{2}|\d+\s?(?:일|주|개월|시간|분)\s?(?:전|이내|내|후|이전|까지)|당일|한 달 전")
MONEY = re.compile(r"\d[\d,]*\s?(?:원|만원|천원|%)|무료|유료|\d{2,3},\d{3}")
SIZE = re.compile(r"\d[\d,.]*\s?(?:mm|cm|m\b|㎡|kg|t\b|톤|tons?|kw|평)", re.I)
YESNO = re.compile(r"가능|불가|금지|허용|제한|안 ?됩니다|됩니다|않|없습니다|있습니다|하여야|해야|필수|선택|제공")
PLACE = re.compile(r"홀|층|로비|데스크|센터|사무국|EMS|마이페이지|페이지|홈페이지|이메일|메일|발급대|창구|실\b|주차장|출입구|로딩|게이트"
                   r"|https?://|\.(?:hwp|hwpx|pdf|docx|xlsx)\b|다운로드")      # '양식 어디서 받아요?' — 내려받을 파일·주소도 '어디'의 답(2026-11-23)

INTENTS = [   # (이름, 질문 패턴, 답에 있어야 할 패턴) — 위에서부터 먼저 맞는 것을 쓴다
    ("contact", re.compile(r"연락처|전화|번호|문의처|이메일|메일 ?주소|e-?mail|어디(?:에|로|다)?\s?(?:문의|연락|물어|신고)|담당\s?부서|누구(?:한테|에게)"), PHONE),
    ("score", re.compile(r"벌점|몇\s?점(?!검)"), re.compile(r"\d+(?:~\d+)?\s?점(?!검)")),      # '벌점 몇 점이에요?' — '높이'가 들어 있어도 묻는 것은 점수(2026-11-23)
    ("size", re.compile(r"높이|규격|크기|면적|하중|너비|폭(?=[은이을도 ]|$)|몇\s?(?:미터|m|kg|톤|kw)|용량"), SIZE),
    # '얼마나 줘요/걸려요/커요'의 '얼마나'는 값(돈)이 아니라 양·정도를 묻는 말이다 — '얼마나 내요/들어요'만 금액으로 본다
    # '무료주차 몇 시간까지 돼요?'는 금액이 아니라 시간 길이를 묻는다(2026-11-23: '무료'에 걸려 ExBox 요금이 답으로 나오던 것)
    ("when", re.compile(r"몇\s?시간|몇\s?분(?!들)|며칠|몇\s?일(?!본)"), re.compile(r"\d+\s?(?:시간|분|일|주|개월)")),
    ("price", re.compile(r"얼마(?!나)|얼마나\s?(내|들|드|해요|하나|합니|받)|비용|가격|단가|금액|요금|수수료|할인|무료|유료"), MONEY),
    # '몇 부스까지 들어가요'의 '까지'는 기한이 아니라 수량의 끝 — 수량(개수)을 먼저 본다(2026-11-23: 더플라츠 114부스 질문이 날짜 '4.5'를 찾던 것)
    ("count", re.compile(r"몇\s?(?:부스|개|명|대|곳|실|구역|칸|팀|장|군데|개소)"), re.compile(r"\d[\d,]*\s?(?:부스|개|명|대|곳|실|구역|칸|팀|장|EA|ea|개소)")),
    ("when", re.compile(r"언제|까지|마감|기한|며칠|몇\s?시|기간|날짜|일정|시간"), DATEISH),
    ("yesno", re.compile(r"되나|돼\??$|돼요|될까|가능|해도|써도|가져가도|들여와도|할 수 있|수 있나|되는지|안 되|금지"), YESNO),
    ("must", re.compile(r"필수|꼭|내야|제출해야|의무|반드시|뭘 내|무엇을 내|어떤 서류"), re.compile(r"필수|의무|반드시|제출|선택")),
    ("where", re.compile(r"어디|장소|위치"), PLACE),
    ("how", re.compile(r"어떻게|어떡|방법|절차|요령|순서|하려면|해야 (하|돼|해)"), None),
]

_NOTE = re.compile(r"^\(참고\)|추론|대응 관계|보임\b|원본 확인|교정")          # 팀이 붙인 해설·추정 — 공식 문서 문장이 아니다
# 수집·검수하면서 본문에 적어 둔 메모: 공식 문서 문장이 아니므로 답 후보에서 아예 뺀다(문서에는 남아 있고 Library에서 보인다)
_MEMO = re.compile(r"\[검증 메모\]|원문 유지\.?$|확인 필요\.$|것으로 보임|으로 추정|로 추정|값이 다름|표기 오류 의심|불일치\)|렌더 ?라벨|답변 시 임의로|의미가 원문에 없음|구조 오류|[와과] 다르다\.?$|[와과] 불일치")
_MARK = re.compile(r"\s*\((?:원본 화면 확인|로고|렌더 라벨|이미지)\)")                 # 전사하면서 붙인 표식 — 화면에 보일 때는 뗀다(근거 문장은 원문 그대로 둔다)
_JUNK = re.compile(r"CONTENTS|목차|^\d+\s?Sourcing|sourcinginmarket\.co\.kr\s|^※?\s?출처|^해당 페이지에서는|바로가기$|\d(\.\d)? ?[KM]iB|^\d{2} [^.]{4,30}$"
                   r"|\.(?:hwp|hwpx|pdf|xlsx|docx|pptx|mp4|zip|png|jpg)\s*$"                       # 첨부파일 이름 줄
                   r"|한눈에 볼 수 있어요|(?:참고|체크|준비|확인|준수)해 ?주세요!\s*$|바로가기 클릭")      # 쪽 머리의 안내 문구
_LABEL = re.compile(r"(다|요|음|함|임|오|니다|세요|시오|됨|있음|없음)[.!]?\s*$|\d|:|—")              # 이 가운데 아무것도 없는 짧은 줄 = 제목·이름표
_HEADER_CELL = {"번호", "구분", "비고", "내용", "항목", "품목", "단가", "단위", "수량", "금액", "제출기한", "제출서류", "담당", "연락처", "위치", "상세내용", "신청양식", "no", "no."}
_COLLOQ = ("이랑", "랑", "하고", "한테", "보고", "이요", "인데", "는데", "이야", "야")


def intent_of(question):
    for name, pat, want in INTENTS:
        if pat.search(question):
            return name, want
    return "what", None


_ASK_FORM = re.compile(r"^(언제|어디|얼마|몇|뭐|무엇|누구|왜|어떻게|어떤)(예요|에요|이에요|인가요|입니까|이야|야|죠|지|니|나요|인지|일까요|일까|냐|인데요|인데)$")


def qwords(question):
    """겹침 계산에 쓸 질문 핵심어(조사·어미·구어 꼬리 제거, 묻는 말 제외)."""
    out = []
    for w in word_tokens(question):
        for tail in _COLLOQ:
            if len(w) > len(tail) + 1 and w.endswith(tail):
                w = w[: -len(tail)]
                break
        if _ASK_FORM.match(w):
            continue                                         # '얼마예요'·'어디예요'·'언제인가요' — 묻는 말에 서술 어미가 붙은 꼴
        if len(w) >= 2 and w not in ASK_WORDS and w not in out:
            out.append(w)
    return out


# 답 문장 고르기에만 쓰는 말 바꿈(검색 사전과 별개 — 검색 점수·평가에 영향 없음)
PARAPHRASE = {"끝": ["종료"], "끝난": ["종료"], "끝나면": ["종료"], "끝나고": ["종료"], "야간": ["오후8시", "20:00", "시간외"], "야간작업": ["시간외작업", "오후8시이후"],
              "사": ["구입", "구매", "판매"], "사려면": ["구입", "구매"], "살": ["구입", "구매"], "신고": ["신고", "연락"], "명단": ["db"],
              "포함": ["포함", "제공"], "벌점": ["벌점", "위반점수"], "빔프로젝터": ["프로젝터"], "빔": ["프로젝터"], "높이": ["높이", "c.h"], "참가비": ["부스비", "단가", "참가비"], "부스비": ["단가", "부스비"], "들여오": ["반입"], "가져오": ["반입"], "버리": ["폐기"], "치우": ["철거"]}


def _variants(w):
    v = {w}
    for s in PARAPHRASE.get(w, []):
        v.add(s)
    for s in SYNONYMS.get(w, []):
        if len(s) >= 2 and s not in ("원", "까지"):
            v.add(s)
    return v


def tables(text):
    """청크 본문 속 마크다운 표 → [{'headers': [...], 'rows': [[칸…], …]}]. 줄바꿈이 눌린 본문('| a | b | | c |')도 읽는다."""
    if "|" not in (text or ""):
        return []
    lines = text.split("\n") if "\n" in text else re.split(r"(?<=\|)\s+(?=\|)", text)
    out, cur = [], None
    for ln in lines:
        st = ln.strip()
        if not st.startswith("|") and st.count("|") >= 2:
            st = st[st.index("|"):]
        if not st.startswith("|"):
            cur = None
            continue
        if not st.endswith("|") and st.count("|") >= 2:
            st = st[: st.rindex("|") + 1]
        if re.fullmatch(r"\|[\s\-:|]+\|", st):          # 구분선: 바로 앞 행이 머리행
            if cur and cur["rows"]:
                hdr = cur["rows"].pop()
                if cur["headers"]:                       # 줄바꿈이 눌린 본문에서 표 두 개가 붙어 있는 경우: 두 번째 구분선부터는 새 표다
                    cur = {"headers": hdr, "rows": []}   # (안 그러면 뒤 표의 머리행('코너부스 | 금액')이 앞 표의 머리행을 덮어쓴다)
                    out.append(cur)
                else:
                    cur["headers"] = hdr
            continue
        cells = [c.strip().replace("**", "") for c in st.strip("|").split("|")]
        if cur is None:
            cur = {"headers": [], "rows": []}
            out.append(cur)
        cur["rows"].append(cells)
    return [t for t in out if t["rows"]]


def _row_of(sentence, tabs):
    """표 행 문장('소제목 | a | b')이 어느 표의 어느 행인지 찾는다 → (headers, cells)."""
    parts = [p.strip() for p in sentence.split(" | ")]
    best = None
    for t in tabs:
        for cells in t["rows"]:
            vals = [normalize(c) for c in cells if c]
            if vals and all(v in parts for v in vals):
                if best is None or len(vals) > len([c for c in best[1] if c]):
                    best = (t["headers"], cells)
    return best


def _is_header_row(s):
    cells = [c.strip().lower() for c in s.split(" | ")]
    return len(cells) >= 2 and sum(c in _HEADER_CELL for c in cells) >= max(2, len(cells) - 1)


_BULLET = re.compile(r"^\s*(?:[-•◦●▶■*]|\d{1,2}[.)]|[①-⑳]|[가-하]\.)\s+")


def _heading_like(line):
    """'의무실 운영시간', '연기를 피하는 방법'처럼 아래 줄들의 제목 구실을 하는 짧은 줄."""
    t = re.sub(r"^#{1,6}\s+|\*\*|^■\s*", "", line).strip()
    if not t or len(t) > 44 or _BULLET.match(line) or "|" in t:
        return None
    if t[0] in "(（※*[":                    # '(소화전 설치 기준 참조)', '※ …' 는 덧붙인 말이지 아래 내용의 제목이 아니다
        return None
    if re.search(r"(다|요|음|함|임)\.?$|[.!?]$|\d{2,}[-)]\s?\d{3}", t):
        return None
    return t


def units(chunk):
    """청크 → 답 후보 단위 [{'text', 'kind': 'sent'|'row'|'faq'|'list', 'q'(맥락), 'ctx'(바로 위 소제목)}].
    줄바꿈이 살아 있는 본문(raw)이 있으면 줄·소제목·표 단위로 읽는다: 소제목 아래 목록은 통째로 한 단위('list')로도 내놓는다.
    FAQ는 'Q. … A. …'의 A만 답으로 쓴다."""
    text = chunk.get("text") or ""
    out = []
    m = re.search(r"Q\.\s*(.{4,200}?\?)\s*A\.\s*(.+)", text, re.S)
    if m:
        ans = [s for s in split_sentences(m.group(2)) if not s.endswith("?")]
        if ans:
            q = normalize(m.group(1))
            n = 2 if len(ans) > 1 and len(ans[0]) + len(ans[1]) <= 220 else 1
            out.append({"text": " ".join(ans[:n]), "kind": "faq", "q": q})
            for a in ans[n:]:
                out.append({"text": a, "kind": "sent", "q": q})
            return out
    raw = chunk.get("raw")
    if raw and raw.count("\n") >= 2:
        return _units_from_lines(raw)
    prev_q, prev_row = None, None
    for s in split_sentences(text):
        if " | " in s and "|" in text:
            if not _is_header_row(s):
                out.append({"text": s, "kind": "row", "prev": prev_row})
            prev_row = s
            continue
        if len(s) > 140 and re.search(r"\s[•◦■▶]\s", s):     # 글머리표가 한 줄로 눌린 문장은 항목별로 쪼갠다(앞머리는 맥락으로 붙임)
            frags = [f.strip() for f in re.split(r"\s[•◦■▶]\s", s) if len(f.strip()) > 3]
            lead = frags[0] if len(frags[0]) <= 30 else None
            for f in (frags[1:] if lead else frags):
                out.append({"text": f, "kind": "sent", "q": lead or ""})
            continue
        if s.endswith("?") or re.search(r"(나요|까요|ㄴ가요|습니까)\??$", s):
            prev_q = s                      # 질문 문장은 답이 아니다 — 바로 뒤 문장이 그 답
            continue
        u = {"text": s, "kind": "sent"}
        if prev_q:
            u["q"] = prev_q
            prev_q = None
        out.append(u)
    return out


# 줄 끝이 조사·연결어미·쉼표로 끝나면 문장이 다음 줄로 이어진 것이다(매뉴얼 원문의 줄바꿈: "…정식 수입통관절차를⏎통하여 수입 가능합니다.")
_CONT_END = re.compile(r"(을|를|은|는|의|에|에서|에게|와|과|로|으로|및|또는|혹은|하여|하며|하고|이며|이고|거나|까지|부터|대해|위해|통해|관한|대한|위한|따라|하는|되는|있는|없는|,)$")
_NEW_ITEM = re.compile(r"^\s*(?:[-•◦●▶■*※#|>]|\d{1,2}[.)]|[①-⑳]|[가-하]\.|\(?\d{1,2}\))")


def _join_wrapped(lines):
    """원문에서 한 문장이 두 줄로 꺾인 것을 잇는다. 앞줄이 충분히 길고(20자 이상) 조사·연결어미·쉼표로 끝나며, 다음 줄이 새 항목(글머리표·번호·제목·표)이 아닐 때만.
    잇지 않으면 "…정식 수입통관절차를"처럼 잘린 문장이 답으로 나간다."""
    out = []
    for line in lines:
        st = line.strip()
        if out:
            prev = out[-1].rstrip()
            if (st and len(prev.strip()) >= 20 and _CONT_END.search(prev) and not _NEW_ITEM.match(st)
                    and not prev.lstrip().startswith(("|", "#", "```")) and "|" not in st[:2]):
                out[-1] = prev + " " + st
                continue
        out.append(line)
    return out


def _units_from_lines(raw):
    out, ctx, block, group = [], None, [], []
    last_head, parent = False, None
    prev_row = None

    def add_list(lines, shown=None):
        """lines = 원문 줄(표는 '칸 | 칸' 꼴 그대로), shown = 화면에 보일 꼴(표 행은 '칸 — 칸 · 칸'). 원문 줄을 근거 문장으로 남긴다."""
        shown = shown or lines
        keep, disp, n = [], [], 0
        for x, d in list(zip(lines, shown))[:8]:      # 들어가는 만큼만(최대 8줄·700자)
            if n + len(x) > 700:
                break
            keep.append(x)
            disp.append(d)
            n += len(x)
        if ctx and len(keep) >= 2:
            out.append({"text": "\n".join(keep), "shown": "\n".join(disp), "kind": "list", "q": ctx, "ctx": ctx, "partial": len(keep) < len(lines)})

    def flush_table():
        nonlocal prev_row
        if not block:
            return
        sep = re.compile(r"\|[\s\-:|]+\|?")
        rows = []
        for i, ln in enumerate(block):
            if sep.fullmatch(ln):
                continue
            cells = [normalize(c) for c in ln.strip().strip("|").split("|")]
            sent = " | ".join(c for c in cells if c)
            if not sent:
                continue
            is_head = (i + 1 < len(block) and bool(sep.fullmatch(block[i + 1]))) or _is_header_row(sent)      # 구분선 바로 윗줄 = 머리행
            if not is_head:
                out.append({"text": sent, "kind": "row", "prev": prev_row, "q": ctx or ""})
                body = [c for c in cells if c and not re.fullmatch(r"\d{1,2}", c)]
                if len(body) >= 2:
                    rows.append((sent, f"{body[0]} — " + " · ".join(body[1:])))
            prev_row = sent
        if 2 <= len(rows) <= 8:              # 짧은 표(담당별 행동 요령 등)는 통째로도 한 단위
            add_list([r[0] for r in rows], [r[1] for r in rows])
        block.clear()

    def flush_group():
        if len(group) >= 2:                  # 소제목 + 목록 2줄 이상 → 절차·요령 질문의 답 후보
            add_list(list(group))
        group.clear()

    lines = _join_wrapped(raw.split("\n"))

    def next_is_list(i, depth=0):
        for j in range(i + 1, len(lines)):
            t = lines[j].strip()
            if t:
                if bool(_BULLET.match(t)) or t.startswith("|"):
                    return True
                # '화물차 로딩덕 진입 동선 안내' 아래에 'Hall A,B (1층)' 같은 소제목이 오고 그 아래 목록이 있으면 위 줄도 소제목(2026-11-23)
                return depth == 0 and bool(_heading_like(t)) and bool(re.search(r"hall|홀|\d\s?층", t, re.I)) and next_is_list(j, 1)   # 홀·층 소제목일 때만
        return False

    for i, line in enumerate(lines):
        st = line.strip()
        if st.startswith("[검증 메모]"):
            continue                         # 수집할 때 붙인 검증 메모 줄(통째로 한 줄) — 답 후보가 아니다(2026-11-23)
        if not st or st.startswith("```"):
            if not st:
                flush_table()
            continue
        if st.startswith("|") or st.count(" | ") >= 2:
            block.append(st)
            continue
        flush_table()
        kv = _KEY_VALUE.match(st)
        if kv and re.search(r"\d", kv.group(2)):
            # '■ 2. 바닥 하중 : 1.5tons / ㎡', '■ 3. 화물 출입구 : 6M × 5M(높이)': 절 제목처럼 생겼지만 '항목 : 값' 한 줄짜리 사실이다.
            # 제목으로 흘려보내면 값이 답 후보에서 빠진다 → 그대로 한 문장으로 쓴다(값에 숫자가 있을 때만).
            flush_group()
            out.append({"text": f"{kv.group(1).strip()} : {kv.group(2).strip()}", "kind": "sent", "q": ctx or "", "ctx": ctx, "item": True})
            continue
        h = _heading_like(st)
        if h and not (re.match(r"^(#{1,6}\s|■|\*\*)", st) or next_is_list(i)):
            h = None                         # 표식도 없고 아래에 목록·표도 없으면 그냥 짧은 문장이다(소제목으로 붙이지 않는다)
        if not h and st.startswith("■"):     # '■ 1. 허용 면적', '■ 가. 전시품 보호': 매뉴얼의 절 제목(글머리표가 아니다)
            t = re.sub(r"^■\s*(?:\d{1,2}|[가-하])[.)]\s*|^■\s*", "", st).strip()
            if 1 < len(t) <= 44 and not re.search(r"(다|요|음|함|임)\.?$|[.!?]$", t) and "|" not in t:
                h = t
        if h:
            flush_group()
            if ctx and last_head:                    # 소제목 바로 아래 소제목: 둘 다 맥락으로(예: '화물차 로딩덕 진입 동선 안내 › Hall A,B (1층)')
                parent = ctx
                ctx = parent + " › " + h
            elif parent and len(h) <= 20 and re.search(r"hall|홀|\d\s?층", h, re.I):      # 같은 부모 아래 다음 홀·층 소제목('Hall C,D (3층)')
                ctx = parent + " › " + h
            else:
                parent, ctx = None, h
            last_head = True
            prev_row = None
            continue
        last_head = False
        body = _BULLET.sub("", st).strip()
        is_item = bool(_BULLET.match(st))
        for s in split_sentences(body) or [body]:
            s = re.sub(r"(?<=[가-힣)\]”\"]) (?:\d{1,2}|[가나다라마바사아자차카타파하])\.$", "", s)      # 한 줄로 눌린 번호 목록의 다음 항목 번호('… 배부 2.')를 뗀다
            if s.endswith("?") or re.search(r"(나요|까요|습니까)\??$", s):
                continue
            out.append({"text": s, "kind": "sent", "q": ctx or "", "ctx": ctx, "item": is_item})
        if is_item and len(body) > 3:
            group.append(body)
        elif not is_item:
            flush_group()
    flush_table()
    flush_group()
    return out


_KEY_VALUE = re.compile(r"^■?\s*\d{1,2}[.)]\s*([^:：|]{2,20}?)\s*[:：]\s*(\S.{1,90})$")      # '■ 2. 바닥 하중 : 1.5tons / ㎡' / '5. 전기 공급 : 220V / 60Hz …'


_VERB_TAIL = ("나", "도", "면", "해", "서", "고", "게", "지", "요", "까", "돼", "려", "는", "은", "던", "야", "어")


def _verbish(t):
    ch = t[-1]
    return t.endswith(_VERB_TAIL) or ("가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8)      # '받을'처럼 ㄹ받침으로 끝나는 꼴


def _stem(words, index, event_id):
    """조사·어미가 붙은 꼴('업체나', '포함돼', '문의해')은 문서에 훨씬 자주 나오는 앞부분('업체', '포함', '문의')으로 바꾼다."""
    if index is None:
        return words
    out = []
    for t in words:
        df = index.word_df(t, event_id)
        for i in range(len(t) - 1, 1, -1):
            if index.word_df(t[:i], event_id) >= max(3, 5 * df):
                t = t[:i]
                break
        if t not in out and t not in ASK_WORDS:
            out.append(t)
    return out


def _weights(words, index, event_id):
    """드문 말(출입증·대관)이 흔한 말(신청·마감)보다 무겁다. 문서에 없거나 거의 없는 활용형('해도', '나면')은 거의 세지 않는다."""
    w = {}
    for t in words:
        df = index.word_df(t, event_id) if index is not None else 1
        w[t] = 0.12 if (not df or (df <= 2 and _verbish(t))) else 1.0 / (1.0 + math.log1p(df))
    return w


def _cov(words, weights, hay):
    tot = sum(weights.values()) or 1.0
    got = sum(weights[t] for t in words if any(v in hay for v in _variants(t)))
    return got / tot


STRONG = re.compile(r"반드시|금지|불가|할 수 없|안 ?됩니다|가능합니다|허용|제공되지 않|지원하지 않")


def focus(s, keys, before=60, after=120):
    """긴 문장에서 핵심어 둘레만 잘라낸다(낱말 경계에서 자르고 잘린 쪽에 … 표시). 핵심어가 없으면 None."""
    pos = min((s.find(k) for k in keys if k in s), default=-1)
    if pos < 0:
        return None
    a, b = max(0, pos - before), min(len(s), pos + after)
    if a > 0:
        sp = s.find(" ", a)
        a = sp + 1 if 0 <= sp < pos else a
    if b < len(s):
        sp = s.rfind(" ", pos, b)
        b = sp if sp > pos + 20 else b
    return ("… " if a > 0 else "") + s[a:b].strip() + (" …" if b < len(s) else "")


_HALL_MENTION = re.compile(r"(?:hall|홀)[\s\-]*([A-D](?:\s*[·,/&~]\s*[A-D])*)(?![A-Za-z0-9])|(?<![A-Za-z])([A-D](?:\s*[·,/&~]\s*[A-D])*)\s*홀", re.I)
_PLATZ = re.compile(r"플라츠|platz", re.I)


def _hall_of(text):
    """글이 가리키는 전시홀 {'A'…'D', 'P'(더플라츠)}. 'Hall C,D (3층)' → {'C','D'}"""
    out = set()
    text = re.sub(r"https?://\S+", " ", text or "")              # 주소 속 '#hall-a'는 홀을 말하는 것이 아니다
    for m in _HALL_MENTION.finditer(text):
        out.update(ch.upper() for ch in re.findall(r"[A-Da-d]", m.group(1) or m.group(2)))
    if _PLATZ.search(text or ""):
        out.add("P")
    return out


def pick(question, chunks, index=None, event_id=None, limit=3, anchor_terms=None):
    """→ (intent, [(unit, chunk, score)…]) 점수 높은 순. 첫 항목이 직접 답 후보.
    anchor_terms: 구어 질문에서 사전이 이어 준 문서 용어(예: '큰 장비가 들어가는 문' → 화물출입구). 주면 질문에서 가장 드문 낱말('문은'·'폭이' 같은 구어 낱말) 대신
    이 용어를 핵심어로 쓴다 — 핵심어가 문장·소제목에 없는 문장은 답 후보에서 밀린다."""
    intent, want = intent_of(question)
    words = _stem(qwords(question), index, event_id)
    weights = _weights(words, index, event_id)
    # 핵심어: 질문에서 가장 드문 말(출입증·대관·급배수…). 이 말이 문장이나 그 소제목에 없으면 답 후보가 아니다
    ranked = sorted((t for t in words if weights[t] > 0.12), key=lambda t: -weights[t])
    anchor = ranked[0] if ranked else None
    anchors = set()                                          # 핵심어 후보: 가장 드문 말 둘('유선 인터넷'의 유선·인터넷)
    for t in ranked[:2]:
        anchors |= _variants(t)
    if anchor_terms:
        terms = [normalize(t).replace(" ", "").lower() for t in anchor_terms if t]
        if terms:
            anchor, anchors = terms[0], set(terms)
    cands = []
    units_cache = {}
    asked_halls = _hall_of(question)
    for rank, c in enumerate(chunks):
        head = normalize((c.get("heading_path") or "") + " " + (c.get("title") or "")).replace(" ", "").lower()
        units_cache[id(c)] = units(c)
        for u in units_cache[id(c)]:
            s = u["text"]
            listy = u["kind"] in ("sent", "row") and len(s) > 110 and s.count(", ") >= 5
            if len(s) > 170 and u["kind"] == "sent" and anchor:      # 한 줄로 눌린 긴 덩어리는 핵심어 둘레만 잘라 쓴다(원문 그대로의 일부)
                w = focus(s, anchors if anchor_terms else _variants(anchor))
                if w:
                    u = dict(u, text=w, clipped=True)
                    s = w
            hay = normalize(s + " " + u.get("q", "")).replace(" ", "").lower()
            prev = normalize(u.get("prev") or "").replace(" ", "").lower()      # 비교표: 바로 윗줄(열 이름)도 맥락
            if re.search(r"\d{2}", prev):
                prev = ""                                    # 숫자가 있는 윗줄은 열 이름이 아니라 다른 자료 행이다
            cov = _cov(words, weights, hay) if words else 0.0
            cov_ctx = _cov(words, weights, hay + head + prev) if words else 0.0
            score = cov + (0.8 if (prev or u["kind"] == "list") else 0.35) * (cov_ctx - cov)   # 소제목·문서 제목에만 있는 말은 약하게, 열 이름·목록의 절 제목은 거의 그대로 인정
            if score <= 0:
                continue
            if anchor and not any(v in hay + head + prev for v in anchors):
                score *= 0.5                                # 핵심어가 문장·소제목 어디에도 없으면 크게 깎는다
            elif anchor and not any(v in hay for v in anchors):
                score *= 0.85
            has_want = want is None or bool(want.search(s))
            if want is not None:
                score *= 1.45 if has_want else 0.55
            if u["kind"] == "row" and s.count(" | ") > 6:
                score *= 0.7                                # 칸이 뒤섞여 한 줄이 된 표 행
            if intent in ("yesno", "must") and STRONG.search(s):
                score *= 1.2
            if u["kind"] == "faq" or (u.get("q") and not u.get("ctx")):
                score *= 1.15
                # FAQ 답이 여러 문장이면 모두 같은 질문(q)을 맥락으로 달고 있어 점수가 같아진다 → 문장 자체에 질문 낱말이 있는 쪽을 앞세운다
                score += 0.2 * (_cov(words, weights, normalize(s).replace(" ", "").lower()) if words else 0.0)
            if u["kind"] == "list":
                ctxn = normalize(u.get("ctx") or "").replace(" ", "").lower()
                if anchor and not any(v in ctxn for v in anchors):
                    continue                                 # 목록을 통째로 답하려면 그 제목이 질문의 핵심어를 담고 있어야 한다('380볼트' 질문에 '제21조 천장' 목록 금지)
                score *= 1.3 if intent in ("how", "what", "must") else 0.6      # 절차·요령을 물으면 목록 전체, 값을 물으면 한 줄
            elif intent == "how" and u["kind"] == "row":
                score *= 0.8
            if len(s) <= 24 and re.search(r"[:：]\s*$", s):
                continue                                     # '신청인 회사명:' 같은 빈 양식 칸 — 값이 없는 이름표
            if len(s) < 12:
                score *= 0.3
            elif u["kind"] == "sent" and len(s) <= 40 and not _LABEL.search(s):
                score *= 0.35                               # '코엑스 작업신고서(아래 양식 참고)' 같은 이름표 줄은 답이 아니다
            elif len(s) > 260 and u["kind"] != "list":
                score *= 0.6                                # 슬라이드가 한 줄로 눌린 덩어리
            if _MEMO.search(s):
                continue
            if _NOTE.search(s):
                continue                                     # 팀이 붙인 해설·추정("…대응 관계는 추론임")은 공식 문서 문장이 아니므로 답에 쓰지 않는다
            jk = _JUNK.search(s)
            if jk and not (u["kind"] == "row" and re.match(r"\.(?:hwp|hwpx|pdf|xlsx|docx|pptx|mp4|zip|png|jpg)", jk.group(0))):
                score *= 0.15                               # (표 행이 파일 주소로 끝나는 것은 '양식 목록' 행이다 — 첨부파일 이름 줄로 보지 않는다)
            if u.get("clipped"):
                score *= 0.75
            if asked_halls:                                  # 질문이 홀을 말했으면(Hall C·더플라츠) 다른 홀 문서·다른 홀을 말하는 문장은 뒤로(2026-11-23)
                sh = _hall_of(s + " " + (u.get("ctx") or ""))      # 바로 위 소제목('Hall C,D (3층)')이 가리키는 홀도 본다
                ch = c.get("hall")
                if ch and ch in asked_halls:
                    score *= 1.2                            # 물은 홀 전용 문서(홀 상세·도면)의 줄
                elif sh & asked_halls:
                    if intent in ("how", "where"):
                        score = score * 1.5 + 0.3          # '홀C로 화물차 진입은 어떻게?' — 여러 홀을 다루는 안내문에서 물은 홀의 줄
                    # 값(규격·금액·기한)을 묻는 질문에서는 올리지 않는다 — 올리면 'Hall C 화물출입구'에서 한 문서의 값이 '문서마다 다름' 안내보다 앞에 나왔다
                elif (sh and not (sh & asked_halls)) or (ch and ch not in asked_halls):
                    score *= 0.6
            if listy:
                score *= 0.7                               # 칸이 쉼표로 줄줄이 이어진 표 줄 — 같은 값을 담은 '항목: 값' 줄이 있으면 그쪽을 앞세운다
            if c.get("other_hall"):
                score *= 0.4                                # 질문이 물은 홀이 아닌 다른 홀의 절(qa.hall_focus가 표시) — 같은 이름의 행이 있어도 직접 답으로 올리지 않는다
            score += 0.04 * max(0, 3 - rank)                # 검색 순위가 높은 청크를 조금 우대
            u = dict(u, has_anchor=bool(anchor) and any(v in hay + prev for v in anchors), has_want=has_want)
            cands.append((score, u, c))
    cands.sort(key=lambda x: -x[0])
    # 금액·기한·연락처처럼 '값'을 묻는 질문의 첫 답은 그 값이 들어 있는 문장이어야 한다
    if want is not None and cands and not cands[0][1]["has_want"]:
        alt = next((x for x in cands if x[1]["has_want"] and x[1]["has_anchor"] and x[0] >= cands[0][0] * 0.4), None)
        if alt:
            cands.remove(alt)
            cands.insert(0, (max(alt[0], cands[0][0]), alt[1], alt[2]))
    # 절차·요령 질문: 첫 답이 목록이면 같은 청크의 다른 목록(경우별 조치 등)을 이어 붙여 한 답으로 만든다
    if cands and cands[0][1]["kind"] == "list" and intent in ("how", "what", "must"):
        top_sc, top_u, top_c = cands[0]
        sibs = [x for x in cands[1:] if x[1]["kind"] == "list" and x[2] is top_c and x[0] >= top_sc * 0.55][:2]
        if sibs:
            order = {id(u): i for i, u in enumerate(units_cache.get(id(top_c), []))}
            grp = sorted([cands[0]] + sibs, key=lambda x: order.get(id(x[1]), 0))
            merged = dict(top_u, kind="list", groups=[(x[1]["ctx"], x[1].get("shown") or x[1]["text"]) for x in grp], text="\n".join(x[1]["text"] for x in grp))
            for x in sibs:
                cands.remove(x)
            cands[0] = (top_sc, merged, top_c)
    out, seen = [], set()
    for sc, u, c in cands:
        if out and sc < out[0][2] * 0.62:
            break
        key = re.sub(r"\W", "", u["text"])[:40]
        if key in seen or any(key[:24] in k or k[:24] in key for k in seen):
            continue
        if out and anchor and not u.get("has_anchor"):      # '함께 볼 내용'은 핵심어가 문장 안에 있는 것만
            continue
        if out and out[0][0]["kind"] == "list" and u["text"] in out[0][0]["text"]:      # 첫 답(목록)에 이미 들어 있는 줄
            continue
        seen.add(key)
        out.append((u, c, sc))
        if len(out) == limit:
            break
    return intent, out


def _clean_cell(c):
    return re.sub(r"\s+", " ", c.replace("•", "").replace("◦", "")).strip(" ·-")


def _column_table(prev, parts, question):
    """머리행이 구분선 없이 바로 윗줄에 있는 비교표('조립부스 | 알파부스 | …' 아래 '제공내역 | 2.44m | 3.82m | …').
    열 개수가 정확히 맞을 때만 열 이름을 붙인다(안 맞으면 None — 짐작으로 칸을 맞추지 않는다)."""
    if not prev:
        return None
    heads = [h.strip() for h in prev.split(" | ") if h.strip()]
    if heads and heads[0] in _HEADER_CELL:
        heads = heads[1:]
    if heads and re.search(r"이미지|사진|비고", heads[-1]) and len(heads) == len(parts):
        heads = heads[:-1]
    key, vals = parts[0], parts[1:]
    if len(heads) != len(vals) or len(vals) < 2 or any(len(h) > 14 or re.search(r"\d{3}", h) for h in heads):
        return None
    words = qwords(question)
    hit = [i for i, h in enumerate(heads) if any(w in h.replace(" ", "") or h.replace(" ", "") in w for w in words)]
    if len(hit) == 1:
        return f"{heads[hit[0]]} {key}: {_clean_cell(vals[hit[0]])}"
    return f"{key} — " + " · ".join(f"{h}: {_clean_cell(v)}" for h, v in zip(heads, vals))


def contact_snippet(sentence, question):
    """한 줄로 눌린 연락망 문장에서 질문이 가리키는 '이름 + 전화번호' 조각만 꺼낸다. 못 찾으면 None."""
    words = qwords(question)
    best = None
    for m in re.finditer(r"([가-힣A-Za-z]{2,15})\s*[:(]?\s*((?:\(?0\d{1,2}\)?[\s\-)]*)\d{3,4}\s?-\s?\d{4}(?:\s?[/,~]\s?\d{3,4})*)", sentence):
        label = m.group(1).strip()
        n = sum(1 for w in words if w in label.replace(" ", "") or label.replace(" ", "") in w)
        if n and (best is None or n > best[0]):
            best = (n, label, m.group(2).strip())
    return f"{best[1]} ☎ {best[2]}" if best else None


def format_row(sentence, chunk, question, intent, prev=None):
    """표 행 문장을 사람이 읽는 한 줄로. 값은 원문 칸 그대로."""
    found = _row_of(sentence, tables(chunk.get("text") or ""))
    parts = [p.strip() for p in sentence.split(" | ")]
    if not (found and found[0]) and intent != "contact":
        col = _column_table(prev, parts, question)
        if col:
            return col
    if found:
        headers, cells = found
        ctx = parts[0] if parts and parts[0] not in [normalize(c) for c in cells] else None
    else:
        headers, cells, ctx = [], parts, None
    pairs = [(headers[i] if i < len(headers) else "", _clean_cell(c)) for i, c in enumerate(cells)]
    pairs = [(h, v) for h, v in pairs if v]
    if len(pairs) > 2 and re.fullmatch(r"\d{1,2}", pairs[0][1]):     # 맨 앞 순번 칸은 뺀다
        pairs = pairs[1:]
    if not pairs:
        return sentence.replace(" | ", " · ")
    if intent == "contact":
        phone = next(((h, v) for h, v in pairs if PHONE.search(v)), None)
        if phone:
            rest = [(h, v) for h, v in pairs if (h, v) != phone]
            words = qwords(question)
            rest.sort(key=lambda hv: ("@" in hv[1] or "가림" in hv[1], -sum(1 for w in words if w in hv[1].replace(" ", ""))))   # 메일 칸·가린 칸은 이름표로 쓰지 않는다
            label = rest[0][1] if rest else None
            org = next((v for h, v in rest[1:] if not PHONE.search(v) and len(v) <= 30), None)
            extra = [v for h, v in rest[1:] if v != org]
            if label and org:
                return f"「{label}」 문의는 {org}(☎ {phone[1]})로 하시면 됩니다." + (f" ({' · '.join(extra)})" if extra else "")
            if label:
                return f"「{label}」 연락처는 ☎ {phone[1]}입니다."
    key = pairs[0][1]
    tail = [(f"{h} {v}" if h and h not in ("비고", "내용", "상세내용") and len(h) <= 12 else v) for h, v in pairs[1:]]
    lead = f"[{ctx}] " if ctx and ctx not in key else ""
    return f"{lead}{key} — " + " · ".join(tail) if tail else f"{lead}{key}"


def render(unit, chunk, question, intent):
    return _MARK.sub("", _render(unit, chunk, question, intent))


def _render(unit, chunk, question, intent):
    s = unit["text"]
    if unit["kind"] == "list":
        groups = unit.get("groups") or [(unit["ctx"], unit.get("shown") or s)]
        return "\n".join(g + "\n" + "\n".join("• " + ln for ln in t.split("\n")) for g, t in groups)
    if unit["kind"] == "sent" and unit.get("ctx") and unit.get("item") and len(s) <= 60 and unit["ctx"] not in s and not re.search(r"[가-힣A-Za-z)]\s?:\s", s):
        if True:
            return f"{unit['ctx']} — {s}"      # 짧은 줄은 바로 위 소제목을 붙여야 뜻이 통한다('의무실 운영시간 — 매일 10:00~18:30')
    if unit["kind"] == "row":
        return format_row(s, chunk, question, intent, unit.get("prev"))
    if intent == "contact" and len(s) > 60:
        snip = contact_snippet(s, question)
        if snip:
            return snip
    return s
