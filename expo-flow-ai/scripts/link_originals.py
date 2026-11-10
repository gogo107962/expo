"""원문 파일(PDF·HWP·DOCX 등)을 Library '원문 열기'에 연결한다.

    python scripts/link_originals.py <팀 공유 폴더> [<폴더2> ...]
      예) python scripts/link_originals.py "C:\\Users\\User\\Downloads\\OneDrive_2026-11-10"

- expo.db documents.source_file(파일명)과 같은 이름의 파일을 폴더들에서 찾아 data/originals/<doc_id>.<ext> 로 복사하고
  data/originals/_index.json 에 {doc_id: {file, name, bytes, sha256}} 를 적는다.
- data/originals/ 는 2026-11-10부터 저장소에 들어 있다(36건, 배포본 Library에서도 원문이 열리게). 이 스크립트는 원문이 추가·교체됐을 때
  다시 돌려 그 폴더를 갱신하는 용도다. 서버는 _index.json 만 읽는다.
- 같은 이름이 여러 개면 '사본'이 아닌 것을 고르고, 그래도 여럿이면 첫 번째를 쓰고 경고한다.
- 인자로 zip 파일을 줘도 되고, 폴더 안에 있는 zip(예: OneDrive_2026-11-10.zip)도 풀지 않고 그대로 뒤진다.
- 인자를 안 주면 내 PC의 Downloads·Desktop·Documents 를 뒤진다.
"""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import zipfile

ROOT = os.environ.get("EXPO_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "db", "expo.db")
OUT = os.path.join(ROOT, "data", "originals")
EXTS = (".pdf", ".hwp", ".hwpx", ".docx", ".xlsx", ".pptx", ".png", ".jpg", ".jpeg")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _zip_name(info):
    """zip 안 한글 파일명: UTF-8 표시가 없으면 cp437로 읽힌 것을 cp949로 되돌린다."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _scan_zip(path, found):
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        return
    for info in z.infolist():
        name = _zip_name(info)
        if not info.is_dir() and name.lower().endswith(EXTS):
            found.setdefault(os.path.basename(name), []).append((path, info, name))


def _copy(src, dst):
    if isinstance(src, tuple):   # (zip 경로, ZipInfo, 이름)
        with zipfile.ZipFile(src[0]) as z, z.open(src[1]) as f, open(dst, "wb") as g:
            shutil.copyfileobj(f, g)
    else:
        shutil.copyfile(src, dst)


def _label(src):
    return f"{os.path.basename(src[0])}!{src[2]}" if isinstance(src, tuple) else src


def main(folders):
    found = {}
    for folder in folders:
        if os.path.isfile(folder) and folder.lower().endswith(".zip"):
            _scan_zip(folder, found)
            continue
        for d, dirs, files in os.walk(folder):
            dirs[:] = [x for x in dirs if x not in (".git", "node_modules", "originals", "__pycache__", "AppData")]
            for fn in files:
                if fn.lower().endswith(EXTS):
                    found.setdefault(fn, []).append(os.path.join(d, fn))
                elif fn.lower().endswith(".zip") and os.path.getsize(os.path.join(d, fn)) > 1_000_000:
                    _scan_zip(os.path.join(d, fn), found)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT doc_id, source_file, title FROM documents WHERE source_file IS NOT NULL").fetchall()
    os.makedirs(OUT, exist_ok=True)
    idx_path = os.path.join(OUT, "_index.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    linked = missing = 0
    for doc_id, sf, title in rows:
        base = os.path.basename(sf.replace("\\", "/"))
        base = re.sub(r"\s+p\.\d+$", "", base)   # 'Hall_A-cad-2024년.pdf p.1' 처럼 쪽 표시가 붙은 경우
        cands = found.get(base)
        if not cands:
            if base.lower().endswith(EXTS):
                missing += 1
            continue
        pick = sorted(cands, key=lambda p: ("사본" in _label(p), isinstance(p, tuple), len(_label(p))))[0]
        ext = os.path.splitext(base)[1].lower()
        dst = os.path.join(OUT, doc_id + ext)
        _copy(pick, dst)
        sizes = {(c[1].file_size if isinstance(c, tuple) else os.path.getsize(c)) for c in cands}
        if len(sizes) > 1:
            print(f"[경고] 같은 이름인데 크기가 다른 파일이 여러 개 → {_label(pick)} 사용: {base}")
        idx[doc_id] = {"file": doc_id + ext, "name": base, "bytes": os.path.getsize(dst), "sha256": sha256(dst)}
        linked += 1
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)
    print(f"연결 {linked}건, 폴더에서 못 찾은 원문 파일 {missing}건 → {idx_path} (총 {len(idx)}건)")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        home = os.path.expanduser("~")
        args = [p for p in (os.path.join(home, x) for x in ("Downloads", "Desktop", "Documents")) if os.path.isdir(p)]
        print("찾는 곳:", ", ".join(args))
    main(args)
