"""제출 전 점검: 참가사가 올린 서류(데모 양식)를 읽어, 정해 둔 기준으로 하나씩 확인한다.

- 기준은 data/precheck/<event>.json 에 있다(data/rules 에 두면 build_db가 행사 규칙 파일로 읽다가 멈춘다). 기준마다 근거 종류가 적혀 있다.
    basis="doc"  공식 문서에 있는 문장(source.quote)이 근거 — 인용문은 DB 조각에 그대로 있다(tests에서 확인)
    basis="demo" 공식 문서에 없어 팀이 임의로 정한 데모 기준
    infer=true   문서 문장을 해석·계산한 것(예: 'D-3주' → 날짜)
- 양식(칸 구성)은 실제 EMS·hwp 양식이 아니라 데모용이다. "칸 이름: 값" 줄을 읽는다.
- LLM을 쓰지 않는다. 같은 파일이면 언제나 같은 결과가 나온다.
- 이 점검은 '제출 전 점검'이다. 주최사·코엑스의 공식 접수·승인이 아니며 EMS 제출 상태를 알지 못한다.
"""
import base64
import datetime
import io
import json
import os
import re
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAX_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED = 3 * 1024 * 1024      # DOCX 안의 document.xml을 풀었을 때 크기 상한(압축 폭탄 방지 — 199KB 파일이 200MB로 풀리는 것을 2026-11-17에 재현)
MAX_PDF_PAGES = 60
MAX_LINES = 20_000                  # 양식에서 읽는 줄 수 상한
MAX_LINE = 4_000                    # 한 줄 길이 상한
MAX_TEXT = 400_000                  # 뽑은 글이 이보다 길면 양식 서류가 아니다
_EMPTY = {"", "-", "–", "없음", "해당 없음", "해당없음", "미정", "x", "X"}


