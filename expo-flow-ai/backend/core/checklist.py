"""② 조건별 필수 판정 + ① 제출 전 점검 (expo.db 기반).

- 판정은 rules.evaluate(조건식, 조건값)로만 한다. 조건 값이 없으면 '미정' → 추가 질문. 필수로 짐작하지 않는다.
- 마감일은 facts에서, 후보가 여럿(충돌)이면 D-day를 계산하지 않고 후보와 출처를 모두 보여준다.
- EMS 연동이 없으므로 제출 상태는 항상 '제출 여부 확인 필요'.
- 견적은 facts의 단가(규칙 파일 값)로 계산한 참고값. 실제 청구액은 사무국 인보이스 기준.
"""
from datetime import date

from . import rules as R

LEVEL_ORDER = {"필수": 0, "조건부 필수": 1, "선택": 2}
JUDGE_ORDER = {"필수": 0, "조건부 필수(해당)": 1, "필수 여부 확인 필요": 1, "선택": 2, "추가 질문": 3, "해당 없음": 4}


def _src(e):
    return {"doc_id": e["doc_id"], "title": e["ref_title"], "loc": e["loc"], "quote": e["quote"], "verified": bool(e["quote_verified"])}


def judge(db, event_id, conditions, today=None):
    """조건값(dict) → 항목별 판정. conditions에 없는 키는 미정으로 본다."""
    defs = db.conditions(event_id)
    known = {d["cond_key"] for d in defs}
    labels = {d["cond_key"]: d["label"] for d in defs}
    today_d = date.fromisoformat(today) if today else date.today()
    items, questions = [], {}
    for it in db.items(event_id):
        try:
            res, used = R.evaluate(it["condition_expr"], conditions, known)
        except R.ExprError as e:
            res, used = "미정", set()
            it["note"] = (it.get("note") or "") + f" [조건식 오류: {e}]"
        if res == "미적용":
            judgement = "해당 없음"
        elif res == "미정":
            judgement = "추가 질문"
            for k in used:
                if conditions.get(k) is None:
                    questions[k] = labels.get(k, k)
        elif it.get("level_conflict"):
            judgement = "필수 여부 확인 필요"   # 문서마다 필수/선택 표기가 달라 임의로 정하지 않는다
        else:
            judgement = "필수" if it["level"] == "필수" else ("조건부 필수(해당)" if it["level"] == "조건부 필수" else "선택")
        lc = None
        if it.get("level_conflict"):
            c = it["level_conflict"]
            lc = {"status": c["status"], "candidates": c["values"], "sources": c["sources"], "conflict_id": c["conflict_id"]}
        dl, dday, days = None, None, None
        if it["deadline_conflict"]:
            c = it["deadline_conflict"]
            dl = {"status": c["status"], "candidates": c["values"], "sources": c["sources"], "conflict_id": c["conflict_id"]}
            dday = "마감일이 문서마다 달라 사무국 확인 필요"
        elif it["deadline"] and it["deadline"]["value_norm"]:
            d = it["deadline"]
            try:
                days = (date.fromisoformat(d["value_norm"]) - today_d).days
                dday = f"D-{days}" if days > 0 else ("D-day" if days == 0 else f"마감 {-days}일 지남")
            except ValueError:
                dday = d["value_raw"]
            dl = {"date": d["value_norm"], "raw": d["value_raw"], "source": {"doc_id": d["doc_id"], "title": d["ref_title"], "loc": d["loc"], "quote": d["quote"]},
                  "validation": d["validation_status"]}
        elif it.get("deadline_by_booth"):
            # 부스 유형마다 마감일이 다른 항목: 부스 유형을 알면 그 날짜, 모르면 유형별 날짜를 모두 보여준다
            bb = it["deadline_by_booth"]
            booth = str(conditions.get("booth") or "")
            f = bb.get(booth)
            if f and f.get("value_norm"):
                try:
                    days = (date.fromisoformat(f["value_norm"]) - today_d).days
                    dday = f"D-{days}" if days > 0 else ("D-day" if days == 0 else f"마감 {-days}일 지남")
                except ValueError:
                    dday = f["value_raw"]
                dl = {"date": f["value_norm"], "raw": f["value_raw"], "booth": booth, "validation": f["validation_status"],
                      "source": {"doc_id": f["doc_id"], "title": f["ref_title"], "loc": f["loc"], "quote": f["quote"]}}
            else:
                dl = {"by_booth": {b: {"date": x["value_norm"], "source": {"doc_id": x["doc_id"], "title": x["ref_title"], "loc": x["loc"], "quote": x["quote"]}}
                                   for b, x in bb.items() if x}}
                dday = "부스 유형별 마감: " + " · ".join(f"{b} {x['date'][5:].replace('-', '.')}" for b, x in dl["by_booth"].items())
        elif it.get("deadline_rule"):
            dl = {"rule": it["deadline_rule"]}                # 날짜가 아닌 상대 기한(기준일에 따라 달라짐)
            dday = it["deadline_rule"]
        else:
            dday = "마감일 표기 없음 · 확인 필요"
        if dl is not None and it.get("deadline_rule") and "rule" not in dl:
            dl["rule"] = it["deadline_rule"]                  # 날짜와 함께 적힌 상대 기한(예: 설계도는 D-3주)
        if it.get("deadline_note"):
            dl = dict(dl or {}, note=it["deadline_note"])
        items.append({
            "id": it["item_id"], "name": it["name"], "level": it["level"], "phase": it["phase"], "judgement": judgement,
            "condition": it["condition_expr"], "where": it["where_to_submit"], "role": it["submitter_role"],
            "deadline": dl, "dday": dday, "days_left": days, "level_conflict": lc, "note": it["note"], "form_id": it["form_id"],
            "evidence": [_src(e) for e in it["evidence"]], "status": "제출 여부 확인 필요",
        })
    items.sort(key=lambda x: (JUDGE_ORDER[x["judgement"]], LEVEL_ORDER[x["level"]], x["days_left"] if x["days_left"] is not None else 9999))
    return {"event_id": event_id, "today": today_d.isoformat(), "conditions": conditions,
            "items": items, "questions": [{"key": k, "label": v} for k, v in questions.items()],
            "summary": {"required": sum(1 for i in items if i["judgement"] in ("필수", "조건부 필수(해당)")),
                        "level_conflicts": sum(1 for i in items if i["judgement"] == "필수 여부 확인 필요"),
                        "optional": sum(1 for i in items if i["judgement"] == "선택"),
                        "pending": sum(1 for i in items if i["judgement"] == "추가 질문"),
                        "not_applicable": sum(1 for i in items if i["judgement"] == "해당 없음"),
                        "deadline_conflicts": sum(1 for i in items if i["deadline"] and "candidates" in i["deadline"])}}


