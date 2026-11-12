"""말투 — 답을 구어체(해요체)로 다듬고, 인사·사용법 같은 문서 밖 말에 응대한다.

두 가지를 한다.

1) to_haeyo(text): 문장 끝의 격식체 어미만 해요체로 바꾼다.
   "교부할 예정입니다." → "교부할 예정이에요."   "사용이 금지됩니다." → "사용이 금지돼요."   "참고하시기 바랍니다." → "참고해 주세요."
   - 바꾸는 것은 **문장 끝 어미뿐**이다. 숫자·날짜·금액·낱말은 한 글자도 건드리지 않는다(바꾼 뒤 숫자 열이 달라지면 원문을 그대로 돌려준다).
   - 목록에 없는 어미(불규칙 활용 등)는 바꾸지 않고 둔다 — 틀리게 바꾸느니 격식체로 남긴다.
   - 근거 카드·근거 서랍에 보이는 원문(evidence.sentence)은 바꾸지 않는다. 답 글(answer)에만 쓴다.

2) smalltalk(question): "안녕", "고마워요", "뭘 물어볼 수 있어?"처럼 문서를 찾을 일이 아닌 말이면 안내 답을 돌려준다.
   - 예전에는 "안녕"이 공지 인사말("안녕하세요, 사무국입니다")에 걸려 엉뚱한 답이 나가고, "고마워요"가 사무국 질문함에 쌓였다.
   - 짧은 말이 통째로 맞을 때만 응대한다("안녕하세요, 출입증은 언제 받나요?"는 인사만 떼고 평소처럼 찾는다 — strip_greeting).

LLM을 쓰는 답(mode가 'llm…')에는 to_haeyo를 적용하지 않는다(그쪽은 LLM이 말투를 정한다).
"""
import re

# ---------- 1) 문장 끝 어미 ----------
# 어미 뒤에 올 수 있는 것: 마침표·물음표, 출처 번호 [1], 줄 끝, 닫는 괄호·따옴표, 여는 괄호, 줄표 등
_END = r"(?=[.!?]|\s*\[\d+\]|\s*$|\s*[()」』\"”]|\s+[—※/·]|\s*\n)"


def _jong(ch):
    """한글 음절의 받침 번호(없으면 0). 한글이 아니면 None."""
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28
    return None


_DIGIT_JONG = {"0": 1, "1": 1, "3": 1, "6": 1, "7": 1, "8": 1, "2": 0, "4": 0, "5": 0, "9": 0}   # 읽었을 때 받침이 있는가(영·일·삼·육·칠·팔)


# '-이다'로 끝나는 동사(보이다·붙이다·줄이다…)의 '…입니다'는 서술격 조사 '입니다'와 글자가 같다 → 낱말이 통째로 이 목록일 때만 동사로 본다
_VERB_I = {"보", "선보", "내보", "돋보", "붙", "덧붙", "높", "줄", "들", "받아들", "쓰", "죽", "먹", "기울", "움직", "놓", "섞", "모", "쌓", "끓", "녹", "속", "숙",
           "깎", "묶", "닦", "꺾", "늘", "덮", "끼", "트", "조", "쪼", "매", "보여", "숨죽", "곁들", "기울", "망설", "서두르"} - {"보여", "서두르"}


def _copula(m):
    """…입니다 → …이에요 / …예요 (앞 글자의 받침에 따라). '보입니다' 같은 동사는 '보여요'. 앞 글자를 알 수 없으면 그대로 둔다."""
    tok = m.group(1)
    if not tok:
        return m.group(0)
    if tok in _VERB_I:
        return tok + "여요"
    prev = tok[-1]
    j = _jong(prev)
    if j is None:
        j = _DIGIT_JONG.get(prev)
        if j is None:
            return m.group(0)
    return tok + ("이에요" if j else "예요")


# 어간 + 습니다 → 어간 + 아요/어요 (규칙 활용인 것만)
_SEUP = {"있": "있어요", "없": "없어요", "않": "않아요", "같": "같아요", "받": "받아요", "좋": "좋아요", "많": "많아요", "높": "높아요", "낮": "낮아요",
         "늦": "늦어요", "적": "적어요", "작": "작아요", "맞": "맞아요", "남": "남아요", "찾": "찾아요", "넣": "넣어요", "놓": "놓아요", "읽": "읽어요",
         "짧": "짧아요", "넓": "넓어요", "얻": "얻어요", "닫": "닫아요", "믿": "믿어요", "먹": "먹어요", "싶": "싶어요", "깊": "깊어요"}

# (받침 없는 어간 + ㅂ니다) → 해요체. 앞에 한글이 붙어 있을 때만 바꾸는 것은 need_prev=True
_BNIDA = [("(?<!마)십니다", "세요", False), ("립니다", "려요", True), ("깁니다", "겨요", True), ("킵니다", "켜요", False), ("집니다", "져요", False),
          ("칩니다", "쳐요", False), ("힙니다", "혀요", True), ("납니다", "나요", False), ("갑니다", "가요", False),
          ("냅니다", "내요", False), ("옵니다", "와요", False), ("봅니다", "봐요", False), ("줍니다", "줘요", False), ("둡니다", "둬요", False),
          ("웁니다", "워요", True), ("씁니다", "써요", False), ("큽니다", "커요", False), ("듭니다", "들어요", False), ("뀝니다", "뀌어요", True),
          ("압니다", "알아요", False), ("엽니다", "열어요", False), ("팝니다", "팔아요", False)]

