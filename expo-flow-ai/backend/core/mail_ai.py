"""메일 초안 AI — 메일 편집기(바이어 초청·참가 모집·협력업체 안내)의 초안을 LLM이 요청에 맞게 다시 쓴다.

역할 분담(중요):
  - 받는 사람 고르기·발송·수신 거부·(광고) 표시는 화면이 한다. AI는 제목과 본문만 쓴다.
  - AI는 [지금 초안]·[사용자 요청]·[보내는 사람]·[행사 공식 정보]에 있는 사실만 쓴다. 그 밖의 숫자(날짜·시간·금액·면적·인원·전화)·
    이메일·주소·링크가 나오면 초안 전체를 버린다(메일은 한 덩어리라 조각만 빼면 문장이 깨진다).
  - {회사명}·{담당자}·{분야}·{부스위치}·{전시일정} 자리 표시는 받는 곳마다 화면이 채운다. 이 밖의 {…}를 만들면 버린다.
  - 받는 사람의 실제 이름·이메일은 LLM에 보내지 않는다(분야만 보낸다).
  - 스위치: 환경변수 AI_MAIL=off 면 끈다(docs/ROLLBACK.md).
"""
import json
import re
import time

from . import llm

PLACEHOLDERS = ("{회사명}", "{담당자}", "{분야}", "{부스위치}", "{전시일정}")
KIND_KO = {"buyer": "바이어(부스 초청·상담 예약)", "prospect": "개별섭외업체(전시 참가 모집)", "partner": "협력업체(시공·설치 업무 안내·견적 요청)"}

SYSTEM = """너는 전시회 업무 메일을 쓰는 'EXPO FLOW AI'의 메일 작성 도우미다.
사용자가 준 [지금 초안]을 [사용자 요청]에 맞게 고쳐 쓴다. 받는 곳마다 보내는 개인화 메일이다.

반드시 지킬 것
1. [지금 초안]·[사용자 요청]·[보내는 사람]·[행사 공식 정보]에 있는 사실만 쓴다. 숫자(날짜·시간·금액·면적·높이·인원·할인율·전화번호), 이메일, 링크, 제품 이름, 혜택(할인·경품·무료 제공)을 새로 지어내지 않는다.
   요청이 없는 사실을 요구하면(예: "할인 혜택 넣어줘"인데 근거가 없음) 그 내용은 쓰지 않고 notes에 "근거가 없어 넣지 않았어요"라고 적는다.
2. 받는 곳마다 바뀌는 자리는 아래 자리 표시만 쓴다: {회사명} {담당자} {분야} {부스위치} {전시일정}. 다른 {…} 자리 표시는 만들지 않는다. 받는 사람의 이름·회사를 직접 적지 않는다.
3. 보내는 사람 이름·소속은 [보내는 사람] 그대로 쓴다.
4. 과장·확언("최고의", "반드시 성과", "100% 보장")을 쓰지 않는다. 상대가 이미 오기로 했다거나 계약했다고 쓰지 않는다.
5. 메일 본문은 비즈니스 메일 말투(~습니다/~드립니다)로 쓴다. 인사 → 용건 → 요청(회신·방문 등) → 맺음 순서. 6~12줄 안팎. 마크다운(**, #)은 쓰지 않는다.
6. 사용자가 다른 언어(예: 영어)로 써 달라고 하면 그 언어로 쓴다. 자리 표시는 그대로 둔다.

출력: 아래 모양의 JSON 하나만 출력한다. 앞뒤에 다른 글이나 ``` 를 붙이지 않는다.
{"subject": "제목", "body": "본문(줄바꿈은 \\n)", "notes": ["바꾼 점 1", "바꾼 점 2"]}
- notes: 지금 초안에서 무엇을 바꿨는지 1~3개, 해요체 한 줄씩.
"""

_LINK = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|https?://\S+|www\.\S+", re.I)
_BRACE = re.compile(r"\{[^{}\n]{1,20}\}")
_HYPE = re.compile(r"100\s?%|보장|최고의|반드시\s?(성과|성공)|무조건")


