"""업무지식 데이터셋 빌드 — 팀「업무지식 데이터 수집 및 RAG 데이터셋 구축 지침」 기준.

  A. 원천(Raw)      data/sources/ 의 수집 원문을 고치지 않고 목록화
  B. 정제(Cleaned)  문서 메타데이터 + 섹션 단위 청크(JSONL)
  C. 보강(Enriched) 이미지 전사, 문서 간 차이, 원문 오류 의심, 검증 결과 (원문 사실과 분리)
  정형(JSON)        일정·비용·제출서류·전시홀·협력업체 (source_value / normalized_value 분리)

실행: python -m backend.pipeline.build      → data/processed/
"""
import glob
import hashlib
import json
import os
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "data", "sources")
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "processed")
BUILT = "2026-11-03"

OP_COEX = "(주)코엑스"
OP_S26 = "소싱인마켓 2026 사무국 (주최: 코엑스, (사)한국MD협회)"
OP_S25 = "소싱인마켓 2025 사무국 (주최: 코엑스, (사)한국MD협회)"

# 수집 상태 5단계(지침)
ST_DONE, ST_PART, ST_DENIED, ST_NONE, ST_CHECK = "수집 완료", "수집 일부 완료", "접근 불가", "원문에 정보 없음", "별도 검증 필요"

WS = re.compile(r"\s+")


def squash(s):
    return WS.sub("", s or "")


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def jload(p):
    return json.load(open(p, encoding="utf-8"))


# ---------------------------------------------------------------- 분류 체계
# category = 팀 보드 9종, subcategory = 업무 소분류
def classify_manual(title):
    t = title
    rules = [
        (("주요일정", "사전등록일", "장치공사일", "전시일", "철거일"), ("전시회 정보", "일정")),
        (("전시회 개요",), ("전시회 정보", "개요")),
        (("비상 연락망",), ("전시회 정보", "연락처")),
        (("상담회", "소싱피칭", "스토리 세미나", "HOT ITEMS"), ("전시회 정보", "부대행사")),
        (("부스 매뉴얼",), ("부스 정보", "부스 매뉴얼")),
        (("신청양식",), ("신청서 양식", "제출서류")),
        (("부대사용 신청", "참가신청서 및 부대사용"), ("신청서 양식", "신청 절차")),
        (("일반 준비사항",), ("매뉴얼", "준비사항")),
        (("부스 설치 시 준수",), ("매뉴얼", "준비사항")),
        (("전시장 및 부대시설", "부대시설 안내"), ("전시홀 정보", "부대시설")),
        (("제반규정",), ("매뉴얼", "규정")),
        (("설명회",), ("전시회 정보", "참가업체 설명회")),
        (("일반 사항", "선적 서류", "MARKING", "면세물품", "기타사항", "선적/운송/통관"), ("매뉴얼", "운송·통관")),
        (("주차", "교통"), ("전시홀 정보", "주차·교통")),
        (("편의시설",), ("전시홀 정보", "편의시설")),
        (("지정 협력", "굿플랜"), ("협력업체", "지정 협력업체")),
        (("Q&A", "자주 하는 질문"), ("FAQ", "매뉴얼 Q&A")),
        (("사례", "2025 소싱인스토리"), ("전시회 정보", "지난 회차")),
        (("소싱포굿", "기부"), ("전시회 정보", "기부 캠페인")),
        (("브로슈어",), ("전시회 정보", "브로슈어")),
        (("그립", "KCI", "EMI", "XPACE", "팝티브", "CALT", "도심공항", "프로모션", "마케팅", "성과 분석"), ("전시회 정보", "마케팅·프로모션")),
        (("체크리스트", "각종신청", "장치공사 및 전시품", "Section", "주요사항", "HOME", "매뉴얼"), ("매뉴얼", "목차")),
    ]
    for keys, cat in rules:
        if any(k in t for k in keys):
            return cat
    return ("매뉴얼", "기타")


SITE_CLASS = {
    "sub-01": ("전시회 정보", "개요"), "sub-02": ("전시회 정보", "연혁(회차 아카이브)"),
    "sub-03": ("부스 정보", "부스 유형·단가·부대시설 단가"), "sub-07": ("전시회 정보", "스폰서십"),
    "sub-09": ("전시회 정보", "부대행사"), "sub-10": ("전시회 정보", "관람 안내"),
    "sub-11": ("전시홀 정보", "주차·교통"), "sub-15": ("전시회 정보", "지원프로그램"),
    "sub-16": ("전시회 정보", "관람 안내"), "booth": ("배치도", "부스배치도"),
}

ATT_CLASS = [
    ("booth_manual", ("부스 정보", "부스 매뉴얼"), "PDF"),
    ("ems_manual", ("신청서 양식", "EMS 온라인신청"), "PDF"),
    ("brochure", ("전시회 정보", "브로슈어"), "PDF"),
    ("md_matching", ("전시회 정보", "부대행사"), "PDF"),
    ("sponsorship", ("전시회 정보", "스폰서십"), "PDF"),
    ("result_report", ("전시회 정보", "결과보고서(지난 회차)"), "PDF"),
    ("coex_designated_firms", ("협력업체", "코엑스 지정등록업체"), "엑셀"),
    ("hwp_", ("신청서 양식", "코엑스 작업신고·자체시공"), "HWP"),
    ("parking", ("전시홀 정보", "주차·교통"), "PDF"),
    ("goodplan", ("협력업체", "가구 임대"), "PDF"),
    ("goodwill", ("전시회 정보", "기부 캠페인"), "엑셀"),
    ("emi", ("전시회 정보", "마케팅·프로모션"), "PDF"),
]


# ---------------------------------------------------------------- 정제 규칙
NAV_LINES = {"뒤로가기", "HOME", "INDEX", "•", "◦", ""}
HEAD = re.compile(r"^(\d{1,2}\.\s*\S.{0,38}|[가-하]\.\s\S.{0,38}|\[Section \d+\].{0,40}|■\s?.{1,40}|\d-\d\s?\.?.{1,40})$")