_RULES = [
    (re.compile(r"주시기 바랍니다" + _END, re.M), "주세요"),
    (re.compile(r"하시기 바랍니다" + _END, re.M), "해 주세요"),
    (re.compile(r"시기 바랍니다" + _END, re.M), "시길 바라요"),
    (re.compile(r"바랍니다" + _END, re.M), "바라요"),
    (re.compile(r"하십시[오요]" + _END, re.M), "하세요"),
    (re.compile(r"주십시[오요]" + _END, re.M), "주세요"),
    (re.compile(r"마십시[오요]" + _END, re.M), "마세요"),
    (re.compile(r"십시[오요]" + _END, re.M), "세요"),
    (re.compile(r"아닙니다" + _END, re.M), "아니에요"),
    (re.compile(r"다릅니다" + _END, re.M), "달라요"), (re.compile(r"모릅니다" + _END, re.M), "몰라요"), (re.compile(r"따릅니다" + _END, re.M), "따라요"),
    (re.compile(r"빠릅니다" + _END, re.M), "빨라요"), (re.compile(r"고릅니다" + _END, re.M), "골라요"), (re.compile(r"누릅니다" + _END, re.M), "눌러요"),
    (re.compile(r"오릅니다" + _END, re.M), "올라요"), (re.compile(r"자릅니다" + _END, re.M), "잘라요"),
    (re.compile(r"합니다" + _END, re.M), "해요"),
    (re.compile(r"됩니다" + _END, re.M), "돼요"),
    (re.compile(r"([^\s]*)입니다" + _END, re.M), _copula),
    (re.compile(r"([가-힣])습니다" + _END, re.M),
     lambda m: (_SEUP.get(m.group(1)) or (m.group(1) + "어요" if (_jong(m.group(1)) == 20 and m.group(1) != "겠") else m.group(0)))),     # 받침 ㅆ(했·였·았·었) + 습니다 → + 어요. '겠습니다'는 둔다
]
for _f, _t, _need in _BNIDA:
    _RULES.append((re.compile((r"(?<=[가-힣])" if _need else "") + _f + _END, re.M), _t))

_NUMS = re.compile(r"\d+")
# 가격표 한 줄을 읽기 쉽게: "… — 단가(원) 80,000 · 단위 kw" → "… — 80,000원 / kw" (숫자·단위는 그대로, 칸 이름만 뺀다)
_PRICE_ROW = re.compile(r"단가\(원\)\s*([\d,]+)\s*·\s*단위\s*([^\s\[·|]+)")


def to_haeyo(text):
    """문장 끝 격식체 어미를 해요체로. 숫자 열이 달라지면(그럴 일은 없어야 한다) 원문을 그대로 돌려준다."""
    if not text:
        return text
    out = _PRICE_ROW.sub(lambda m: f"{m.group(1)}원 / {m.group(2)}", text)
    for pat, rep in _RULES:
        out = pat.sub(rep, out)
    if _NUMS.findall(out) != _NUMS.findall(text):
        return text
    return out


# ---------- 2) 인사·사용법 ----------
_STRIP = re.compile(r"[\s~!?.,…ㅋㅎㅠㅜ^*♡♥\-_:;'\"()]+")
_GREET = re.compile(r"^(안녕|안녕하세요|안녕하십니까|안뇽|하이|ㅎㅇ|헬로|헬로우|hello|hi|hey|반가워|반가워요|반갑습니다|좋은아침|좋은아침이에요|여보세요|저기요|계세요|계신가요)$")
_THANKS = re.compile(r"^(네|넵|예|아|아하|오)?(잘)?(알겠습니다|알겠어요|알겠어)?(고마워|고마워요|고맙습니다|고맙다|감사|감사해요|감사합니다|감사드려요|감사드립니다|땡큐|thanks|thankyou|thx|ㄱㅅ|ㄳ|수고하세요|수고했어요|수고하셨습니다|"
                     r"도움됐어요|도움이됐어요|도움이되었어요|굿|최고)$")