def load(event_id):
    p = os.path.join(ROOT, "data", "precheck", f"{event_id}.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ── DOCX 글 뽑기: 정규식의 '.*?'·'[^>]+'는 닫는 꼬리표가 없는 글에서 글자 수의 제곱만큼 느려진다
#    (300KB짜리 '<w:tr>' 반복만으로 20초 넘게 멈추는 것을 2026-11-17에 재현). 아래는 모두 한 번 훑는 방식이다.
def _strip_tags(x):
    parts = x.split("<")
    out = [parts[0]]
    for p in parts[1:]:
        k = p.find(">")
        out.append(p[k + 1:] if k >= 0 else "")      # 닫히지 않은 '<…'는 버린다
    return "".join(out)


def _blocks(x, tag):
    """x 안의 <tag …>…</tag> 구간을 차례로 (앞쪽 글, 구간) 으로 돌려준다. 닫는 꼬리표가 없으면 거기서 멈추고 나머지를 앞쪽 글로 준다."""
    open_, close = "<" + tag, "</" + tag + ">"
    pos, n = 0, len(x)
    while pos < n:
        i = x.find(open_, pos)
        while i >= 0 and x[i + len(open_):i + len(open_) + 1] not in (" ", ">"):      # <w:trPr> 같은 다른 꼬리표는 건너뛴다
            i = x.find(open_, i + len(open_))
        if i < 0:
            break
        j = x.find(close, i)
        if j < 0:
            break
        yield x[pos:i], x[i:j + len(close)]
        pos = j + len(close)
    yield x[pos:], None


_BREAK = re.compile(r"</w:p>|<w:br ?/>")


def _docx_text(xml):
    out = []
    for before, row in _blocks(xml, "w:tr"):
        out.append(_strip_tags(_BREAK.sub("\n", before)))
        if row is None:
            continue
        cells = []
        for _, cell in _blocks(row, "w:tc"):
            if cell is not None:
                cells.append(" ".join(_strip_tags(_BREAK.sub(" ", cell)).split()))
        # 표의 한 줄은 '칸 이름 | 값' — 칸 안의 줄바꿈은 띄어쓰기로, 첫 칸과 나머지 칸 사이는 ':' 로
        out.append("\n" + (cells[0] + ": " + " ".join(cells[1:]) if len(cells) > 1 else " ".join(cells)) + "\n")
    txt = "".join(out)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        txt = txt.replace(a, b)
    if len(txt) > MAX_TEXT:
        raise ValueError("파일 안의 글이 너무 많아요. 양식 서류가 맞는지 확인해 주세요.")
    return txt


def extract_text(filename, data):
    """PDF(글자 PDF)·DOCX·TXT에서 글을 뽑는다. 그림으로 된 PDF(스캔본)는 읽지 못한다."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        pages = PdfReader(io.BytesIO(data)).pages
        if len(pages) > MAX_PDF_PAGES:
            raise ValueError(f"PDF 쪽수가 너무 많아요({len(pages)}쪽). 양식 서류는 {MAX_PDF_PAGES}쪽까지 읽어요.")
        out, n = [], 0
        for pg in pages:
            t = pg.extract_text() or ""
            n += len(t)
            if n > MAX_TEXT:
                raise ValueError("파일 안의 글이 너무 많아요. 양식 서류가 맞는지 확인해 주세요.")
            out.append(t)
        return "\n".join(out)
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > MAX_UNZIPPED:      # 풀기 전에 크기부터 본다
                raise ValueError("파일을 풀었을 때 크기가 너무 커요. 양식 서류가 맞는지 확인해 주세요.")
            with z.open("word/document.xml") as fh:
                raw = fh.read(MAX_UNZIPPED + 1)                              # 헤더에 적힌 크기가 거짓이어도 여기서 멈춘다
            if len(raw) > MAX_UNZIPPED:
                raise ValueError("파일을 풀었을 때 크기가 너무 커요. 양식 서류가 맞는지 확인해 주세요.")
            xml = raw.decode("utf-8", "replace")
        return _docx_text(xml)
    if ext in (".txt", ".md", ".csv", ""):
        return data.decode("utf-8", "replace")
    raise ValueError(f"읽을 수 없는 파일 형식이에요({ext}). PDF·DOCX·TXT만 읽어요.")


def parse_fields(text, names):
    """'칸 이름: 값' 줄에서 값을 읽는다. 정해 둔 칸 이름(names)만 받는다."""
    norm = lambda s: re.sub(r"[\s·]", "", s or "")
    want = {norm(n): n for n in names}
    out = {}
    for line in (text or "")[:MAX_TEXT].splitlines()[:MAX_LINES]:
        if len(line) > MAX_LINE:      # 양식의 한 칸이 이렇게 길 수는 없다(느린 입력을 미리 거른다)
            continue
        line = line.strip(" \t:：|")
        m = re.search(r"[:：]", line)
        if not m:
            continue
        parts = [line[:m.start()].strip(), line[m.end():].strip()]
        if len(parts) != 2:
            continue
        key = want.get(norm(parts[0]))
        if key and key not in out:
            out[key] = parts[1].strip(" :：|").strip()
    return out


def _filled(v):
    return bool(v) and v.strip() not in _EMPTY


def _num(v):
    m = re.search(r"-?\d+(?:\.\d+)?", (v or "").replace(",", ""))
    return float(m.group(0)) if m else None


def _date(v, year):
    v = v or ""
    m = re.search(r"(20\d{2})[-./년]\s*(\d{1,2})[-./월]\s*(\d{1,2})", v)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.search(r"(\d{1,2})\s*[./월-]\s*(\d{1,2})", v)
        if not m:
            return None
        y, mo, d = year, int(m.group(1)), int(m.group(2))
    try:
        return datetime.date(y, mo, d)
    except ValueError:
        return None


def _cond_ok(c, f):
    w = c.get("when")
    if w and w["has"] not in (f.get(w["field"]) or ""):
        return False
    wf = c.get("when_filled")
    if wf and not _filled(f.get(wf)):
        return False
    return True


def _norm_co(s):
    return re.sub(r"\(주\)|㈜|주식회사|\s|[().,·]", "", s or "").lower()


def run(spec, type_id, filename, text, partners=None):
    """점검 결과를 돌려준다. status: ok(통과) · fail(고칠 항목) · warn(확인 필요) · info(안내) · skip(해당 없음)."""
    t = next((x for x in spec["types"] if x["id"] == type_id), None)
    if not t:
        raise ValueError("모르는 서류 종류예요.")
    f = parse_fields(text, t["fields"])
    open_d = datetime.date.fromisoformat(spec["open_date"])
    if not f:      # 칸을 하나도 읽지 못했으면 판정하지 않는다(빈 서류를 '통과'로 보이게 하지 않는다)
        raise ValueError("이 파일에서 양식의 칸을 읽지 못했어요. ‘칸 이름: 값’ 형식의 데모 양식(DOCX·글자 PDF·TXT)인지 확인해 주세요. 스캔한 그림 파일은 읽지 못해요.")
    res = []
    for c in t["checks"]:
        v = f.get(c.get("field") or "", "")
        kind, st, seen = c["kind"], "ok", v
        if not _cond_ok(c, f):
            st = "skip"
        elif kind == "notice":
            st = c.get("severity", "warn")
        elif kind == "req":
            ok = _filled(v) and (not c.get("also") or _filled(f.get(c["also"])))
            st = "ok" if ok else "fail"
        elif kind == "maxlen":
            st = "ok" if _filled(v) and len(v) <= c["n"] else ("skip" if not _filled(v) else "fail")
        elif kind == "regex":
            st = "ok" if re.search(c["re"], v or "") else "fail"
        elif kind == "ext":
            st = "ok" if os.path.splitext(v)[1].lower().lstrip(".") in c["allow"] else "fail"
        elif kind == "has":
            st = "ok" if any(w in (v or "") for w in c["words"]) else "fail"
        elif kind == "lacks":
            hit = [w for w in c["words"] if w in (v or "")]
            st, seen = ("fail", ", ".join(hit)) if hit else ("ok", v)
        elif kind == "flag":
            hit = [w for w in c["words"] if w in (v or "")]
            st, seen = ("fail", ", ".join(hit)) if hit else ("skip", v)
        elif kind == "max":
            n = _num(v)
            st = "fail" if n is None or n > c["n"] else "ok"
        elif kind == "min":
            n = _num(v)
            st = "fail" if n is None or n < c["n"] else "ok"
        elif kind == "integer":
            n = _num(v)
            st = "skip" if n == 0 else ("ok" if n is not None and n == int(n) else "fail")      # 0은 '신청 없음' — 다른 기준에서 본다
        elif kind == "enum":
            st = "ok" if any(re.sub(r"\s", "", x) in re.sub(r"\s", "", v or "") for x in c["values"]) else "fail"
        elif kind == "before":
            d = _date(v, open_d.year)
            limit = open_d - datetime.timedelta(days=c["days_before_open"])
            st = "fail" if d is None or d > limit else "ok"
        elif kind == "pair":
            hit = any(w in (v or "") for w in c["words"])
            st = "skip" if not hit else ("ok" if c["need_has"] in (f.get(c["need_field"]) or "") else "fail")
        elif kind == "count_match":      # 명단(쉼표·줄바꿈·가운뎃점으로 나눔)의 인원 수가 숫자 칸과 같은지
            names = [x for x in re.split(r"[,、/·\n]+", v or "") if x.strip()]
            n = _num(f.get(c["num_field"]))
            st, seen = ("ok" if n is not None and len(names) == int(n) else "fail"), f"명단 {len(names)}명 / {c['num_field']} {f.get(c['num_field']) or '—'}"
        elif kind == "ratio_max":        # 두 칸의 비(예: 중량 ÷ 바닥 접지 면적)가 n 이하인지
            a_, b_ = _num(v), _num(f.get(c["per_field"]))
            if a_ is None or not b_:
                st = "skip"              # 값이 없으면 다른 기준(칸을 적었는지)에서 잡는다
            else:
                st, seen = ("ok" if a_ / b_ <= c["n"] else "fail"), f"{c.get('ratio_label', '')}{a_ / b_:,.0f}{c.get('ratio_unit', '')} (= {v} ÷ {f.get(c['per_field'])})"
        elif kind == "atleast":          # 값이 n 이상이면 안내한다(아니면 해당 없음)
            n = _num(v)
            st = "fail" if n is not None and n >= c["n"] else "skip"
        elif kind == "row_parts":        # 명단의 줄마다 n개 항목(예: 성명 · 부서 · 직위)이 다 있는지. 줄은 '/'·줄바꿈·';', 항목은 '·'·','·'|'로 나눈다
            rows = [re.sub(r"^\s*\d+[.)]\s*", "", x).strip() for x in re.split(r"[/\n;]+", v or "")]
            rows = [x for x in rows if x]
            bad = [i + 1 for i, x in enumerate(rows) if len([y for y in re.split(r"[·,|]+", x) if y.strip()]) < c["n"]]
            if not rows:
                st = "skip"              # 명단이 비었으면 '적었는지' 기준에서 잡는다
            else:
                st, seen = ("fail" if bad else "ok"), (f"{', '.join(map(str, bad))}번째 줄에 항목이 빠짐 (명단 {len(rows)}명)" if bad else f"명단 {len(rows)}명")
        elif kind == "sum_min":          # 여러 칸의 숫자를 더한 값이 n 이상인지(예: 전기 6개 품목의 합)
            total = sum(_num(f.get(x)) or 0 for x in c["fields"])
            st, seen = ("ok" if total >= c["n"] else "fail"), f"합계 {total:g}"
        elif kind == "integers":         # 여러 칸의 숫자가 모두 정수인지(0·빈칸은 '신청 없음')
            vals = [(x, _num(f.get(x))) for x in c["fields"]]
            bad = [f"{x} {n:g}" for x, n in vals if n and n != int(n)]
            st, seen = ("skip", None) if not any(n for _, n in vals) else (("fail", ", ".join(bad)) if bad else ("ok", ", ".join(f"{x} {n:g}" for x, n in vals if n)))
        elif kind == "partner":
            # category 가 있으면 그 업종의 등록업체만 본다(예: 전기공사는 '전기시설' 업종)
            names = {_norm_co(p.get("company")) for p in (partners or []) if not c.get("category") or p.get("category") == c["category"]}
            st = "fail" if not _filled(v) or _norm_co(v) not in names else "ok"
        if st == "fail" and c.get("severity") in ("warn", "info"):
            st = c["severity"]
        row = {"id": c["id"], "label": c["label"], "status": st, "basis": c["basis"], "infer": bool(c.get("infer")),
               "field": c.get("field") or (c.get("fields_label") or "여러 칸" if c.get("fields") else None), "seen": seen if (c.get("field") or c.get("fields")) else None,
               "message": c["fail"] if st in ("fail", "warn", "info") else None}
        if c.get("source"):
            row["source"] = c["source"]
        if c.get("list"):
            row["list"] = "2026년 코엑스 전시장 등록업체 명단"
        res.append(row)
    cnt = {k: sum(1 for r in res if r["status"] == k) for k in ("ok", "fail", "warn", "info", "skip")}
    missing = [n for n in t["fields"] if n not in f]
    return {
        "type": {"id": t["id"], "name": t["name"], "item": t.get("item"), "where": t.get("where")},
        "filename": filename, "fields": f, "fields_missing": missing, "results": res, "summary": cnt,
        "verdict": "고칠 항목 있음" if cnt["fail"] else ("확인 필요" if cnt["warn"] else "점검 통과"),
        "basis_count": {"doc": sum(1 for r in res if r["basis"] == "doc"), "demo": sum(1 for r in res if r["basis"] == "demo")},
        "notice": "제출 전 점검 결과예요. 주최사·코엑스의 공식 접수·승인이 아니고, 이 서비스는 EMS 제출 상태를 알 수 없어요. "
                  + ({"ems": "칸 구성은 EMS 매뉴얼의 화면 그림에서 옮긴 것이고, 실제 EMS 화면을 직접 읽은 것은 아니에요.",
                      "hwp": "칸 구성은 매뉴얼에 첨부된 hwp 양식에서 옮긴 것이고, hwp 파일을 직접 읽은 것은 아니에요."}.get((t.get("official_form") or {}).get("kind"), "양식은 데모용이에요.")),
        "readable": bool(f),
    }


def decode(content_b64):
    data = base64.b64decode(content_b64 or "", validate=False)
    if len(data) > MAX_BYTES:
        raise ValueError("파일이 너무 커요(5MB까지).")
    return data