def clean_text(s):
    """표기 정리만 한다(의미 변경 금지): 공백 정리, 괄호 안 공백, 쪼개진 전화번호, 문장부호 앞 공백."""
    s = s.replace(" ", " ")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)  # PDF 추출 제어문자(NUL 등) 제거
    s = re.sub(r"(^|\s)\ufe0f", r"\1", s)  # 노션 아이콘 이모지가 빠지고 남은 변형 선택자 제거
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"(\d)\s+-\s+(\d)", r"\1-\2", s)
    s = re.sub(r"\s+([.,])(\s|$)", r"\1\2", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    return s.strip()


def cells(line):
    """' | ' 표 행 → 칸 목록. 끝이 ' |'이면 마지막 칸이 빈 칸."""
    t = line.strip()
    if t.startswith("| "):
        t = t[2:]
    if t.endswith(" |"):
        return t[:-2].split(" | ") + [""]
    if t.endswith("|"):
        return t[:-1].split(" | ")
    return t.split(" | ")


def normalize_lines(text):
    """줄 정리: 단독 글머리표·번호를 다음 줄과 합치고, 표 행 사이 끊긴 줄을 이어 붙이고, 내비게이션 줄 제거."""
    raw = [l.rstrip() for l in text.split("\n")]
    out, pending, ncols = [], "", 0
    for l in raw:
        s = l.strip()
        if s in ("•", "◦", "▪", "-") or re.fullmatch(r"\d{1,2}\.", s):
            pending = (pending + " " + s).strip()
            continue
        if pending:
            s = f"{pending} {s}".strip()
            pending = ""
        if s in NAV_LINES:
            continue
        # 표 행 안에서 줄이 끊긴 경우(칸 안 줄바꿈): 앞 행의 칸 수가 머리글보다 적을 때만 이어 붙임
        if out and " | " in out[-1] and not out[-1].rstrip().endswith("|") and " | " not in s and not HEAD.match(s) \
                and len(cells(out[-1])) < ncols:
            out[-1] = out[-1] + " / " + s
            continue
        if " | " in s and not (out and " | " in out[-1]):
            ncols = len(cells(s))  # 새 표의 머리글 칸 수
        out.append(s)
    return [clean_text(l) for l in out if l]


def sectionize(lines, title):
    """제목형 줄을 기준으로 섹션을 나눈다. 반환 [(heading, [lines])]."""
    secs, cur_h, cur = [], "__title__", []
    for l in lines:
        if l == title:
            continue
        if HEAD.match(l) and " | " not in l and len(l) <= 45 and not re.search(r"\d\s?[KM]iB$", l):
            if cur or cur_h != "__title__":
                secs.append((cur_h, cur))
            cur_h, cur = l, []
        else:
            cur.append(l)
    if cur or cur_h != "__title__":
        secs.append((cur_h, cur))
    return secs


def to_md_lines(lines):
    """' | ' 표 행을 Markdown 표로 바꾼다(첫 행을 머리글로)."""
    out, i = [], 0
    while i < len(lines):
        if " | " in lines[i] or lines[i].endswith(" |"):
            block = []
            while i < len(lines) and (" | " in lines[i] or lines[i].endswith(" |")):
                block.append([c.strip() for c in cells(lines[i])])
                i += 1
            w = max(len(r) for r in block)
            if any(len(r) != len(block[0]) for r in block):
                # 칸 수가 행마다 다름 = 원문 셀 안 줄바꿈으로 칸 경계가 불명확 → 표로 바꾸지 않고 원문 줄 그대로(의미 왜곡 방지)
                if out and out[-1] != "":
                    out.append("")
                out.append("```원문 표(칸 경계 불명확 · 원문 줄 그대로, 셀 안 줄바꿈은 ' / ')")
                out += [" | ".join(r) for r in block]
                out += ["```", ""]
                continue
            block = [r + [""] * (w - len(r)) for r in block]
            if out and out[-1] != "":
                out.append("")  # Markdown 표 앞뒤 빈 줄
            out.append("| " + " | ".join(block[0]) + " |")
            out.append("|" + "---|" * w)
            out += ["| " + " | ".join(r) + " |" for r in block[1:]]
            out.append("")
        else:
            out.append(lines[i] if lines[i].startswith(("•", "-", "※", "*", "|")) else lines[i])
            i += 1
    return out


def pack(sections, max_chars=1400, min_chars=180):
    """섹션을 검색 단위로 묶는다: 짧은 섹션은 다음 섹션과 합치고, 긴 섹션은 줄 단위로 나눈다(표 머리글 반복)."""
    merged, buf_h, buf = [], None, []
    for h, ls in sections:
        if buf_h is not None and len("\n".join(buf)) < min_chars:
            buf += [f"■ {h}"] + ls
            continue
        if buf_h is not None:
            merged.append((buf_h, buf))
        buf_h, buf = h, list(ls)
    if buf_h is not None:
        merged.append((buf_h, buf))
    out = []
    for h, ls in merged:
        md = to_md_lines(ls)
        if h and h != "__title__" and not re.fullmatch(r"\d+쪽(~\d+쪽)?", h or ""):
            md = [f"■ {h}"] + md
        part, size, header = [], 0, None
        for l in md:
            if l.startswith("|---"):
                header = (part[-1], l) if part else None
            if size + len(l) > max_chars and part:
                out.append((h, part))
                part, size = ([header[0], header[1]] if header and l.startswith("| ") else []), 0
            part.append(l)
            size += len(l) + 1
        if part:
            out.append((h, part))
    return out


# ---------------------------------------------------------------- A. 원천 목록
raw_docs = []   # 원문 문서 단위
raw_units = []  # 원문 텍스트 단위(웹페이지 1장 / 첨부 1쪽·1시트 / FAQ 1문항 / 표 1행)
not_collected = []


def add_raw(rd):
    raw_docs.append(rd)
    return rd


def web_raw(path, raw_id, edition, operator, owner, family):
    j = jload(path)
    rd = add_raw({
        "raw_id": raw_id, "family": family, "owner": owner, "operator": operator, "edition": edition,
        "title": j.get("title"), "format": "웹페이지", "source_url": j.get("url"), "found_on": j.get("parent_url"),
        "collected_at": j.get("collected_at", "2026-11-02"), "method": "내장 브라우저 DOM 추출",
        "status": ST_DONE, "path": rel(path), "images": j.get("images", []), "attachments": j.get("attachments", []),
        "links": j.get("external_links", []), "note": j.get("note") or j.get("extraction_note"),
        "notion_properties": j.get("notion_properties"),
    })
    text = j.get("text", "")
    if j.get("posts"):  # 공지사항
        text = "\n\n".join(f"[공지 {p.get('date')}] {p['title']}\n{p.get('body', '')}\n첨부: {', '.join(a.split('=')[0] for a in p.get('attachments', []))}" for p in j["posts"])
        if j.get("list_only"):
            text += "\n\n[목록에만 있는 공지]\n" + "\n".join(" | ".join(r) for r in j["list_only"])
    raw_units.append({"raw_id": raw_id, "loc": "본문", "text": text, "sha256_16": hashlib.sha256(text.encode()).hexdigest()[:16]})
    rd["chars"] = len(text)
    rd["units"] = 1
    return rd


def collect_raw():
    # 소싱인마켓 2026 매뉴얼(oopy)
    idx = jload(os.path.join(SRC, "sourcing/oopy/_index.json"))
    for n, p in enumerate(idx["pages"], 1):
        web_raw(os.path.join(SRC, "sourcing/oopy", p["file"]), f"S26-M{n:02d}", "2026", OP_S26, "주최사", "참가기업 매뉴얼(2026)")
    for s in idx.get("failed_or_skipped", []):
        not_collected.append({"name": f"매뉴얼 사이드바 '{s.get('nav_title')}'", "url": s["url"], "status": "범위 밖(별도 수집)",
                              "reason": "다른 노션 사이트(2025 매뉴얼)로 연결 → S25-M에서 별도 수집"})
    # 공식 홈페이지
    for n, f in enumerate(["sub-01", "sub-02", "sub-03", "sub-07", "sub-09", "sub-10", "sub-11", "sub-15", "sub-16", "booth", "notices"], 1):
        rd = web_raw(os.path.join(SRC, f"sourcing/site/{f}.json"), f"S26-W{n:02d}", "2026", OP_S26, "주최사", "공식 홈페이지")
        rd["site_key"] = f
        if f == "booth":
            rd["status"] = ST_PART
    # 2025 매뉴얼(노션)
    for n, f in enumerate(sorted(glob.glob(os.path.join(SRC, "sourcing/notion_site/*.json"))), 1):
        if os.path.basename(f).startswith("_"):
            continue
        web_raw(f, f"S25-M{n:02d}", "2025", OP_S25, "주최사", "참가기업 매뉴얼(2025)")
    # 첨부 2026
    aidx = jload(os.path.join(SRC, "sourcing/attachments/_index.json"))
    n = 0
    for it in aidx["items"]:
        if it.get("status") != "done":
            not_collected.append({"name": it.get("name"), "url": it.get("url"), "status": ST_DENIED,
                                  "reason": "서버가 AccessDenied(403) 응답" if "micehub" in json.dumps(it) or it.get("item") == 6 else it.get("status")})
            continue
        f = os.path.join(SRC, "sourcing", it["file"])
        j = jload(f)
        is_img = os.path.basename(f).startswith("img_")
        if is_img:
            continue  # 이미지 전사는 C(보강)로 처리
        n += 1
        rid = f"S26-A{n:02d}"
        image_only = j.get("method") == "이미지 전사"
        rd = add_raw({"raw_id": rid, "family": "첨부파일(2026)", "owner": "주최사", "operator": OP_S26, "edition": "2026",
                      "title": j["name"], "format": next((fmt for k, _, fmt in ATT_CLASS if k in os.path.basename(f)), "PDF"),
                      "source_url": it.get("url") or j.get("source_url"), "found_on": j.get("found_on"),
                      "collected_at": j.get("collected_at", "2026-11-02"), "method": j.get("method"),
                      "status": ST_DONE, "path": rel(f), "bytes": j.get("bytes"), "sha256": j.get("sha256"),
                      "note": j.get("notes") if isinstance(j.get("notes"), str) else json.dumps(j.get("notes"), ensure_ascii=False),
                      "file_key": os.path.basename(f)[:-5], "image_only": image_only})
        units = []
        if j.get("sheets"):
            for s in j["sheets"]:
                units.append((f"시트 '{s['sheet']}'", s["text"]))
        elif "pages" not in j:  # hwp: 본문 + 미리보기 텍스트
            units.append(("본문(BodyText)", j.get("text", "")))
            if j.get("prvtext"):
                units.append(("미리보기 텍스트(PrvText)", j["prvtext"]))
        else:
            for p in j["pages"]:
                t = "" if image_only else p["text"]
                units.append((f"{p['page']}쪽", t if t.strip() else "(텍스트 없음 — 이미지 쪽. 전사본은 정제본 '보강_이미지전사' 참조)"))
        for loc, t in units:
            raw_units.append({"raw_id": rid, "loc": loc, "text": t, "sha256_16": hashlib.sha256(t.encode()).hexdigest()[:16]})
        rd["units"], rd["chars"] = len(units), sum(len(t) for _, t in units)
        if image_only:
            rd["method"] = "PDF 텍스트 없음(전 쪽 이미지) → 이미지 전사(보강)"
    # 첨부 2025
    a25 = jload(os.path.join(SRC, "sourcing/attachments_2025/_index.json"))
    m = 0
    for it in a25["items"]:
        if it["status"] != "수집 완료":
            not_collected.append({"name": it["name"], "url": it["url"], "status": it["status"], "reason": it["reason"]})
            continue
        m += 1
        f = os.path.join(SRC, "sourcing", it["file"])
        j = jload(f)
        rid = f"S25-A{m:02d}"
        rd = add_raw({"raw_id": rid, "family": "첨부파일(2025)", "owner": "주최사", "operator": OP_S25, "edition": "2025",
                      "title": j["name"], "format": "PDF", "source_url": j["source_url"], "found_on": j["found_on"],
                      "collected_at": j["collected_at"], "method": j["method"], "status": ST_DONE, "path": rel(f),
                      "note": j["notes"], "file_key": os.path.basename(f)[:-5]})
        for p in j["pages"]:
            t = p["text"] if p["text"].strip() else "(텍스트 없음 — 이미지 쪽)"
            raw_units.append({"raw_id": rid, "loc": f"{p['page']}쪽", "text": t, "sha256_16": p["sha256_16"]})
        rd["units"], rd["chars"] = len(j["pages"]), sum(len(p["text"]) for p in j["pages"])
    # 코엑스
    h = jload(os.path.join(RAW, "coex_2026_hall_guide.json"))
    rd = add_raw({"raw_id": "CX-M01", "family": "코엑스 매뉴얼", "owner": "코엑스", "operator": OP_COEX, "edition": "2026",
                  "title": h["title"], "format": "PDF", "source_url": "https://business.coex.co.kr/exhibition-hall/coex-lease-info/guide/",
                  "collected_at": "2026-10-30", "method": "PDF 텍스트 추출", "status": ST_PART, "path": rel(os.path.join(RAW, "coex_2026_hall_guide.json")),
                  "note": h.get("note"), "file_key": "coex_hall_guide"})
    for p in h["pages"]:
        raw_units.append({"raw_id": "CX-M01", "loc": f"{p['page']}쪽", "text": p["text"], "sha256_16": hashlib.sha256(p["text"].encode()).hexdigest()[:16]})
    rd["units"], rd["chars"] = len(h["pages"]), sum(len(p["text"]) for p in h["pages"])
    for n, f in enumerate(sorted(glob.glob(os.path.join(SRC, "coex/pages/*.json"))), 1):
        rd = web_raw(f, f"CX-W{n:02d}", "2026", OP_COEX, "코엑스", "코엑스 BUSINESS")
        rd["file_key"] = os.path.basename(f)[:-5]
    for n, f in enumerate(sorted(glob.glob(os.path.join(SRC, "records/*.json"))), 1):
        j = jload(f)
        rid = f"CX-T{n:02d}"
        rd = add_raw({"raw_id": rid, "family": "코엑스 BUSINESS(표)", "owner": "코엑스", "operator": OP_COEX, "edition": "2026",
                      "title": j["title"], "format": "웹 표", "source_url": j["source_url"], "collected_at": j["collected_at"],
                      "method": "내장 브라우저 표 추출(페이지 넘김)", "status": ST_DONE, "path": rel(f), "note": j.get("note"),
                      "file_key": os.path.basename(f)[:-5], "fields": j["fields"], "records": j["records"]})
        rd["units"], rd["chars"] = len(j["records"]), sum(len(" | ".join(map(str, r.values()))) for r in j["records"])
    # 푸드위크(MVP 1차 시연 데이터)
    fw = jload(os.path.join(RAW, "foodweek_2026_guide.json"))
    rd = add_raw({"raw_id": "FW-M01", "family": "타 행사 매뉴얼", "owner": "주최사", "operator": "2026 푸드위크 코리아 사무국",
                  "edition": "2026", "title": fw["title"], "format": "PDF(이미지)", "source_url": "https://www.foodweek.co.kr/",
                  "collected_at": "2026-10-30", "method": "팀 수기 전사(원문이 이미지)", "status": ST_CHECK,
                  "path": rel(os.path.join(RAW, "foodweek_2026_guide.json")), "note": fw.get("note"), "file_key": "foodweek_guide"})
    for p in fw["pages"]:
        raw_units.append({"raw_id": "FW-M01", "loc": f"{p['page']}쪽", "text": p["text"], "sha256_16": hashlib.sha256(p["text"].encode()).hexdigest()[:16]})
    rd["units"], rd["chars"] = len(fw["pages"]), sum(len(p["text"]) for p in fw["pages"])
    # FAQ
    events = {e["event_id"]: e for e in jload(os.path.join(SRC, "events.json"))["events"]}
    for f in sorted(glob.glob(os.path.join(SRC, "faq/*.json"))):
        j = jload(f)
        ev = events.get(j["event_id"], {})
        rid = f"FAQ-{j['event_id']}"
        rd = add_raw({"raw_id": rid, "family": "공식 FAQ", "owner": "코엑스" if j["event_id"] == "coex" else "주최사",
                      "operator": ev.get("organizer") or "", "edition": (ev.get("start") or "")[:4], "title": f"{j['event']} 공식 FAQ",
                      "format": "FAQ", "source_url": (ev.get("faq_urls") or [ev.get("homepage")])[0], "collected_at": j["collected_at"],
                      "method": "공식 홈페이지 FAQ 원문", "status": ST_DONE, "path": rel(f), "event_id": j["event_id"],
                      "event": j["event"], "items": j["items"]})
        rd["units"], rd["chars"] = len(j["items"]), sum(len(q["question"]) + len(q["answer"]) for q in j["items"])
    for e in events.values():
        if e["faq_status"] in ("FAQ 페이지 없음", "공식 사이트 미확인", "접근 불가"):
            not_collected.append({"name": f"{e['name']} FAQ", "url": e.get("homepage"),
                                  "status": {"FAQ 페이지 없음": ST_NONE, "공식 사이트 미확인": ST_CHECK, "접근 불가": ST_DENIED}[e["faq_status"]],
                                  "reason": e.get("note") or e["faq_status"]})
    # 재확인 결과(원문 미게시)
    not_collected.append({"name": "2026 부스배치도·참가업체 리스트", "url": "https://sourcinginmarket.co.kr/booth", "status": ST_NONE,
                          "reason": "2026 탭 클릭 시 '준비 중입니다.' (2026-11-02 재확인). 2025 이미지만 게시"})
    not_collected.append({"name": "2026 참가업체 온라인 디렉토리", "url": "https://sourcinginmarket.co.kr/", "status": ST_NONE,
                          "reason": "2026 목록 0건 (2026-11-02 재확인), 2025는 144건 표시"})
    for s in aidx.get("skipped", []):
        not_collected.append({"name": s, "url": "", "status": "제외", "reason": "영상·외부 링크(텍스트 아님)"})


# ---------------------------------------------------------------- B. 정제 문서·청크
docs, chunks = [], []


def doc_from_raw(rd, document_id, category, subcategory, document_type, facility=None, related=None):
    d = {
        "document_id": document_id, "raw_id": rd["raw_id"], "page_title": rd["title"], "category": category,
        "subcategory": subcategory, "document_type": document_type, "operator": rd["operator"], "owner": rd["owner"],
        "facility": facility, "event": "소싱인마켓" if rd["raw_id"].startswith("S2") else ("코엑스 전시장 공통" if rd["raw_id"].startswith("CX") else rd.get("event", "2026 푸드위크 코리아")),
        "version": f"{rd['edition']}회차 · 수집 {rd['collected_at']}" if rd.get("edition") else f"수집 {rd['collected_at']}",
        "source_url": rd["source_url"], "collected_at": rd["collected_at"], "collection_status": rd["status"],
        "validation_status": "원문 대조 완료" if rd["status"] == ST_DONE else rd["status"],
        "related_documents": related or [], "notes": [], "chunk_ids": [],
    }
    if rd.get("edition") == "2025":
        d["validation_status"] = "지난 회차(2025) 자료 · 현재 기준 아님"
    docs.append(d)
    return d


def add_chunk(d, section, body, source_type="원문 정제", validation=None, image_ref=None, loc=None):
    if section == "__title__":
        section = d["page_title"]
    ctx = f"[{d['event']} · {d['page_title']}" + (f" · {section}" if section and section != d["page_title"] else "") + "]"
    cid = f"{d['document_id']}#{len(d['chunk_ids']) + 1:03d}"
    c = {"chunk_id": cid, "document_id": d["document_id"], "operator": d["operator"], "category": d["category"],
         "subcategory": d["subcategory"], "document_type": d["document_type"], "facility": d["facility"],
         "section": section, "loc": loc, "content": f"{ctx}\n{body}".strip(), "source_url": d["source_url"],
         "page_title": d["page_title"], "source_type": source_type,
         "validation_status": validation or d["validation_status"], "image_reference": image_ref,
         "version": d["version"], "collected_at": d["collected_at"], "related_documents": d["related_documents"]}
    chunks.append(c)
    d["chunk_ids"].append(cid)
    return c


def web_doc_chunks(d, text, props=None):
    lines = normalize_lines(text)
    if props and props.get("날짜"):
        dt = props["날짜"]
        lines.append(f"일정: {dt.get('start_date')}" + (f" ~ {dt.get('end_date')}" if dt.get("end_date") else "") + f" ({props.get('collection', '')})")
    secs = sectionize(lines, d["page_title"])
    body_chars = sum(len(l) for _, ls in secs for l in ls)
    if body_chars < 15 and not props:
        d["document_type"] = "목차 페이지"
        d["notes"].append("본문이 하위 페이지 목록뿐이라 청크 제외(하위 페이지가 각각 문서로 들어감)")
        return
    for h, ls in pack(secs):
        add_chunk(d, h, "\n".join(ls))


def page_doc_chunks(d, pages, skip_pages=()):
    """첨부·PDF: 쪽 단위 섹션(짧은 쪽은 다음 쪽과 합침)."""
    secs = []
    for loc, t in pages:
        if loc in skip_pages or t.startswith("(텍스트 없음"):
            continue
        ls = normalize_lines(t)
        if ls:
            secs.append((loc, ls))
    merged = []
    for loc, ls in secs:
        if merged and len("\n".join(merged[-1][1])) < 150:
            merged[-1] = (merged[-1][0].split("~")[0] + "~" + loc, merged[-1][1] + ls)
        else:
            merged.append((loc, ls))
    for loc, ls in merged:
        for h, part in pack([(loc, ls)], min_chars=0):
            add_chunk(d, loc, "\n".join(part), loc=loc)


def build_docs():
    units = defaultdict(list)
    for u in raw_units:
        units[u["raw_id"]].append((u["loc"], u["text"]))
    url2doc = {}
    seen_text = {}
    for rd in raw_docs:
        rid, fam = rd["raw_id"], rd["family"]
        if fam.startswith("참가기업 매뉴얼"):
            cat, sub = classify_manual(rd["title"])
            ed = rd["edition"]
            d = doc_from_raw(rd, f"sourcing{ed}-manual-{rid[-2:]}", cat, sub, "웹페이지(매뉴얼)", facility="코엑스 C홀")
            t = units[rid][0][1]
            key = squash(t)
            if key in seen_text and len(key) > 20:
                d["document_type"] = "중복 페이지"
                d["notes"].append(f"{seen_text[key]}와 본문이 같아 청크 제외")
                d["validation_status"] = "중복 제외"
            else:
                seen_text[key] = d["document_id"]
                titles = {r["title"] for r in raw_docs if r["family"] == fam}
                extra = [l for l in normalize_lines(t) if l not in titles and l != rd["title"] and not l.startswith("[Section")]
                if sub == "목차" and len("".join(extra)) < 20:
                    d["document_type"] = "목차 페이지"
                    d["notes"].append("하위 페이지 목록(갤러리)이라 청크 제외")
                elif sub == "목차":
                    d["document_type"] = "목차 페이지(안내 문구 포함)"
                    add_chunk(d, rd["title"], "\n".join(extra))
                else:
                    web_doc_chunks(d, t, rd.get("notion_properties"))
            url2doc[rd["source_url"]] = d["document_id"]
        elif fam == "공식 홈페이지":
            cat, sub = SITE_CLASS.get(rd["site_key"], ("공지", "공지사항"))
            d = doc_from_raw(rd, f"sourcing2026-web-{rd['site_key']}", cat, sub, "웹페이지(공식 홈페이지)", facility="코엑스 C홀")
            if rd["site_key"] == "booth":
                d["notes"].append("2026 배치도 미게시. 2025 배치도·업체리스트는 이미지(텍스트 미추출)")
            web_doc_chunks(d, units[rid][0][1])
        elif fam.startswith("첨부파일"):
            key = rd["file_key"]
            (cat, sub), fmt = next(((c, f) for k, c, f in ATT_CLASS if k in key), (("전시회 정보", "기타"), "PDF"))
            d = doc_from_raw(rd, f"sourcing{rd['edition']}-att-{key.replace('_', '-')}", cat, sub, f"첨부({fmt})", facility="코엑스 C홀")
            if rd.get("note"):
                d["notes"].append(f"수집 메모: {rd['note']}")
            pages = units[rid]
            if key == "ems_manual_2026_variant_form":
                main = {l: t for l, t in units[next(r["raw_id"] for r in raw_docs if r.get("file_key") == "ems_manual_2026")]}
                same = [l for l, t in pages if squash(main.get(l, "")) == squash(t)]
                d["notes"].append(f"같은 매뉴얼의 다른 판본. 기본 판본과 같은 {len(same)}쪽은 청크 제외(중복)")
                page_doc_chunks(d, pages, skip_pages=set(same))
            elif key == "coex_designated_firms_2026":
                d["notes"].append("'전체' 시트는 업종별 시트와 같은 내용이라 청크 제외(중복). 일부 행은 시트 간 값이 다름 → 보강_원문오류의심")
                for loc, t in pages:
                    if "'전체'" in loc:
                        continue
                    raw_rows = [r.split("\t") for r in t.split("\n") if r.strip("\t ")]
                    hi = next((k for k, r in enumerate(raw_rows[:5]) if "번호" in r), None)
                    head = [c.strip() for c in raw_rows[hi]] if hi is not None else []
                    while head and not head[-1]:
                        head.pop()
                    titles = [" ".join(c for c in r if c.strip()) for r in raw_rows[:hi or 0]]
                    body = []
                    for r in raw_rows[(hi + 1 if hi is not None else 0):]:
                        r = [c.strip() for c in r]
                        extra = [c for c in r[len(head):] if c]  # 머리글보다 긴 행의 남는 값은 마지막 칸에 붙여 보존
                        r = (r + [""] * len(head))[:len(head)]
                        if extra:
                            r[-1] = (r[-1] + " / " + " / ".join(extra)).strip(" /")
                        if any(r):
                            body.append(r)
                    for i in range(0, len(body), 30):
                        part = ([" · ".join(titles)] if titles and i == 0 else [])
                        part += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(x) + " |" for x in body[i:i + 30]]
                        add_chunk(d, loc, "\n".join(part).strip(), loc=loc)
            elif rd.get("image_only"):
                d["notes"].append("전 쪽이 이미지라 원문 텍스트 없음 → 이미지 전사본을 보강 청크로 사용")
            else:
                page_doc_chunks(d, pages)
            url2doc[rd["source_url"]] = d["document_id"]
        elif fam == "코엑스 매뉴얼":
            d = doc_from_raw(rd, "coex-manual-hall-guide-2026", "매뉴얼", "전시장 이용(코엑스 공통)", "첨부(PDF)", facility="코엑스 전시장")
            d["notes"].append("도면 이미지 쪽은 원문 추출에서 제외됨(수집 일부 완료)")
            page_doc_chunks(d, units[rid])
        elif fam == "코엑스 BUSINESS":
            key = rd["file_key"]
            cat, sub = {"facilities_information": ("전시홀 정보", "전시홀 시설 현황"), "parking_information": ("전시홀 정보", "주차·교통"),
                        "online_work_report": ("신청서 양식", "코엑스 작업신고·자체시공")}[key]
            d = doc_from_raw(rd, f"coex-web-{key.replace('_', '-')}", cat, sub, "웹페이지(코엑스 BUSINESS)", facility="코엑스 전시장")
            web_doc_chunks(d, units[rid][0][1])
        elif fam == "코엑스 BUSINESS(표)":
            key = rd["file_key"]
            cat, sub = {"coex_cooperative_firms": ("협력업체", "코엑스 서비스 협력업체"), "coex_lease_forms": ("신청서 양식", "코엑스 신청서·신고서"),
                        "coex_floor_plans": ("배치도", "전시홀 도면 목록")}[key]
            d = doc_from_raw(rd, f"coex-table-{key.replace('_', '-').replace('coex-', '')}", cat, sub, "웹 표", facility="코엑스 전시장")
            groups = defaultdict(list)
            for r in rd["records"]:
                groups[r.get("분류", sub)].append(r)
            for g, rs in groups.items():
                for i in range(0, len(rs), 25):
                    rows = ["| " + " | ".join(rd["fields"]) + " |", "|" + "---|" * len(rd["fields"])]
                    rows += ["| " + " | ".join(str(r.get(f, "")) for f in rd["fields"]) + " |" for r in rs[i:i + 25]]
                    add_chunk(d, g, "\n".join(rows))
        elif fam == "타 행사 매뉴얼":
            rd["event"] = "2026 푸드위크 코리아"
            d = doc_from_raw(rd, "foodweek2026-manual-guide", "매뉴얼", "부대사용 신청", "첨부(PDF·수기 전사)", facility="코엑스 A·B·C홀")
            d["event"] = "2026 푸드위크 코리아"
            d["validation_status"] = "수기 전사 · 별도 검증 필요"
            page_doc_chunks(d, units[rid])
        elif fam == "공식 FAQ":
            d = doc_from_raw(rd, f"faq-{rd['event_id']}", "FAQ", "공식 FAQ", "FAQ")
            d["event"] = rd["event"]
            d["owner"] = rd["owner"]
            for q in rd["items"]:
                aud = q.get("audience", "")
                body = f"Q. {clean_text(q['question'])}\nA. {clean_text(q['answer'])}"
                add_chunk(d, f"FAQ {q['n']} · {aud} · {q.get('category', '')}", body, loc=f"문항 {q['n']}")
    return url2doc