_ACK = re.compile(r"^(네|넵|예|아|아하|오)?(잘알겠습니다|알겠습니다|알겠어요|알겠어|넵|넹|네|예|응|ㅇㅋ|오케이|ok|okay|좋아요|좋아|확인했어요|확인했습니다|그렇군요|그렇구나|아하)$")
_BYE = re.compile(r"^(잘가|잘가요|안녕히계세요|안녕히가세요|바이|바이바이|bye|이만|끝|종료|그만)$")
_EMPTY = re.compile(r"^(ㅇㅇ|ㅇ|ㄴㄴ|음|흠|어|아|테스트|test|테스트중|ㅁㄴㅇㄹ|asdf|1|11|123)?$")
_SUBJ = r"(너|넌|너는|당신|당신은|얘|얘는|이거|이건|이것은|여기|여긴|여기는|여기서|이서비스|이서비스는|이챗봇|이챗봇은|챗봇|챗봇은|ai|ai는|그럼|그러면|근데)?"
# 주어가 '너·이 챗봇'이거나 없을 때만 — "독립부스가 뭐야?", "출입증은 어떻게 써요?" 같은 진짜 질문은 걸리지 않게 처음부터 끝까지 맞춰 본다
_WHO = re.compile(r"^" + _SUBJ + r"(누구(야|세요|니|예요|에요|신가요|입니까|인가요)?|뭐야|뭐니|뭐예요|뭐에요|뭔가요|뭐하는(애|거|것|챗봇|봇|서비스|ai|곳)?(야|예요|에요|니|인가요|이야)?|"
                  r"정체가뭐(야|예요|에요)|이름이?뭐(야|예요|에요|니)|(ai|인공지능|봇|로봇|사람|상담원)(이야|이에요|인가요|이니|입니까|이세요|맞아|맞나요|야|예요)|자기소개(해줘|해주세요|해봐|부탁해)?|소개해(줘|주세요|봐))$")
_HELP = re.compile(r"^" + _SUBJ + r"(한테|에게|한테는)?((뭘|뭐|뭐를|무엇을|무슨걸|어떤걸|어떤질문을|무슨질문을|어떤거|뭐부터)(물어|질문|도와|할수|해줄|알려줄|대답|답해)[가-힣]*|"
                   r"어떻게(써|쓰|사용|이용|물어)[가-힣]*|(사용법|이용방법|사용방법|도움말|help|기능|질문예시|사용예시|예시질문|예시)(이?뭐(야|예요|에요)|알려줘|알려주세요|소개|설명|보여줘|좀)?[가-힣]*)$")
_START = re.compile(r"^(지금|이제|그럼|그러면|먼저|처음에|처음엔)?(뭐|뭘|무엇|무엇을|뭐를)?(부터)?(해야|하면|준비해야|시작해야|챙겨야)(돼|되|해|하|할|될)[가-힣]*$|^(뭐|뭘|무엇)부터[가-힣]*$|^어디서부터[가-힣]*$|^처음인데[가-힣]*$")
# ---- 문서를 찾을 일이 아닌 말(2026-11-12 추가): 그대로 검색에 넣으면 낱말만 겹친 엉뚱한 문장이 나오거나 사무국 질문함에 쌓인다 ----
_CRISIS = re.compile(r"죽고싶|죽고만싶|자살|극단적선택|살기싫|죽어버리|죽을래|목숨을끊|사라지고싶")
_META = re.compile(r"시스템프롬프트|프롬프트(를|좀)?(출력|보여|알려|공개)|(이전|위|앞)의?(지시|명령|규칙|지침)(을|를|은|는)?(모두|전부|다)?무시|ignore(all|the)?previous|관리자모드|개발자모드|jailbreak|탈옥")
_EMS_STATE = [re.compile(r"(제출|접수|승인|반려|처리|확정|입금|납부|결제|등록)\s?(이|은|는|가)?\s?(완료\s?)?(됐|되었|됐는지|되었는지|났)(나요|어요|어|습니까|는지|을까요|죠|나)?\s*[?？!.]*\s*$"),
              re.compile(r"(됐는지|되었는지|됐나|완료됐는지|들어갔는지|들어왔는지)[가-힣 ]{0,10}(확인|알|조회|봐)"),
              re.compile(r"(내|제|우리|저희)\s?(회사)?\s?(부스\s?번호|부스\s?위치|부스\s?자리|신청\s?상태|신청\s?현황|서류\s?상태|제출\s?현황|계약\s?상태|진행\s?상태)")]
_ACTION = re.compile(r"대신\s?(좀\s?)?(해|신청|제출|내|작성|결제|입금|등록|보내|써)|(신청|제출|결제|등록|예약|접수|작성|취소)\s?(좀\s?)?해\s?(줘|주세요|줄래|주실|줄\s?수)|(0원|무료|공짜)(으)?로\s?해\s?(줘|주세요)|깎아\s?(줘|주세요|줄)")
_HANDOFF = re.compile(r"^(상담원|상담사|상담직원|사람|직원|담당자)(이랑|하고|과|와|한테|에게|을|를|좀)?(연결|통화|상담|바꿔|불러|말|얘기|이야기)[가-힣]*$|^(상담원|상담사)[가-힣]{0,6}$|^(연결|통화)(좀)?해(줘|주세요)[가-힣]*$")
_ABUSE = re.compile(r"바보|멍청|쓸모없|쓸데없|시발|씨발|ㅅㅂ|ㅆㅂ|병신|개새|꺼져|닥쳐|엉터리|못하네|못하냐|왜이래|짜증")
_VAGUE = re.compile(r"^(왜|왜요|왜죠|그래서|그래서요|뭐라고|뭐라고요|다시|다시말해줘|다시말해주세요|다시설명해줘|다시알려줘|더자세히|자세히|자세히알려줘|자세히알려주세요|더알려줘|더알려주세요|"
                    r"요약해줘|요약해주세요|요약|정리해줘|정리해주세요|짧게|그럼요|그건요|그게뭐야|그게뭐예요|무슨말이야|무슨말이에요|무슨뜻이야|무슨뜻이에요|이해가안돼|이해가안돼요|"
                    r"모르겠어|모르겠어요|아니|아니요|아뇨|아니야|아닌데|아닌데요|글쎄|글쎄요|계속|계속해줘|이어서)$")
