"""서식 파일(.docx/.xlsx)에서 '기재 항목'(라벨)을 뽑아 data/sources/coex/library/_form_fields.json 에 저장한다.

    python scripts/extract_form_fields.py <코엑스 원본 폴더>   (예: …/코엑스/신청서 및 신고서 가 들어 있는 상위 폴더)

- 원본 서식 파일은 저장소에 넣지 않는다(팀 공유 zip). 이 스크립트가 만든 JSON(라벨 목록·sha256)만 저장소에 둔다.
- 라벨 판단: 표의 셀 또는 문단 중 짧고(≤ 20자) 값이 비어 있는 것, 또는 ':'로 끝나는 것. 사람이 보고 다듬을 초안이다.
- .hwp 는 여기서 다루지 않는다(소싱인마켓 hwp 2종은 정제본 텍스트에서 build_db가 직접 뽑는다).
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "sources", "coex", "library", "_form_fields.json")
MAN = os.path.join(ROOT, "data", "sources", "coex", "library", "_originals_manifest.json")

_SKIP = re.compile(r"^(코엑스|coex|www\.|135-|서울시|삼성동|담당|팀장|\d+\.?$|\(인\)|년\s*월\s*일|\d{4}\.\s*\.\s*\.)", re.I)


def _label(s):
    s = re.sub(r"\s+", " ", s or "").strip(" :：■□▪·-*")
    if not s or len(s) > 20 or _SKIP.search(s):
        return None
    if re.fullmatch(r"[\d\s.,()\-/]+", s):
        return None
    return s


def docx_fields(path):
    import docx
    d = docx.Document(path)
    labels, seen = [], set()

    def add(s):
        lab = _label(s)
        if lab and lab not in seen:
            seen.add(lab); labels.append(lab)
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells]
            for i, c in enumerate(cells):
                nxt = cells[i + 1] if i + 1 < len(cells) else ""
                if c and (not nxt or nxt == c or c.endswith((":", "："))):
                    add(c)
    for p in d.paragraphs:
        t = p.text.strip()
        if t.endswith((":", "：")) or re.match(r"^[■□▪]\s*\S", t):
            add(re.split(r"[:：]", t)[0])
    title = next((p.text.strip() for p in d.paragraphs if p.text.strip()), None)
    return title, labels


def xlsx_fields(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    labels, seen = [], set()
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            vals = [str(v).strip() if v is not None else "" for v in row]
            for i, v in enumerate(vals):
                nxt = vals[i + 1] if i + 1 < len(vals) else ""
                lab = _label(v) if v and (not nxt or v.endswith((":", "："))) else None
                if lab and lab not in seen:
                    seen.add(lab); labels.append(lab)
    return wb.worksheets[0].title, labels


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(folder):
    man = json.load(open(MAN, encoding="utf-8"))
    want = {f["sha256"]: f["path"] for f in man["files"] if f["group"] == "신청서 및 신고서"}
    out = {"note": "scripts/extract_form_fields.py 가 서식 파일에서 뽑은 기재 항목 초안(사람 검토 전). 키는 원본 sha256.", "forms": {}}
    for dirpath, _, files in os.walk(folder):
        for fn in files:
            p = os.path.join(dirpath, fn)
            if not fn.lower().endswith((".docx", ".xlsx")) or fn.startswith("~$"):
                continue
            h = sha256(p)
            if h not in want:
                continue
            try:
                title, labels = docx_fields(p) if fn.lower().endswith(".docx") else xlsx_fields(p)
            except Exception as e:  # 손상 파일 등
                out["forms"][h] = {"path": want[h], "error": f"{type(e).__name__}: {e}"}
                continue
            out["forms"][h] = {"path": want[h], "title": title, "fields": labels[:40]}
            print(f"{want[h]}: {len(labels)}개 — {', '.join(labels[:8])}")
    missing = [p for h, p in want.items() if h not in out["forms"]]
    if missing:
        print("원본을 찾지 못한 서식:", missing)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("→", OUT, len(out["forms"]), "건")


if __name__ == "__main__":
    main(sys.argv[1])
