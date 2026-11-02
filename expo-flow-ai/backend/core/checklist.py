"""참가기업 조건 → 맞춤 준비 체크리스트.

규칙(data/rules/<행사>.json)은 매뉴얼을 구조화한 것이고, 모든 항목은 근거 쪽을 가진다.
EMS 연동이 없으므로 '제출 완료' 여부는 알 수 없다 → 상태는 '제출 여부 확인 필요'.
"""
from datetime import date

LEVEL_ORDER = {"필수": 0, "조건부 필수": 1, "선택": 2}


def _applies(when: str, p: dict) -> bool:
    booth = p.get("booth", "조립")
    flags = {
        "always": True,
        "always_optional": True,
        "booth == '독립'": booth == "독립",
        "refrigeration": bool(p.get("refrigeration")),
        "power_kw > 0": float(p.get("power_kw") or 0) > 0,
        "water": bool(p.get("water")),
        "lan": bool(p.get("lan")),
        "hazardous": bool(p.get("hazardous")),
        "heavy": bool(p.get("heavy")),
        "bonded": bool(p.get("bonded")),
        "business": bool(p.get("business")),
        "sponsor": bool(p.get("sponsor")),
        "showcase": bool(p.get("showcase")),
        "event": bool(p.get("event")),
    }
    return flags.get(when, False)


def build(rules: dict, profile: dict, today: str = None) -> dict:
    today_d = date.fromisoformat(today) if today else date.today()
    booth = profile.get("booth", "조립")
    items = []
    for it in rules["items"]:
        if not _applies(it["when"], profile):
            continue
        note = it.get("note")
        flag = None
        if "note_by_booth" in it:
            note = it["note_by_booth"].get(booth, it["note_by_booth"]["default"])
        if it.get("conflict_unless") and booth != it["conflict_unless"]:
            flag = "문서 간 표기 차이 · 사무국 확인 필요"
        if it["id"] in ("sponsor", "mdmeeting"):
            flag = "문서 내 날짜 차이 · 사무국 확인 필요"
        dl = it.get("deadline")
        if dl:
            d = (date.fromisoformat(dl) - today_d).days
            dday = f"D-{d}" if d > 0 else ("D-day" if d == 0 else f"마감 {-d}일 지남")
        else:
            d, dday = None, "마감일 표기 없음 · 확인 필요"
        items.append({
            "id": it["id"], "name": it["name"], "level": it["level"], "where": it["where"],
            "deadline": dl, "days_left": d, "dday": dday, "note": note, "flag": flag,
            "sources": [{"doc_id": rules["source_doc"], "page": p} for p in it["pages"]]
                       + ([it["platform_ref"]] if it.get("platform_ref") else []),
            "status": "제출 여부 확인 필요",
        })
    items.sort(key=lambda x: (LEVEL_ORDER[x["level"]], x["days_left"] if x["days_left"] is not None else 9999))

    pr = rules["prices"]
    kw = float(profile.get("power_kw") or 0)
    lines = []
    if kw:
        unit = pr["power_24h_per_kw"] if profile.get("refrigeration") else pr["power_day_per_kw"]
        lines.append({"name": f"전기 {kw:g}kW ({'24시간' if profile.get('refrigeration') else '주간'})", "amount": int(unit * kw)})
    for key, label in (("lan", "유선 LAN 1회선"), ("water", "급배수 1개소"), ("air", "압축공기 1개소")):
        if profile.get(key):
            lines.append({"name": label, "amount": pr[key]})
    estimate = {"lines": lines, "total": sum(l["amount"] for l in lines), "vat": pr["vat"],
                "pages": pr["source_pages"],
                "note": "매뉴얼 단가로 계산한 참고값. 실제 청구액은 사무국 인보이스 기준."}
    return {"event": rules["event"], "period": rules["period"], "today": today_d.isoformat(),
            "profile": profile, "items": items, "estimate": estimate, "ems": rules["ems"],
            "summary": {"required": sum(1 for i in items if i["level"] != "선택"),
                        "optional": sum(1 for i in items if i["level"] == "선택"),
                        "flags": sum(1 for i in items if i["flag"])}}