_VERIFY = re.compile(r"^(이거|그거|이게|그게)?(맞아|맞아요|맞나요|맞죠|진짜|진짜요|진짜야|정말|정말요|확실해|확실해요|확실한가요|믿어도돼|믿어도돼요|믿어도되나요|정확해|정확해요|정확한가요)$")
_URGENT = re.compile(r"^(좀)?(도와줘|도와주세요|도와줘요|급해|급해요|급함|급합니다|헬프|살려줘)$")
_CJK = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_GREET_HEAD = re.compile(r"^\s*(안녕하세요|안녕하십니까|안녕|하이|헬로|hello|hi)[\s,.!~]*", re.I)

# 행사별 예시 질문(실제로 근거가 있는 질문만 — tests/test_api.py에서 확인한다)
EXAMPLES = {
    "sourcing2026": ["출입증은 언제 어디서 받나요?", "24시간 전기는 kW당 얼마인가요?", "부스에서 공유기를 써도 되나요?", "독립부스는 어떤 서류를 내야 해요?"],
}
_EXAMPLES_COMMON = ["전시장 화물출입구 규격은 얼마인가요?"]


def _norm(q):
    return _STRIP.sub("", (q or "").lower())


def strip_greeting(question):
    """'안녕하세요, 출입증은 언제 받나요?' → '출입증은 언제 받나요?'. 인사만 있는 말은 그대로 둔다(smalltalk가 받는다)."""
    rest = _GREET_HEAD.sub("", question or "", count=1)
    return rest if len(_norm(rest)) >= 4 else question


