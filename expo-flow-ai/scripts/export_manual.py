"""소싱인마켓 참가기업 매뉴얼(https://sourcinginmarket.oopy.io/) — 사이트 메뉴 구조 그대로 원문·정제본 만들기.

원문/  소싱인마켓-2026-참가기업-매뉴얼_원문.xlsx  (페이지 원문 텍스트 · 첨부 원문 · 파일·사진 목록, 카테고리별)
      원본파일/<카테고리>/<페이지>/  (첨부·사진 원본 — 별도 정리, plan.json 생성)
정제본/ sourcing-in-market-2026.md  (카테고리 → 페이지 → 본문·표 · 첨부 내용 · 사진 전사)

실행: python -m backend.pipeline.build && python scripts/export_manual.py <출력 폴더> [원본 zip manifest.json]
"""
import glob
import json
import os
import re
import sys

from openpyxl import Workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_xlsx as X  # noqa: E402

ROOT, P, GH = X.ROOT, X.P, X.GH
OOPY = os.path.join(ROOT, "data", "sources", "sourcing", "oopy")
OUTDIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(P, "manual")
ZIPMAN = sys.argv[2] if len(sys.argv) > 2 else None
RAW_NAME = "소싱인마켓-2026-참가기업-매뉴얼_원문.xlsx"
MD_NAME = "sourcing-in-market-2026.md"
SITE = "https://sourcinginmarket.oopy.io/"
NAV = {1: "전시회 주요 사항", 2: "각종 신청&이용 안내", 3: "장치공사 및 전시품 반/출입", 4: "참가업체 마케팅 지원 패키지",
       5: "참가업체 설명회 영상 확인하기", 6: "참가업체 프로모션 가이드", 7: "선적/운송/통관", 8: "교통·주차 안내", 9: "지정 협력 업체", 10: "소싱인마켓 Q&A"}
TEAM_RELATED = ["coex-exhibition-hall-users-guide.md", "coex-facility-operation-rules.md", "coex-service-partner-manual.md"]


def safe(s):
    return re.sub(r'[\\/:*?"<>|]', "_", s).strip()[:60]


def sort_key(title):
    m = re.match(r"\[Section (\d+)\]", title) or re.match(r"(\d+)\.", title)
    return (0, int(m.group(1)), title) if m else (1, 0, title)


# ------------------------------------------------------------------ 사이트 트리
def load_tree():
    pages = {}
    for f in glob.glob(os.path.join(OOPY, "*.json")):
        if os.path.basename(f).startswith("_"):
            continue
        j = json.load(open(f, encoding="utf-8"))
        pages[j["url"]] = j
    kids = {}
    for u, j in pages.items():
        kids.setdefault(j.get("logical_parent_url") or j.get("parent_url"), []).append(u)
    order = []  # (category_no, category_name, page_url, depth)

    def walk(u, cat, depth):
        order.append((cat, u, depth))
        for k in sorted(kids.get(u, []), key=lambda x: sort_key(pages[x]["title"])):
            walk(k, cat, depth + 1)

    order.append((0, SITE, 0))
    for k in sorted(kids.get(SITE, []), key=lambda x: sort_key(pages[x]["title"])):
        m = re.match(r"\[Section (\d+)\]", pages[k]["title"])
        if m:
            walk(k, int(m.group(1)), 0)
        else:
            order.append((0, k, 1))  # 홈의 일정 캘린더 항목
    order.sort(key=lambda x: x[0])
    return pages, order


def cat_name(n, pages=None, order=None):
    if n == 0:
        return "00_홈(메인 페이지)"
    return f"{n:02d}_{NAV[n]}"


# ------------------------------------------------------------------ 데이터 결합
def load_all():
    man = X.J("master_manifest.json")
    cat = X.J("raw_catalog.json")
    chunks = [json.loads(l) for l in open(os.path.join(P, "chunks.jsonl"), encoding="utf-8")]
    en = X.J("enriched.json")
    st = X.J("structured.json")
    return man, cat, chunks, en, st