def estimate(db, event_id, conditions):
    """facts의 단가(규칙 파일 값)로 참고 견적. 단가가 없는 항목은 '단가 미확인'."""
    lines, missing = [], []
    kw = float(conditions.get("power_kw") or 0)
    if kw:
        key = "power_24h_per_kw" if conditions.get("refrigeration") else "power_day_per_kw"
        unit = db.price(event_id, key)
        if unit:
            lines.append({"name": f"전기 {kw:g}kW ({'24시간' if conditions.get('refrigeration') else '주간'})", "amount": int(unit * kw), "fact_id": f"{event_id}:price:{key}"})
        else:
            missing.append("전기 단가")
    for key, label in (("lan", "유선 LAN 1회선"), ("water", "급배수 1개소"), ("air", "압축공기 1개소")):
        if conditions.get(key):
            unit = db.price(event_id, key)
            if unit:
                lines.append({"name": label, "amount": unit, "fact_id": f"{event_id}:price:{key}"})
            else:
                missing.append(label + " 단가")
    return {"lines": lines, "total": sum(l["amount"] for l in lines), "vat": "VAT 별도", "missing": missing,
            "note": "규칙 파일에 적힌 공식 단가로 계산한 참고값. 실제 청구액은 사무국 인보이스 기준."}


def build(db, event_id, conditions, today=None):
    """① 제출 전 점검 = 판정 + 마감 + 견적 + 서식. 기존 응답 필드(items·estimate·summary)를 유지한다."""
    j = judge(db, event_id, conditions, today)
    forms = db.forms(event_id)
    form_by_id = {f["form_id"]: f for f in forms}
    for it in j["items"]:
        it["form"] = form_by_id.get(it["form_id"]) if it["form_id"] else None
        it["forms"] = [f for f in forms if f.get("related_item") == it["id"]]   # 관련 서식(기재 항목은 자동 추출 초안)
    ev = db.event(event_id) or {}
    return {"event": ev.get("name"), "period": f"{ev.get('period_start')} ~ {ev.get('period_end')}" if ev.get("period_start") else None,
            "ems": {"url": ev.get("ems_url")}, "today": j["today"], "profile": conditions,
            "items": [i for i in j["items"] if i["judgement"] != "해당 없음"], "questions": j["questions"],
            "estimate": estimate(db, event_id, conditions), "forms": [f for f in forms if f["event_scope"] == event_id],
            "summary": j["summary"]}
