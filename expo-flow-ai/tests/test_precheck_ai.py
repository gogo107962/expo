"""제출 전 점검 AI 분석(precheck_ai) 검사 — LLM 대신 정해 둔 답을 넣어, 코드 검사가 지어낸 값을 걸러 내는지 본다.

    python tests/test_precheck_ai.py      (또는 pytest)
"""
import base64
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.core import precheck as pc          # noqa: E402
from backend.core import precheck_ai as pa       # noqa: E402

SAMPLES = os.path.join(ROOT, "frontend", "desk", "samples")


def _res(fname, type_id):
    spec = pc.load("sourcing2026")
    with open(os.path.join(SAMPLES, fname), "rb") as f:
        text = pc.extract_text(fname, f.read())
    return pc.run(spec, type_id, fname, text, [])


def _fake(answer):
    seen = {}

    def call(user):
        seen["user"] = user
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
    return call, seen


def test_prompt_has_values_not_file():
    r = _res("s18_event_fix.docx", "event")
    u = pa.build_user(r)
    assert "부스 방문 참관객 누구나" in u            # 칸 값은 보낸다
    assert "id=target" in u and "고칠 항목" in u     # 걸린 기준과 id
    assert "| 체험/이벤트 대상 | * | 입력 |" in u      # 공식 문서 문장


def test_good_answer_kept():
    r = _res("s18_event_fix.docx", "event")
    call, _ = _fake({
        "summary": "필수 칸 두 곳이 비어 있고 썸네일 형식이 맞지 않아요. 먼저 ‘체험/이벤트 대상’과 ‘담당자 이메일’을 채우세요.",
        "fixes": [
            {"id": "target", "how": "‘참가 조건’ 칸에 적은 내용을 대상 칸에도 적으면 돼요.", "draft": "부스 방문 참관객 누구나"},
            {"id": "email", "how": "담당자 이도윤 님의 업무 이메일을 확인해 적으세요.", "draft": None},
            {"id": "thumb_ext", "how": "썸네일을 png로 바꿔 다시 올리세요.", "draft": "gripper_thumb.png"},
        ],
        "extra": [{"field": "홈페이지 링크", "value": "https://example.com", "note": "예시용 주소가 그대로 남아 있어요. 회사 홈페이지 주소로 바꾸세요."}],
        "inquiry": None})
    out = pa.review(r, call)
    ai = out["ai"]
    assert ai and ai["summary"] and set(ai["fixes"]) == {"target", "email", "thumb_ext"}, out
    assert ai["fixes"]["target"]["draft"] == "부스 방문 참관객 누구나"
    assert ai["fixes"]["email"]["draft"] is None
    assert ai["extra"] and ai["extra"][0]["field"] == "홈페이지 링크"
    assert out["dropped"] == [], out["dropped"]


def test_invented_values_dropped():
    r = _res("s18_event_fix.docx", "event")
    call, _ = _fake({
        "summary": "문제없어요. 바로 제출해도 돼요.",                                      # 고칠 항목이 있는데 문제없다 → 버림
        "fixes": [
            {"id": "email", "how": "이메일을 적으세요.", "draft": "doyoon.lee@hanbit.co.kr"},   # 서류에 없는 이메일 → 예시 값 버림
            {"id": "target", "how": "대상은 02-6000-0000으로 문의하세요.", "draft": None},       # 없는 전화번호 → 버림
            {"id": "nope", "how": "없는 기준", "draft": None},                                # 없는 id → 무시
        ],
        "extra": [{"field": "담당자 이름", "value": "김철수", "note": "이름이 달라요."},        # 서류 값이 아님 → 버림
                  {"field": "없는 칸", "value": "x", "note": "y"}],
        "inquiry": "부스번호 C-999 관련 문의드려요."})                                       # 없는 숫자 → 버림
    out = pa.review(r, call)
    ai = out["ai"] or {}
    assert not ai.get("summary")
    assert ai.get("fixes", {}).get("email", {}).get("draft") is None and ai["fixes"]["email"]["how"]
    assert "target" not in ai.get("fixes", {})
    assert "nope" not in ai.get("fixes", {})
    assert not ai.get("extra")
    assert not ai.get("inquiry")
    assert len(out["dropped"]) >= 5, out["dropped"]


def test_guess_sentences_and_bad_json():
    r = _res("s14_pledge_fix.docx", "pledge")
    call, _ = _fake({"summary": "전기공사 업체부터 바꾸세요. 아마 대표자 칸은 실수로 빠진 것 같아요.", "fixes": [], "extra": [], "inquiry": None})
    out = pa.review(r, call)
    assert out["ai"]["summary"] == "전기공사 업체부터 바꾸세요.", out
    call2, _ = _fake("죄송하지만 JSON을 만들 수 없어요")
    out2 = pa.review(r, call2)
    assert out2["ai"] is None and out2["reason"]


def test_off_without_key():
    old = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        out = pa.review(_res("s14_pledge_fix.docx", "pledge"))
        assert out["on"] is False and out["ai"] is None
    finally:
        if old is not None:
            os.environ["ANTHROPIC_API_KEY"] = old


def test_switch_off():
    """롤백 스위치: AI_PRECHECK=off 이면 LLM을 부르지 않는다."""
    called = []
    os.environ["AI_PRECHECK"] = "off"
    try:
        out = pa.review(_res("s14_pledge_fix.docx", "pledge"), lambda u: called.append(u) or "{}")
        assert out["on"] is False and out.get("switched_off") and not called
    finally:
        os.environ.pop("AI_PRECHECK", None)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print(f"{n}개 통과")
