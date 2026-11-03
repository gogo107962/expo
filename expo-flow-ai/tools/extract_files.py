"""원본 파일 → 텍스트 추출 (PDF·HWP·XLSX·DOCX·ZIP·이미지 OCR).

python tools/extract_files.py <원본 폴더> <출력 json> [tessdata 폴더]
- PDF: pdftotext -layout 쪽별
- HWP(5.0): OLE 복합문서 직접 해석 → BodyText 섹션(deflate) 레코드의 PARA_TEXT, 없으면 PrvText
- XLSX: openpyxl 시트별 탭 구분 / DOCX: word/document.xml 문단
- ZIP: 안의 파일을 같은 방식으로
- 이미지: tesseract kor+eng (자동 인식 → '검증 필요')
"""
import io
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
import zlib
import hashlib
from xml.etree import ElementTree as ET


# ---------------------------------------------------------------- OLE(CFB) 최소 구현
class CFB:
    def __init__(self, data):
        self.d = data
        if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            raise ValueError("OLE 아님")
        self.ss = 1 << struct.unpack_from("<H", data, 30)[0]
        self.mss = 1 << struct.unpack_from("<H", data, 32)[0]
        nfat = struct.unpack_from("<I", data, 44)[0]
        self.dir0 = struct.unpack_from("<I", data, 48)[0]
        self.cutoff = struct.unpack_from("<I", data, 56)[0]
        self.minifat0 = struct.unpack_from("<I", data, 60)[0]
        difat0, ndifat = struct.unpack_from("<II", data, 68)
        difat = list(struct.unpack_from("<109I", data, 76))
        s = difat0
        for _ in range(ndifat):
            sec = self.sec(s)
            vals = struct.unpack_from(f"<{self.ss // 4}I", sec)
            difat += vals[:-1]
            s = vals[-1]
        self.fat = []
        for s in difat[:nfat]:
            if s >= 0xFFFFFFFA:
                continue
            self.fat += struct.unpack_from(f"<{self.ss // 4}I", self.sec(s))
        dirdata = self.chain(self.dir0)
        self.entries = []
        for i in range(len(dirdata) // 128):
            e = dirdata[i * 128:(i + 1) * 128]
            nl = struct.unpack_from("<H", e, 64)[0]
            name = e[:max(0, nl - 2)].decode("utf-16le", "ignore")
            typ = e[66]
            left, right, child = struct.unpack_from("<III", e, 68)
            start, size = struct.unpack_from("<IQ", e, 116)
            self.entries.append({"name": name, "type": typ, "left": left, "right": right, "child": child, "start": start, "size": size & 0xFFFFFFFF})
        root = self.entries[0]
        self.ministream = self.chain(root["start"])[:root["size"]] if root["start"] < 0xFFFFFFFA else b""
        self.minifat = []
        if self.minifat0 < 0xFFFFFFFA:
            mf = self.chain(self.minifat0)
            self.minifat = list(struct.unpack_from(f"<{len(mf) // 4}I", mf))
        self.paths = {}
        self._walk(root["child"], "")

    def sec(self, n):
        o = (n + 1) * self.ss
        return self.d[o:o + self.ss]

    def chain(self, s):
        out, seen = bytearray(), set()
        while s < 0xFFFFFFFA and s not in seen and s < len(self.fat):
            seen.add(s)
            out += self.sec(s)
            s = self.fat[s]
        return bytes(out)

    def minichain(self, s):
        out, seen = bytearray(), set()
        while s < 0xFFFFFFFA and s not in seen and s < len(self.minifat):
            seen.add(s)
            out += self.ministream[s * self.mss:(s + 1) * self.mss]
            s = self.minifat[s]
        return bytes(out)

    def _walk(self, i, prefix):
        if i == 0xFFFFFFFF or i >= len(self.entries):
            return
        e = self.entries[i]
        self._walk(e["left"], prefix)
        p = prefix + e["name"]
        if e["type"] == 1:
            self._walk(e["child"], p + "/")
        elif e["type"] == 2:
            self.paths[p] = e
        self._walk(e["right"], prefix)

    def read(self, path):
        e = self.paths[path]
        data = self.minichain(e["start"]) if e["size"] < self.cutoff else self.chain(e["start"])
        return data[:e["size"]]


EXT_CTRL = set(range(1, 4)) | set(range(11, 19)) | set(range(21, 24))
INL_CTRL = {4, 5, 6, 7, 8, 9, 19, 20}


def hwp_text(data):
    c = CFB(data)
    hdr = c.read("FileHeader")
    flags = struct.unpack_from("<I", hdr, 36)[0]
    compressed, encrypted = flags & 1, flags & 2
    secs = sorted([p for p in c.paths if p.startswith("BodyText/Section")], key=lambda p: int(re.sub(r"\D", "", p) or 0))
    paras = []
    if not encrypted:
        for p in secs:
            raw = c.read(p)
            if compressed:
                try:
                    raw = zlib.decompress(raw, -15)
                except zlib.error:
                    continue
            i = 0
            while i + 4 <= len(raw):
                h = struct.unpack_from("<I", raw, i)[0]
                tag, size = h & 0x3FF, (h >> 20) & 0xFFF
                i += 4
                if size == 0xFFF:
                    size = struct.unpack_from("<I", raw, i)[0]
                    i += 4
                rec = raw[i:i + size]
                i += size
                if tag == 67:  # HWPTAG_PARA_TEXT
                    chars = struct.unpack_from(f"<{len(rec) // 2}H", rec)
                    out, k = [], 0
                    while k < len(chars):
                        ch = chars[k]
                        if ch < 32:
                            if ch in EXT_CTRL or ch in INL_CTRL:
                                if ch == 9:
                                    out.append("\t")
                                k += 8
                                continue
                            if ch in (10, 13):
                                out.append("\n")
                            k += 1
                            continue
                        out.append(chr(ch))
                        k += 1
                    t = "".join(out).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace").strip()  # 서로게이트 쌍 결합
                    if t:
                        paras.append(t)
    body = "\n".join(paras)
    prv = ""
    if "PrvText" in c.paths:
        prv = c.read("PrvText").decode("utf-16le", "ignore").strip("\x00").strip()
    return body, prv, bool(encrypted)


def pdf_pages(path):
    n = 0
    try:
        info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
        n = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    except Exception:
        pass
    pages = []
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), path, "-"], capture_output=True, text=True, timeout=120).stdout
        pages.append({"page": p, "text": t.replace("\x0c", "").rstrip()})
    return pages


