# -*- coding: utf-8 -*-
"""COEX 데이터셋 v1.0 -> v1.1 보정 스크립트 (2026-11-16, 사용자 승인: 원문 오류 45건 추천안대로 처리)

원칙
- raw/ 원문은 한 글자도 바꾸지 않는다.
- 정제본에는 normalized_value(보정값)와 '정제 보정 안내(원문 아님)' 문구만 더한다.
- 새 필드·청킹 기준 변경 없음. 청크 수·chunk_id 동일.
사용: python3 patch_v1_1.py <v1.0 폴더> <v1.1 출력 폴더>
"""
import json, os, shutil, sys

SRC, OUT = sys.argv[1], sys.argv[2]
DATE = "2026-11-16"
VER = "v1.1"
TAG = "※ 정제 보정 안내(원문 아님, v1.1): "

if os.path.exists(OUT):
    sys.exit(f"출력 폴더가 이미 있음: {OUT}")
shutil.copytree(SRC, OUT)
D = os.path.join(OUT, "documents")

GROUPS = {
    "A": "숫자 오류 의심",
    "B": "원문에 정보 없음·모호",
    "C": "최신성 확인",
    "D": "답변 가이드(검산 일치)",
    "E": "표기·오타 차이",
    "F": "표 구조 처리 기록",
    "G": "미분석·범위 밖",
}

# issue_id -> (group, resolution_status, resolution, inquiry_id)
R = {
 # A. 숫자
 "coex-hall-a-v01": ("A", "normalized", "보정값 472.4×236.2ft 채택(144.0×72.0m 환산). 원문 값은 source_value에 유지.", None),
 "coex-hall-a-v02": ("A", "resolved_by_decision", "2026-11-05 결정 연결: 일반 천장고 7.5/9.0m(2024 CAD 범례와 일치), 천장 배너 설치 높이는 8.0m(coex-dwg-hall-a-banner-2024).", None),
 "coex-hall-c-v01": ("A", "resolved_by_decision", "2026-11-05 결정 연결: 2024 최신 CAD와 일치하는 2,572m² 채택. 2018 매뉴얼 2,592m²는 참고.", None),
 "coex-hall-c-v02": ("A", "normalized", "보정값 약 111,385ft² 채택(10,348m² 환산). 원문 111,600은 Hall A 환산값과 같아 오기로 판단.", None),
 "coex-hall-c-v03": ("A", "resolved_by_decision", "2026-11-05 결정 연결: 2024 최신 CAD 기준 다용도실 5실(23·46.17·58.2·61.94·61.94m²). 웹 '4개소'는 참고.", None),
 "coex-hall-the-platz-v01": ("A", "normalized", "보정값 23,939ft² 채택(2,224m² 환산, 쉼표 위치 오류).", None),
 "coex-hall-the-platz-v02": ("A", "normalized", "면적 87.5m² 채택(원문 ft² 942와 일치). 치수 15×6.5m는 확인 필요로 병기.", "Q11"),
 # B. 정보 없음
 "coex-amenities-v01": ("B", "answer_rule+inquiry", "2F~4F 운영시간은 '원문에 정보 없음'으로 답변.", "Q04"),
 "coex-amenities-v05": ("B", "answer_rule+inquiry", "'원문에 정보 없음'으로 답변.", "Q05"),
 "coex-hall-c-v04": ("B", "answer_rule+inquiry", "무주공간 범위를 단정하지 않음.", "Q06"),
 "coex-lease-procedure-v01": ("B", "inquiry", "다른 대관 유형은 확인 전까지 언급하지 않음.", "Q07"),
 "coex-lease-procedure-v04": ("B", "answer_rule+inquiry", "내부위원 역할을 추정해 답하지 않음.", "Q08"),
 "coex-parking-information-v01": ("B", "answer_rule+inquiry", "Hall C·D 적용 여부를 단정하지 않고 코엑스 확인을 안내.", "Q01"),
 "coex-parking-information-v04": ("B", "answer_rule+inquiry", "사전구매 주차권 기준으로 보인다는 추정임을 밝혀 답변.", "Q02"),
 "coex-parking-information-v05": ("B", "answer_rule", "'원문에 정보 없음'으로 답변. 요금 페이지는 다음 수집 후보.", None),
 "coex-rental-inquiry-v03": ("B", "answer_rule+inquiry", "해당 입력칸은 추정임을 밝혀 답변.", "Q10"),
 "coex-rental-inquiry-v04": ("B", "record_only", "양식을 제출하지 않으므로 기록만 유지.", None),
 # C. 최신성
 "coex-parking-information-v02": ("C", "recency_check", "답변에 '최신 공지 확인' 문구를 붙임.", "Q03"),
 "coex-lease-procedure-v05": ("C", "recency_check", "답변에 '연도별 공지 확인' 문구를 붙임.", "Q09"),
 # D. 답변 가이드
 "coex-facilities-information-v01": ("D", "no_action", "검산 일치. 조치 없음.", None),
 "coex-facilities-information-v03": ("D", "answer_rule", "THE PLATZ 임대문의는 회의실 경로로 구분해 안내.", None),
 "coex-hall-b-v01": ("D", "answer_rule", "S/S 포함 여부를 구분해 답변.", None),
 "coex-hall-d-v01": ("D", "answer_rule", "S/S 포함 여부를 구분해 답변.", None),
 "coex-hall-d-v02": ("D", "answer_rule", "수용인원은 '참고용'으로 답변.", None),
 "coex-hall-the-platz-v05": ("D", "answer_rule", "임대문의 경로(회의실)를 구분해 안내.", None),
 # E. 표기
 "coex-amenities-v02": ("E", "keep_source", "원문 유지.", None),
 "coex-facilities-information-v02": ("E", "keep_source", "원문 유지.", None),
 "coex-lease-procedure-v02": ("E", "keep_source", "원문 유지.", None),
 "coex-lease-procedure-v03": ("E", "keep_source", "원문 유지.", None),
 "coex-parking-information-v03": ("E", "keep_source", "원문 유지(청크에서는 v1.0부터 분리).", None),
 "coex-rental-inquiry-v01": ("E", "keep_source", "원문 유지. 청크에 검색용 동의어 '촬영' 안내 추가.", None),
 "coex-rental-inquiry-v02": ("E", "keep_source", "원문 유지.", None),
 # F. 구조 기록
 "coex-hall-a-v03": ("F", "record_only", "기록만 유지.", None),
 "coex-hall-b-v03": ("F", "record_only", "기록만 유지.", None),
 "coex-hall-c-v05": ("F", "record_only", "기록만 유지.", None),
 "coex-hall-d-v03": ("F", "record_only", "기록만 유지.", None),
 "coex-hall-the-platz-v06": ("F", "record_only", "기록만 유지.", None),
 "coex-hall-the-platz-v04": ("F", "record_only", "6열 정리 유지.", None),
 "coex-hall-the-platz-v03": ("F", "record_only", "기록만 유지.", None),
 # G. 향후 작업
 "coex-amenities-v03": ("G", "record_only", "기록만 유지.", None),
 "coex-amenities-v04": ("G", "future_work", "다음 작업: 층 지도 이미지 분석.", None),
 "coex-parking-information-v06": ("G", "future_work", "다음 작업: 주차 지도 이미지 분석.", None),
 "coex-facilities-information-v04": ("G", "record_only", "기록만 유지.", None),
 "coex-hall-b-v02": ("G", "future_work", "다음 작업: 2024 CAD 도면 값으로 천장고 보강 가능 여부 검토.", None),
 "coex-rental-inquiry-v05": ("G", "record_only", "기록만 유지.", None),
}

