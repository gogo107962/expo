"""data/processed/ → 팀즈 공유용 엑셀 2개: 원문 / 정제본.

실행: python -m backend.pipeline.build && python scripts/export_xlsx.py [출력 폴더]
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "data", "processed")
OUTDIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(P, "export")
DATE = "20261103"
GH = "https://github.com/trewqyu/expo/tree/feature/ai-assistant-mvp/expo-flow-ai/"
LIMIT = 32000  # 엑셀 셀 최대 32,767자

F = "Arial"
HF = Font(name=F, bold=True, color="FFFFFF", size=10)
HFILL = PatternFill("solid", fgColor="1F3A5F")
BF = Font(name=F, size=10)
BOLD = Font(name=F, size=10, bold=True)
TITLE = Font(name=F, size=14, bold=True)
LINK = Font(name=F, size=10, color="0563C1", underline="single")
WARN = PatternFill("solid", fgColor="FFF4CE")
thin = Side(style="thin", color="D0D5DD")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")


def J(name):
    return json.load(open(os.path.join(P, name), encoding="utf-8"))


def table(wb, title, cols, rows, widths, wrap_cols=(), warn=None):
    """cols: 머리글 목록, rows: 리스트의 리스트."""
    ws = wb.create_sheet(title)
    ws.append(cols)
    for c, w in enumerate(widths, 1):
        cell = ws.cell(row=1, column=c)
        cell.font, cell.fill, cell.border = HF, HFILL, BOX
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.row_dimensions[1].height = 30
    for r in rows:
        vals = [("" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)) for v in r]
        ws.append([ILLEGAL_CHARACTERS_RE.sub("␀", v) if isinstance(v, str) else v for v in vals])  # 엑셀에 못 넣는 제어문자는 ␀로 표시
        rr = ws.max_row
        flag = warn(r) if warn else False
        for c in range(1, len(cols) + 1):
            cell = ws.cell(row=rr, column=c)
            cell.font, cell.border = BF, BOX
            cell.alignment = WRAP if cols[c - 1] in wrap_cols else TOP
            if flag:
                cell.fill = WARN
            v = cell.value
            if isinstance(v, str) and v.startswith("="):  # 원문 텍스트가 '='로 시작하면 수식이 아니라 글자로 저장
                cell.data_type = "s"
            if isinstance(v, str) and v.startswith("http") and " " not in v and len(v) < 2000:
                cell.hyperlink, cell.font = v, LINK
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(ws.max_row, 2)}"
    return ws


def guide(wb, title, blocks):
    ws = wb.active
    ws.title = title
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 110
    ws.append([blocks[0]])
    ws["A1"].font = TITLE
    ws.append([])
    for b in blocks[1:]:
        if isinstance(b, str):
            ws.append([b])
            ws.cell(row=ws.max_row, column=1).font = BOLD
            ws.cell(row=ws.max_row, column=1).fill = PatternFill("solid", fgColor="E8EEF6")
            ws.merge_cells(start_row=ws.max_row, start_column=1, end_row=ws.max_row, end_column=2)
        else:
            ws.append(list(b))
            ws.cell(row=ws.max_row, column=1).font = BOLD
            ws.cell(row=ws.max_row, column=1).alignment = TOP
            c2 = ws.cell(row=ws.max_row, column=2)
            c2.font, c2.alignment = BF, Alignment(wrap_text=True, vertical="top", horizontal="left")
            if isinstance(c2.value, str) and c2.value.startswith("http"):
                c2.hyperlink, c2.font = c2.value, LINK
    return ws


def split(text):
    text = text or ""
    if len(text) <= LIMIT:
        return [text]
    return [text[i:i + LIMIT] for i in range(0, len(text), LIMIT)]


# =================================================================== 원문
def build_raw():
    cat = J("raw_catalog.json")
    man = J("master_manifest.json")
    raws = cat["raw_documents"]
    full = {}
    for f in ("faq", "records"):
        pass
    # FAQ·표 원문은 원천 파일에서 직접 읽는다
    wb = Workbook()
    st = ["수집 완료", "수집 일부 완료", "접근 불가", "원문에 정보 없음", "별도 검증 필요"]
    guide(wb, "안내", [
        "EXPO FLOW AI · 업무지식 원문(Raw Data) — 소싱인마켓 2026 · 코엑스",
        "이 파일은",
        ("목적", "AI Assistant(RAG)에 쓸 공식 자료의 원문을 고치지 않고 그대로 모은 A단계(Raw) 데이터. 요약·교정 없음. 원문의 오타·깨진 글자·이상 표기도 그대로 보존."),
        ("기준", "팀「업무지식 데이터 수집 및 RAG 데이터셋 구축 지침」 2장 조건 1·3-A"),
        ("수집일", "2026-11-02 (코엑스 이용 안내서·푸드위크 가이드는 2026-10-30)"),
        ("짝 파일", f"EXPO_FLOW_AI_정제본_{DATE}.xlsx — 이 원문을 정제·구조화·검증한 B·C단계"),
        ("원천 파일(JSON)", GH + "data/sources"),
        ("수집 방법 상세", GH + "docs/DATA_COLLECTION.md"),
        "요약 (수식으로 계산)",
        ("원문 문서 수", "=COUNTA('문서목록'!A:A)-1"),
        ("원문 텍스트 행", "=COUNTA('원문_본문'!A:A)-1"),
        ("FAQ 문항", "=COUNTA('원문_FAQ'!A:A)-1"),
        ("총 글자 수(문서목록 합계)", "=SUM('문서목록'!N:N)"),
        ("미수집·제외", "=COUNTA('미수집'!A:A)-1"),
        "시트 설명",
        ("문서목록", "원문 문서 1건 = 1행. 출처·형식·수집 방법·상태·원본 지문(sha256)·글자 수"),
        ("원문_본문", "웹페이지 본문, 첨부파일(PDF 쪽 / 엑셀 시트 / HWP 본문)의 원문 텍스트. 3만2천 자가 넘으면 여러 행으로 나눔(조각 번호)"),
        ("원문_FAQ", "행사 공식 FAQ 질문·답변 원문(16개 행사 233문항)"),
        ("원문_협력업체 / 원문_신청서양식 / 원문_도면목록", "코엑스 BUSINESS 사이트 표를 행 그대로"),
        ("원문_이미지·링크", "원문 페이지에 있던 이미지·첨부·외부 링크 목록(원문에 적힌 alt·캡션만, 분석 없음)"),
        ("미수집", "수집하지 못했거나 제외한 자료와 사유"),
        "수집 상태 정의",
        ("수집 완료", "원문 전체를 옮기고 대조함"),
        ("수집 일부 완료", "일부만 텍스트로 확보(예: 도면 이미지 쪽 제외)"),
        ("접근 불가", "서버가 접근을 막음"),
        ("원문에 정보 없음", "공식 페이지에 해당 정보가 아직 없음"),
        ("별도 검증 필요", "수기 전사 등 원문 대조가 기계적으로 안 된 것"),
        "수집 원칙",
        ("1", "공식 출처만(행사 공식 홈페이지·참가기업 매뉴얼·코엑스 BUSINESS·그 첨부). 블로그·뉴스 제외"),
        ("2", "원문 그대로. 표는 한 줄에 한 행, 칸은 ' | ' (엑셀은 탭)"),
        ("3", "첨부는 내려받지 않고 페이지 안에서 pdf.js·SheetJS·CFB(hwp)로 추출, 쪽마다 sha256을 브라우저·저장본 양쪽에서 대조"),
        ("4", "그림으로만 된 정보는 원문에 '텍스트 없음'으로 두고, 받아 적은 전사본은 정제본(보강)에만 둠"),
        ("5", "엑셀 셀에 넣을 수 없는 제어문자(PDF 추출 때 생긴 NUL)는 ␀ 기호로 표시(굿플랜 안내 PDF 11곳). 원천 JSON에는 그대로 있음"),
    ])
    rows = []
    for r in raws:
        rows.append([r["raw_id"], r["family"], r["owner"], r["operator"], r.get("edition"), r["title"], r["format"],
                     r.get("source_url"), r.get("found_on"), r["collected_at"], r.get("method"), r["status"], r.get("units"),
                     r.get("chars"), r.get("bytes"), r.get("sha256"), len(r.get("images") or []), len(r.get("attachments") or []),
                     GH + r["path"], r.get("note")])
    table(wb, "문서목록", ["raw_id", "구분", "출처 주체", "운영 주체", "회차", "자료명", "형식", "원문 URL", "걸려 있던 페이지",
                       "수집일", "수집 방법", "수집 상태", "단위 수(쪽·시트·문항·행)", "글자 수", "원본 바이트", "원본 sha256",
                       "이미지 수", "첨부 링크 수", "원천 파일(GitHub)", "수집 메모(원문 이상 표기 등)"],
          rows, [10, 16, 9, 26, 6, 40, 9, 40, 30, 11, 22, 13, 10, 9, 12, 24, 8, 8, 40, 60],
          wrap_cols=("자료명", "수집 메모(원문 이상 표기 등)", "운영 주체", "걸려 있던 페이지"),
          warn=lambda r: r[11] != "수집 완료")

    title = {r["raw_id"]: r["title"] for r in raws}
    body = []
    for u in cat["raw_units"]:
        if u["raw_id"].startswith(("FAQ-", "CX-T")):
            continue
        parts = split(u["text"])
        for i, t in enumerate(parts, 1):
            body.append([u["raw_id"], title[u["raw_id"]], u["loc"], f"{i}/{len(parts)}", t, u["sha256_16"]])
    table(wb, "원문_본문", ["raw_id", "자료명", "위치(본문/쪽/시트)", "조각", "원문 텍스트", "텍스트 지문(sha256 앞 16자)"],
          body, [10, 36, 16, 6, 120, 18], wrap_cols=("원문 텍스트", "자료명"))

    src = os.path.join(ROOT, "data", "sources")
    faq = []
    for r in raws:
        if r["raw_id"].startswith("FAQ-"):
            j = json.load(open(os.path.join(ROOT, r["path"]), encoding="utf-8"))
            for q in j["items"]:
                faq.append([r["raw_id"], j["event"], q["n"], q.get("audience"), q.get("category"), q["question"], q["answer"],
                            q.get("source_url") or r.get("source_url")])
    table(wb, "원문_FAQ", ["raw_id", "행사", "번호", "대상", "분류(수집팀 부여)", "질문(원문)", "답변(원문)", "출처 URL"],
          faq, [16, 26, 6, 9, 14, 45, 80, 40], wrap_cols=("질문(원문)", "답변(원문)", "행사"))

    for r in raws:
        if r["raw_id"].startswith("CX-T"):
            j = json.load(open(os.path.join(ROOT, r["path"]), encoding="utf-8"))
            name = {"coex_cooperative_firms": "원문_협력업체", "coex_lease_forms": "원문_신청서양식", "coex_floor_plans": "원문_도면목록"}[r["file_key"]]
            fields = j["fields"]
            table(wb, name, ["raw_id", "행"] + fields, [[r["raw_id"], i] + [x.get(f, "") for f in fields] for i, x in enumerate(j["records"], 1)],
                  [10, 6] + [max(12, min(60, max(len(str(x.get(f, ""))) for x in j["records"]) + 2)) for f in fields])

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
    table(wb, "원문_이미지·링크", ["raw_id", "페이지", "종류", "원문 alt·캡션·이름", "원본 주소"], links, [10, 36, 9, 40, 80],
          wrap_cols=("페이지", "원문 alt·캡션·이름"))

    table(wb, "미수집", ["자료", "주소", "상태", "사유"], [[n["name"], n.get("url"), n["status"], n["reason"]] for n in man["not_collected"]],
          [44, 50, 16, 70], wrap_cols=("자료", "사유"), warn=lambda r: r[2] in ("접근 불가", "미수집"))
    path = os.path.join(OUTDIR, f"EXPO_FLOW_AI_원문_{DATE}.xlsx")
    wb.save(path)
    return path, len(raws), len(body), len(faq)


# =================================================================== 정제본
def build_clean():
    man = J("master_manifest.json")
    chunks = [json.loads(l) for l in open(os.path.join(P, "chunks.jsonl"), encoding="utf-8")]
    st = J("structured.json")
    en = J("enriched.json")
    rep = open(os.path.join(P, "collection_report.md"), encoding="utf-8").read()
    wb = Workbook()
    guide(wb, "안내", [
        "EXPO FLOW AI · 업무지식 정제본(Cleaned + Enriched) — 소싱인마켓 2026 · 코엑스",
        "이 파일은",
        ("목적", "원문 파일(A)을 RAG 검색에 맞게 정제·구조화(B)하고, 분석·검증 정보를 원문 사실과 분리해 보강(C)한 데이터"),
        ("기준", "팀「업무지식 데이터 수집 및 RAG 데이터셋 구축 지침」 3~6장"),
        ("짝 파일", f"EXPO_FLOW_AI_원문_{DATE}.xlsx (raw_id로 연결)"),
        ("빌드", "python -m backend.pipeline.build → data/processed/ (chunks.jsonl · master_manifest.json · structured.json · enriched.json · collection_report.md)"),
        ("GitHub", GH + "data/processed"),
        "요약 (수식으로 계산)",
        ("정제 문서 수", "=COUNTA('문서목록'!A:A)-1"),
        ("RAG 청크 수", "=COUNTA('청크(RAG)'!A:A)-1"),
        ("이미지 전사 청크", "=COUNTIF('청크(RAG)'!J:J,\"이미지 전사*\")"),
        ("확인 필요 표시 청크", "=COUNTIF('청크(RAG)'!K:K,\"*확인 필요*\")"),
        ("문서 간 차이(행)", "=COUNTA('보강_문서간차이'!A:A)-1"),
        ("품질 점검 통과(처리 포함)", "=(COUNTIF('검증결과'!B:B,\"통과\")+COUNTIF('검증결과'!B:B,\"처리\"))&\" / \"&(COUNTA('검증결과'!A:A)-1)"),
        "정제 규칙 (B단계 · 의미 변경 없음)",
        ("표기 정리", "연속 공백 1칸, 괄호 안 공백 제거, '02 - 6000 - 8694' → '02-6000-8694', 단독 글머리표(•)·번호를 다음 줄과 합침"),
        ("제거", "'뒤로가기'·'HOME'·'INDEX' 같은 내비게이션 줄, 하위 목록뿐인 목차 페이지(문서목록에는 남김), 중복(EMS 매뉴얼 다른 판본의 같은 쪽, 지정등록업체 '전체' 시트)"),
        ("섹션", "원문의 번호 제목(1. / 가. / [Section n] / ■)을 섹션 경계로 사용. 짧은 섹션은 다음 섹션과 합치고(180자 미만), 긴 섹션은 1,400자 안팎으로 나누며 표 머리글을 반복"),
        ("표", "원문 ' | ' 표를 Markdown 표로 변환(행·열 그대로)"),
        ("문맥 머리말", "모든 청크 첫 줄에 [행사 · 문서 · 섹션] — 청크 하나만 검색돼도 무엇에 대한 내용인지 알 수 있게"),
        "분류 체계",
        ("category(9)", "매뉴얼 · 신청서 양식 · 협력업체 · 전시홀 정보 · 배치도 · 부스 정보 · 전시회 정보 · FAQ · 공지 (팀 보드 기준)"),
        ("owner", "코엑스(전시장 공통) / 주최사(행사별)"),
        ("source_type", "원문 정제 / 이미지 전사(보강)"),
        ("validation_status", "원문 대조 완료 · 전사본 별도 검증 필요 · 문서 간 차이 사무국 확인 필요 · 지난 회차(2025) · 수기 전사"),
        "원문 값과 정규화 값",
        ("정형_ 시트", "source_value = 원문 그대로 인용, normalized_value = 날짜(YYYY-MM-DD)·금액(원)·면적(㎡)으로 바꾼 값, validation_status/validation_note = 검증 상태. 문서끼리 다르면 하나를 고르지 않고 모두 남김"),
        "주의",
        ("EMS", "코엑스 EMS와 연동하지 않음 → 제출·승인 상태는 알 수 없음('제출 여부 확인 필요')"),
        ("이미지", "이미지 121개 중 정보성 이미지 31개만 전사. 나머지 90개는 '미분석'(홍보·스크린샷 여부 미확인)"),
        ("권한", "공식 페이지에 공개된 자료라도 AI 학습·재사용 권한은 별도 확인 필요"),
    ])

    docs = man["documents"]
    table(wb, "문서목록", ["document_id", "raw_id", "page_title", "category", "subcategory", "document_type", "operator", "owner", "event",
                       "facility", "version", "source_url", "collected_at", "collection_status", "validation_status", "청크 수", "related_documents", "정제 메모"],
          [[d["document_id"], d["raw_id"], d["page_title"], d["category"], d["subcategory"], d["document_type"], d["operator"], d["owner"],
            d["event"], d["facility"], d["version"], d["source_url"], d["collected_at"], d["collection_status"], d["validation_status"],
            None, ", ".join(d["related_documents"]), " / ".join(d["notes"])] for d in docs],
          [34, 10, 36, 12, 18, 16, 24, 8, 16, 12, 18, 40, 11, 13, 26, 8, 40, 60],
          wrap_cols=("page_title", "정제 메모", "operator", "related_documents"),
          warn=lambda r: "확인" in (r[14] or "") or "2025" in (r[14] or ""))
    ws = wb["문서목록"]
    for r in range(2, ws.max_row + 1):
        ws.cell(row=r, column=16, value=f"=COUNTIF('청크(RAG)'!$B:$B,A{r})")

    cols = ["chunk_id", "document_id", "category", "subcategory", "document_type", "operator", "facility", "section", "content",
            "source_type", "validation_status", "image_reference", "page_title", "source_url", "version", "collected_at", "related_documents"]
    table(wb, "청크(RAG)", cols, [[c.get(k) if k != "related_documents" else ", ".join(c[k]) for k in cols] for c in chunks],
          [32, 30, 12, 16, 14, 22, 12, 26, 100, 14, 26, 10, 30, 36, 18, 11, 30],
          wrap_cols=("content", "section", "validation_status", "page_title"),
          warn=lambda r: "확인" in (r[10] or "") or r[9] != "원문 정제")

    def stab(name, rows, widths=None, wrap=()):
        if not rows:
            return
        cols = list(rows[0].keys())
        for r in rows[1:]:
            for k in r:
                if k not in cols:
                    cols.append(k)
        table(wb, name, cols, [[r.get(k) for k in cols] for r in rows],
              widths or [min(60, max(10, max(len(str(r.get(k) or "")) for r in rows[:200]) + 2)) for k in cols],
              wrap_cols=wrap, warn=lambda r: any(isinstance(v, str) and ("차이" in v or "미표기" in v or "없음" in v) for v in r))

    stab("정형_일정", st["일정"], wrap=("source_value", "validation_note", "항목", "근거 문서"))
    stab("정형_비용", st["비용"], wrap=("source_value", "validation_note"))
    stab("정형_제출서류", st["제출서류"], [16, 8, 40, 11, 20, 18, 30, 22, 80, 24, 50, 22], wrap=("항목", "근거(원문 인용)", "메모", "어디서", "확인 필요"))
    stab("정형_전시홀", st["전시홀"], wrap=("validation_note", "capacity_source_value", "use_source_value"))
    stab("정형_협력업체", st["협력업체"])
    stab("보강_문서간차이", en["conflicts"], [20, 22, 8, 18, 34, 34, 8, 60, 34, 28, 40], wrap=("source_value(원문 인용)", "note", "page_title", "topic"))
    stab("보강_원문오류의심", en["suspected_errors"], [16, 30, 10, 40, 34, 34, 8, 50, 34, 30, 40], wrap=("source_value(원문 인용)", "note", "value", "topic"))
    stab("보강_이미지", en["images"], [9, 34, 30, 16, 50, 50, 12, 80, 22], wrap=("transcription", "image_description", "page_title"))

    checks = []
    in_checks = False
    for line in rep.split("\n"):
        if line.startswith("## 품질 점검"):
            in_checks = True
            continue
        if in_checks and line.startswith("| ") and not line.startswith("| 점검") and not line.startswith("|---"):
            a, b, c = [x.strip() for x in line.strip("|").split(" | ", 2)]
            checks.append([a, b, c])
        elif in_checks and line.startswith("## "):
            break
    table(wb, "검증결과", ["점검 항목(지침 6장)", "결과", "내용"], checks, [24, 10, 120], wrap_cols=("내용",),
          warn=lambda r: r[1] not in ("통과", "처리"))
    path = os.path.join(OUTDIR, f"EXPO_FLOW_AI_정제본_{DATE}.xlsx")
    wb.save(path)
    return path, len(docs), len(chunks)


if __name__ == "__main__":
    os.makedirs(OUTDIR, exist_ok=True)
    print(build_raw())
    print(build_clean())
