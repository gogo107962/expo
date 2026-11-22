"""LLM 답변 작성기 — 검색된 근거 안에서만 답을 쓰게 하고, 쓴 답을 다시 검사한다.

역할 분담(중요):
  - 무엇이 근거인지(검색), 답을 보류할지(근거 부족), 문서끼리 값이 다른지(충돌), 무엇이 필수인지(규칙)는 코드가 정한다.
  - LLM은 그 근거를 읽고 '질문에 맞는 말로 정리'만 한다. 근거에 없는 숫자·날짜·전화번호가 답에 나오면 그 답을 버리고 추출형 답으로 돌아간다.

켜는 법: 환경변수 ANTHROPIC_API_KEY (없으면 전부 꺼져 있고 추출형 답변만 쓴다).
  LLM_MODEL        기본 claude-sonnet-5-5
  LLM_DAILY_LIMIT  하루 호출 상한(기본 300) — 공개 배포본에서 크레딧이 한꺼번에 나가지 않게
  LLM_TIMEOUT      초(기본 40)
  LLM_EFFORT       생각 수준(기본 low)
  ANTHROPIC_WORKSPACE_ID  워크스페이스에 묶이지 않은 키일 때만 필요(anthropic-workspace-id 헤더로 보냄)
키가 거절(401·403)되거나 워크스페이스 ID가 빠져 있으면(400) 10분 동안 부르지 않고 추출형으로만 답한다. /api/health의 llm_status.key_shape로 키 모양(예·아니오)만 볼 수 있다.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
NO_ANSWER = "근거부족"

_lock = threading.Lock()
_usage = {"day": None, "calls": 0, "input_tokens": 0, "output_tokens": 0, "rejected": 0, "errors": 0, "last_error": None}
_cache = {}

SYSTEM = """너는 전시회 참가기업의 준비 업무를 돕는 'EXPO FLOW AI'의 답변 작성기다. 사용자는 전시 참가 실무자다.
아래 [근거]에 있는 내용만으로 질문에 답한다. 너의 일은 근거를 읽고 질문에 맞게 정리하는 것이지, 새로운 사실을 보태는 것이 아니다.

반드시 지킬 것
1. 첫 문장에서 질문에 대한 결론을 바로 말한다. 인사말, "근거에 따르면"·"근거에서 확인되는" 같은 서두, 질문 되풀이는 쓰지 않는다. '근거'라는 말 대신 '공식 문서'라고 쓴다.
2. 근거에 없는 내용은 쓰지 않는다. 특히 숫자·날짜·시간·금액·전화번호·규격은 근거에 적힌 그대로 옮긴다. 계산하거나 환산하거나 추정하지 않는다.
3. 사실을 말하는 문장 끝에는 그 내용이 나온 근거 번호를 [1]처럼 붙인다. 여러 근거면 [1][2]. 번호 없는 사실 문장은 쓰지 않는다.
4. 근거가 질문에 답하지 못하면(주제는 비슷하지만 묻는 내용이 없으면) 다른 말 없이 정확히 "근거부족" 한 단어만 출력한다. 근거가 질문의 일부만 답하면 답할 수 있는 부분만 답하고, 나머지는 "공식 문서에서 확인하지 못했어요"라고 쓴다.
5. [문서마다 다른 값]에 나온 항목은 어느 값이 맞다고 고르지 않는다. 최신일 것 같다는 이유로도 고르지 않는다.
6. 업체·제품을 추천하거나 순위를 매기지 않는다. 사용자가 서류를 이미 냈는지, 승인됐는지는 알 수 없으므로 그런 말은 하지 않는다.
7. 근거에 "(참고)", "추론", "보임"처럼 수집한 사람이 붙인 해설이 섞여 있으면 공식 내용으로 옮기지 않는다.
8. 근거의 표가 깨져 있거나 칸 대응이 불분명하면 짐작으로 맞추지 말고, 확실히 읽히는 값만 쓴다.
9. 사용자의 사정이나 문서의 뜻을 짐작해서 말하지 않는다. "~일 가능성이 높아요", "~일 것 같아요", "~(으)로 보여요", "아마" 같은 추측 표현은 쓰지 않는다. 사용자가 어느 경우에 해당하는지 근거만으로 알 수 없으면 경우를 나눠 각각 적고, 어느 경우인지는 사용자가 확인하게 한다.