def xlsx_sheets(data):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows(values_only=True):
            vals = ["" if v is None else str(v) for v in r]
            while vals and not vals[-1]:
                vals.pop()
            if any(vals):
                rows.append("\t".join(vals))
        out.append({"sheet": ws.title, "text": "\n".join(rows)})
    return out


def docx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    x = ET.fromstring(z.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = ["".join(t.text or "" for t in p.iter("{%s}t" % ns["w"])) for p in x.iter("{%s}p" % ns["w"])]
    return "\n".join(p for p in paras if p.strip())


def ocr(path, tess):
    try:
        r = subprocess.run(["tesseract", "--tessdata-dir", tess, path, "-", "-l", "kor+eng", "--psm", "3"], capture_output=True, text=True, timeout=180)
        return re.sub(r"\n{3,}", "\n\n", r.stdout).strip()
    except Exception as e:
        return f"(OCR 실패: {e})"


def extract(name, data, tmpdir, tess):
    ext = name.rsplit(".", 1)[-1].lower()
    rec = {"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "ext": ext}
    try:
        if ext == "pdf":
            p = os.path.join(tmpdir, "x.pdf")
            open(p, "wb").write(data)
            rec["pages"] = pdf_pages(p)
            rec["method"] = "pdftotext"
            rec["image_only_pages"] = [x["page"] for x in rec["pages"] if len(x["text"].strip()) < 20]
        elif ext == "hwp":
            body, prv, enc = hwp_text(data)
            rec.update({"text": body, "prvtext": prv, "encrypted": enc, "method": "HWP5 레코드(PARA_TEXT) 직접 해석"})
        elif ext == "xlsx":
            rec["sheets"] = xlsx_sheets(data)
            rec["method"] = "openpyxl"
        elif ext == "docx":
            rec["text"] = docx_text(data)
            rec["method"] = "docx XML"
        elif ext == "zip":
            z = zipfile.ZipFile(io.BytesIO(data))
            rec["members"] = []
            for n in z.namelist():
                if n.endswith("/"):
                    continue
                try:
                    nm = n.encode("cp437").decode("cp949")
                except Exception:
                    nm = n
                rec["members"].append(extract(nm, z.read(n), tmpdir, tess))
            rec["method"] = "zip 내부 파일 추출"
        elif ext in ("png", "jpg", "jpeg", "gif", "webp", "bmp"):
            p = os.path.join(tmpdir, "x." + ext)
            open(p, "wb").write(data)
            rec["ocr"] = ocr(p, tess)
            rec["method"] = "OCR(tesseract kor+eng, 자동)"
        else:
            rec["method"] = "미지원 형식"
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"
    return rec


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    tess = sys.argv[3] if len(sys.argv) > 3 else "/usr/share/tesseract-ocr/5/tessdata"
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), "_tmp_extract")
    os.makedirs(tmp, exist_ok=True)
    res = {}
    files = [os.path.join(dp, f) for dp, _, fs in os.walk(src) for f in fs]
    for i, f in enumerate(sorted(files)):
        rel = os.path.relpath(f, src)
        if rel.startswith("_") or rel.endswith(".json"):
            continue
        res[rel] = extract(os.path.basename(f), open(f, "rb").read(), tmp, tess)
        if i % 25 == 0:
            print(i, rel, flush=True)
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    open(out, "w", encoding="utf-8", errors="replace").write(txt)
    print("done", len(res))