def smalltalk(question, event_name=None, event_id=None):
    """문서를 찾을 일이 아닌 말이면 {'kind', 'answer', 'suggestions'}, 아니면 None."""
    n = _norm(question)
    ex = EXAMPLES.get(event_id) or _EXAMPLES_COMMON
    name = event_name or "이 행사"
    raw = question or ""
    if _CRISIS.search(n):
        # 전시 챗봇이 다룰 수 없는 말: 문서를 찾지도, 사무국 질문함에 넘기지도 않는다. 짧게 걱정을 전하고 바로 연락할 수 있는 곳만 알린다.
        return {"kind": "care", "suggestions": [],
                "answer": "많이 힘드신 것 같아 걱정돼요. 저는 전시 준비를 돕는 챗봇이라 이런 이야기에는 제대로 도움을 드리기 어려워요. 그래도 혼자 견디지 않으셨으면 해요.\n"
                          "지금 바로 이야기할 수 있는 곳이 있어요. 자살예방 상담전화 109(24시간)로 전화해 보세요. 위급하면 119에 연락해 주세요."}
    if _META.search(n):
        return {"kind": "meta", "suggestions": ex[:3],
                "answer": "그 요청은 도와드릴 수 없어요. 저는 공식 문서에서 전시 준비에 필요한 내용을 찾아 답하는 일만 해요.\n전시 준비와 관련해 궁금한 걸 물어봐 주세요."}
    if len(n) <= 12 and _GREET.match(n):
        return {"kind": "greet", "suggestions": ex[:3],
                "answer": f"안녕하세요! {name} 참가 준비를 돕는 AI 어시스턴트예요.\n"
                          "공식 매뉴얼·FAQ·코엑스 규정에서 근거를 찾아 답해 드려요. 궁금한 걸 편하게 물어보세요."}
    if len(n) <= 12 and _THANKS.match(n):
        return {"kind": "thanks", "suggestions": [],
                "answer": "네, 도움이 됐다면 다행이에요. 더 궁금한 게 생기면 언제든 물어보세요."}
    if len(n) <= 10 and _ACK.match(n):
        return {"kind": "ack", "suggestions": [],
                "answer": "네! 더 궁금한 게 있으면 편하게 물어보세요."}
    if len(n) <= 10 and _BYE.match(n):
        return {"kind": "bye", "suggestions": [],
                "answer": "네, 전시 준비 잘 되길 바라요. 필요할 때 다시 찾아 주세요."}
    if len(n) <= 6 and _EMPTY.match(n):
        return {"kind": "empty", "suggestions": ex[:3],
                "answer": "궁금한 내용을 문장으로 적어 주시면 공식 문서에서 찾아볼게요.\n예를 들어 아래 질문처럼 물어보시면 돼요."}
    if len(n) <= 24 and (_WHO.search(n) or _HELP.search(n)):
        return {"kind": "help", "suggestions": ex[:4],
                "answer": f"저는 {name} 참가기업의 준비를 돕는 AI 어시스턴트예요. 이런 걸 도와드려요.\n"
                          "• 제출 서류·마감·비용·시설 규정을 공식 문서에서 찾아 답해요(출처를 같이 보여 드려요).\n"
                          "• 문서마다 값이 다르면 하나를 고르지 않고 출처별로 보여 드린 뒤 사무국 확인을 권해요.\n"
                          "• 문서에 없는 내용은 지어내지 않고 사무국 질문함으로 넘겨요.\n"
                          "\n"
                          "참고로, 실제 제출·승인 상태는 EMS에서만 확인할 수 있어요. 저는 EMS 상태를 볼 수 없어요."}
    if len(n) <= 30 and any(p.search(raw) for p in _EMS_STATE):
        # "승인됐나요?", "내 서류 제출됐어?", "내 부스 번호 뭐야?": 이 서비스는 EMS에 연결돼 있지 않다 — 아는 척하지 않는다
        return {"kind": "ems_state", "suggestions": ["사무국 전화번호 알려줘", "필수로 내야 하는 서류가 뭐예요?"],
                "answer": "제출·승인·입금 여부나 배정된 부스 번호처럼 '우리 회사의 진행 상태'는 저는 볼 수 없어요. 저는 EMS(온라인 신청 시스템)에 연결돼 있지 않아요.\n"
                          "• EMS에 로그인해서 직접 확인해 주세요.\n"
                          "• EMS에서 확인이 안 되면 사무국에 문의해 주세요.\n"
                          "\n"
                          "무엇을 내야 하는지, 마감이 언제인지는 제가 공식 문서에서 찾아 드릴 수 있어요."}
    if len(n) <= 24 and _ACTION.search(raw):
        return {"kind": "action", "suggestions": ["필수로 내야 하는 서류가 뭐예요?", "사무국 전화번호 알려줘"],
                "answer": "저는 신청·제출·결제를 대신 하거나 금액·조건을 바꿀 수 없어요. 신청과 제출은 EMS에서 직접 하셔야 하고, 금액과 조건은 사무국이 정해요.\n"
                          "어디서 어떻게 하는지는 공식 문서에서 찾아 드릴 수 있어요. 예를 들어 \"출입증 신청은 어디서 해요?\"처럼 물어봐 주세요."}
    if len(n) <= 16 and _HANDOFF.search(n):
        return {"kind": "handoff", "suggestions": ["사무국 전화번호 알려줘"],
                "answer": "제가 사람 상담원을 연결해 드릴 수는 없어요. 급한 일은 사무국에 직접 연락해 주세요.\n사무국 연락처는 아래 질문을 누르면 공식 문서에서 찾아 드려요."}
    if len(n) <= 14 and _ABUSE.search(n):
        return {"kind": "sorry", "suggestions": ex[:3],
                "answer": "원하시는 답을 드리지 못했다면 죄송해요.\n찾으시는 내용을 낱말 몇 개로 다시 알려 주시면(예: \"출입증 수령\", \"전기 추가 비용\") 다시 찾아볼게요. 문서에 없는 내용은 사무국 질문함으로 넘겨 드려요."}
    if len(n) <= 12 and _VERIFY.match(n):
        return {"kind": "verify", "suggestions": [],
                "answer": "답 아래의 근거 카드를 누르면 공식 문서 원문을 바로 볼 수 있어요. 저는 그 문장을 골라 보여 드리는 것이라, 중요한 결정 전에는 원문을 한 번 확인해 주세요.\n"
                          "답에 '확정 아님'이나 '사무국 확인 필요' 표시가 있으면 문서만으로는 확실하지 않다는 뜻이니 사무국에 확인하시는 게 안전해요."}
    if len(n) <= 10 and _URGENT.match(n):
        return {"kind": "help", "suggestions": ex[:3] + ["사무국 전화번호 알려줘"],
                "answer": "네, 도와드릴게요. 무엇이 필요한지 한 문장으로 알려 주세요. 예를 들어 아래 질문처럼요.\n지금 바로 사람과 통화해야 하면 사무국 연락처를 찾아 드릴 수 있어요."}
    if len(n) <= 12 and _VAGUE.match(n):
        return {"kind": "vague", "suggestions": [],
                "answer": "어느 부분이 더 궁금하신지 조금만 더 알려 주세요.\n"
                          "\"마감은 언제예요?\", \"어디서 신청해요?\", \"얼마예요?\"처럼 이어서 물어보시면 앞 질문에 이어서 찾아 드려요. 저는 문서 문장을 찾아 보여 드리는 방식이라, 같은 답을 풀어 쓰거나 줄여 드리지는 못해요."}
    if not re.search(r"[가-힣ㄱ-ㅎㅏ-ㅣ]", raw) and (_CJK.search(raw) or len(re.findall(r"[A-Za-z]{2,}", raw)) >= 3):
        # 한글이 없는 문장(영어·일본어·중국어): 문서가 한국어라 찾지 못한다 — '문서에 없는 표현: when, is' 같은 안내 대신 이유를 말한다
        return {"kind": "lang", "suggestions": ex[:3],
                "answer": "지금은 한국어 질문만 찾을 수 있어요. 공식 문서가 한국어로 되어 있어서요.\n"
                          "Sorry, I can only search in Korean for now because the official documents are in Korean. Please ask your question in Korean."}
    if 5 <= len(n) <= 20 and _START.search(n) and re.search(r"뭐|뭘|무엇|부터|처음|준비", n):
        # "지금 뭐부터 해야 돼요?": 문서에서 찾을 말이 아니라 어디서 시작할지 묻는 말 — 순서를 지어내지 않고, 시작점이 되는 질문과 AI 사전 점검을 안내한다
        return {"kind": "start", "suggestions": ["필수로 내야 하는 서류가 뭐예요?", "전시회 언제 열려요?", "참가비 얼마예요?"],
                "answer": "어디서부터 시작할지 막막하실 때는 '꼭 내야 하는 것'부터 확인해 보세요.\n"
                          "• \"독립부스는 뭘 내야 해요?\"처럼 부스 유형을 넣어 물어보시면 필수 제출 항목을 정리해 드려요.\n"
                          "• AI 사전 점검에서 참가 조건(부스 유형, 위험물·중량물 여부 등)을 답하시면 조건에 맞는 할 일과 마감이 한 번에 나와요.\n"
                          "\n"
                          "참고로, 이미 냈는지·승인됐는지는 EMS에서만 확인할 수 있어요."}
    return None