쓰는 방식
- 해요체로 쓴다(~해요, ~예요, ~돼요, ~하세요). "~습니다/~입니다"로 끝내지 않는다. 2~5문장이 기본이다. 항목이 셋 이상이면 "• "로 시작하는 목록을 쓴다(각 항목 한 줄).
- 누가(참가기업·시공업체·주최사), 언제까지, 어디에(EMS·사무국·홀매니저실 등) 해야 하는지가 근거에 있으면 빠뜨리지 않는다.
- 둘 이상을 비교해 달라는 질문에는 첫 문장에 가장 큰 차이를 말하고, 이어서 대상마다 "• 대상 이름: 내용" 줄을 같은 순서(제공 내역 → 시공 → 비용·규격 → 신청 조건)로 나란히 쓴다. 한쪽만 근거에 있으면 없는 쪽은 "근거에서 확인하지 못했어요"라고 쓴다.
- 마크다운 제목(#), 굵게(**), 표는 쓰지 않는다. 근거 문서 이름을 길게 인용하지 않는다(번호로 충분하다).
"""


AUTH_RETRY_SECONDS = 600      # 키가 거절(401·403)되면 이 시간 동안은 부르지 않는다 — 질문마다 실패 호출로 답이 늦어지지 않게


def _key():
    """환경변수의 키에서 붙여 넣을 때 딸려 온 앞뒤 공백·줄바꿈·따옴표를 뗀다(값 자체는 바꾸지 않는다)."""
    k = os.environ.get("ANTHROPIC_API_KEY") or ""
    return k.strip().strip("\"'").strip()


def _workspace():
    """워크스페이스에 묶이지 않은 키는 요청마다 워크스페이스 ID(anthropic-workspace-id 헤더)를 보내야 한다(Claude Platform 문서 'Authentication').
    ANTHROPIC_WORKSPACE_ID 환경변수에 넣으면 보낸다. 워크스페이스에 묶인 키면 필요 없다."""
    return (os.environ.get("ANTHROPIC_WORKSPACE_ID") or "").strip().strip("\"'").strip()


def enabled():
    return bool(_key())


def key_shape():
    """키가 거절될 때 원인을 가리기 위한 '모양' 점검. 키 값·길이는 내보내지 않는다(예·아니오만)."""
    raw = os.environ.get("ANTHROPIC_API_KEY") or ""
    k = _key()
    if not k:
        return None
    return {"starts_with_sk_ant": k.startswith("sk-ant-"), "length_looks_complete": len(k) >= 80,
            "had_outer_space_or_quotes": raw != k, "has_space_inside": bool(re.search(r"\s", k)), "ascii_only": k.isascii(),
            "workspace_id_set": bool(_workspace())}


def auth_blocked():
    with _lock:
        return time.time() < (_usage.get("auth_blocked_until") or 0)


def label():
    """health·화면 표시용 한 줄."""
    if not enabled():
        return "off (추출형 답변)"
    if auth_blocked():
        return f"키 설정 문제 — 추출형 답변으로 동작 중 ({model()})"
    return f"on ({model()})"


def feature_on(name):
    """AI 기능별 스위치(롤백용) — 환경변수 AI_<이름>=off 이면 그 기능만 끈다(기본 켜짐). 코드를 되돌리지 않고 Render 대시보드에서 바로 끌 수 있다.
    이름: PRECHECK(제출 전 점검 AI 검토) · MAIL(메일 초안 AI). 끄면 화면은 AI 이전과 같은 모습으로 돌아간다. docs/ROLLBACK.md"""
    v = (os.environ.get("AI_" + name.upper()) or "on").strip().lower()
    return v not in ("off", "0", "false", "no")


def model():
    return os.environ.get("LLM_MODEL", DEFAULT_MODEL)


def _today():
    return time.strftime("%Y-%m-%d")


def status():
    """관리자·health 표시용. 키 값은 절대 내보내지 않는다."""
    with _lock:
        if _usage["day"] != _today():
            _usage.update(day=_today(), calls=0, input_tokens=0, output_tokens=0, rejected=0, errors=0)
        blocked = time.time() < (_usage.get("auth_blocked_until") or 0)
        return {"on": enabled() and not blocked, "model": model() if enabled() else None, "calls_today": _usage["calls"], "daily_limit": daily_limit(),
                "input_tokens_today": _usage["input_tokens"], "output_tokens_today": _usage["output_tokens"],
                "rejected_today": _usage["rejected"], "guess_sentences_dropped": _usage.get("guess_dropped", 0), "errors_today": _usage["errors"], "last_error": _usage["last_error"],
                "key_rejected": blocked, "key_shape": key_shape()}


def daily_limit():
    try:
        return int(os.environ.get("LLM_DAILY_LIMIT", "300"))
    except ValueError:
        return 300


def note_rejected():
    with _lock:
        _usage["rejected"] += 1


def build_user(question, event_name, sources, confirmed=None, conflicts=None, conditions=None, supplement=False):
    """sources = [(번호, 라벨, 본문)], confirmed = 코드가 이미 만든 확정 답(규칙 판정·사실값·출처별 값), conflicts = [{'topic', 'values': [(값, 출처)…]}]"""
    parts = [f"[행사] {event_name}"]
    if conditions:
        parts.append("[사용자가 입력한 참가 조건] " + ", ".join(f"{c['label']}={c['value']}" for c in conditions))
    if conflicts:
        lines = []
        for c in conflicts:
            lines.append(f"- {c['topic']}: " + " / ".join(f"{v}({src})" for v, src in c["values"]))
        parts.append("[문서마다 다른 값] 아래 항목은 공식 문서끼리 값이 다르다. 어느 값이 맞는지 고르지 마라. 질문이 이 항목을 묻는다면 아래 값들을 "
                     "하나도 빼지 말고 출처와 함께 모두 적은 뒤 '문서마다 달라 사무국 확인이 필요하다'고 써라(값을 하나만 적으면 안 된다). "
                     "질문과 상관없는 항목이면 언급하지 마라.\n" + "\n".join(lines))
    parts.append("[근거]\n" + "\n\n".join(f"[{n}] ({label})\n{text}" for n, label, text in sources))
    if confirmed:
        if supplement:
            parts.append("[이미 사용자에게 보여준 확정 답] (규칙·검수값으로 만든 것. 이 내용을 반복하거나 바꾸지 마라)\n" + confirmed)
            parts.append(f"[질문] {question}\n\n[할 일] 위 확정 답은 그대로 화면에 나간다. 너는 그 아래에 붙일 '덧붙임'만 쓴다: 근거에서 사용자가 이 질문과 관련해 "
                         f"추가로 알아야 할 절차·주의사항·조건을 1~3문장으로. 확정 답과 겹치는 말은 쓰지 않는다. 날짜·시각·금액은 확정 답에 이미 나온 것만 쓰고 새로 꺼내 쓰지 않는다(다른 항목의 마감일·금액을 덧붙이지 않는다). 덧붙일 것이 없으면 \"{NO_ANSWER}\"만 출력한다.")
            return "\n\n".join(parts)
        parts.append("[확정 정보] (규칙·검수값. 답의 결론은 이것과 어긋나면 안 된다)\n" + confirmed)
    parts.append(f"[질문] {question}")
    return "\n\n".join(parts)


def call(user, max_tokens=700, system=None):
    """Anthropic Messages API 호출 → 답 문자열. 키 없음·하루 상한·오류면 None(호출부가 추출형으로 돌아간다).
    system: 시스템 지시(기본은 질의응답용 SYSTEM). 제출 전 점검 AI 분석(precheck_ai)은 자기 지시를 넘긴다."""
    key = _key()
    if not key:
        return None
    system = system or SYSTEM
    ck = hashlib.sha256((model() + "\n" + (system if system is not SYSTEM else "") + "\n" + user).encode()).hexdigest()
    with _lock:
        if _usage["day"] != _today():
            _usage.update(day=_today(), calls=0, input_tokens=0, output_tokens=0, rejected=0, errors=0)
        if ck in _cache:
            return _cache[ck]
        if time.time() < (_usage.get("auth_blocked_until") or 0):
            return None                              # 키가 거절된 상태: 다시 부르지 않고 추출형으로
        if _usage["calls"] >= daily_limit():
            _usage["last_error"] = f"하루 호출 상한({daily_limit()}) 도달"
            return None
        _usage["calls"] += 1
    # temperature는 보내지 않는다: Claude 5.5 계열은 이 값을 받으면 400("`temperature` is deprecated for this model")으로 거절한다(2026-11-12 배포본에서 확인).
    # 생각(thinking)은 가장 낮게: 이 일은 주어진 근거를 정리하는 것이라 깊은 추론이 필요 없다. 기본값(adaptive·effort high)으로 두면 생각 토큰이 출력 요금·max_tokens에 들어가
    #   답 하나에 출력 650토큰쯤 쓰고 길이 상한에 걸려 버려지는 답도 나왔다(2026-11-12 배포본 82회 측정). Sonnet 5.5 이관 안내서의 가장 낮은 설정(between_tools + effort)을 쓴다.
    #   이 설정을 받지 않는 모델이면(400) 그 뒤로는 빼고 보낸다.
    body = {"model": model(), "max_tokens": max(max_tokens, 4096), "system": system, "messages": [{"role": "user", "content": user}]}
    if not _usage.get("no_thinking_opts"):
        body["thinking"] = {"type": "between_tools"}
        body["output_config"] = {"effort": os.environ.get("LLM_EFFORT", "low")}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    if _workspace():
        headers["anthropic-workspace-id"] = _workspace()
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=float(os.environ.get("LLM_TIMEOUT", "40"))) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = (json.load(e).get("error") or {}).get("message", "")[:160]
        except Exception:  # noqa: BLE001
            pass
        with _lock:
            _usage["errors"] += 1
            _usage["last_error"] = f"HTTP {e.code} {detail}".strip()
            if e.code == 400 and "thinking" in body and re.search(r"thinking|output_config|effort", detail):
                _usage["no_thinking_opts"] = True        # 이 모델은 생각 설정을 받지 않는다 → 다음 호출부터 빼고 보낸다(이번 질문은 추출형으로)
            if e.code in (401, 403) or (e.code == 400 and "workspace" in detail.lower()):
                # 키가 거절됐거나(401·403), 워크스페이스에 묶이지 않은 키인데 워크스페이스 ID가 없다(400): 설정을 고치기 전에는 다시 불러도 같다
                _usage["auth_blocked_until"] = time.time() + AUTH_RETRY_SECONDS
                if e.code == 400:
                    _usage["last_error"] = ("HTTP 400 키가 워크스페이스에 묶여 있지 않음 — 환경변수 ANTHROPIC_WORKSPACE_ID에 워크스페이스 ID를 넣거나, "
                                            "워크스페이스를 지정해 만든 키로 바꿔야 함")
        return None
    except Exception as e:  # noqa: BLE001 — 네트워크·시간 초과: 추출형으로 대체
        with _lock:
            _usage["errors"] += 1
            _usage["last_error"] = type(e).__name__
        return None
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    u = data.get("usage") or {}
    with _lock:
        _usage["input_tokens"] += int(u.get("input_tokens") or 0)
        _usage["output_tokens"] += int(u.get("output_tokens") or 0)
        if data.get("stop_reason") == "max_tokens":
            _usage["last_error"] = "답이 길이 상한에서 잘림"
            return None
        if len(_cache) > 500:
            _cache.clear()
        _cache[ck] = text
    return text


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _digit_runs(text):
    return {m.group(0).replace(",", "").rstrip(".") for m in _NUM.finditer(text or "")}


def check(answer, allowed_text, n_sources):
    """LLM 답 검사 → (통과 여부, 이유). 하나라도 걸리면 답을 버린다.
    1) 출처 번호가 하나 이상 있고, 없는 번호를 가리키지 않는다.
    2) 답에 나온 숫자(두 자리 이상 — 날짜·시간·금액·전화·규격)는 모두 근거·확정 정보·질문 안에 있다.
    3) 마크다운 제목·표 같은 형식 위반, 지나치게 긴 답이 아니다."""
    if not answer or not answer.strip():
        return False, "빈 답"
    cites = [int(n) for n in re.findall(r"\[(\d{1,2})\]", answer)]
    if not cites:
        return False, "출처 번호 없음"
    if any(n < 1 or n > n_sources for n in cites):
        return False, "없는 출처 번호"
    body = re.sub(r"\[\d{1,2}\]", " ", answer)
    have = _digit_runs(allowed_text)
    joined = re.sub(r"\D", "", allowed_text or "")
    bad = []
    for run in _digit_runs(body):
        d = run.replace(".", "")
        if len(d) < 2:
            continue
        if run in have or d in have:
            continue
        if len(d) >= 4 and d in joined:          # '02-6000-1112'가 '0260001112'로 붙어 나온 경우 등
            continue
        bad.append(run)
    if bad:
        return False, "근거에 없는 숫자 " + ", ".join(sorted(bad)[:5])
    if len(answer) > 1400:
        return False, "답이 너무 김"
    if re.search(r"^#{1,6}\s|^\|.+\|$", answer, re.M):
        return False, "형식 위반(제목·표)"
    return True, ""


# 추측 표현: 문서에 없는 짐작을 LLM이 답에 보태는 일을 막는다(2026-11-16 배포본 평가에서 "보세통관이나 재수출통관 중 하나일 가능성이 높아요" 확인,
#   11/12 표본에서는 "의무라기보다 권장으로 보인다"). 시스템 지시(9번)로 먼저 막고, 그래도 나오면 그 문장만 뺀다.
_GUESS_ALWAYS = re.compile(r"것\s?같(아요|습니다|네요)|(?:으로|로)\s?보(여요|입니다|여집니다|여져요)|아마(도)?\s|추정|짐작|듯(해요|합니다|싶)")
_GUESS_UNLESS_IN_SOURCE = [re.compile(r"가능성이\s?(높|크|큰|커)"), re.compile(r"예상(돼|됩|되)")]      # 문서가 그렇게 적은 경우(예: '대형사고로 이어질 가능성이 높습니다')는 남긴다
_SENT_SPLIT = re.compile(r"(?:(?<=[^\d\s][.!?])|(?<=\]))\s+(?=[^\[\s])")      # 문장 끝에서만 나눈다('2026. 8. 7.'의 점에서는 나누지 않고, 출처 표시는 앞 문장에 붙여 둔다)


def drop_guesses(text, source_text=""):
    """LLM 답에서 추측 표현이 든 문장을 뺀다 → (남은 글, 뺀 문장 수). 문단·목록 모양은 그대로 둔다. 뺀 뒤 남는 문장이 없는 줄은 없앤다."""
    out, dropped = [], 0
    for line in (text or "").split("\n"):
        if not line.strip():
            out.append(line)
            continue
        bullet = "• " if line.startswith("• ") else ""
        keep = []
        for sent in _SENT_SPLIT.split(line[len(bullet):].strip()):
            guess = bool(_GUESS_ALWAYS.search(sent)) or any(p.search(sent) and not p.search(source_text or "") for p in _GUESS_UNLESS_IN_SOURCE)
            if guess:
                dropped += 1
            elif sent:
                keep.append(sent)
        if keep:
            out.append(bullet + " ".join(keep))
    if dropped:
        with _lock:
            _usage["guess_dropped"] = _usage.get("guess_dropped", 0) + dropped
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip(), dropped


def drop_one_sided(text, conflicts):
    """LLM 글에서 '문서마다 다른 값'의 한쪽 값만 적은 문장을 뺀다 → (남은 글, 뺀 문장 수).
    conflicts = [{'topic', 'values': [(값, 출처)…]}] — 값이 글로 된 차이(예: 계약금 기산점 '인보이스 발행일로부터 7일' / '신청서 접수 후 7일 이내')를 다룬다.
    날짜·금액처럼 숫자로 된 값은 service._drop_unconfirmed_values 와 '하나만 단정' 검사가 맡는다.
    — 2026-11-16 배포본: "잔금은 언제까지 내요?" 덧붙임이 '계약금은 신청서 접수 후 7일 이내'만 적었다(매뉴얼·홈페이지는 '인보이스 발행일로부터 7일')."""
    groups = []
    for c in conflicts or []:
        vals = {re.sub(r"\s+", "", str(v)) for v, _ in c.get("values") or []} - {""}
        if len(vals) >= 2 and any(len(v) >= 6 for v in vals):
            groups.append(vals)
    whole = re.sub(r"\s+", "", text or "")
    groups = [vals for vals in groups if not all(v in whole for v in vals)]      # 글 전체에 값이 모두 나오면(문장을 나눠 둘 다 적음) 건드리지 않는다
    if not groups:
        return (text or "").strip(), 0
    out, dropped = [], 0
    for line in (text or "").split("\n"):
        if not line.strip():
            out.append(line)
            continue
        bullet = "• " if line.startswith("• ") else ""
        keep = []
        for sent in _SENT_SPLIT.split(line[len(bullet):].strip()):
            flat = re.sub(r"\s+", "", sent)
            one_sided = any(any(len(v) >= 6 and v in flat for v in vals) for vals in groups)
            if one_sided:
                dropped += 1
            elif sent:
                keep.append(sent)
        if keep:
            out.append(bullet + " ".join(keep))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip(), dropped


def clean(answer):
    """굵게 표시·남는 공백 정리, 글머리표를 '• '로 통일."""
    t = (answer or "").replace("**", "")
    t = re.sub(r"^[ \t]*[-*]\s+", "• ", t, flags=re.M)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