CHUNK_NOTES = {
 "coex-hall-a#03-spec-table": "규모(Ft) 원문 '42.4 > 472.4x236.2'는 표기 오류로 보이며 보정값은 472.4×236.2ft(144.0×72.0m 환산)입니다. 높이 7.5/9.0m는 일반 천장고(2024 CAD 범례와 일치)이고, 천장 배너 설치 높이는 8.0m 기준입니다(2024 CAD 천장 배너 위치도).",
 "coex-hall-c#03-spec-table": "전체 면적(Ft²) 원문 111,600은 Hall A 값과 같아 오기로 보이며 보정값은 약 111,385ft²(10,348m² 환산)입니다. C1 2,572m²는 2024 최신 CAD와 일치해 그대로 채택합니다(2018 매뉴얼 2,592m²는 참고).",
 "coex-hall-c#02-spec-detail": "다용도실은 2024 최신 CAD 기준 5실(23·46.17·58.2·61.94·61.94m²)로, 웹 원문 '4개소'와 다릅니다. 최신 CAD 기준으로 안내합니다.",
 "coex-hall-c#01-overview": "'무주공간'이 어느 구간인지는 원문에 없습니다. 특정 구간으로 단정하지 말고 코엑스 확인을 안내합니다.",
 "coex-hall-the-platz#03-spec-table": "도면기준 면적 ft² 원문 '2,3939'는 쉼표 위치 오류로 보이며 보정값은 23,939ft²입니다. 부속룸1은 면적 87.5m²(ft² 942와 일치)를 채택하며, 치수 15×6.5m는 면적과 맞지 않아 확인이 필요합니다.",
 "coex-parking-information#03-truck-free-parking": "이 기준은 원문 소제목상 Hall A,B(1층)에만 적혀 있으며, Hall C,D(3층)에도 적용되는지는 원문에 없습니다. 단정하지 말고 코엑스 확인을 안내합니다. 'QR 코드 배치 예정'은 원문의 '예정' 표현이라 현재 배치 여부는 최신 공지 확인이 필요합니다.",
 "coex-parking-information#05-parking-pass-prepurchase": "'3일 이상 연속된 일자만 가능'의 대상은 문맥상 사전구매 주차권으로 보이나 원문에 명시되어 있지 않습니다. 주차 요금·할인 금액은 원문에 정보가 없습니다.",
 "coex-amenities#02-info-desk": "종합안내데스크 운영시간은 원문에 정보가 없습니다.",
 "coex-amenities#03-medical-room": "의무실 운영시간은 원문에 정보가 없습니다.",
 "coex-amenities#06-accessible-restroom": "운영시간 '오전 8시 30분 ~ 오후 6시'는 원문에서 1F 항목에만 적혀 있습니다.",
 "coex-amenities#07-accessible-restroom": "2F~4F 장애인 화장실 운영시간은 원문에 정보가 없습니다(1F 운영시간을 그대로 적용해 답하지 말 것).",
 "coex-lease-procedure#04-step3-review": "내부위원(2명)의 역할 칸은 원문에서 비어 있습니다. 역할을 추정해 답하지 않습니다.",
 "coex-lease-procedure#02-step1-application": "실제 접수일은 연도별로 코엑스 홈페이지 공지사항 확인이 필요합니다(최신성).",
 "coex-rental-inquiry#03-form-fields": "'쵤영'은 원문 오타이며 '촬영'을 뜻합니다(촬영/제작발표회).",
 "coex-rental-inquiry#01-notices": "'참고사항' 란은 양식에 같은 이름의 칸이 없습니다. '기타 희망일자 및 요청사항' 또는 '행사소개 및 특이사항 기재' 칸으로 보이나 확인이 필요합니다.",
}

