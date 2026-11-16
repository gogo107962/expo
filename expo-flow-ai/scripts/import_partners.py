"""코엑스 전시장 등록업체(협력업체) 명단 엑셀 → data/sources/coex_partners_2026.json

    python scripts/import_partners.py [엑셀 경로]      # 기본: data/originals/coex-registered-firms-2026.xlsx

- 원본: 「2026년 코엑스 전시장 등록업체」 엑셀(업종별 시트 15개, 2026-11-16 사용자 제공).
- 옮기는 칸: 번호 · 회사명 · 영문회사명 · 전화 · 홈페이지. '해외마케팅 담당자' 칸(개인 이메일)은 옮기지 않는다.
- 값은 엑셀에 적힌 그대로 둔다(전화번호 표기도 고치지 않는다). 빈 칸은 빈 값.
- build_db 가 이 파일을 partners 표로 싣고, GET /api/partners 와 Library '협력업체 리스트'가 보여 준다.
"""
import hashlib
import json
import os
import sys

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "originals", "coex-registered-firms-2026.xlsx")
OUT = os.path.join(ROOT, "data", "sources", "coex_partners_2026.json")


def cell(v):
    return "" if v is None else str(v).strip()


def main():
    wb = openpyxl.load_workbook(SRC, data_only=True)
    cats = []
    for ws in wb.worksheets:
        if ws.title.strip() == "전체":      # 업종별 시트를 모은 시트 — 같은 내용이라 건너뛴다
            continue
        name = cell(ws.cell(2, 1).value).split(". ", 1)[-1]
        items = []
        for r in ws.iter_rows(min_row=4, values_only=True):
            if not r[1]:
                continue
            items.append({"no": cell(r[0]), "company": cell(r[1]), "company_en": cell(r[2]), "phone": cell(r[3]), "homepage": cell(r[4])})
        cats.append({"category": name, "sheet": ws.title.strip(), "items": items})
    # 같은 엑셀 안에서 '전체' 시트와 업종 시트의 표기가 다른 업체: 어느 쪽이 맞는지 고르지 않고 업종 시트 값을 싣되 다른 표기를 함께 적어 둔다
    diffs = []
    if "전체" in wb.sheetnames:
        allrows = {(cell(r[0]), cell(r[1])) for r in wb["전체"].iter_rows(values_only=True) if r[1] and r[0] and "-" in str(r[0])}
        mine = {(i["no"], i["company"]) for c in cats for i in c["items"]}
        only_all, only_cat = sorted(allrows - mine), sorted(mine - allrows)
        by_no = dict(only_all)
        for c in cats:
            for i in c["items"]:
                if (i["no"], i["company"]) in only_cat:
                    alt = by_no.get(i["no"]) or next((n for no, n in only_all if no.split("-")[0] == i["no"].split("-")[0] and no not in dict(only_cat)), "")
                    i["alt"] = alt
                    diffs.append({"category": c["category"], "no": i["no"], "company": i["company"], "all_sheet": alt})
    with open(SRC, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    out = {"title": cell(wb.worksheets[0].cell(1, 1).value) or "2026년 코엑스 전시장 등록업체", "source_file": os.path.basename(SRC), "source_sha256": sha,
           "note": "엑셀에 적힌 값 그대로. '해외마케팅 담당자' 칸(개인 이메일)은 싣지 않음.", "total": sum(len(c["items"]) for c in cats), "sheet_differences": diffs, "categories": cats}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{OUT}: {len(cats)}개 업종 · {out['total']}개사")
    for c in cats:
        print(f"  {c['category']}: {len(c['items'])}")


if __name__ == "__main__":
    main()