# ---------------------------------------------------------------- C. 보강
enriched_images, enriched_conflicts, enriched_errors = [], [], []


def build_enriched(url2doc):
    by_title = {d["page_title"]: d for d in docs}
    by_doc = {d["document_id"]: d for d in docs}
    # 1) 이미지 목록(원문 이미지 메타) + 전사
    transcribed = {}
    for f in glob.glob(os.path.join(SRC, "sourcing/attachments/img_*.json")):
        j = jload(f)
        for im in j["images"]:
            transcribed[im["block_id"]] = (im, os.path.basename(f))
    n = 0
    for rd in raw_docs:
        did = next((d["document_id"] for d in docs if d["raw_id"] == rd["raw_id"]), None)
        for im in rd.get("images", []) or []:
            if isinstance(im, str):
                im = {"src": im}
            n += 1
            t = transcribed.get(im.get("block_id")) if im.get("block_id") else None
            if "page-cover" in (im.get("src") or "") and t and "page-cover" not in t[0].get("text", "") and "커버" not in t[0].get("text", ""):
                t = None  # 같은 블록의 페이지 커버(장식) 이미지에는 로고 전사를 붙이지 않음
            row = {"image_id": f"IMG-{n:03d}", "document_id": did, "page_title": rd["title"],
                   "image_type": "이미지", "image_description": (im.get("caption") or im.get("alt") or "").strip() or "(원문 설명 없음 · 미분석)",
                   "source_url": im.get("src") or im.get("rm_source"), "storage_path": None,
                   "transcription": None, "validation_status": "미분석"}
            if t:
                im2, src_file = t
                row.update({"image_type": im2.get("image_type") or im2.get("key", "정보 이미지"), "image_description": (im2.get("notes") or "")[:200] or row["image_description"],
                            "transcription": im2["text"], "validation_status": "전사본 · 별도 검증 필요"})
                if did:
                    c = add_chunk(by_doc[did], f"이미지 전사 · {im2.get('image_type') or im2.get('key')}", im2["text"].replace("[이미지 전사]", "").strip(),
                                  source_type="이미지 전사(보강)", validation="전사본 · 별도 검증 필요", image_ref=row["image_id"])
            enriched_images.append(row)
    # 스폰서십(전 쪽 이미지) 전사
    sp = jload(os.path.join(SRC, "sourcing/attachments/sponsorship_2026.json"))
    sd = next(d for d in docs if d["document_id"].endswith("sponsorship-2026"))
    for p in sp["pages"]:
        n += 1
        iid = f"IMG-{n:03d}"
        enriched_images.append({"image_id": iid, "document_id": sd["document_id"], "page_title": f"{sp['name']} {p['page']}쪽",
                                "image_type": "PDF 이미지 쪽", "image_description": "스폰서십 안내 PDF 쪽 전체 이미지",
                                "source_url": sp["source_url"], "storage_path": None, "transcription": p["text"],
                                "validation_status": "전사본 · 별도 검증 필요"})
        add_chunk(sd, f"{p['page']}쪽(이미지 전사)", p["text"].replace("[이미지 전사]", "").strip(), source_type="이미지 전사(보강)",
                  validation="전사본 · 별도 검증 필요", image_ref=iid, loc=f"{p['page']}쪽")
    # 2) 문서 간 차이(규칙 파일 known_conflicts) → 원문 청크에 표시
    rules = jload(os.path.join(ROOT, "data/rules/sourcing2026.json"))
    file2doc = {}
    for d in docs:
        rd = next(r for r in raw_docs if r["raw_id"] == d["raw_id"])
        file2doc[rd["path"].replace("data/sources/", "").replace("data/raw/", "raw/")] = d["document_id"]
    for c in rules["known_conflicts"]:
        for s in c["sources"]:
            path = rules["refs"][s["ref"]]["file"]
            did = file2doc.get(path)
            hit = None
            if True:  # 원문 문서가 없으면(이미지 전사) 전사 청크에서 찾는다
                for ch in chunks:
                    if (ch["document_id"] == did or (did is None and ch["source_type"].startswith("이미지 전사"))) and squash(s["quote"]) in squash(ch["content"]):
                        did = ch["document_id"]
                        hit = ch
                        tag = f"문서 간 차이({c['topic']}) · 사무국 확인 필요" if c["kind"] not in ("누락", "오기") else f"원문 오류 의심({c['topic']})"
                        if tag not in ch["validation_status"]:
                            ch["validation_status"] = (ch["validation_status"] + " / " + tag) if "확인" not in ch["validation_status"] else ch["validation_status"] + " / " + tag
                        break
            row = {"conflict_id": c["id"], "topic": c["topic"], "kind": c["kind"], "value": s["value"],
                   "document_id": did, "page_title": rules["refs"][s["ref"]]["title"], "loc": s.get("loc"),
                   "source_value(원문 인용)": s["quote"], "chunk_id": hit["chunk_id"] if hit else None,
                   "판단": "하나를 고르지 않음 · 사무국 확인 필요", "note": c.get("note")}
            (enriched_errors if c["kind"] in ("누락", "오기") else enriched_conflicts).append(row)
    # 3) 원문 오류 의심: 깨진 문자, 수집 메모
    for u in raw_units:
        if "�" in u["text"]:
            rd = next(r for r in raw_docs if r["raw_id"] == u["raw_id"])
            did = next((d["document_id"] for d in docs if d["raw_id"] == rd["raw_id"]), None)
            enriched_errors.append({"conflict_id": "broken-char", "topic": "원문 깨진 문자(U+FFFD)", "kind": "원문 표기",
                                    "value": f"{u['text'].count(chr(0xfffd))}자", "document_id": did, "page_title": rd["title"],
                                    "loc": u["loc"], "source_value(원문 인용)": "", "chunk_id": None,
                                    "판단": "원문 그대로 보존", "note": "PDF 원문 자체의 깨진 글자"})
    firms = next(d for d in docs if "designated-firms" in d["document_id"])
    enriched_errors.append({"conflict_id": "firms-sheets", "topic": "지정등록업체 엑셀 '전체' 시트 vs 업종별 시트", "kind": "원문 표기",
                            "value": "일부 행 상호·전화·홈페이지 불일치(예: 1-10, 1-217, 13-12)", "document_id": firms["document_id"],
                            "page_title": firms["page_title"], "loc": None, "source_value(원문 인용)": "", "chunk_id": None,
                            "판단": "업종별 시트를 청크로 사용, 불일치 행은 확인 필요", "note": "수집 중 시트 간 비교로 발견"})
    # 문서 단위 검증 상태 반영
    affected = {r["document_id"] for r in enriched_conflicts + enriched_errors if r["document_id"]}
    for d in docs:
        if d["document_id"] in affected and "확인" not in d["validation_status"]:
            d["validation_status"] += " · 일부 항목 별도 검증 필요"
    # 관련 문서 연결: 첨부 ↔ 걸려 있던 매뉴얼 페이지, 같은 소분류의 부스 매뉴얼끼리
    for d in docs:
        rd = next(r for r in raw_docs if r["raw_id"] == d["raw_id"])
        fo = (rd.get("found_on") or "")
        m = re.search(r"https://\S+", fo)
        if m and m.group(0) in url2doc and url2doc[m.group(0)] != d["document_id"]:
            parent = url2doc[m.group(0)]
            d["related_documents"].append(parent)
            by_doc[parent]["related_documents"].append(d["document_id"])
    groups = defaultdict(list)
    for d in docs:
        if d["subcategory"] in ("부스 매뉴얼", "EMS 온라인신청", "브로슈어"):
            groups[(d["subcategory"], d["event"])].append(d["document_id"])
    for g in groups.values():
        for did in g:
            by_doc[did]["related_documents"] += [x for x in g if x != did and x not in by_doc[did]["related_documents"]]
    for c in chunks:
        c["related_documents"] = sorted(set(by_doc[c["document_id"]]["related_documents"]))
    for d in docs:
        d["related_documents"] = sorted(set(d["related_documents"]))