def setv(obj, value, status, note):
    obj["normalized_value"] = value
    obj["validation_status"] = status
    obj["validation_note"] = note

def patch_structured(did, sd):
    if did == "coex-hall-a":
        u = sd["spec_units"][0]
        setv(u["dim_ft"], [472.4, 236.2], "normalized_by_decision",
             "원문 '42.4 > 472.4x236.2'. 144.0×72.0m 환산값 472.4×236.2ft를 보정값으로 채택(2026-11-16 사용자 승인).")
        setv(u["height_m"], [7.5, 9.0], "resolved_by_decision",
             "일반 천장고 7.5/9.0m(2024 CAD 평면도·천장평면도 범례와 일치). 천장 배너 설치 높이는 8.0m(coex-dwg-hall-a-banner-2024, 2026-11-05 결정).")
    elif did == "coex-hall-c":
        for u in sd["spec_units"]:
            if u["unit"].startswith("C (1+2+3+4)"):
                setv(u["area_ft2"], 111385, "normalized_by_decision",
                     "원문 111,600은 Hall A(10,368m²) 환산값과 같음. 10,348m² 환산 약 111,385ft²를 보정값으로 채택(2026-11-16 사용자 승인).")
            if u["unit"] == "C1":
                setv(u["area_m2"], 2572, "resolved_by_decision",
                     "2024 최신 CAD(coex-dwg-hall-c-floor-2024)와 일치하는 2,572m² 채택(2026-11-05 결정). 2018 매뉴얼 36×72m=2,592m²는 참고.")
        ur = sd["attributes"]["utility_room"]
        setv(ur, 5, "resolved_by_decision",
             "웹 원문 '4개소'. 2024 최신 CAD 기준 5실(23·46.17·58.2·61.94·61.94m²) 채택(2026-11-05 결정, coex-dwg-hall-c-floor-2024).")
    elif did == "coex-hall-the-platz":
        for u in sd["spec_units"]:
            if u["unit"].startswith("The PLATZ"):
                setv(u["area_ft2"], 23939, "normalized_by_decision",
                     "원문 '2,3939'는 쉼표 위치 오류. 2,224m² 환산 23,939ft² 채택(2026-11-16 사용자 승인).")
            if u["unit"] == "부속룸1":
                setv(u["area_m2"], 87.5, "normalized_by_decision",
                     "원문 ft² 942와 일치하는 87.5m² 채택(2026-11-16 사용자 승인). 치수 15×6.5m(=97.5m²)는 확인 필요.")
                u["dim_m"]["validation_status"] = "needs_review"
                u["dim_m"]["validation_note"] = "15×6.5m=97.5m²로 채택 면적 87.5m²와 맞지 않음. 실제 치수 코엑스 확인 필요(문의 Q11)."

