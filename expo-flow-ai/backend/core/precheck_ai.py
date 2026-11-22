"""제출 전 점검 AI 분석 — 규칙 점검(precheck.run)이 끝난 결과를 LLM이 읽고, 참가사가 바로 고칠 수 있게 풀어 준다.

역할 분담(중요):
  - 무엇이 고칠 항목(✕)·확인 필요(!)인지는 규칙(precheck.run)이 정한다. AI는 판정을 바꾸지 않는다.
  - AI가 하는 일은 넷: ① 종합 의견 ② 항목별 고치는 방법과 칸에 넣을 예시 값 ③ 규칙에 없는, 다시 볼 만한 칸 ④ 주최사 문의 초안.
  - AI 글은 [서류에 적힌 값]·[점검 결과]·[공식 문서 문장] 안에서만 쓰게 하고, 코드가 다시 검사한다:
      · 이 안에 없는 숫자(두 자리 이상)·이메일·주소가 나오면 그 조각을 버린다(전화번호·날짜·금액을 지어내지 못하게).
      · '다시 볼 만한 칸'은 서류에 실제로 있는 칸과 값을 그대로 인용해야 남는다.
      · 추측 표현("~것 같아요", "~로 보여요") 문장은 뺀다. 고칠 항목이 있는데 "문제없다·통과"라고 하면 종합 의견을 버린다.
  - 검사에 걸린 조각은 화면에 내보내지 않고 dropped 에 이유만 남긴다. LLM이 꺼져 있거나 실패하면 규칙 결과만 보인다.
"""
import json
import re
import time

from . import llm

SYSTEM = """너는 전시회 참가기업의 서류 준비를 돕는 'EXPO FLOW AI'의 서류 검토 도우미다. 사용자는 전시 참가 실무자다.
규칙 엔진이 참가사가 올린 서류를 이미 점검했다. 너는 그 결과를 읽고, 참가사가 무엇을 어떻게 고치면 되는지 알려 준다.

반드시 지킬 것
1. 판정(고칠 항목·확인 필요·통과)은 규칙 엔진이 정한 그대로다. 판정을 바꾸거나 새로 판정하지 않는다. 고칠 항목이 하나라도 있으면 "문제없다", "통과", "제출해도 된다"고 말하지 않는다.
2. [서류에 적힌 값], [점검 결과], [공식 문서 문장]에 없는 사실을 만들지 않는다. 특히 숫자·날짜·시간·금액·전화번호·이메일·주소·업체 이름을 새로 지어내지 않는다.
3. 칸에 넣을 예시 값(draft)은 다음 경우에만 쓴다:
   - 같은 서류의 다른 칸에 이미 적힌 값으로 채울 수 있을 때(그 값을 그대로 옮긴다)
   - 사유·설명처럼 문장으로 적는 칸일 때(서류에 적힌 내용만으로 만든 짧은 예시 문장)
   - 허용된 형식으로 바꾸면 될 때(예: 파일 확장자를 공식 문서가 허용한 형식으로)
   그 밖에(서류에 없는 이메일·전화번호·업체 이름·날짜가 필요한 칸) draft는 null로 두고, how에 무엇을 확인해 적어야 하는지만 쓴다.
4. 사용자가 서류를 이미 냈는지, 승인됐는지는 알 수 없다. "제출됐다", "승인된다"고 말하지 않는다. 공식 제출과 승인은 EMS와 주최사가 한다.
5. 추측 표현("~것 같아요", "~로 보여요", "아마", "가능성이 높아요")을 쓰지 않는다.
6. 업체를 추천하지 않는다. 등록업체가 필요하면 "코엑스 등록업체 명단에서 확인"이라고만 쓴다.

출력: 아래 모양의 JSON 하나만 출력한다. 앞뒤에 다른 글, 코드 블록 표시(```)를 붙이지 않는다.
{
  "summary": "종합 의견 2~3문장. 첫 문장에 가장 먼저 고칠 것을 말한다.",
  "fixes": [{"id": "점검 결과의 id", "how": "고치는 방법 1~2문장", "draft": "칸에 넣을 예시 값 또는 null"}],
  "extra": [{"field": "칸 이름(서류에 있는 그대로)", "value": "그 칸에 적힌 값(서류에 있는 그대로)", "note": "규칙에는 걸리지 않았지만 다시 볼 이유 1문장"}],
  "inquiry": "주최사에 물어야 할 것이 있을 때만 보낼 문의 초안 2~4문장, 없으면 null"
}
- fixes: [점검 결과]에서 상태가 '고칠 항목'·'확인 필요'인 것마다 하나씩, 같은 id로 쓴다.
- extra: 규칙이 보지 않는 것 가운데 다시 볼 만한 칸(칸끼리 내용이 어긋남, 예시용 값이 그대로 남음, 형식이 어색함 등). 없으면 빈 목록. 최대 3개.
- inquiry: 공식 문서가 '사무국에 확인'하라고 했거나 확인 필요 항목이 있을 때만. 참가업체명·부스번호가 서류에 있으면 넣는다.
- 모든 글은 해요체로 쓴다. 마크다운(**, #, 표)은 쓰지 않는다.
"""

