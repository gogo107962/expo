"""메일 초안 AI(mail_ai) 검사 — LLM 대신 정해 둔 답을 넣어, 지어낸 숫자·링크·자리 표시·과장이 든 초안을 버리는지 본다.

    python tests/test_mail_ai.py      (또는 pytest)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.core import mail_ai as ma      # noqa: E402

EV = {"event": "소싱인마켓 2026 (Sourcing in Market 2026)", "period": "2026-11-25 ~ 2026-11-27", "venue": "코엑스", "hall": "Hall C (3층)"}
SUBJ = "[초청] 소싱인마켓 2026 한빛로보틱스 부스 · {회사명}"
BODY = ("{담당자}님, 안녕하세요. 한빛로보틱스 마케팅팀 김서윤입니다.\n\n{전시일정} 코엑스에서 열리는 소싱인마켓 2026에 참가합니다. "
        "저희 부스는 {부스위치}이고, {분야} 현장에 맞춘 협동로봇·AMR 데모를 준비했습니다.\n\n방문 가능하신 날짜와 시간을 알려 주시면 상담 자리를 먼저 잡아 두겠습니다.\n\n감사합니다.\n김서윤 드림")


def _run(ans, instruction="상담 예약을 부르게 더 짧게"):
    seen = {}

    def call(u):
        seen["u"] = u
        return ans if isinstance(ans, str) else json.dumps(ans, ensure_ascii=False)
    out = ma.draft(EV, "buyer", instruction, SUBJ, BODY, "김서윤 · ㈜한빛로보틱스 마케팅팀", ["물류", "제조"], call)
    return out, seen


def test_good_draft_kept():
    out, seen = _run({"subject": "{회사명} 맞춤 협동로봇 데모 상담 · 소싱인마켓 2026",
                      "body": "{담당자}님, 안녕하세요. 한빛로보틱스 김서윤입니다.\n\n{전시일정} 코엑스 Hall C에서 열리는 소싱인마켓 2026에서 {분야} 현장에 맞춘 협동로봇·AMR 데모를 보여 드립니다. 부스는 {부스위치}입니다.\n\n편하신 날짜와 시간을 회신해 주시면 상담 자리를 먼저 잡아 두겠습니다.\n\n김서윤 드림",
                      "notes": ["제목에 상담을 앞세웠어요.", "본문을 짧게 줄였어요."]})
    assert out["on"] and out.get("body") and not out["rejected"], out
    assert len(out["notes"]) == 2
    assert "물류" in seen["u"] and "2026-11-25" in seen["u"]        # 분야·행사 공식 정보가 들어간다


def test_invented_facts_rejected():
    for bad, why in [
        ({"subject": "초청", "body": "{담당자}님, 방문하시면 20% 할인 쿠폰을 드립니다. 상담은 02-6000-1234로 연락 주세요. 감사합니다 김서윤 드림", "notes": []}, "숫자"),
        ({"subject": "초청", "body": "{담당자}님, 자세한 내용은 https://hanbit-robotics.example/booth 에서 확인하세요. 감사합니다 김서윤 드림", "notes": []}, "링크"),
        ({"subject": "초청 {직함}", "body": "{담당자}님 {직함}께, 부스로 초청합니다. 상담 자리를 잡아 드리겠습니다. 김서윤 드림", "notes": []}, "자리 표시"),
        ({"subject": "초청", "body": "{담당자}님, 업계 최고의 협동로봇으로 성과를 보장합니다. 꼭 방문해 주세요. 김서윤 드림", "notes": []}, "과장"),
    ]:
        out, _ = _run(bad)
        assert not out.get("body") and any(why in r for r in out["rejected"]), (why, out)


def test_bad_json_and_switch():
    out, _ = _run("메일을 쓸 수 없어요")
    assert out["on"] and not out.get("body") and out["reason"]
    os.environ["AI_MAIL"] = "off"
    try:
        out2, seen = _run({"subject": "x", "body": "y" * 30})
        assert out2["on"] is False and out2.get("switched_off") and not seen
    finally:
        os.environ.pop("AI_MAIL", None)


def test_notes_with_invented_numbers_dropped():
    out, _ = _run({"subject": SUBJ, "body": BODY, "notes": ["상담 시간을 30분으로 정했어요.", "인사말을 다듬었어요."]})
    assert out.get("body") and out["notes"] == ["인사말을 다듬었어요."], out


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print(f"{n}개 통과")