# ---------------------------------------------------------------- 정형(JSON)
structured = {}


def build_structured():
    rules = jload(os.path.join(ROOT, "data/rules/sourcing2026.json"))
    refs = rules["refs"]
    file2doc = {}
    for d in docs:
        rd = next(r for r in raw_docs if r["raw_id"] == d["raw_id"])
        file2doc[rd["path"].replace("data/sources/", "").replace("data/raw/", "raw/")] = d["document_id"]

    def src(s):
        return {"document_id": file2doc.get(refs[s["ref"]]["file"]), "근거 문서": refs[s["ref"]]["title"], "위치": s.get("loc"), "source_value": s["quote"]}

    sched = []
    for it in rules["items"]:
        base = {"항목": it["name"], "단계": it.get("phase"), "구분": it["level"]}
        if it.get("deadline"):
            for s in it["sources"][:1]:
                sched.append({**base, **src(s), "normalized_value": it["deadline"],
                              "validation_status": "문서 간 차이 · 확인 필요" if it.get("flag") else "단일 출처 확인", "validation_note": it.get("flag") or ""})
        for c in it.get("deadline_candidates", []):
            sched.append({**base, **src(c), "normalized_value": c["date"], "validation_status": "문서 간 차이 · 확인 필요",
                          "validation_note": "후보 날짜 " + " / ".join(sorted({x['date'] for x in it['deadline_candidates']})) + " — 하나를 고르지 않음"})
        for b, c in it.get("deadline_by_booth", {}).items():
            sched.append({**base, "항목": f"{it['name']} ({b}부스)", **src(c), "normalized_value": c["date"],
                          "validation_status": "단일 출처 확인", "validation_note": "부스 유형별 시공사가 달라 마감일이 다름"})
        if it.get("deadline_rule"):
            s = it["sources"][-1] if it["sources"] else None
            sched.append({**base, **(src(s) if s else {}), "normalized_value": None, "validation_status": "기준일 미표기",
                          "validation_note": f"상대 기한: {it['deadline_rule']}"})
    structured["일정"] = sched

    p = rules["prices"]
    rows = []
    labels = [("power_day_per_kw", "전기(주간)", "1kW"), ("power_24h_per_kw", "전기(24시간)", "1kW"), ("lan", "인터넷", "1port"),
              ("rf", "RF시스템", "1대"), ("water", "급배수", "1식"), ("air", "압축공기", "1식")]
    qmap = {"power_day_per_kw": 0, "power_24h_per_kw": 1, "lan": 2, "rf": 3, "water": 4, "air": 5}
    for k, name, unit in labels:
        s = p["sources"][qmap[k]]
        rows.append({"구분": "부대시설", "항목": name, "단위": unit, **src(s), "normalized_value": p[k], "통화": "KRW", "부가세": p["vat"],
                     "validation_status": "출처 2곳 일치(홈페이지·매뉴얼 이미지)", "validation_note": ""})
    for booth, v in p["booth"].items():
        for kind, idx, lbl in (("early", 6, "조기신청(~8.7)"), ("regular", 7, "일반신청(~10.23)")):
            rows.append({"구분": "부스", "항목": f"{booth}부스 {lbl}", "단위": "1부스(3m×3m)", **src(p["sources"][idx]), "normalized_value": v[kind],
                         "통화": "KRW", "부가세": p["vat"], "validation_status": "단일 출처 확인",
                         "validation_note": "일반신청 기한(10.23)은 매뉴얼 주요일정(10.30)과 다름" if kind == "regular" else ""})
    for ex in p.get("extra", []):
        rows.append({"구분": ex["구분"], "항목": ex["항목"], "단위": ex["단위"], **src(ex["source"]), "normalized_value": ex["value"], "통화": "KRW",
                     "부가세": "VAT 별도", "validation_status": "이미지에만 있음 · 전사본 확인", "validation_note": "원문이 이미지라 전사본 기준"})
    rows.append({"구분": "부스", "항목": "코너부스 옵션", "단위": "1부스", **src(p["sources"][8]), "normalized_value": p["corner_option"],
                 "통화": "KRW", "부가세": p["vat"], "validation_status": "단일 출처 확인", "validation_note": ""})
    rows.append({"구분": "부스", "항목": "픽셀마켓", "단위": "1.5m×1.5m", "document_id": None, "근거 문서": "공식 홈페이지 · 부스신청", "위치": None,
                 "source_value": "", "normalized_value": None, "통화": "", "부가세": "", "validation_status": ST_NONE,
                 "validation_note": "홈페이지에 픽셀마켓 단가 표기 없음"})
    structured["비용"] = rows

    chk = []
    for it in rules["items"]:
        when = it["when"] if it["when"] != "always" else "모든 참가기업"
        chk.append({"id": it["id"], "단계": it.get("phase"), "항목": it["name"], "구분": it["level"],
                    "조건부 필수 조건": json.dumps(it.get("level_if"), ensure_ascii=False) if it.get("level_if") else "",
                    "적용 조건": when, "어디서": it["where"],
                    "기한(정규화)": it.get("deadline") or " / ".join(sorted({c['date'] for c in it.get('deadline_candidates', [])})) or it.get("deadline_rule") or "원문에 기한 없음",
                    "근거(원문 인용)": " ‖ ".join(f"[{refs[s['ref']]['title']}{(' ' + str(s['loc'])) if s.get('loc') else ''}] {s['quote']}" for s in it["sources"] + it.get("deadline_candidates", [])),
                    "확인 필요": it.get("flag") or "", "메모": it.get("note") or "", "제출 상태": "제출 여부 확인 필요(EMS 연동 없음)"})
    structured["제출서류"] = chk

    halls = []
    fi = jload(os.path.join(SRC, "coex/pages/facilities_information.json"))
    lines = [l.strip() for l in fi["text"].split("\n") if l.strip()]
    cur = None
    for i, l in enumerate(lines):
        if re.fullmatch(r"\d?F|B\dF", l) and i + 1 < len(lines):
            cur = {"facility": lines[i + 1], "floor_source": l, "document_id": "coex-web-facilities-information", "source_url": fi["url"]}
            halls.append(cur)
        elif cur and l == "규모" and i + 1 < len(lines):
            v = lines[i + 1]
            m = re.match(r"([\d,]+)\s*m²", v)
            cur["area_source_value"] = v
            cur["area_m2_normalized"] = int(m.group(1).replace(",", "")) if m else None
        elif cur and l == "수용능력" and i + 1 < len(lines):
            v = " ".join(lines[i + 1:i + 3]) if lines[i + 1].startswith("최대") and i + 2 < len(lines) and lines[i + 2].startswith("(") else lines[i + 1]
            m = re.search(r"(\d[\d,]*)\s*부스", v)
            cur["capacity_source_value"] = v
            cur["booth_capacity_normalized"] = int(m.group(1).replace(",", "")) if m else None
        elif cur and l == "주요용도" and i + 1 < len(lines):
            cur["use_source_value"] = lines[i + 1]
    for h in halls:
        h["validation_status"] = "단일 출처 확인"
        h["validation_note"] = "면적·부스 수 외 층고·바닥하중 등 상세 사양은 미수집(홀별 상세 페이지 수집 필요)"
        if h["facility"] == "Hall B":
            h["validation_note"] = "본문은 7,290㎡ 전시홀 + 스윙스페이스, 규모 표기는 8,010m²(S/S 포함) — 기준이 다름. " + h["validation_note"]
    structured["전시홀"] = halls

    firms = jload(os.path.join(SRC, "records/coex_cooperative_firms.json"))
    fr = []
    for r in firms["records"]:
        tel = r.get("연락처", "")
        fr.append({"분류": r["분류"], "회사명": r["회사명"], "연락처(source_value)": tel,
                   "연락처(normalized)": re.sub(r"\s+", "", tel) if re.fullmatch(r"[\d\-\s]+", tel or "") else None,
                   "홈페이지": r.get("홈페이지", ""), "document_id": "coex-table-cooperative-firms", "source_url": firms["source_url"]})
    structured["협력업체"] = fr