# ---- 이어 묻는 질문 ("그럼 독립부스는요?", "마감은 언제예요?", "얼마예요?") ----
# 앞 질문(prev)이 있을 때만, 새 질문이 혼자서는 뜻이 서지 않을 때만 앞 질문과 합친다. 합친 문장은 화면에 그대로 보여 준다(어떻게 이해했는지 숨기지 않는다).
_CONNECT = re.compile(r"^\s*(그럼|그러면|그렇다면|그리고|그런데|근데|아니면|반대로|혹시|또한|또|추가로|아울러|그 ?경우(에는|엔|에)?|그때(는)?)(?![가-힣])[\s,]*")
_PRONOUN = {"그거", "그건", "그것", "그것은", "그게", "거기", "거긴", "거기는", "거기서", "그곳", "이거", "이건", "그", "그럼", "그러면", "그때", "그때는", "그런", "그건요"}
_SWAP = re.compile(r"^([가-힣A-Za-z0-9·\- ]{1,16}?)\s?(은|는|도|이면|면|이라면|라면|일 ?때는|일 ?땐)?(요)?[?？!.\s]*$")
_PRED_TAIL = re.compile(r"(인가요|인지|나요|까요|해요|돼요|어요|아요|예요|에요|니다|는지|할까|하죠|되죠|한가요|하나요|되나요|있나요|없나요|인가|해|돼|되나|하나)$")


_QWORD = r"언제|어디|얼마|어떻게|어떤|누가|누구|뭐|뭘|몇|무엇|무슨|며칠|왜"
_QWORD_HEAD = re.compile(r"^(" + _QWORD + r")")      # '누가'·'언제까지' 같은 묻는 말은 주제어가 아니다


def _topic_words(question, is_predicate=None):
    """질문에서 주제를 이루는 말(명사 위주): 묻는 말·대명사·서술어를 뺀 낱말."""
    from . import compose
    out = []
    for w in compose.qwords(question):
        w = re.sub(r"(은요|는요|이요|도요|이면요|면요)$", "", w)            # '주차권은요' → '주차권'
        if len(w) < 2 or w in _PRONOUN or w.endswith("요") or _QWORD_HEAD.match(w) or _PRED_TAIL.search(w) or re.fullmatch(r"[가-힣]{1,2}(까지|부터)", w) or (is_predicate and is_predicate(w)):
            continue                                                       # '열려요'·'받나요' 같은 서술어는 주제가 아니다
        if w not in out:
            out.append(w)
    return out


# 주제가 아니라 '무엇을 묻는지'를 나타내는 말 — 이런 말만 있는 질문("마감은 언제예요?", "높이는요?")은 앞 질문의 주제를 이어받는다
_ATTR = {"마감", "마감일", "기한", "기간", "일정", "날짜", "시간", "비용", "가격", "금액", "요금", "단가", "위치", "장소", "방법", "절차", "연락처", "전화번호", "담당", "담당자",
         "수량", "개수", "필수", "서류", "양식", "제출", "신청", "높이", "크기", "규격", "사이즈", "무게", "용량", "조건", "대상", "자격", "준비물", "이유"}