def _t(v, n):
    return re.sub(r"[ \t]+\n", "\n", str(v or "")).strip()[:n] if isinstance(v, str) else ""


def build_user(event, kind, instruction, subject, body, sender, cats):
    lines = [f"[메일 종류] {KIND_KO.get(kind, kind)}"]
    if event:
        lines.append("[행사 공식 정보] " + " · ".join(x for x in [event.get("event"), f"기간 {event.get('period')}" if event.get("period") else "",
                                                          f"장소 {event.get('venue') or ''} {event.get('hall') or ''}".strip()] if x))
    lines.append(f"[보내는 사람] {sender}")
    if cats:
        lines.append("[받는 곳들의 분야] " + ", ".join(cats))
    lines.append(f"[지금 초안]\n제목: {subject}\n본문:\n{body}")
    lines.append(f"[사용자 요청] {instruction or '더 읽기 쉽고 회신을 부르는 메일로 다듬어 주세요.'}")
    return "\n\n".join(lines)


def _parse(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(t[a:b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _bad_numbers(text, allowed):
    have = llm._digit_runs(allowed)
    joined = re.sub(r"\D", "", allowed)
    bad = []
    for run in llm._digit_runs(text):
        d = run.replace(".", "")
        if len(d) < 2 or run in have or d in have or (len(d) >= 4 and d in joined):
            continue
        bad.append(run)
    return bad


def check(subject, body, allowed):
    """AI 초안 검사 → 걸린 이유 목록(비면 통과)."""
    why = []
    text = subject + "\n" + body
    bad = _bad_numbers(text, allowed)
    if bad:
        why.append("근거에 없는 숫자 " + ", ".join(sorted(set(bad))[:4]))
    low = allowed.lower()
    links = [m.group(0) for m in _LINK.finditer(text) if m.group(0).lower().rstrip(".,)") not in low]
    if links:
        why.append("근거에 없는 이메일·링크 " + ", ".join(links[:2]))
    braces = [m.group(0) for m in _BRACE.finditer(text) if m.group(0) not in PLACEHOLDERS]
    if braces:
        why.append("없는 자리 표시 " + ", ".join(braces[:3]))
    hype = [m.group(0) for m in _HYPE.finditer(text) if m.group(0) not in allowed]
    if hype:
        why.append("과장 표현 " + ", ".join(hype[:2]))
    if not subject.strip() or len(body.strip()) < 20:
        why.append("제목·본문이 비어 있음")
    if len(body) > 2500:
        why.append("본문이 너무 김")
    return why


def draft(event, kind, instruction, subject, body, sender, cats, call=None):
    """→ {"on", "subject", "body", "notes", "rejected": [이유], "elapsed_ms", "model"}"""
    t0 = time.time()
    if not llm.feature_on("mail"):
        return {"on": False, "switched_off": True, "reason": "메일 초안 AI가 꺼져 있어요(AI_MAIL=off)."}
    if call is None:
        if not llm.enabled() or llm.auth_blocked():
            return {"on": False, "reason": "LLM이 꺼져 있어요."}
        call = lambda u: llm.call(u, max_tokens=1500, system=SYSTEM)      # noqa: E731
    user = build_user(event, kind, instruction, subject, body, sender, cats)
    out = {"on": True, "model": llm.model() if llm.enabled() else None, "rejected": []}
    d = _parse(call(user))
    if not d:
        out["reason"] = "AI 초안을 받지 못했어요(시간 초과·하루 호출 상한·형식 오류)."
    else:
        s, b = llm.clean(_t(d.get("subject"), 200)).replace("\n", " "), llm.clean(_t(d.get("body"), 3000))
        why = check(s, b, user)
        if why:
            out["rejected"] = why
            out["reason"] = "AI 초안이 검사를 통과하지 못해 보여 주지 않아요: " + " · ".join(why)
        else:
            notes = [llm.clean(_t(x, 160)) for x in (d.get("notes") or []) if isinstance(x, str)][:3]
            notes = [x for x in notes if x and not _bad_numbers(x, user)]
            out.update(subject=s, body=b, notes=notes)
    out["elapsed_ms"] = int((time.time() - t0) * 1000)
    return out
