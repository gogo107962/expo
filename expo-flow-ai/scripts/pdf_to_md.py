"""PDF → 정제본 md(머리말 v1 + <!-- p.N --> 쪽 표시) 초안 생성기.

    python scripts/pdf_to_md.py <pdf> <doc_id> --title "제목" --doc-type 매뉴얼 --audience 참가업체,시공업체 \
        --stage "신청 승인 후" --topics 비상,화재 --source-url URL --source-posted 2024-01 [--ocr] [--tessdata DIR]

- 텍스트 레이어가 있는 쪽은 그대로 옮기고(줄바꿈만 정리), 없는 쪽은 --ocr 이면 tesseract(kor+eng)로 읽어
  '[OCR 전사 · 검토 전]' 표시를 붙인다. OCR 쪽은 build_db가 content_type=OCR 로 적재해 검색에서 뺀다(검수 후 사람 전사로 승격).
- 이 스크립트는 '초안'을 만든다. 표·도면·그림 글자는 사람이 원본을 보고 다듬어야 한다(README의 전사 규칙).
"""
import argparse
import os
import re
import subprocess
import tempfile

from pypdf import PdfReader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "data", "sources", "coex", "library", "정제본")


def clean_text(t: str) -> str:
    t = t.replace("\x00", "")
    # 글자마다 공백이 낀 추출본('전 시 장')만 붙인다. 정상 문장은 건드리지 않는다(한글-공백-한글 비율로 판단).
    pairs = len(re.findall(r"[가-힣] [가-힣]", t)); hangul = len(re.findall(r"[가-힣]", t))
    if hangul and pairs / hangul > 0.45:
        t = re.sub(r"(?<=[가-힣])\s(?=[가-힣])", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def ocr_page(pdf, page, tessdata):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "220", "-f", str(page), "-l", str(page), "-png", pdf, os.path.join(d, "p")], check=True)
        png = next(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".png"))
        env = dict(os.environ, TESSDATA_PREFIX=tessdata) if tessdata else os.environ
        r = subprocess.run(["tesseract", png, "-", "-l", "kor+eng", "--psm", "6"], capture_output=True, text=True, env=env)
        return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf"); ap.add_argument("doc_id")
    ap.add_argument("--title", required=True); ap.add_argument("--doc-type", default="매뉴얼")
    ap.add_argument("--audience", default="참가업체"); ap.add_argument("--stage", default="신청 승인 후 (행사 준비)")
    ap.add_argument("--topics", default=""); ap.add_argument("--halls", default="A, B, C, D")
    ap.add_argument("--source-url", default="미확인"); ap.add_argument("--source-posted", default="미확인")
    ap.add_argument("--source-owner", default="코엑스"); ap.add_argument("--ocr", action="store_true"); ap.add_argument("--tessdata", default=None)
    ap.add_argument("--min-chars", type=int, default=40); ap.add_argument("--out", default=None)
    a = ap.parse_args()

    r = PdfReader(a.pdf)
    n = len(r.pages)
    lines, ocr_pages, empty_pages = [], [], []
    for i, pg in enumerate(r.pages, 1):
        t = clean_text(pg.extract_text() or "")
        if len(t.replace(" ", "")) < a.min_chars:
            if a.ocr:
                t = clean_text(ocr_page(a.pdf, i, a.tessdata))
                if len(t.replace(" ", "")) >= a.min_chars:
                    ocr_pages.append(i)
                    lines.append(f"\n<!-- p.{i} -->\n\n## {i}쪽 [OCR 전사 · 검토 전]\n\n{t}\n")
                    continue
            empty_pages.append(i)
            lines.append(f"\n<!-- p.{i} -->\n\n## {i}쪽 (그림만 있음 · 글자 없음)\n")
            continue
        lines.append(f"\n<!-- p.{i} -->\n\n## {i}쪽\n\n{t}\n")
    notes = []
    if ocr_pages:
        notes.append(f"OCR 전사 쪽 {ocr_pages} — 검색 제외, 사람 검수 후 승격")
    if empty_pages:
        notes.append(f"글자 없는 쪽 {empty_pages}")
    head = "\n".join([
        "---", f"doc_id: {a.doc_id}", f"title: {a.title}", f"source_file: {os.path.basename(a.pdf)}", f"source_owner: {a.source_owner}",
        f"doc_type: {a.doc_type}", f"audience: [{a.audience}]", f"stage: {a.stage}", f"topics: [{a.topics}]", f"halls: [{a.halls}]",
        f"source_url: {a.source_url}", f"source_posted: {a.source_posted}", f"source_version: {a.source_posted}", f"pages: {n}",
        "converted: 2026-11-10", "validation_status: 텍스트 추출본 · 원문 대조 전",
        "conversion_notes: scripts/pdf_to_md.py 자동 추출(초안). " + "; ".join(notes), "---", "", f"# {a.title}", ""])
    out = a.out or os.path.join(OUT_DIR, a.doc_id + ".md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines))
    print(f"{out}: {n}쪽, OCR {len(ocr_pages)}쪽, 빈 쪽 {len(empty_pages)}")


if __name__ == "__main__":
    main()