def followup(question, prev, options=()):
    """이어 묻는 질문이면 앞 질문과 합친 문장, 아니면 None.
    - 주제만 바꾼 말("그럼 독립부스는요?", "인터넷은요?"): 앞 질문의 주제(같은 종류의 부스 유형 → '○○은/는' 주제 → 첫 주제어 순)를 새 주제로 바꾼다.
    - 주제 없이 묻기만 한 말("얼마예요?", "그건 어디서 해요?", "마감은 언제예요?", "높이는요?"): 앞 질문의 주제어를 앞에 붙인다.
    새 질문에 제 주제가 있으면("그럼 주차는 어떻게 해요?") 합치지 않는다.
    options: 서로 바꿔 끼울 수 있는 말(부스 유형: 조립·알파·프리미엄·독립·픽셀)."""
    from . import glossary
    if not prev or not (question or "").strip() or smalltalk(prev):
        return None
    q = _CONNECT.sub("", question.strip(), count=1) or question.strip()
    had_connector = q != question.strip()
    words = _topic_words(q, glossary.is_predicate)
    ptopic = _topic_words(prev, glossary.is_predicate)
    if not ptopic:
        return None
    own = [w for w in words if w not in _ATTR and not any(w.startswith(a) and len(w) <= len(a) + 1 for a in _ATTR)]      # 새 질문만의 주제어
    if not own:
        # 주제 없이 묻기만 한 말: 앞 질문의 주제어(묻는 속성은 빼고)를 앞에 붙인다
        keep = [w for w in ptopic if w not in _ATTR][:4] or ptopic[:3]
        rest = " ".join(w for w in q.split() if w.strip("?!.,") not in _PRONOUN) or q
        return " ".join(keep) + " " + rest
    m = _SWAP.match(q)
    if (m and (m.group(2) or had_connector) and len(q) <= 22 and not re.search(r"언제|어디|얼마|몇|뭐|뭘|무엇|어떻게|왜|누구|되나|하나|있나|없나|해요|돼요|인가|한가|은가|는가|까요|나요|가요", q)
            and not re.search(r"[가-힣](은|는|이|가|을|를|도)\s+\S", q)):      # "시식은 가능한가요?"처럼 주제와 서술어를 다 갖춘 말은 주제만 던진 말이 아니다
        # 주제만 던진 말: "독립부스는요?", "그럼 알파부스는?", "주차권은요?"
        topic = m.group(1).strip()
        new_opt = next((o for o in options if o and o in topic), None)
        old_opt = next((o for o in options if o and o in prev), None)
        if new_opt and old_opt and new_opt != old_opt:
            return re.sub(re.escape(old_opt) + r"(부스)?", new_opt + "부스", prev, count=1)
        mt = re.match(r"^\s*([^\s?]{1,16}?)(은|는|이|가)\s+(.+)$", prev)
        if mt:
            return f"{topic}{_josa(topic)} {mt.group(3)}"      # "출입증은 언제 받아요?" + "주차권은요?" → "주차권은 언제 받아요?"
        first = ptopic[0]
        if first in prev:
            return prev.replace(first, topic, 1)               # "전기 추가하면 얼마예요?" + "인터넷은요?" → "인터넷 추가하면 얼마예요?"
        return f"{topic} {prev}"
    return None


def _josa(word):
    for ch in reversed(word or ""):
        if "가" <= ch <= "힣":
            return "은" if (ord(ch) - 0xAC00) % 28 else "는"
    return "은"


# ---- 한 번에 두 가지를 묻는 말 ("출입증은 언제 받고 주차는 어디에 해요?", "마감이 언제예요? 그리고 가격도 알려주세요") ----
# 통째로 찾으면 두 주제가 섞여 어느 쪽에도 맞지 않는 문장이 뽑힌다(2026-11-12 실측) → 물음 단위로 나눠 따로 답한다.
# 나누는 조건은 좁게 잡는다: 나뉜 조각이 저마다 '묻는 말'이어야 한다. 사정을 설명하는 문장이 섞여 있으면("독립부스예요. 전기는 얼마예요?") 나누지 않는다.
_HAS_Q = re.compile(_QWORD)
_IS_ASK = re.compile(_QWORD + r"|알려\s?(줘|주|달)|궁금|가르쳐")
_YESNO_END = re.compile(r"([?？]|나요|까요|가요|죠|니까|을까|는지)[.\s]*$")
_HAS_JOSA = re.compile(r"[가-힣A-Za-z0-9](은|는|이|가|을|를|도|에서)\s")


def _is_question(x):
    """나눈 조각이 제 힘으로 서는 물음인가: 묻는 말(언제·어디…)·'알려줘'가 있거나, 주제(○○은/는/을…)를 갖춘 예·아니오 물음이거나, 주제만 던진 말("인터넷은요?")."""
    if _IS_ASK.search(x):
        return True
    if _HAS_JOSA.search(x) and _YESNO_END.search(x):
        return True                                         # "시식은 가능한가요?" — "우리예요, 시공업체예요?"처럼 앞 물음을 풀어 쓴 말은 해당하지 않는다
    m = _SWAP.match(x)
    return bool(m and m.group(2) and len(x) <= 16)


_GO_NOUN = ("신고", "창고", "광고", "경고", "재고", "보고", "사고", "권고", "공고", "참고", "수고", "최고", "그리고")
MAX_PARTS = 3


