"""팀즈 공유 폴더용 산출물(소싱인마켓 2026) — 원문 1개(xlsx) + 정제본 1개(md).

팀 폴더 규칙: 원문/ 은 원본 형식·한글 파일명, 정제본/ 은 자료별 .md·영문 케밥 파일명.
코엑스 공통 자료(이용 안내서·협력업체 매뉴얼 등)는 팀 정제본 폴더에 이미 있어 제외하고 관련 문서로만 연결한다.

실행: python -m backend.pipeline.build && python scripts/export_teams.py [출력 폴더]
"""
import json
import os
import re
import sys

from openpyxl import Workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_xlsx as X  # noqa: E402

ROOT = X.ROOT
P = X.P
OUTDIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(P, "teams")
RAW_NAME = "소싱인마켓-2026-참가기업-자료_원문.xlsx"
MD_NAME = "sourcing-in-market-2026.md"
DOC_ID = "sourcing-in-market-2026"
GH = X.GH
TEAM_RELATED = ["coex-exhibition-hall-users-guide.md", "coex-facility-operation-rules.md", "coex-service-partner-manual.md"]


def in_scope(raw_id):
    return raw_id.startswith(("S26", "S25")) or raw_id == "FAQ-sourcing2026"


def load():
    cat = X.J("raw_catalog.json")
    man = X.J("master_manifest.json")
    chunks = [json.loads(l) for l in open(os.path.join(P, "chunks.jsonl"), encoding="utf-8")]
    return cat, man, chunks, X.J("structured.json"), X.J("enriched.json")