def beautify(body):
    """청크 본문 → 읽기 좋은 Markdown(내용·순서 그대로)."""
    lines, merged, fence = body.split("\n"), [], False
    for l in lines:
        if l.startswith("```"):
            fence = not fence
            merged.append((l, False))
            continue
        if fence:
            merged.append((l, False))
            continue
        short = bool(l) and len(l) < 30 and not l.startswith(("|", "• ", "■ ", "-", "※", "*"))
        if short and merged and merged[-1][1]:
            merged[-1] = (merged[-1][0] + " " + l, True)
        else:
            merged.append((l, short))
    out, fence = [], False
    for l, _ in merged:
        if l.startswith("```") or fence:
            if l.startswith("```"):
                if not fence and out and out[-1] != "":
                    out.append("")
                fence = not fence
            out.append(l)
            continue
        if l.startswith("• "):
            l = "- " + l[2:]
        elif l.startswith("■ "):
            l = "**" + l[2:] + "**"
        if out and out[-1] != "" and not (l.startswith("|") and out[-1].startswith("|")) and not (l.startswith("- ") and out[-1].startswith("- ")):
            out.append("")
        out.append(l)
    return "\n".join(out).strip()


def chunk_body(c):
    return c["content"].split("\n", 1)[1] if "\n" in c["content"] else ""


def esc(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def mdtable(cols, rows):
    return ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(esc(v) for v in r) + " |" for r in rows]


