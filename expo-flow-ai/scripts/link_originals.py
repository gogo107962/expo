"""원문 파일(PDF·HWP·DOCX 등)을 Library '원문 열기'에 연결한다.

    python scripts/link_originals.py <팀 공유 폴더> [<폴더2> ...]
      예) python scripts/link_originals.py "C:\\Users\\User\\Downloads\\OneDrive_2026-11-10"

- expo.db documents.source_file(파일명)과 같은 이름의 파일을 폴더들에서 찾아 data/originals/<doc_id>.<ext> 로 복사하고
  data/originals/_index.json 에 {doc_id: {file, name, bytes, sha256}} 를 적는다.
- data/originals/ 는 저장소에 넣지 않는다(.gitignore). 팀원마다 이 스크립트를 한 번 돌리면 된다. 서버는 _index.json 만 읽는다.
- 같은 이름이 여러 개면 '사본'이 아닌 것을 고르고, 그래도 여럿이면 첫 번째를 쓰고 경고한다.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "db", "expo.db")
OUT = os.path.join(ROOT, "data", "originals")
EXTS = (".pdf", ".hwp", ".hwpx", ".docx", ".xlsx", ".pptx", ".png", ".jpg", ".jpeg")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(folders):
    found = {}
    for folder in folders:
        for d, _, files in os.walk(folder):
            for fn in files:
                if fn.lower().endswith(EXTS):
                    found.setdefault(fn, []).append(os.path.join(d, fn))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT doc_id, source_file, title FROM documents WHERE source_file IS NOT NULL").fetchall()
    os.makedirs(OUT, exist_ok=True)
    idx_path = os.path.join(OUT, "_index.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    linked = missing = 0
    for doc_id, sf, title in rows:
        base = os.path.basename(sf.replace("\\", "/"))
        cands = found.get(base)
        if not cands:
            if base.lower().endswith(EXTS):
                missing += 1
            continue
        pick = sorted(cands, key=lambda p: ("사본" in p, len(p)))[0]
        if len(cands) > 1 and not all(sha256(c) == sha256(pick) for c in cands):
            print(f"[경고] 같은 이름 여러 개(내용 다름) → {pick} 사용: {base}")
        ext = os.path.splitext(base)[1].lower()
        dst = os.path.join(OUT, doc_id + ext)
        shutil.copyfile(pick, dst)
        idx[doc_id] = {"file": doc_id + ext, "name": base, "bytes": os.path.getsize(dst), "sha256": sha256(dst)}
        linked += 1
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)
    print(f"연결 {linked}건, 폴더에서 못 찾은 원문 파일 {missing}건 → {idx_path} (총 {len(idx)}건)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    main(sys.argv[1:])