# ================================================================== 원문 xlsx
def build_raw(cat, man):
    raws = [r for r in cat["raw_documents"] if in_scope(r["raw_id"])]
    ids = {r["raw_id"] for r in raws}
    wb = Workbook()
    X.guide(wb, "안내", [
        "소싱인마켓 2026 참가기업 자료 — 원문(Raw Data)",
        "이 파일은",
        ("목적", "AI Assistant(RAG)용 공식 자료의 원문을 고치지 않고 모은 A단계 데이터. 요약·교정 없음, 원문의 오타·깨진 글자·이상 표기도 그대로"),
        ("범위", "소싱인마켓 2026 참가기업 매뉴얼(51쪽) · 공식 홈페이지 · 첨부파일 · 공식 FAQ, 참고용 2025 회차 매뉴얼. 코엑스 공통 자료는 팀 폴더의 기존 파일 사용"),
        ("기준", "팀「업무지식 데이터 수집 및 RAG 데이터셋 구축 지침」 2장 조건 1·3-A"),
        ("수집일", "2026-11-02"),
        ("짝 파일", f"정제본/{MD_NAME}"),
        ("원천 JSON", GH + "data/sources/sourcing"),
        ("수집 방법 상세", GH + "docs/DATA_COLLECTION.md"),
        "요약 (수식)",
        ("원문 문서 수", "=COUNTA('문서목록'!A:A)-1"),
        ("원문 텍스트 행", "=COUNTA('원문_본문'!A:A)-1"),
        ("FAQ 문항", "=COUNTA('원문_FAQ'!A:A)-1"),
        ("총 글자 수", "=SUM('문서목록'!N:N)"),
        ("미수집·제외", "=COUNTA('미수집'!A:A)-1"),
        "시트",
        ("문서목록", "원문 문서 1건 = 1행 (출처·형식·수집 방법·상태·원본 sha256·글자 수). 노란색 = 수집 완료가 아닌 것"),
        ("원문_본문", "웹페이지 본문, 첨부(PDF 쪽 / 엑셀 시트 / HWP 본문) 원문 텍스트"),
        ("원문_FAQ", "공식 홈페이지 FAQ 원문"),
        ("원문_이미지·링크", "원문 페이지에 있던 이미지·첨부·외부 링크(원문의 alt·캡션만, 분석 없음)"),
        ("미수집", "못 가져온 자료와 사유"),
        "수집 상태 정의",
        ("수집 완료", "원문 전체를 옮기고 대조함"),
        ("수집 일부 완료", "일부만 텍스트로 확보"),
        ("접근 불가", "서버가 접근을 막음"),
        ("원문에 정보 없음", "공식 페이지에 정보가 아직 없음"),
        ("별도 검증 필요", "원문 대조가 기계적으로 안 된 것"),
        "원칙",
        ("1", "공식 출처만(행사 공식 홈페이지·참가기업 매뉴얼·그 첨부)"),
        ("2", "표는 한 줄에 한 행, 칸은 ' | ' (엑셀 첨부는 탭)"),
        ("3", "첨부는 페이지 안에서 pdf.js·SheetJS·CFB(hwp)로 추출, 쪽마다 sha256을 양쪽에서 대조. 원본 파일은 원본 URL·바이트·sha256으로 추적"),
        ("4", "그림으로만 된 쪽은 '텍스트 없음'으로 두고, 받아 적은 전사본은 정제본에만 둠"),
        ("5", "엑셀에 넣을 수 없는 제어문자(NUL)는 ␀로 표시(굿플랜 안내 PDF 11곳)"),
    ])
    X.table(wb, "문서목록", ["raw_id", "구분", "출처 주체", "운영 주체", "회차", "자료명", "형식", "원문 URL", "걸려 있던 페이지", "수집일",
                         "수집 방법", "수집 상태", "단위 수(쪽·시트·문항)", "글자 수", "원본 바이트", "원본 sha256", "이미지 수", "첨부 링크 수",
                         "원천 파일(GitHub)", "수집 메모(원문 이상 표기 등)"],
            [[r["raw_id"], r["family"], r["owner"], r["operator"], r.get("edition"), r["title"], r["format"], r.get("source_url"),
              r.get("found_on"), r["collected_at"], r.get("method"), r["status"], r.get("units"), r.get("chars"), r.get("bytes"),
              r.get("sha256"), len(r.get("images") or []), len(r.get("attachments") or []), GH + r["path"], r.get("note")] for r in raws],
            [10, 16, 9, 26, 6, 40, 9, 40, 30, 11, 22, 13, 10, 9, 12, 24, 8, 8, 40, 60],
            wrap_cols=("자료명", "수집 메모(원문 이상 표기 등)", "운영 주체", "걸려 있던 페이지"), warn=lambda r: r[11] != "수집 완료")
    title = {r["raw_id"]: r["title"] for r in raws}
    body = []
    for u in cat["raw_units"]:
        if u["raw_id"] in ids and not u["raw_id"].startswith("FAQ"):
            parts = X.split(u["text"])
            for i, t in enumerate(parts, 1):
                body.append([u["raw_id"], title[u["raw_id"]], u["loc"], f"{i}/{len(parts)}", t, u["sha256_16"]])
    X.table(wb, "원문_본문", ["raw_id", "자료명", "위치(본문/쪽/시트)", "조각", "원문 텍스트", "텍스트 지문(sha256 앞 16자)"], body,
            [10, 36, 16, 6, 120, 18], wrap_cols=("원문 텍스트", "자료명"))
    faq = []
    for r in raws:
        if r["raw_id"] == "FAQ-sourcing2026":
            j = json.load(open(os.path.join(ROOT, r["path"]), encoding="utf-8"))
            faq = [[r["raw_id"], q["n"], q.get("audience"), q.get("category"), q["question"], q["answer"], q.get("source_url") or r["source_url"]] for q in j["items"]]
    X.table(wb, "원문_FAQ", ["raw_id", "번호", "대상", "분류(수집팀 부여)", "질문(원문)", "답변(원문)", "출처 URL"], faq,
            [16, 6, 9, 14, 45, 90, 40], wrap_cols=("질문(원문)", "답변(원문)"))
    links = []
    for r in raws:
        for im in r.get("images") or []:
            im = {"src": im} if isinstance(im, str) else im
            links.append([r["raw_id"], r["title"], "이미지", (im.get("caption") or im.get("alt") or "").strip(), im.get("src") or im.get("rm_source")])
        for a in r.get("attachments") or []:
            a = {"name": a} if isinstance(a, str) else a
            links.append([r["raw_id"], r["title"], "첨부파일", a.get("name") or "", a.get("source") or a.get("url") or ""])
        for l in r.get("links") or []:
            l = {"url": l} if isinstance(l, str) else l
            links.append([r["raw_id"], r["title"], "외부 링크", l.get("text") or l.get("title") or "", l.get("url") or l.get("href") or ""])
    X.table(wb, "원문_이미지·링크", ["raw_id", "페이지", "종류", "원문 alt·캡션·이름", "원본 주소"], links, [10, 36, 9, 40, 80],
            wrap_cols=("페이지", "원문 alt·캡션·이름"))
    nc = [n for n in man["not_collected"] if any(k in (n["name"] + (n.get("url") or "")) for k in ("소싱", "sourcing", "2025", "2026", "KCI", "EMI", "mp4", "매뉴얼"))]
    X.table(wb, "미수집", ["자료", "주소", "상태", "사유"], [[n["name"], n.get("url"), n["status"], n["reason"]] for n in nc],
            [44, 50, 16, 70], wrap_cols=("자료", "사유"), warn=lambda r: r[2] in ("접근 불가", "미수집"))
    path = os.path.join(OUTDIR, "원문", RAW_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path, raws, nc


# ================================================================== 정제본 md
CAT_ORDER = ["전시회 정보", "신청서 양식", "부스 정보", "전시홀 정보", "매뉴얼", "협력업체", "배치도", "공지", "FAQ"]


def esc(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def mdtable(cols, rows):
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(esc(v) for v in r) + " |" for r in rows]
    return out


def build_md(cat, man, chunks, st, en, raws, nc):
    docs = [d for d in man["documents"] if in_scope(d["raw_id"])]
    d26 = [d for d in docs if not d["raw_id"].startswith("S25")]
    d25 = [d for d in docs if d["raw_id"].startswith("S25")]
    ids26 = {d["document_id"] for d in d26}
    ch26 = [c for c in chunks if c["document_id"] in ids26]
    by_doc = {}
    for c in ch26:
        by_doc.setdefault(c["document_id"], []).append(c)
    rawtext = {u["raw_id"]: u["text"] for u in cat["raw_units"] if u["raw_id"] == "S26-M19"}

    L = []
    a = L.append
    urls = ["https://sourcinginmarket.oopy.io/", "https://sourcinginmarket.co.kr/", "https://sourcing.ems.coex.co.kr/"]
    a("---")
    a(f"document_id: {DOC_ID}")
    a("title: 소싱인마켓 2026 참가기업 업무지식 (정제본)")
    a("category: 전시회 정보 / 매뉴얼 / 신청서 양식 / 부스 정보 / FAQ (주최사 자료)")
    a("subcategory: 참가기업 준비 업무 전반")
    a("document_type: 행사별 업무지식 통합 정제 문서")
    a("operator: 소싱인마켓 2026 사무국 (주최: 코엑스, (사)한국MD협회)")
    a("facility: 코엑스 3층 C홀")
    a("source_url:")
    for u in urls:
        a(f"  - {u}")
    a("collected_at: 2026-11-02")
    a("version: 2026회차 · 정제 2026-11-03")
    a(f"collection_status: 수집 완료 (일부 미수집·원문에 정보 없음 {len(nc)}건 — 7장)")
    a("validation_status: 원문 대조 완료 · 문서 간 차이·이미지 전사는 별도 검증 필요 (6장)")
    a(f"raw_file: 원문/{RAW_NAME}")
    a("related_documents: [" + ", ".join(TEAM_RELATED) + "]")
    a("---")
    a("")
    a("# 소싱인마켓 2026 참가기업 업무지식 (정제본)")
    a("")
    a("> 소싱인마켓 2026 공식 자료(참가기업 매뉴얼·공식 홈페이지·첨부파일·FAQ)를 원문 의미를 바꾸지 않고 검색하기 좋게 정리한 문서.")
    a("> **원문에서 확인한 사실**(1~4장)과 **분석·검증 정보**(5~6장, 보강)를 나눠 적었다. 문서끼리 값이 다르면 하나를 고르지 않고 모두 남겼다.")
    a("")
    a("## 목차")
    for t in ["1. 원문 정보", "2. 행사 개요", "3. 핵심 정형 데이터 (일정·비용·제출서류)", "4. 섹션별 상세 내용", "5. 이미지 및 첨부파일 정보",
              "6. 주의사항 및 원문 오류", "7. 미수집·제외", "8. 관련 문서", "9. RAG 청킹 참조", "10. 정제·검증 기록"]:
        a(f"- {t}")
    a("")

    # 1
    a("## 1. 원문 정보")
    a("")
    a(f"원문 파일: `원문/{RAW_NAME}` — 아래 raw_id로 행을 찾을 수 있다.")
    a("")
    rows = [[r["raw_id"], r["title"], r["format"], r["status"], r.get("source_url") or ""] for r in raws if not r["raw_id"].startswith("S25")]
    L.extend(mdtable(["raw_id", "자료명", "형식", "수집 상태", "원문 URL"], rows))
    a("")
    a(f"참고용 2025 회차 매뉴얼 {len([r for r in raws if r['raw_id'].startswith('S25')])}건은 원문 파일에만 있고, 이 문서 본문에는 넣지 않았다(8장 목록).")
    a("")

    # 2
    a("## 2. 행사 개요")
    a("")
    a("출처: 참가기업 매뉴얼 「1. 전시회 개요」 표 (원문 그대로)")
    a("")
    ov = next((u["text"] for u in cat["raw_units"] if u["raw_id"] == next(r["raw_id"] for r in raws if r["title"] == "1. 전시회 개요")), "")
    keep = [l for l in ov.split("\n") if " | " in l and l.split(" | ")[0].strip() in ("명칭", "기간", "장소", "주최", "입장료", "개최규모")]
    L.extend(mdtable(["항목", "내용"], [[l.split(" | ", 1)[0].strip(), l.split(" | ", 1)[1].strip()] for l in keep]))
    a("")

    # 3
    a("## 3. 핵심 정형 데이터")
    a("")
    a("`source_value` = 원문 인용, `normalized_value` = 날짜(YYYY-MM-DD)·금액(원)으로 정리한 값. **같은 항목이 여러 줄이면 문서끼리 값이 다르다는 뜻**이며 사무국 확인이 필요하다.")
    a("")
    a("### 3-1. 주요 일정·기한")
    a("")
    L.extend(mdtable(["항목", "단계", "근거 문서", "source_value", "normalized_value", "validation_status", "비고"],
                     [[r["항목"], r.get("단계"), r.get("근거 문서"), r.get("source_value"), r.get("normalized_value") or "—",
                       r["validation_status"], r.get("validation_note")] for r in st["일정"]]))
    a("")
    a("### 3-2. 부스·부대시설 비용 (VAT 별도)")
    a("")
    L.extend(mdtable(["구분", "항목", "단위", "source_value", "normalized_value(원)", "validation_status", "비고"],
                     [[r["구분"], r["항목"], r["단위"], r.get("source_value"), f"{r['normalized_value']:,}" if r.get("normalized_value") else "—",
                       r["validation_status"], r.get("validation_note")] for r in st["비용"]]))
    a("")
    a("### 3-3. 제출서류·준비 항목 (참가 조건별)")
    a("")
    a("제출·승인 상태는 코엑스 EMS와 연동하지 않아 알 수 없다 → 모든 항목 '제출 여부 확인 필요'.")
    a("")
    L.extend(mdtable(["단계", "항목", "구분", "적용 조건", "어디서", "기한", "확인 필요"],
                     [[r["단계"], r["항목"], r["구분"] + (" (" + r["조건부 필수 조건"].replace('"', "") + ")" if r["조건부 필수 조건"] else ""),
                       r["적용 조건"], r["어디서"], r["기한(정규화)"], r["확인 필요"]] for r in st["제출서류"]]))
    a("")
    a("<details><summary>3-3 항목별 원문 근거</summary>")
    a("")
    for r in st["제출서류"]:
        a(f"- **{r['항목']}**: {r['근거(원문 인용)']}" + (f" — {r['메모']}" if r["메모"] else ""))
    a("")
    a("</details>")
    a("")

    # 4
    a("## 4. 섹션별 상세 내용")
    a("")
    a("원문 문서별 정제 내용. 각 블록 위 주석의 `chunk_id`가 RAG 검색 단위다(9장). 이미지 전사 블록은 5장에 따로 모았다.")
    a("")
    order = sorted(d26, key=lambda d: (CAT_ORDER.index(d["category"]) if d["category"] in CAT_ORDER else 99, d["subcategory"], d["raw_id"]))
    cur_cat = None
    n = 0
    for d in order:
        cs = [c for c in by_doc.get(d["document_id"], []) if c["source_type"] == "원문 정제"]
        if not cs:
            continue
        if d["category"] != cur_cat:
            cur_cat = d["category"]
            n += 1
            a(f"### 4-{n}. {cur_cat}")
            a("")
        a(f"#### {d['page_title']}")
        a("")
        a(f"- document_id: `{d['document_id']}` · raw_id: `{d['raw_id']}` · 소분류: {d['subcategory']} · 형식: {d['document_type']}")
        a(f"- 출처: {d['source_url']}")
        a(f"- 검증: {d['validation_status']}" + (f" · 메모: {' / '.join(d['notes'])}" if d["notes"] else ""))
        a("")
        for c in cs:
            body = c["content"].split("\n", 1)[1] if "\n" in c["content"] else ""
            # 웹 화면 배치 때문에 잘게 끊긴 짧은 줄(30자 미만)이 연속되면 한 줄로 이어 읽기 쉽게(내용·순서 그대로)
            src_lines, merged, fence = body.split("\n"), [], False
            for l in src_lines:
                if l.startswith("```"):
                    fence = not fence
                    merged.append((l, False))
                    continue
                if fence:
                    merged.append((l, False))
                    continue
                short = l and len(l) < 30 and not l.startswith(("|", "• ", "■ ", "-", "※", "*"))
                if short and merged and merged[-1][1]:
                    merged[-1] = (merged[-1][0] + " " + l, True)
                else:
                    merged.append((l, bool(short)))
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
                is_row = l.startswith("|")
                prev_row = bool(out) and out[-1].startswith("|")
                if out and out[-1] != "" and not (is_row and prev_row) and not (l.startswith("- ") and out[-1].startswith("- ")):
                    out.append("")  # 문단·목록·표를 빈 줄로 구분(Markdown에서 줄이 합쳐지지 않게)
                out.append(l)
            body = "\n".join(out).strip()
            a(f"<!-- chunk_id: {c['chunk_id']} | section: {c['section']} | validation: {c['validation_status']} -->")
            if "확인 필요" in c["validation_status"] or "오류" in c["validation_status"]:
                a(f"> ⚠️ {c['validation_status'].split(' / ', 1)[-1]}")
                a("")
            a(body)
            a("")

    # 5
    a("## 5. 이미지 및 첨부파일 정보 (보강)")
    a("")
    imgs = [i for i in en["images"] if i["document_id"] in ids26]
    tr = [i for i in imgs if i["transcription"]]
    a(f"원문 페이지의 이미지 {len(imgs)}개 중 정보가 담긴 {len(tr)}개를 사람이 보고 원문 그대로 받아 적었다(**전사본 · 별도 검증 필요**). "
      f"나머지 {len(imgs) - len(tr)}개는 '미분석'(홍보·스크린샷 여부 미확인)으로 원문 파일 '원문_이미지·링크' 시트에 목록만 있다.")
    a("")
    for i in tr:
        a(f"#### {i['image_id']} · {i['page_title']}")
        a("")
        a(f"- image_type: {i['image_type']} · document_id: `{i['document_id']}` · source_url: {i['source_url']}")
        if i.get("image_description") and not i["image_description"].startswith("("):
            a(f"- 설명: {i['image_description']}")
        a("")
        a(i["transcription"].replace("[이미지 전사]", "").strip())
        a("")
    a("첨부파일(원본 PDF·엑셀·HWP)은 1장 표의 원문 URL로 받을 수 있고, 원본 바이트·sha256은 원문 파일 '문서목록' 시트에 있다.")
    a("")

    # 6
    a("## 6. 주의사항 및 원문 오류 (보강)")
    a("")
    a("### 6-1. 공식 문서 간 차이 — 하나를 고르지 않음, 사무국 확인 필요")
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
    a("### 6-2. 원문 오류 의심")
    a("")
    L.extend(mdtable(["항목", "값", "문서", "판단"], [[r["topic"], r["value"], r["page_title"] + (f" {r['loc']}" if r.get("loc") else ""), r["판단"]]
                                                  for r in en["suspected_errors"] if (r["document_id"] or "").startswith("sourcing2026")]))
    a("")
    a("### 6-3. 이용 시 주의")
    a("")
    a("- 2026-11-02 기준 자료. 주요 마감(참가신청·부대시설·잔금)은 이미 지났을 수 있으니 최신 공지를 함께 확인.")
    a("- 2026 부스배치도·참가업체 리스트는 공식 홈페이지에 아직 없음(7장).")
    a("- 공식 페이지에 공개된 자료라도 AI 학습·재사용 권한은 별도 확인 필요.")
    a("")

    # 7
    a("## 7. 미수집·제외")
    a("")
    L.extend(mdtable(["자료", "상태", "사유", "주소"], [[x["name"], x["status"], x["reason"], x.get("url") or ""] for x in nc]))
    a("")

    # 8
    a("## 8. 관련 문서")
    a("")
    a("팀 정제본 폴더의 코엑스 공통 자료(전시장 규정·시설·협력업체는 행사와 관계없이 적용):")
    for t in TEAM_RELATED:
        a(f"- `{t}`")
    a("")
    a("참고용 2025 회차 매뉴얼(원문 파일에만 수록, 현재 기준 아님):")
    for d in d25:
        a(f"- {d['page_title']} — {d['source_url']}")
    a("")

    # 9
    a("## 9. RAG 청킹 참조")
    a("")
    a(f"- 이 문서의 검색 단위: 청크 **{len(ch26)}개** (원문 정제 {sum(1 for c in ch26 if c['source_type'] == '원문 정제')} · 이미지 전사 {sum(1 for c in ch26 if c['source_type'] != '원문 정제')})")
    a(f"- JSONL: {GH}data/processed/chunks.jsonl (`document_id`가 `sourcing2026-`로 시작하는 행)")
    a("- 필드: chunk_id · document_id · operator · category · subcategory · document_type · facility · section · content · source_url · page_title · source_type · validation_status · image_reference · version · collected_at · related_documents")
    a("- content 첫 줄은 `[행사 · 문서 · 섹션]` 문맥 머리말 → 청크 하나만 검색돼도 무엇에 대한 내용인지 알 수 있음")
    a("- 청크 기준: 원문 번호 제목(1. / 가. / [Section n] / ■) 단위, 180자 미만은 다음 섹션과 합치고 1,400자 안팎에서 나눔(표 머리글 반복)")
    a("")

    # 10
    a("## 10. 정제·검증 기록")
    a("")
    a("정제 규칙(의미 변경 없음): 연속 공백 1칸 · 괄호 안 공백 제거 · `02 - 6000 - 8694` → `02-6000-8694` · 단독 글머리표를 다음 줄과 합침 · '뒤로가기/HOME/INDEX' 줄 제거 · 하위 목록뿐인 목차 페이지 제외 · 원문 `|` 표 → Markdown 표 · PDF 제어문자(NUL) 제거.")
    a("")
    rep = open(os.path.join(P, "collection_report.md"), encoding="utf-8").read()
    sec = rep.split("## 품질 점검 (지침 6장)")[1].split("## ")[0].strip()
    a("지침 6장 품질 점검(전체 데이터셋 기준):")
    a("")
    a(sec)
    a("")
    a(f"빌드: `python -m backend.pipeline.build && python scripts/export_teams.py` · 소스: {GH}")
    a("")
    text = "\n".join(L)
    text = re.sub(r"\n{3,}", "\n\n", text)
    path = os.path.join(OUTDIR, "정제본", MD_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
    return path, len(ch26), len(text)


if __name__ == "__main__":
    cat, man, chunks, st, en = load()
    p1, raws, nc = build_raw(cat, man)
    print(p1, len(raws))
    print(build_md(cat, man, chunks, st, en, raws, nc))