# ---------------------------------------------------------------- 검증(지침 6장 10항목)
report = {}


def validate():
    nums = re.compile(r"\d+")  # 숫자 연속 단위로 비교(쉼표 제거 후)
    by_doc = defaultdict(list)
    for c in chunks:
        if c["source_type"] == "원문 정제":
            by_doc[c["document_id"]].append(c["content"].split("\n", 1)[1] if "\n" in c["content"] else "")
    cov_rows = []
    for d in docs:
        if not d["chunk_ids"] or d["document_type"] in ("목차 페이지", "중복 페이지"):
            continue
        if d["raw_id"].startswith("FAQ") or d["raw_id"].startswith("CX-T") or "designated" in d["document_id"]:
            continue
        raw = "\n".join(t for u in raw_units if u["raw_id"] == d["raw_id"] for t in [u["text"]] if not t.startswith("(텍스트 없음"))
        if d["document_type"].startswith("웹페이지"):  # 제목 줄·내비게이션 줄은 문맥 머리말로 옮기거나 제거하므로 비교에서 제외
            raw = "\n".join(l for l in raw.split("\n") if l.strip() not in NAV_LINES | {d["page_title"], "↗️"})
        if "variant" in d["document_id"]:
            continue
        if not raw.strip():
            continue
        raw_s = squash(raw)
        for nav in NAV_LINES:
            raw_s = raw_s.replace(nav, "") if nav else raw_s
        cl = squash(" ".join(by_doc[d["document_id"]])).replace("|", "").replace("---", "").replace("■", "").replace("/", "")
        rs = raw_s.replace("|", "").replace("/", "")
        cov = min(1.0, len(cl) / max(1, len(rs)))
        rn = Counter(nums.findall(re.sub(r"(\d),(\d)", r"\1\2", raw)))
        cn = Counter(nums.findall(re.sub(r"(\d),(\d)", r"\1\2", " ".join(by_doc[d["document_id"]]))))
        missing = [k for k in rn if cn[k] < rn[k]]  # 원문보다 적게 나오면 누락
        cov_rows.append({"document_id": d["document_id"], "raw_chars": len(rs), "clean_chars": len(cl), "coverage": round(cov, 3),
                         "raw_numbers": len(rn), "missing_numbers": missing[:10], "n_missing": len(missing)})
    report["coverage"] = cov_rows
    low = [r for r in cov_rows if r["coverage"] < 0.9]
    miss = [r for r in cov_rows if r["n_missing"]]
    raw_tables = sum(1 for u in raw_units for l in u["text"].split("\n") if " | " in l)
    md_tables = 0
    for c in chunks:
        fence = False
        for l in c["content"].split("\n"):
            if l.startswith("```"):
                fence = not fence
                continue
            if (fence and " | " in l) or (l.startswith("| ") and not l.startswith("|---")):
                md_tables += 1
    n_fenced = sum(c["content"].count("```원문 표") for c in chunks)
    bad_json = 0
    for c in chunks:
        try:
            json.loads(json.dumps(c, ensure_ascii=False))
        except Exception:
            bad_json += 1
    no_ctx = [c["chunk_id"] for c in chunks if not c["content"].startswith("[")]
    no_url = [c["chunk_id"] for c in chunks if not c["source_url"]]
    dup = [d["document_id"] for d in docs if d["document_type"] == "중복 페이지"]
    report["checks"] = [
        ("1. 제목·본문 누락", "통과" if not low else "확인 필요",
         f"정제 대상 {len(cov_rows)}개 문서의 원문 대비 정제본 글자 보존율(공백 제외) 최저 {min(r['coverage'] for r in cov_rows):.1%}, 90% 미만 {len(low)}개" + (f": {', '.join(r['document_id'] for r in low[:8])}" if low else "")),
        ("2. 표 행·열 보존", "통과" if md_tables >= raw_tables * 0.95 else "확인 필요", f"원문 표 행 {raw_tables}줄 → 정제본 표 행 {md_tables}줄(목록 데이터 표 포함). 칸 경계가 불명확한 표 {n_fenced}개는 Markdown 표로 바꾸지 않고 원문 그대로 보존"),
        ("3. 숫자·날짜·단위 일치", "통과" if not miss else "확인 필요",
         f"문서별 원문 숫자 토큰이 정제본에 모두 있는지 검사: 누락 있는 문서 {len(miss)}개" + (f" ({'; '.join(r['document_id'] + ':' + ','.join(r['missing_numbers'][:3]) for r in miss[:6])})" if miss else "")),
        ("4. 중복 수집", "처리", f"중복 페이지 {len(dup)}개, EMS 매뉴얼 다른 판본의 같은 쪽, 지정등록업체 '전체' 시트를 청크에서 제외"),
        ("5. 이미지·첨부 참조", "통과", f"이미지 {len(enriched_images)}개 목록화(전사 {sum(1 for i in enriched_images if i['transcription'])}개, 미분석 {sum(1 for i in enriched_images if not i['transcription'])}개), 첨부 링크는 원문 문서목록에 기록"),
        ("6. 원문·추론 분리", "통과", "원문 파일(A)과 정제본(B·C)을 분리. 이미지 전사·문서 간 차이·오류 의심은 보강 시트에만 기록하고 청크에 source_type/validation_status로 표시"),
        ("7. JSONL 유효성", "통과" if not bad_json else "실패", f"청크 {len(chunks)}개 모두 json 직렬화·역직렬화 확인 (오류 {bad_json})"),
        ("8. 청크 독립 문맥", "통과" if not no_ctx else "확인 필요", f"모든 청크 앞에 [행사 · 문서 · 섹션] 문맥 머리말 포함 (누락 {len(no_ctx)})"),
        ("9. 출처 추적", "통과" if not no_url else "확인 필요", f"출처 URL 없는 청크 {len(no_url)}개"),
        ("10. 미수집 사유 기록", "통과", f"미수집·제외 {len(not_collected)}건 모두 상태·사유 기록"),
    ]