seen = set()
changes = {}
for fn in sorted(os.listdir(D)):
    if not fn.endswith(".json"):
        continue
    did = fn[:-5]
    p = os.path.join(D, fn)
    d = json.load(open(p, encoding="utf-8"))
    d["metadata"]["version"] = VER
    d["metadata"]["v1_1_note"] = f"{DATE} 원문 오류 45건 정리 반영. raw 원문 변경 없음."
    for v in d.get("validation_issues", []):
        g, st, res, q = R[v["issue_id"]]
        seen.add(v["issue_id"])
        v.update(group=g, group_label=GROUPS[g], resolution_status=st, resolution=res, resolved_at=DATE)
        if q:
            v["inquiry_id"] = q
    patch_structured(did, d["structured_data"])
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # chunks
    jp = os.path.join(D, did + ".jsonl")
    out = []
    for line in open(jp, encoding="utf-8"):
        c = json.loads(line)
        c["version"] = VER
        if c["chunk_id"] in CHUNK_NOTES:
            c["content"] = c["content"].rstrip() + "\n" + TAG + CHUNK_NOTES[c["chunk_id"]]
            changes.setdefault(did, []).append(c["chunk_id"])
        out.append(json.dumps(c, ensure_ascii=False))
    open(jp, "w", encoding="utf-8").write("\n".join(out) + "\n")

    # md: version + 보정 내역 섹션
    mp = os.path.join(D, did + ".md")
    md = open(mp, encoding="utf-8").read().replace("version: v1.0", "version: v1.1", 1)
    rows = [v for v in d.get("validation_issues", [])]
    sec = ["## 5-1. v1.1 보정 내역 (2026-11-16, 원문 아님)", "",
           "원문(raw)은 바꾸지 않았고, 아래 처리 결과를 정제본·청크에 반영했습니다.", "",
           "| 이슈 | 묶음 | 처리 | 내용 | 문의 |", "| --- | --- | --- | --- | --- |"]
    for v in rows:
        sec.append(f"| {v['issue_id']} | {v['group']}. {v['group_label']} | {v['resolution_status']} | {v['resolution']} | {v.get('inquiry_id','')} |")
    if did in changes:
        sec += ["", "보정 안내 문구를 붙인 청크: " + ", ".join(f"`{x}`" for x in changes[did])]
    sec = "\n".join(sec) + "\n\n"
    anchor = "## 6. 관련 문서"
    assert anchor in md, did
    md = md.replace(anchor, sec + anchor, 1)
    open(mp, "w", encoding="utf-8").write(md)

missing = set(R) - seen
assert not missing, missing
assert len(seen) == 45, len(seen)
assert set(CHUNK_NOTES) == {c for v in changes.values() for c in v}, set(CHUNK_NOTES) ^ {c for v in changes.values() for c in v}

# all_chunks
with open(os.path.join(OUT, "all_chunks.jsonl"), "w", encoding="utf-8") as f:
    for fn in sorted(os.listdir(D)):
        if fn.endswith(".jsonl"):
            f.write(open(os.path.join(D, fn), encoding="utf-8").read())

# manifest
mp = os.path.join(OUT, "master_manifest.json")
m = json.load(open(mp, encoding="utf-8"))
m["version"] = VER
m["generated_at"] = DATE
for doc in m["documents"]:
    doc["version"] = VER
m["files"]["changelog"] = "CHANGELOG_v1.1.md"
m["files"]["inquiry_list"] = "코엑스_문의목록_20261116.md"
m["v1_1"] = {"date": DATE, "base": "v1.0 (2026-11-02)", "issues_processed": 45,
             "by_group": {g: sum(1 for x in R.values() if x[0] == g) for g in GROUPS},
             "chunks_with_note": sorted(CHUNK_NOTES), "raw_changed": False, "chunk_count_changed": False}
json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("ok", {g: sum(1 for x in R.values() if x[0] == g) for g in GROUPS}, len(CHUNK_NOTES))