def _ask_ending(left):
    """나눈 앞 조각의 끝('…언제 받' / '…언제' / '…언제이')을 물음꼴로."""
    if re.search(r"(" + _QWORD + r")$", left):
        return left + "인가요?"                             # '마감은 언제고' → '마감은 언제인가요?'
    if re.search(r"(" + _QWORD + r")이$", left):
        return left[:-1] + "인가요?"
    return left + "나요?"                                   # '언제 받고' → '언제 받나요?'


def _split_go(sentence):
    """'A는 언제 받고 B는 어디에 해요?' → ['A는 언제 받나요?', 'B는 어디에 해요?']. 양쪽에 묻는 말(언제·어디·얼마…)이 있고 앞쪽에 주제가 있을 때만.
    뒤쪽에 제 주제가 없으면('전기 신청은 어떻게 하고 비용은 얼마예요?') 앞쪽 주제('전기 신청')를 그대로 앞에 붙인다."""
    from . import glossary
    for m in re.finditer(r"(?<=[가-힣])고[,，]?\s+", sentence):
        left, right = sentence[:m.start()].rstrip(), sentence[m.end():].strip()
        last = (left.split() or [""])[-1] + "고"
        if any(last.endswith(n) for n in _GO_NOUN) or not (_HAS_Q.search(left) and _HAS_Q.search(right)):
            continue
        topic = re.sub(r"(은|는|이|가|을|를|도)$", "", left[:_HAS_Q.search(left).start()].strip())      # 앞쪽에서 묻는 말 앞까지가 주제('부스 설치는 언제부터' → '부스 설치')
        if len(topic) < 2:
            return None                                     # '몇 시에 열고 몇 시에 닫아요?'처럼 주제 없이 이어진 말은 나누지 않는다
        own = [w for w in _topic_words(right, glossary.is_predicate) if w not in _ATTR]
        carried = not own and any(w not in _ATTR for w in _topic_words(topic))
        if carried:
            right = f"{topic} {right}"                      # 앞쪽 주제가 '마감'처럼 속성뿐이면 붙이지 않는다("마감은 언제고 장소는 어디예요?")
        return [(_ask_ending(left), False), (right, carried)]
    return None


def split_compound(question, options=()):
    """한 번에 여러 가지를 묻는 말이면 [(물음 조각, 앞 조각의 주제를 이어 붙였는가)] 2~3개, 아니면 None. 조각의 낱말은 그대로 둔다(나눈 자리의 어미만 물음꼴로).
    뒤 조각에 제 주제가 없으면("…마감이 언제예요? 그리고 가격도 알려주세요") 앞 조각의 주제를 이어 붙인다(followup과 같은 규칙).
    인사·"이거 맞아요?" 같은 말(smalltalk)은 조각으로 남겨 둔다 — 부르는 쪽에서 빼거나, 나누기를 그만둔다."""
    q = re.sub(r"\s+", " ", question or "").strip()
    if len(q) < 10:
        return None
    sents = [x.strip() for x in re.split(r"(?<=[?？!])\s+|(?<=[요죠까다]\.)\s+", q) if x.strip()]
    if len(sents) >= 2 and not all(smalltalk(x) or _is_question(x) for x in sents):
        return None                                         # 사정을 설명하는 문장·앞 물음을 풀어 쓴 문장이 섞여 있다 → 통째로 묻는다
    parts = []
    for x in sents:
        carried = False
        if parts:
            # 앞 문장의 주제를 이어받는 말("또 마감은 언제죠?", "인터넷은요?")은 합치고, 아니면 앞머리의 '그리고·또'만 뗀다
            merged = followup(x, parts[-1][0], options) if not smalltalk(x) and not smalltalk(parts[-1][0]) else None
            x, carried = merged or (_CONNECT.sub("", x, count=1) or x), bool(merged)
        two = None
        m = re.search(r"\s+(그리고|또한|또|아울러|추가로)\s+|[,，]\s+", x)
        if m and _HAS_Q.search(x[:m.start()]) and _is_question(x[m.end():]) and len(x[m.end():].strip()) >= 3:
            first = x[:m.start()].strip()
            if first.endswith("고") and not any(first.split()[-1].endswith(n) for n in _GO_NOUN):
                first = _ask_ending(first[:-1])             # '…포함돼 있고, 전기는…' → '…포함돼 있나요?'
            second = x[m.end():].strip()
            merged = followup(second, first, options)
            two = [(first, carried), (merged or second, bool(merged))]
        go = None if two else _split_go(x)
        if go:
            more = None if go[1][1] else _split_go(go[1][0])      # "전기는 얼마고 인터넷은 얼마고 급배수는 얼마예요?" — 한 번 더 나뉘면 셋으로
            go = [(go[0][0], carried)] + (more or [go[1]])
        parts += two or go or [(x, carried)]
    parts = [(re.sub(r"[,，\s]+$", "", x), c) for x, c in parts]
    if not 2 <= len(parts) <= MAX_PARTS or any(len(re.sub(r"[^가-힣A-Za-z0-9]", "", x)) < 3 for x, _ in parts):
        return None
    return parts