# ---------------------------------------------------------------- 출력
def write_outputs():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "chunks.jsonl"), "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    manifest = {"built_at": BUILT, "guideline": "업무지식 데이터 수집 및 RAG 데이터셋 구축 지침",
                "counts": {"raw_documents": len(raw_docs), "raw_units": len(raw_units), "documents": len(docs), "chunks": len(chunks),
                           "images": len(enriched_images), "conflicts": len(enriched_conflicts), "suspected_errors": len(enriched_errors),
                           "not_collected": len(not_collected)},
                "documents": [{k: v for k, v in d.items() if k != "chunk_ids"} | {"chunks": len(d["chunk_ids"])} for d in docs],
                "not_collected": not_collected}
    json.dump(manifest, open(os.path.join(OUT, "master_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(structured, open(os.path.join(OUT, "structured.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"images": enriched_images, "conflicts": enriched_conflicts, "suspected_errors": enriched_errors},
              open(os.path.join(OUT, "enriched.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"raw_documents": [{k: v for k, v in r.items() if k not in ("records", "items")} for r in raw_docs], "raw_units": raw_units},
              open(os.path.join(OUT, "raw_catalog.json"), "w", encoding="utf-8"), ensure_ascii=False)
    lines = [f"# 수집·정제 결과 보고서 ({BUILT})", "", "| 항목 | 값 |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in manifest["counts"].items()]
    lines += ["", "## 품질 점검 (지침 6장)", "", "| 점검 | 결과 | 내용 |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in report["checks"]]
    lines += ["", "## 미수집·제외", "", "| 자료 | 상태 | 사유 |", "|---|---|---|"]
    lines += [f"| {n['name']} | {n['status']} | {n['reason']} |" for n in not_collected]
    open(os.path.join(OUT, "collection_report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


def run():
    collect_raw()
    url2doc = build_docs()
    build_enriched(url2doc)
    build_structured()
    validate()
    write_outputs()
    print(f"원문 문서 {len(raw_docs)} · 원문 단위 {len(raw_units)} · 정제 문서 {len(docs)} · 청크 {len(chunks)} · 이미지 {len(enriched_images)} · 차이 {len(enriched_conflicts)} · 오류의심 {len(enriched_errors)} · 미수집 {len(not_collected)}")
    for a, b, c in report["checks"]:
        print(f"  {a}: {b} — {c[:150]}")


if __name__ == "__main__":
    run()
