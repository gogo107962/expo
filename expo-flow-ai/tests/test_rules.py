"""조건식 평가기·판정 테스트.  실행: python -m pytest -q  (또는 python tests/test_rules.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core import rules as R  # noqa: E402

KNOWN = {"booth", "refrigeration", "power_kw", "hazardous", "bonded", "self_build"}


def ev(expr, vals):
    return R.evaluate(expr, vals, KNOWN)[0]


def test_always():
    assert ev("always", {}) == "적용"


def test_bool_true_false_missing():
    assert ev("hazardous", {"hazardous": True}) == "적용"
    assert ev("hazardous", {"hazardous": False}) == "미적용"
    assert ev("hazardous", {}) == "미정"          # 없는 값은 필수로 짐작하지 않는다


def test_eq_and_in():
    assert ev("booth == '독립'", {"booth": "독립"}) == "적용"
    assert ev("booth == '독립'", {"booth": "조립"}) == "미적용"
    assert ev("booth in ['조립','알파','프리미엄']", {"booth": "알파"}) == "적용"
    assert ev("booth in ['조립','알파']", {}) == "미정"


def test_number():
    assert ev("power_kw > 0", {"power_kw": 3}) == "적용"
    assert ev("power_kw > 0", {"power_kw": 0}) == "미적용"
    assert ev("power_kw > 0", {"power_kw": "abc"}) == "미정"


def test_and_or_three_valued():
    assert ev("booth == '독립' and self_build", {"booth": "독립", "self_build": True}) == "적용"
    assert ev("booth == '독립' and self_build", {"booth": "조립"}) == "미적용"   # 거짓 and 미정 = 거짓
    assert ev("booth == '독립' and self_build", {"booth": "독립"}) == "미정"
    assert ev("hazardous or bonded", {"bonded": True}) == "적용"                 # 미정 or 참 = 참


def test_unknown_key_is_error():
    try:
        ev("foo", {})
    except R.ExprError:
        return
    raise AssertionError("정의되지 않은 키는 오류여야 한다")


def test_no_eval_injection():
    try:
        ev("__import__('os')", {})
    except R.ExprError:
        return
    raise AssertionError("파이썬 코드는 거부해야 한다")


def test_extract_conditions():
    defs = [{"cond_key": "booth", "type": "enum", "options": ["조립", "알파", "프리미엄", "독립"]},
            {"cond_key": "refrigeration", "type": "bool"}, {"cond_key": "power_kw", "type": "number"}, {"cond_key": "bonded", "type": "bool"}]
    out, why = R.extract_conditions("독립부스에서 냉장고를 밤새 돌리고 추가 전기 3kW가 필요해요. 보세 전시품은 없어요.", defs)
    assert out["booth"] == "독립" and out["refrigeration"] is True and out["power_kw"] == 3.0
    assert out["bonded"] is False


def test_all_rule_files_parse():
    import json
    rdir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "rules")
    for name in os.listdir(rdir):
        r = json.load(open(os.path.join(rdir, name), encoding="utf-8"))
        if "items" not in r:
            continue
        keys = set(r.get("conditions", {}))
        for it in r["items"]:
            R.validate({"always_optional": "always"}.get(it["when"], it["when"]), keys)


if __name__ == "__main__":
    import inspect
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and inspect.isfunction(fn):
            try:
                fn(); print("ok  ", name)
            except Exception as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