STATUS_KO = {"fail": "고칠 항목", "warn": "확인 필요", "info": "안내", "ok": "통과", "skip": "해당 없음"}
_EMAILISH = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|https?://\S+|www\.\S+", re.I)
_SAYS_OK = re.compile(r"문제\s?(가\s)?없|통과(했|예요|입니다|이에요)|제출해도\s?(돼|됩|괜찮)|고칠\s?(것|항목)이?\s?없")


def build_user(res):
    """규칙 점검 결과 → LLM에 보낼 글. 파일 원문이 아니라 읽어 낸 칸 값만 보낸다."""
    t = res["type"]
    lines = [f"[서류] {t['name']}" + (f" · 실제 제출처: {t['where']}" if t.get("where") else ""),
             f"[규칙 엔진 판정] {res['verdict']} (고칠 항목 {res['summary']['fail']} · 확인 필요 {res['summary']['warn']} · 통과 {res['summary']['ok']})"]
    lines.append("[서류에 적힌 값]\n" + "\n".join(f"- {k}: {v if str(v).strip() else '(비어 있음)'}" for k, v in res["fields"].items()))
    if res.get("fields_missing"):
        lines.append("[서류에서 찾지 못한 칸] " + ", ".join(res["fields_missing"]))
    rows, quotes = [], []
    for r in res["results"]:
        if r["status"] == "skip":
            continue
        line = f"- id={r['id']} · {STATUS_KO[r['status']]} · {r['label']}"
        if r.get("message"):
            line += f" · 결과: {r['message']}"
        if r.get("field") and r["status"] != "ok":
            line += f" · 적힌 값: {r.get('seen') or '(비어 있음)'}"
        line += " · 근거: " + ("공식 문서" if r["basis"] == "doc" else "팀이 정한 데모 기준(공식 문서 아님)")
        rows.append(line)
        if r.get("source") and r["status"] != "ok":
            quotes.append(f"- (id={r['id']}) {r['source']['title']}: {r['source']['quote']}")
    lines.append("[점검 결과]\n" + "\n".join(rows))
    if quotes:
        lines.append("[공식 문서 문장]\n" + "\n".join(quotes))
    return "\n\n".join(lines)