# ------------------------------------------------------------------ 원문 xlsx
def build_raw(pages, order, man, cat, en, zipman):
    url2raw = {r["source_url"]: r for r in cat["raw_documents"]}
    raw_text = {u["raw_id"]: u["text"] for u in cat["raw_units"] if u["raw_id"].startswith("S26-M")}
    att_raws = [r for r in cat["raw_documents"] if r["raw_id"].startswith("S26-A")]
    att_units = {}
    for u in cat["raw_units"]:
        att_units.setdefault(u["raw_id"], []).append(u)
    wb = Workbook()
    X.guide(wb, "안내", [
        "소싱인마켓 2026 참가기업 매뉴얼 — 원문(Raw Data)",
        "이 파일은",
        ("대상", SITE + " (주최: 코엑스·(사)한국MD협회 사무국이 운영하는 참가기업 매뉴얼)"),
        ("목적", "매뉴얼의 모든 페이지·첨부파일·사진을 고치지 않고 모은 A단계 원문. 사이트 메뉴 구조(섹션 1~10)대로 정리"),
        ("수집일", "페이지·첨부 텍스트 2026-11-02 · 원본 파일·사진 2026-11-03"),
        ("짝 파일", f"정제본/{MD_NAME}"),
        ("원본 파일", "원문/원본파일/<카테고리>/<페이지>/ 폴더에 첨부(PDF·HWP·XLSX·MP4)와 사진 원본. '파일목록'·'사진목록' 시트의 sha256로 무결성 확인 가능"),
        ("수집 방법", GH + "docs/DATA_COLLECTION.md"),
        "요약 (수식)",
        ("페이지 수", "=COUNTA('원문_페이지'!A:A)-1"),
        ("첨부 원문 행(쪽·시트)", "=COUNTA('원문_첨부'!A:A)-1"),
        ("원본 파일 수", "=COUNTA('파일목록'!A:A)-1"),
        ("사진 수", "=COUNTA('사진목록'!A:A)-1"),
        ("미수집·제외", "=COUNTA('미수집'!A:A)-1"),
        "시트",
        ("사이트구조", "카테고리 → 페이지(들여쓰기 = 하위 페이지), 페이지별 글자 수·첨부 수·사진 수"),
        ("원문_페이지", "페이지 본문 원문(표는 ' | ')"),
        ("원문_첨부", "첨부 PDF 쪽 / 엑셀 시트 / HWP 본문의 원문 텍스트(이미지뿐인 쪽은 '텍스트 없음')"),
        ("파일목록 / 사진목록", "원본 파일·사진 목록과 원본 폴더 안 경로, 크기, sha256"),
        ("미수집", "받지 못했거나 제외한 것과 사유"),
        "원칙",
        ("1", "원문 그대로(요약·교정 없음). 원문의 오타·이상 표기도 보존"),
        ("2", "사진 속 글자를 받아 적은 전사본은 원문이 아니므로 정제본에만 둠"),
        ("3", "엑셀에 넣을 수 없는 제어문자(NUL)는 ␀로 표시"),
    ])
    # 사이트구조
    rows = []
    for c, u, d in order:
        j = pages[u]
        rows.append([cat_name(c), ("  " * d) + j["title"], u, len(j.get("text", "")), len(j.get("attachments", [])), len(j.get("images", [])),
                     url2raw.get(u, {}).get("raw_id")])
    X.table(wb, "사이트구조", ["카테고리", "페이지(들여쓰기=하위)", "URL", "글자 수", "첨부 수", "사진 수", "raw_id"], rows,
            [28, 46, 60, 9, 8, 8, 10], wrap_cols=("페이지(들여쓰기=하위)",))
    # 원문_페이지
    rows = []
    for c, u, d in order:
        j = pages[u]
        txt = j.get("text", "")
        if j.get("notion_properties"):
            txt += "\n[노션 속성] " + json.dumps(j["notion_properties"], ensure_ascii=False)
        for i, part in enumerate(X.split(txt), 1):
            rows.append([cat_name(c), j["title"], u, url2raw.get(u, {}).get("raw_id"), part])
    X.table(wb, "원문_페이지", ["카테고리", "페이지", "URL", "raw_id", "원문 텍스트"], rows, [26, 34, 40, 10, 120], wrap_cols=("원문 텍스트", "페이지"))
    # 원문_첨부
    url_cat = {u: c for c, u, d in order}
    rows = []
    for r in att_raws:
        fo = re.search(r"https://\S+", r.get("found_on") or "")
        pu = fo.group(0) if fo else None
        for u in att_units.get(r["raw_id"], []):
            for i, part in enumerate(X.split(u["text"]), 1):
                rows.append([cat_name(url_cat.get(pu, 0)), pages.get(pu, {}).get("title", ""), r["title"], u["loc"], part, u["sha256_16"]])
    X.table(wb, "원문_첨부", ["카테고리", "걸려 있던 페이지", "파일명", "쪽/시트", "원문 텍스트", "텍스트 지문"], rows, [26, 28, 40, 12, 110, 18],
            wrap_cols=("원문 텍스트", "파일명"))
    # 파일·사진 목록 (원본 정리 계획)
    plan, frows, irows = [], [], []
    zitems = {}
    if zipman:
        for it in json.load(open(zipman, encoding="utf-8"))["items"]:
            zitems[it["p"]] = it
    dl = json.load(open(os.path.join(os.path.dirname(zipman), "oopy_dl.json"), encoding="utf-8")) if zipman and os.path.exists(os.path.join(os.path.dirname(zipman), "oopy_dl.json")) else []
    trans = {i.get("source_url"): i for i in en["images"]}
    tr_by_file = {}
    for f in glob.glob(os.path.join(ROOT, "data/sources/sourcing/attachments/img_*.json")):
        for im in json.load(open(f, encoding="utf-8"))["images"]:
            tr_by_file[im["block_id"]] = im
    for x in dl:
        pu = x["pu"]
        c = url_cat.get(pu, 0)
        zp = x["p"]
        z = next((v for k, v in zitems.items() if k.rsplit(".", 1)[0] == zp.rsplit(".", 1)[0]), None)
        fname = (z["p"] if z else zp).split("/", 1)[1]
        dest = f"원본파일/{safe(cat_name(c))}/{safe(pages[pu]['title'])}/{fname}"
        if z and z.get("ok"):
            plan.append({"zip_path": "소싱인마켓_매뉴얼_원본/" + z["p"], "dest": dest})
        if x["k"] == "file":
            frows.append([cat_name(c), pages[pu]["title"], x["n"], fname.rsplit(".", 1)[-1].upper(), z["bytes"] if z else None,
                          z["sha"] if z else None, dest if z and z.get("ok") else "", "수집 완료" if z and z.get("ok") else "미수집"])
        else:
            t = tr_by_file.get(x["b"])
            irows.append([cat_name(c), pages[pu]["title"], fname, z["bytes"] if z and z.get("ok") else None, z["sha"] if z and z.get("ok") else None,
                          dest if z and z.get("ok") else "", (t or {}).get("image_type") or (t or {}).get("key") or "",
                          "전사함(정제본)" if t else ("받지 못함" if not (z and z.get("ok")) else "전사 안 함")])
    X.table(wb, "파일목록", ["카테고리", "페이지", "파일명(원문)", "형식", "바이트", "sha256", "원본 폴더 경로", "상태"], frows,
            [26, 28, 50, 6, 12, 30, 70, 10], wrap_cols=("파일명(원문)",), warn=lambda r: r[7] != "수집 완료")
    X.table(wb, "사진목록", ["카테고리", "페이지", "사진 파일", "바이트", "sha256", "원본 폴더 경로", "사진 종류", "전사"], irows,
            [26, 28, 40, 10, 30, 70, 20, 14], warn=lambda r: r[7] == "받지 못함")
    nc = [["2026 소싱인마켓 사전사업설명회.mp4", "2026 참가업체 온라인설명회", "제외", "910MB 영상 — 용량이 커서 원본 폴더에 넣지 않음(매뉴얼 페이지에서 재생 가능)"],
          ["소싱인마켓 2025_전시회 성과 분석 서비스 소개 영상 바로가기", "EMI › 소싱인마켓 2025 사례", "외부 링크", "Google Drive 영상 링크(텍스트 없음)"],
          ["소싱인마켓 EMI 서비스 가이드", "EMI › 소싱인마켓 2025 사례", "외부 링크", "Google Drive 문서 링크 — 미수집(드라이브 접근 필요)"]]
    nc += [[r[2], r[1], "받지 못함", "링크 미리보기 아이콘(유튜브·구글폼) — 내용 없는 이미지"] for r in irows if r[7] == "받지 못함"]
    nc += [["[Section 9] 지정 협력 업체 하위 목록", "[Section 9] 지정 협력 업체", "범위 밖", "코엑스 BUSINESS 사이트로 연결 → 팀 폴더 coex-service-partner-manual.md 참조"]]
    X.table(wb, "미수집", ["자료", "페이지", "상태", "사유"], nc, [50, 34, 12, 70], wrap_cols=("자료", "사유"))
    path = os.path.join(OUTDIR, "원문", RAW_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    json.dump(plan, open(os.path.join(OUTDIR, "원문", "_plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return path, len(frows), len(irows), nc


# ------------------------------------------------------------------ 정제본 md
def build_md(pages, order, man, cat, chunks, en, st, nc):
    docs = {d["document_id"]: d for d in man["documents"]}
    url2doc = {d["source_url"]: d for d in man["documents"] if d["raw_id"].startswith("S26-M")}
    by_doc = {}
    for c in chunks:
        by_doc.setdefault(c["document_id"], []).append(c)
    att_docs = [d for d in man["documents"] if d["raw_id"].startswith("S26-A")]
    raws = {r["raw_id"]: r for r in cat["raw_documents"]}
    att_by_page = {}
    for d in att_docs:
        fo = re.search(r"https://\S+", raws[d["raw_id"]].get("found_on") or "")
        if fo:
            att_by_page.setdefault(fo.group(0), []).append(d)
    img_by_doc = {}
    for i in en["images"]:
        if i.get("transcription"):
            img_by_doc.setdefault(i["document_id"], []).append(i)
    url_cat = {u: c for c, u, d in order}

    L = []
    a = L.append
    a("---")
    a("document_id: sourcing-in-market-2026")
    a("title: 소싱인마켓 2026 참가기업 매뉴얼 (정제본)")
    a("category: 매뉴얼 / 전시회 정보 / 신청서 양식 / 부스 정보 / 전시홀 정보 (주최사 자료)")
    a("document_type: 행사 참가기업 매뉴얼 — 사이트 메뉴 구조대로 통합 정제")
    a("operator: 소싱인마켓 2026 사무국 (주최: 코엑스, (사)한국MD협회)")
    a("facility: 코엑스 3층 C홀")
    a(f"source_url: {SITE}")
    a("collected_at: 2026-11-02 (원본 파일·사진 2026-11-03)")
    a("version: 2026회차 · 정제 2026-11-03")
    a("collection_status: 수집 완료 (페이지 51 · 첨부 18종 · 사진 45/48 · 제외·미수집은 9장)")
    a("validation_status: 페이지·첨부는 원문 대조 완료 · 사진 전사와 문서 간 차이는 별도 검증 필요")
    a(f"raw_file: 원문/{RAW_NAME}")
    a("related_documents: [" + ", ".join(TEAM_RELATED) + "]")
    a("---")
    a("")
    a("# 소싱인마켓 2026 참가기업 매뉴얼 (정제본)")
    a("")
    a(f"> 원문: [코엑스 소싱인마켓 참가기업 매뉴얼]({SITE}). 사이트 메뉴(섹션 1~10) 순서대로 **페이지 본문 → 첨부파일 내용 → 사진 속 글자(전사)** 를 정리했다.")
    a("> 원문 의미는 바꾸지 않았고, 사진 전사·문서 간 차이처럼 분석이 들어간 정보는 ⚠️/🖼️ 표시로 구분했다. 문서끼리 값이 다르면 하나를 고르지 않는다.")
    a("")
    a("## 목차")
    a("")
    cats = sorted({c for c, u, d in order})
    for c in cats:
        a(f"- {cat_name(c)[3:]}" if c else "- 홈(메인 페이지)")
        for cc, u, d in order:
            if cc == c and d >= 1 and not pages[u]["title"] in ("사전등록일", "장치공사일", "전시일", "철거일"):
                a(f"  {'  ' * (d - 1)}- {pages[u]['title']}")
    a("- 부록 A. 핵심 정형 데이터(일정·비용·제출서류)")
    a("- 부록 B. 문서 간 차이·원문 오류")
    a("- 부록 C. 제외·미수집 / RAG 청킹 참조 / 검증")
    a("")
    shown_att = set()
    for c in cats:
        a(f"## {('섹션 ' + str(c) + '. ' + NAV[c]) if c else '홈(메인 페이지)'}")
        a("")
        for cc, u, d in order:
            if cc != c:
                continue
            j = pages[u]
            doc = url2doc.get(u)
            h = "###" if d <= 1 else "####"
            if c and d == 0:  # 섹션 목차 페이지
                kids = [pages[x]["title"] for cx, x, dx in order if cx == c and dx == 1]
                if kids:
                    a(f"> 원문 섹션 페이지: [{j['title']}]({u}) · 하위: {', '.join(kids)}")
                    a("")
                    continue
                # 하위 페이지가 없는 섹션은 본문을 그대로 보여 준다(아래 일반 처리)
            a(f"{h} {j['title']}")
            a("")
            meta = f"- 출처: {u}"
            if doc:
                meta += f" · document_id: `{doc['document_id']}` · 분류: {doc['category']} / {doc['subcategory']}"
            a(meta)
            if j.get("notion_properties", {}).get("날짜"):
                dt = j["notion_properties"]["날짜"]
                a(f"- 일정(노션 캘린더 속성): {dt.get('start_date')}" + (f" ~ {dt.get('end_date')}" if dt.get("end_date") else ""))
            a("")
            cs = [x for x in by_doc.get(doc["document_id"], []) if x["source_type"] == "원문 정제"] if doc else []
            for x in cs:
                if "확인 필요" in x["validation_status"] or "오류" in x["validation_status"]:
                    a(f"> ⚠️ {x['validation_status'].split(' / ', 1)[-1]} (부록 B)")
                    a("")
                a(f"<!-- chunk_id: {x['chunk_id']} -->")
                a(beautify(chunk_body(x)))
                a("")
            for i in img_by_doc.get(doc["document_id"] if doc else "", []):
                a(f"> 🖼️ **사진 속 글자(전사 · 별도 검증 필요)** — {i['image_type']}")
                a(">")
                for line in i["transcription"].replace("[이미지 전사]", "").strip().split("\n"):
                    a("> " + line)
                a("")
            for l in j.get("external_links", []) or []:
                l = {"url": l} if isinstance(l, str) else l
                a(f"- 🔗 링크: {(l.get('text') or l.get('title') or '').strip()} {l.get('url') or l.get('href') or ''}".rstrip())
            if j.get("external_links"):
                a("")
            for ad in att_by_page.get(u, []):
                a(f"**📎 첨부: {ad['page_title']}**")
                a("")
                a(f"- document_id: `{ad['document_id']}` · 형식: {ad['document_type']} · 검증: {ad['validation_status']}")
                if ad["notes"]:
                    a(f"- 메모: {' / '.join(ad['notes'])}")
                a("")
                if ad["document_id"] in shown_att:
                    continue
                shown_att.add(ad["document_id"])
                for x in by_doc.get(ad["document_id"], []):
                    tag = "(사진 전사)" if x["source_type"] != "원문 정제" else ""
                    a(f"<!-- chunk_id: {x['chunk_id']} -->")
                    a(f"*{x['section']}* {tag}")
                    a("")
                    a(beautify(chunk_body(x)))
                    a("")
            # 같은 EMS 매뉴얼 사본이 걸린 페이지 안내
            for att in j.get("attachments", []):
                if "EMS" in (att.get("name") or "") and not any("ems" in d["document_id"] for d in att_by_page.get(u, [])):
                    a(f"**📎 첨부: {att['name']}** — 같은 파일(sha256 동일)이므로 내용은 「2. 부대사용 신청 제출 방법」·「코엑스 소싱인마켓 참가기업 매뉴얼(홈)」의 EMS 매뉴얼 참조")
                    a("")
                elif att.get("kind") == "video" or (att.get("name") or "").endswith(".mp4"):
                    a(f"- 🎬 영상 첨부: {att['name']} ({att.get('size', '')}) — 텍스트 없음")
                elif (att.get("source") or "").startswith("https://drive.google"):
                    a(f"- 🔗 외부 링크: {att['name']} — {att['source']}")
            a("")

    # 부록 A
    a("## 부록 A. 핵심 정형 데이터")
    a("")
    a("`source_value` = 원문 인용, `normalized_value` = 날짜·금액으로 정리한 값. 같은 항목이 여러 줄이면 문서끼리 값이 다르다는 뜻(사무국 확인 필요).")
    a("")
    a("### A-1. 일정·기한")
    a("")
    L.extend(mdtable(["항목", "근거 문서", "source_value", "normalized_value", "validation_status", "비고"],
                     [[r["항목"], r.get("근거 문서"), r.get("source_value"), r.get("normalized_value") or "—", r["validation_status"], r.get("validation_note")] for r in st["일정"]]))
    a("")
    a("### A-2. 비용 (VAT 별도)")
    a("")
    L.extend(mdtable(["구분", "항목", "단위", "source_value", "normalized_value(원)", "validation_status"],
                     [[r["구분"], r["항목"], r["단위"], r.get("source_value"), f"{r['normalized_value']:,}" if r.get("normalized_value") else "—", r["validation_status"]] for r in st["비용"]]))
    a("")
    a("### A-3. 제출서류·준비 항목 (참가 조건별, 제출 상태는 EMS 연동이 없어 '확인 필요')")
    a("")
    L.extend(mdtable(["단계", "항목", "구분", "적용 조건", "어디서", "기한", "확인 필요"],
                     [[r["단계"], r["항목"], r["구분"], r["적용 조건"], r["어디서"], r["기한(정규화)"], r["확인 필요"]] for r in st["제출서류"]]))
    a("")
    # 부록 B
    a("## 부록 B. 문서 간 차이·원문 오류 (보강 · 하나를 고르지 않음)")
    a("")
    a("매뉴얼 안의 문서끼리, 또는 매뉴얼과 공식 홈페이지·FAQ 사이에 값이 다른 곳. 공식 홈페이지·FAQ는 매뉴얼 밖 자료로 비교용으로만 인용했다.")
    a("")
    by_topic = {}
    for r in en["conflicts"]:
        by_topic.setdefault(r["topic"], []).append(r)
    for t, rs in by_topic.items():
        a(f"**{t}**")
        a("")
        L.extend(mdtable(["값", "출처", "원문 인용"], [[r["value"], r["page_title"] + (f" {r['loc']}" if r.get("loc") else ""), r["source_value(원문 인용)"]] for r in rs]))
        if rs[0].get("note"):
            a("")
            a(f"> {rs[0]['note']}")
        a("")
    a("**원문 오류 의심**")
    a("")
    L.extend(mdtable(["항목", "값", "문서", "판단"], [[r["topic"], r["value"], r["page_title"] + (f" {r['loc']}" if r.get("loc") else ""), r["판단"]]
                                                  for r in en["suspected_errors"] if (r["document_id"] or "").startswith("sourcing2026")]))
    a("")
    # 부록 C
    a("## 부록 C. 제외·미수집 / RAG 청킹 참조 / 검증")
    a("")
    L.extend(mdtable(["자료", "페이지", "상태", "사유"], nc))
    a("")
    ids = {d["document_id"] for d in url2doc.values()} | {d["document_id"] for d in att_docs}
    n = sum(1 for c in chunks if c["document_id"] in ids)
    a(f"- 이 문서의 검색 단위(청크): **{n}개** — JSONL: {GH}data/processed/chunks.jsonl (`<!-- chunk_id -->` 주석으로 위치 표시)")
    a("- 청크 첫 줄은 `[행사 · 문서 · 섹션]` 문맥 머리말, 원문 번호 제목 단위로 나누고 180자 미만은 합침, 1,400자 안팎에서 나눔(표 머리글 반복)")
    a("- 정제 규칙(의미 변경 없음): 공백 정리 · `02 - 6000 - 8694` → `02-6000-8694` · 글머리표 정리 · '뒤로가기/HOME/INDEX' 제거 · `|` 표 → Markdown 표(칸 경계가 불명확한 표는 원문 줄 그대로) · PDF 제어문자 제거")
    a("")
    rep = open(os.path.join(P, "collection_report.md"), encoding="utf-8").read()
    a("지침 6장 품질 점검(전체 데이터셋 기준):")
    a("")
    a(rep.split("## 품질 점검 (지침 6장)")[1].split("## ")[0].strip())
    a("")
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(L))
    path = os.path.join(OUTDIR, "정제본", MD_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
    return path, n, len(text)


if __name__ == "__main__":
    pages, order = load_tree()
    man, cat, chunks, en, st = load_all()
    r = build_raw(pages, order, man, cat, en, ZIPMAN)
    print(r[:3])
    print(build_md(pages, order, man, cat, chunks, en, st, r[3]))