def _parse(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(t[a:b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _s(v, n):
    """글 하나를 다듬는다: 문자열이 아니면 버리고, 마크다운 굵게를 빼고, 길이를 자른다."""
    if not isinstance(v, str):
        return None
    v = llm.clean(v).strip()
    return v[:n] if v else None


def _bad_bits(text, allowed):
    """글에 [허용 글]에 없는 숫자(두 자리 이상)·이메일·주소가 있으면 그 목록."""
    if not text:
        return []
    have = llm._digit_runs(allowed)
    joined = re.sub(r"\D", "", allowed)
    bad = []
    for run in llm._digit_runs(text):
        d = run.replace(".", "")
        if len(d) < 2 or run in have or d in have or (len(d) >= 4 and d in joined):
            continue
        bad.append(run)
    low = allowed.lower()
    bad += [m.group(0) for m in _EMAILISH.finditer(text) if m.group(0).lower().rstrip(".,)") not in low]
    return bad


def _norm(s):
    return re.sub(r"\s+", "", str(s or ""))


def review(res, call=None):
    """규칙 점검 결과(precheck.run의 반환값) → AI 분석.
    돌려주는 값: {"on", "ai": {summary, fixes{id: {how, draft}}, extra[], inquiry} 또는 None, "dropped": [이유], "elapsed_ms", "model"}
    call: 시험용으로 LLM 대신 쓸 함수(글 → 답 글)."""
    t0 = time.time()
    if not llm.feature_on("precheck"):
        return {"on": False, "ai": None, "dropped": [], "switched_off": True, "reason": "AI 검토가 꺼져 있어요(AI_PRECHECK=off). 규칙 점검 결과만 보여요."}
    if call is None:
        if not llm.enabled() or llm.auth_blocked():
            return {"on": False, "ai": None, "dropped": [], "reason": "LLM이 꺼져 있어요. 규칙 점검 결과만 보여요."}
        call = lambda user: llm.call(user, max_tokens=1500, system=SYSTEM)      # noqa: E731
    user = build_user(res)
    raw = call(user)
    out = {"on": True, "ai": None, "dropped": [], "model": llm.model() if llm.enabled() else None}
    d = _parse(raw)
    if not d:
        out["reason"] = "AI 분석을 받지 못했어요(시간 초과·하루 호출 상한·형식 오류)."
        out["elapsed_ms"] = int((time.time() - t0) * 1000)
        return out
    allowed = user      # 서류 값 + 점검 결과 + 공식 문서 문장 + 서류 이름
    dropped = out["dropped"]
    targets = {r["id"]: r for r in res["results"] if r["status"] in ("fail", "warn")}

    def keep(text, where):
        if not text:
            return None
        bad = _bad_bits(text, allowed)
        if bad:
            dropped.append(f"{where}: 서류·공식 문서에 없는 값 {', '.join(bad[:3])}")
            return None
        text2, n = llm.drop_guesses(text, allowed)
        if n:
            dropped.append(f"{where}: 추측 문장 {n}개 뺌")
        return text2 or None

    summary = keep(_s(d.get("summary"), 400), "종합 의견")
    if summary and res["summary"]["fail"] and _SAYS_OK.search(summary):
        dropped.append("종합 의견: 고칠 항목이 있는데 문제없다고 함")
        summary = None

    fixes = {}
    for f in d.get("fixes") or []:
        if not isinstance(f, dict) or f.get("id") not in targets or f["id"] in fixes:
            continue
        how = keep(_s(f.get("how"), 300), f"수정 방법({f['id']})")
        draft = _s(f.get("draft"), 200)
        if draft and draft.lower() in ("null", "none", "없음"):
            draft = None
        if draft:
            bad = _bad_bits(draft, allowed)
            if bad:
                dropped.append(f"예시 값({f['id']}): 서류·공식 문서에 없는 값 {', '.join(bad[:3])}")
                draft = None
        if how or draft:
            fixes[f["id"]] = {"how": how, "draft": draft, "field": targets[f["id"]].get("field")}

    extra = []
    fields = {_norm(k): (k, v) for k, v in res["fields"].items()}
    for x in (d.get("extra") or [])[:5]:
        if not isinstance(x, dict):
            continue
        k = fields.get(_norm(x.get("field")))
        val = _s(x.get("value"), 200)
        if not k or not val or _norm(val) not in _norm(k[1]):
            dropped.append(f"다시 볼 칸: 서류에 없는 칸·값 인용({str(x.get('field'))[:20]})")
            continue
        if any(t.get("field") == k[0] for t in targets.values()):
            continue      # 이미 규칙이 잡은 칸은 되풀이하지 않는다
        note = keep(_s(x.get("note"), 200), f"다시 볼 칸({k[0]})")
        if note:
            extra.append({"field": k[0], "value": val, "note": note})
        if len(extra) >= 3:
            break

    inquiry = keep(_s(d.get("inquiry"), 600), "문의 초안")

    if summary or fixes or extra or inquiry:
        out["ai"] = {"summary": summary, "fixes": fixes, "extra": extra, "inquiry": inquiry}
    else:
        out["reason"] = "AI 분석이 검사를 통과하지 못해 보여 주지 않아요."
    out["elapsed_ms"] = int((time.time() - t0) * 1000)
    return out
