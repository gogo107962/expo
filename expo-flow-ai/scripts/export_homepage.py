"""소싱인마켓 2026 공식 홈페이지(https://sourcinginmarket.co.kr/) — 메뉴 구조 그대로 원문·정제본 만들기.

원문/  소싱인마켓-2026-공식홈페이지_원문.xlsx  + 원본파일_홈페이지/<메뉴>/<페이지·게시판>/...
정제본/ sourcing-in-market-2026-homepage.md

python scripts/export_homepage.py <출력 폴더> <추출 결과 json> [사람 전사 json]
"""
import json
import os
import re
import sys

from openpyxl import Workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import export_xlsx as X  # noqa: E402
from export_manual import beautify, mdtable, safe  # noqa: E402
from backend.pipeline.build import normalize_lines, sectionize, pack  # noqa: E402

ROOT, GH = X.ROOT, X.GH
HP = os.path.join(ROOT, "data", "sources", "sourcing", "homepage")
OUTDIR = sys.argv[1]
EXTRACT = json.load(open(sys.argv[2], encoding="utf-8"))
HUMAN = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 and os.path.exists(sys.argv[3]) else {}
SITE = "https://sourcinginmarket.co.kr/"
RAW_NAME = "소싱인마켓-2026-공식홈페이지_원문.xlsx"
MD_NAME = "sourcing-in-market-2026-homepage.md"
BOARD_ORDER = {"136": 1, "sub-12": 2, "137": 3, "138": 4, "135": 5, "139": 6}
TEAM_RELATED = ["sourcing-in-market-2026.md", "coex-exhibition-hall-users-guide.md", "coex-service-partner-manual.md"]


def J(f):
    return json.load(open(os.path.join(HP, f), encoding="utf-8"))


TITLES = {  # 브라우저 제목이 '소싱인마켓 2026'뿐인 페이지 → 화면 내용 기준 이름
    "home.json": "메인(홈)", "product-directories.json": "참가업체 디렉토리(e-소싱)", "booth-events.json": "체험/이벤트",
    "tickets-2692.json": "입장권 구매 상세(티켓 2692)", "newsletters.json": "뉴스레터 구독", "privacy-policy.json": "개인정보처리방침",
    "terms-of-service.json": "이용약관", "email-prohibition.json": "이메일무단수집거부", "boards-136-FIELD8.json": "깨진 공지 링크(${FIELD8})",
    "company-directories-list.json": "참가기업 디렉토리 목록", "company-sign-in.json": "참가업체 로그인 화면", "sign-in.json": "로그인 화면",
    "submission-regist.json": "제출 등록 화면", "visit-buyer-regist.json": "방문 바이어 등록 화면",
}
NOT_PAGES = re.compile(r"^(directory_\d{4}|booth_events)\.json$")  # 부록에서 따로 다룸


def ptitle(t, f=None):
    if f in TITLES:
        return TITLES[f]
    return re.sub(r"\s*-\s*소싱인마켓 2026$", "", t or "").strip() or "(제목 없음)"


def load():
    idx = J("_index.json")
    pages = []
    for p in idx["pages"]:
        if NOT_PAGES.match(p["file"]):
            continue
        j = J(p["file"])
        j["_file"] = p["file"]
        j["_menu"] = p["menu"]
        j["_mo"] = p["menu_order"]
        j["_po"] = p["page_order"]
        j["_title"] = ptitle(j.get("title"), p["file"])
        pages.append(j)
    boards = []
    for b in idx["boards"]:
        j = J(b["file"])
        j["_file"] = b["file"]
        boards.append(j)
    dirs = {y: J(f"directory_{y}.json") for y in ("2025", "2024", "2026") if os.path.exists(os.path.join(HP, f"directory_{y}.json"))}
    ev = J("booth_events.json") if os.path.exists(os.path.join(HP, "booth_events.json")) else None
    man = J("_originals_manifest.json")
    return idx, pages, boards, dirs, ev, man


def menu_key(mo, menu):
    return safe(f"{mo:02d}_{menu}")


def clean_page_text(t, title):
    lines = [l for l in (t or "").split("\n") if not re.fullmatch(r"/[\w\-/?=.]+", l.strip())]
    return "\n".join(lines)


def ext_text(rec, maxlen=None):
    """추출 결과 → (텍스트, 방법, 상태)."""
    if not rec:
        return "", "", "추출 결과 없음"
    if rec.get("error"):
        return "", rec.get("method", ""), "추출 실패: " + rec["error"]
    if "pages" in rec:
        t = "\n\n".join(f"[{p['page']}쪽]\n{p['text']}" for p in rec["pages"] if p["text"].strip())
        st = "원문 추출" + (f" (이미지뿐인 쪽 {len(rec['image_only_pages'])}개: OCR 안 함)" if rec.get("image_only_pages") else "")
        return t, rec["method"], st
    if "sheets" in rec:
        return "\n\n".join(f"[시트 {s['sheet']}]\n{s['text']}" for s in rec["sheets"]), rec["method"], "원문 추출"
    if "members" in rec:
        parts = []
        for m in rec["members"]:
            t, me, st = ext_text(m)
            parts.append(f"[압축 안 파일: {m['name']}] ({st})\n{t}")
        return "\n\n".join(parts), rec["method"], "원문 추출"
    if "ocr" in rec:
        return rec["ocr"], rec["method"], "OCR 자동 인식 · 오류 가능 · 별도 검증 필요"
    if "text" in rec:
        t = rec["text"] or rec.get("prvtext", "")
        st = "원문 추출" if rec["text"] else "미리보기 텍스트만"
        if rec.get("encrypted"):
            st = "암호화 문서 · 본문 추출 불가(미리보기만)"
        return t, rec["method"], st
    return "", rec.get("method", ""), "미지원 형식"


# ------------------------------------------------------------------ 원본 정리 계획 + 목록
EV_GLOBAL = None

# 수집 에이전트가 영어로 남긴 메모 → 한국어 (팀 공유용)
KO_RULES = [
    (r"Menu item 참가업체 매뉴얼 \(/sub-04\) issues an HTTP redirect to the external site (\S+) \(title \"([^\"]+)\"\)\. Not collected here; it was collected separately in data/sources/sourcing/oopy/ \(see oopy_originals_manifest.json\)\.",
     r"메뉴 '참가업체 매뉴얼'(/sub-04)은 외부 사이트 \1(제목 「\2」)로 바로 넘어감. 여기서는 수집하지 않고 참가기업 매뉴얼 자료(sourcing-in-market-2026.md)로 따로 수집함."),
    (r"추가 발견: broken template link \"([^\"]+)\" found inside notice post (\d+) body; page renders only the board heading\.",
     r"추가 발견: 공지 글 \2 본문 안의 깨진 링크 \"\1\" — 열면 게시판 제목만 나옴."),
    (r"추가 발견: /company-directories\?year=2025 \(company directory list\) renders \"0개의 목록이 있습니다\.\" on the live site; final URL drops \?year\.",
     "추가 발견: 기업 디렉토리 목록(/company-directories?year=2025)은 실제 화면에 \"0개의 목록이 있습니다.\"로 나옴(주소의 ?year가 빠짐)."),
    (r"추가 발견 \(header link 참가업체\)\. Login page: text recorded only; no login attempted\.", "추가 발견(상단 '참가업체' 링크). 로그인 화면 — 화면 글자만 기록, 로그인하지 않음."),
    (r"추가 발견 \(linked from ([^)]+)\)\. Page redirects to a cross-origin login/authentication page \(EMS account\); not followed because login is out of scope\. Main content was empty before redirect\.",
     r"추가 발견(\1에서 연결). EMS 계정 로그인 화면으로 넘어가며, 로그인은 수집 범위 밖이라 따라가지 않음. 넘어가기 전 본문은 비어 있음."),
    (r"fetch failed in browser: Failed to fetch", "외부 사이트가 다운로드를 막음(브라우저 fetch 실패) — 주소만 기록"),
    (r"external link \(record only, per scope\)", "외부 링크(수집 범위 밖 · 주소만 기록)"),
    (r"external redirect; collected separately in data/sources/sourcing/oopy/", "외부 사이트로 이동 — 참가기업 매뉴얼 자료로 따로 수집"),
    (r"videos are recorded \(URLs\) but not downloaded by policy", "영상은 주소만 기록(수집 원칙상 내려받지 않음)"),
    (r"skipped for size budget: trend-report card images \(618 files, ~521 MB total per HEAD\); URL recorded", "용량 때문에 제외: 트렌드리포트 카드 이미지(618개, 약 521MB) — 주소만 기록"),
    (r"skipped for size budget: event photo gallery \(256 files, ~1\.3 GB total per HEAD\); URL recorded", "용량 때문에 제외: 행사 사진 갤러리(256개, 약 1.3GB) — 주소만 기록"),
    (r"skipped for size budget: e-소싱 product images \(1,335 files, ~2\.1 GB total per HEAD\); URL recorded", "용량 때문에 제외: e-소싱 제품 사진(1,335개, 약 2.1GB) — 주소만 기록"),
    (r"home page partner/sponsor logo or UI icon \(count recorded, not downloaded\)", "메인 화면 파트너·후원사 로고 또는 화면 아이콘(개수만 기록, 내려받지 않음)"),
    (r"UI icon/arrow/logo \(not downloaded\)", "화면 아이콘·화살표·로고(내려받지 않음)"),
    (r"video attachment \(skipped by policy\)", "영상 첨부(수집 원칙상 제외)"),
    (r"video \(skipped by policy\)", "영상(수집 원칙상 제외)"),
    (r"not in zip \(not planned\)", "내려받지 않음(장식·중복 이미지)"),
    (r"hidden in default view \(e\.g\. inactive tab/slide\)", "처음 화면에서는 숨겨진 이미지(다른 탭·슬라이드)"),
    (r"full per-file list in _originals_manifest\.json \(ok=false\)", "파일별 주소 전체는 _originals_manifest.json"),
    (r"YouTube embeds and the main-page mp4 video", "YouTube 삽입 영상과 메인 화면 mp4 영상"),
    (r"\(target of /sub-04 참가업체 매뉴얼\)", "(/sub-04 '참가업체 매뉴얼'이 연결되는 곳)"),
    (r"\(menu 프로그램 > ([^)]+)\)", r"(메뉴 프로그램 > \1)"),
]
KIND_KO = {"trend_image": "트렌드리포트 카드 이미지", "gallery_image": "갤러리 사진", "directory_image": "e-소싱 제품 사진", "ui_icon_or_logo": "아이콘·로고", "video": "영상"}


def ko(t):
    t = t or ""
    for a_, b_ in KO_RULES:
        t = re.sub(a_, b_, t)
    return t.replace('\\"', '"').replace("(header ", "(상단 ")


def nc_row(n):
    what = n.get("what") or n.get("name") or n.get("item") or KIND_KO.get(n.get("kind"), n.get("kind") or "")
    url = n.get("url") or n.get("page_url") or ", ".join((n.get("examples") or [])[:2])
    reason = ko(n.get("reason") or n.get("status") or "") + (f" · {ko(n['note'])}" if n.get("note") else "")
    return [ko(what), ko(url), n.get("count") or "", reason]


def build_items(pages, boards, man):
    """zip 안 파일 → (메뉴, 위치, 종류, 원문 이름, zip 경로, 원본 URL, 대상 경로)."""
    items = []
    mitems = {it.get("path") or it.get("zip_path"): it for it in man["items"]}
    for p in pages:
        base = f"원본파일_홈페이지/{menu_key(p['_mo'], p['_menu'])}/{safe(p['_title'])}"
        for a in p.get("attachments") or []:
            items.append({"menu": p["_menu"], "where": p["_title"], "kind": "첨부", "name": a.get("name"), "zip": a.get("zip_path"), "url": a.get("url"),
                          "dest": f"{base}/{os.path.basename(a['zip_path'])}" if a.get("zip_path") else None, "page_url": p["url"]})
        for im in p.get("images") or []:
            items.append({"menu": p["_menu"], "where": p["_title"], "kind": "사진", "name": im.get("alt") or os.path.basename(im.get("zip_path") or im.get("src") or ""),
                          "zip": im.get("zip_path"), "url": im.get("src"), "note": im.get("note"),
                          "dest": f"{base}/{os.path.basename(im['zip_path'])}" if im.get("zip_path") else None, "page_url": p["url"]})
    for b in boards:
        bname = b["board"]
        for post in b["posts"]:
            base = f"원본파일_홈페이지/06_공지사항/{safe(bname)}/{post['id']}_{safe(post.get('title') or '')[:40]}"
            for kind, key in (("첨부", "attachments"), ("사진", "images")):
                for a in post.get(key) or [] if isinstance(post.get(key), list) else []:
                    items.append({"menu": "공지사항", "where": f"{bname} › {post.get('title')}", "kind": kind, "name": a.get("name") or os.path.basename(a.get("zip_path") or a.get("url") or a.get("src") or ""),
                                  "zip": a.get("zip_path"), "url": a.get("url") or a.get("src"), "note": a.get("note") or a.get("error"),
                                  "dest": f"{base}/{os.path.basename(a['zip_path'])}" if a.get("zip_path") else None, "page_url": post["url"],
                                  "post_id": post["id"], "board": bname})
            th = post.get("thumbnail")
            if isinstance(th, dict) and not post.get("attachments") and not th.get("zip_path"):
                pass
    if EV_GLOBAL:
        for e in EV_GLOBAL.get("entries", []):
            th = e.get("thumbnail") or {}
            if th.get("zip_path"):
                items.append({"menu": "프로그램", "where": f"체험/이벤트 › {e.get('title')}", "kind": "사진", "name": th.get("name"), "zip": th["zip_path"], "url": th.get("url"),
                              "dest": f"원본파일_홈페이지/{menu_key(5, '프로그램')}/{safe(TITLES['booth-events.json'])}/{e.get('idx')}_{os.path.basename(th['zip_path'])}", "page_url": e.get("detail_url")})
    for it in items:
        m = mitems.get(it["zip"]) if it.get("zip") else None
        it["bytes"] = (m or {}).get("bytes")
        it["sha256"] = (m or {}).get("sha256")
        it["ok"] = bool(m and m.get("ok", True) and it.get("zip"))
    return items


# ------------------------------------------------------------------ 원문 xlsx
def build_raw(idx, pages, boards, dirs, ev, items):
    wb = Workbook()
    X.guide(wb, "안내", [
        "소싱인마켓 2026 공식 홈페이지 — 원문(Raw Data)",
        "이 파일은",
        ("대상", SITE + " (코엑스 EMS 플랫폼 위의 행사 공식 홈페이지)"),
        ("목적", "홈페이지의 모든 메뉴 페이지·게시판 글·참가업체 디렉토리·첨부·사진을 고치지 않고 모은 A단계 원문. 홈페이지 메뉴 순서대로 정리"),
        ("수집일", "2026-11-03"),
        ("짝 파일", f"정제본/{MD_NAME} · 매뉴얼은 별도(소싱인마켓-2026-참가기업-매뉴얼_원문.xlsx)"),
        ("원본 파일", "원문/원본파일_홈페이지/<메뉴>/<페이지·게시판>/ — 첨부·사진 원본. '파일목록' 시트의 sha256로 무결성 확인"),
        ("수집 방법", "데스크톱 앱 내장 브라우저로 각 페이지를 열어 화면 글자를 그대로 저장(탭·숨김 패널 포함). 목록은 페이지가 쓰는 공개 API로 확인. 로그인·양식 제출 없음"),
        "요약 (수식)",
        ("메뉴 페이지", "=COUNTA('원문_페이지'!A:A)-1"),
        ("게시판 글", "=COUNTA('원문_게시판'!A:A)-1"),
        ("첨부 원문 행", "=COUNTA('원문_첨부'!A:A)-1"),
        ("디렉토리 항목", "=COUNTA('원문_디렉토리'!A:A)-1"),
        ("원본 파일·사진(받음)", "=COUNTIF('파일목록'!J:J,\"수집 완료\")"),
        ("미수집·제외", "=COUNTA('미수집'!A:A)-1"),
        "주의",
        ("게시판", "게시판 설정상 글 수가 목록보다 많지만(예: 공지사항 275 vs 89), 공개 목록에 나오는 글만 수집"),
        ("첨부 링크", "보도자료·공지 일부 첨부 링크가 깨져 있어(cdn2.micehub.com/home/null…) 같은 파일을 /home/2021/sourcing/Files/ 경로에서 받음 → '별도 검증 필요'"),
        ("디렉토리", "기업 상세 페이지가 사이트에서 빈 화면으로 나와, 기업 기본 정보(회사명·홈페이지·국가·업종)는 페이지가 쓰는 공개 API 값으로 보충. 담당자 등 개인 정보는 제외"),
        ("사진 속 글자", "원문이 아니므로 정제본에만(OCR 자동 인식은 오류 가능 표시)"),
        ("#REF! 글자", "'원문_첨부'의 일부 '#REF!'는 원본 엑셀 양식(강남관 지원사업 서식)에 원래 들어 있던 글자 — 이 파일의 수식 오류 아님"),
    ])
    rows = []
    for p in sorted(pages, key=lambda x: (x["_mo"], x["_po"])):
        rows.append([menu_key(p["_mo"], p["_menu"]), p["_title"], p["url"], p.get("status"), len(p.get("text") or ""), len(p.get("tabs") or []),
                     len(p.get("images") or []), len(p.get("attachments") or []), ko(p.get("note"))])
    for b in boards:
        rows.append(["06_공지사항", f"[게시판] {b['board']}", b["url"], b.get("status"), sum(len(x.get("text") or "") for x in b["posts"]), 0,
                     sum(len(x.get("images") or []) if isinstance(x.get("images"), list) else 0 for x in b["posts"]),
                     sum(len(x.get("attachments") or []) if isinstance(x.get("attachments"), list) else 0 for x in b["posts"]),
                     f"글 {len(b['posts'])}개 (설정상 {b.get('post_count_setting')})"])
    X.table(wb, "사이트구조", ["메뉴", "페이지", "URL", "수집 상태", "글자 수", "탭 수", "사진 수", "첨부 수", "메모"], rows,
            [22, 34, 50, 13, 9, 6, 8, 8, 60], wrap_cols=("메모", "페이지"), warn=lambda r: r[3] != "수집 완료")
    rows = []
    for p in sorted(pages, key=lambda x: (x["_mo"], x["_po"])):
        txt = p.get("text") or ""
        for t in p.get("tabs") or []:
            txt += f"\n\n[탭: {t['name']}]\n{t['text']}"
        for k, part in enumerate(X.split(txt), 1):
            rows.append([menu_key(p["_mo"], p["_menu"]), p["_title"], p["url"], part])
    X.table(wb, "원문_페이지", ["메뉴", "페이지", "URL", "원문 텍스트(탭 포함)"], rows, [22, 30, 44, 120], wrap_cols=("원문 텍스트(탭 포함)",))
    rows = []
    for b in boards:
        for x in b["posts"]:
            for part in X.split(x.get("text") or ""):
                rows.append([b["board"], x["id"], x.get("title"), x.get("author"), x.get("date"), "고정" if x.get("is_pinned") else "", x["url"], part, x.get("status")])
    X.table(wb, "원문_게시판", ["게시판", "글 번호", "제목", "작성자", "등록일", "고정", "URL", "원문 텍스트", "수집 상태"], rows,
            [14, 8, 40, 8, 18, 6, 40, 100, 12], wrap_cols=("원문 텍스트", "제목"))
    rows = []
    for it in items:
        if it["kind"] != "첨부" or not it.get("zip"):
            continue
        rec = EXTRACT.get(it["zip"])
        t, me, st = ext_text(rec)
        if "OCR" in st:
            continue
        for part in X.split(t) or [""]:
            rows.append([it["menu"], it["where"], it["name"], me, st, part])
    X.table(wb, "원문_첨부", ["메뉴", "위치", "파일명", "추출 방법", "상태", "원문 텍스트"], rows, [14, 40, 40, 20, 24, 110], wrap_cols=("원문 텍스트", "위치", "파일명"))
    rows = []
    for y, d in dirs.items():
        for e in d.get("entries", []):
            rows.append([y, e.get("company"), e.get("company_eng"), e.get("product"), e.get("product_eng"), e.get("industry_type"), e.get("business_type"),
                         e.get("country"), e.get("homepage"), e.get("description_ko"), e.get("detail_url")])
    X.table(wb, "원문_디렉토리", ["연도", "회사명", "회사명(영문)", "제품명", "제품명(영문)", "업종", "업태", "국가", "홈페이지", "제품 설명(원문)", "상세 URL"], rows,
            [6, 24, 24, 30, 30, 18, 10, 6, 30, 80, 40], wrap_cols=("제품 설명(원문)", "제품명"))
    rows = [[it["menu"], it["where"], it["kind"], it["name"], (it["name"] or "").rsplit(".", 1)[-1].upper(), it.get("bytes"), it.get("sha256"), it.get("dest") or "", it.get("url"),
             "수집 완료" if it["ok"] else "미수집", ko(it.get("note") or "")] for it in items]
    X.table(wb, "파일목록", ["메뉴", "위치", "종류", "파일명", "형식", "바이트", "sha256", "원본 폴더 경로", "원본 URL", "상태", "메모"], rows,
            [12, 40, 6, 40, 6, 10, 30, 60, 50, 10, 50], wrap_cols=("위치", "파일명", "메모"), warn=lambda r: r[9] != "수집 완료")
    rows = [nc_row(n) for n in idx["not_collected"]]
    X.table(wb, "미수집", ["자료", "주소(예시)", "수", "사유"], rows, [50, 60, 8, 80], wrap_cols=("자료", "사유"))
    path = os.path.join(OUTDIR, "원문", RAW_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    plan = [{"zip_path": it["zip"], "dest": it["dest"]} for it in items if it["ok"] and it.get("dest")]
    json.dump(plan, open(os.path.join(OUTDIR, "원문", "_원본파일_홈페이지_정리계획.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return path, len(plan)


# ------------------------------------------------------------------ 정제본 md
def clean_block(text, title):
    lines = normalize_lines(clean_page_text(text, title))
    secs = sectionize(lines, title)
    return "\n\n".join(beautify("\n".join(ls if h == "__title__" else [f"■ {h}"] + ls)) for h, ls in pack(secs, min_chars=0))


def img_block(it, L):
    rec = EXTRACT.get(it["zip"]) if it.get("zip") else None
    h = HUMAN.get(it["zip"]) if it.get("zip") else None
    if h and h.startswith("[설명]"):
        L.append(f"- 🖼️ 사진: {it['name']} — {h[4:].strip()} (글자 없음 또는 장식)")
        return
    if h:
        L.append(f"> 🖼️ **사진 속 글자(사람이 보고 받아 적음 · 별도 검증 필요)** — {it['name']}")
        L.append(">")
        L += ["> " + l for l in h.strip().split("\n")]
        L.append("")
        return
    t = (rec or {}).get("ocr", "")
    t = re.sub(r"[ \t]+", " ", t).strip()
    if len(re.sub(r"\W", "", t)) >= 15:
        L.append(f"> 🤖 **사진 속 글자(OCR 자동 인식 · 오류 가능 · 별도 검증 필요)** — {it['name']}")
        L.append(">")
        L += ["> " + l for l in t.split("\n") if l.strip()]
        L.append("")
    elif it.get("zip"):
        L.append(f"- 🖼️ 사진: {it['name']} (글자 거의 없음)")


def att_block(it, L):
    rec = EXTRACT.get(it["zip"]) if it.get("zip") else None
    t, me, st = ext_text(rec)
    L.append(f"**📎 첨부: {it['name']}** — {st}" + (f" · 원본 경로: `{it['dest']}`" if it.get("dest") else " · 미수집"))
    L.append("")
    if t.strip() and "OCR" not in st:
        body = "\n".join(normalize_lines(t))
        if len(body) > 12000:
            body = body[:12000] + "\n…(이하 생략 — 전문은 원문 엑셀 '원문_첨부' 시트)"
        L.append(beautify(body))
        L.append("")


def build_md(idx, pages, boards, dirs, ev, items):
    L = []
    a = L.append
    a("---")
    a("document_id: sourcing-in-market-2026-homepage")
    a("title: 소싱인마켓 2026 공식 홈페이지 (정제본)")
    a("category: 전시회 정보 / 부스 정보 / 배치도 / 공지 / FAQ (주최사 자료)")
    a("document_type: 행사 공식 홈페이지 — 메뉴 구조대로 통합 정제")
    a("operator: 소싱인마켓 2026 사무국 (주최: 코엑스, (사)한국MD협회)")
    a("facility: 코엑스 3층 C홀")
    a(f"source_url: {SITE}")
    a("collected_at: 2026-11-03")
    a("version: 2026회차 · 정제 2026-11-03")
    a("collection_status: 수집 완료(메뉴 페이지·게시판 글·디렉토리) · 대용량 사진 일부 미수집(부록)")
    a("validation_status: 화면 글자는 원문 대조 완료 · 사진 OCR·대체 경로 첨부는 별도 검증 필요")
    a(f"raw_file: 원문/{RAW_NAME}")
    a("related_documents: [" + ", ".join(TEAM_RELATED) + "]")
    a("---")
    a("")
    a("# 소싱인마켓 2026 공식 홈페이지 (정제본)")
    a("")
    a(f"> 원문: [{SITE}]({SITE}). 홈페이지 메뉴(소싱인마켓 · 참가업체 · 바이어 · 참관객 · 프로그램 · 공지사항) 순서대로 **페이지 글 → 탭 → 첨부 내용 → 사진 속 글자**를 정리했다.")
    a("> 🖼️ = 사람이 보고 받아 적은 글자, 🤖 = 자동 인식(OCR) 글자(오류 가능). 참가기업 매뉴얼은 별도 문서 `sourcing-in-market-2026.md`.")
    a("")
    by_page = {}
    for it in items:
        by_page.setdefault(it["page_url"], []).append(it)
    menus = {}
    for p in pages:
        menus.setdefault((p["_mo"], p["_menu"]), []).append(p)
    a("## 목차")
    a("")
    for (mo, menu), ps in sorted(menus.items()):
        a(f"- {menu}: " + " · ".join(x["_title"] for x in sorted(ps, key=lambda x: x["_po"])) + (" · 게시판 5개" if menu == "공지사항" else ""))
    a("- 부록. 참가업체 디렉토리(e-소싱) / 제외·미수집 / 검증")
    a("")
    for (mo, menu), ps in sorted(menus.items()):
        a(f"## {mo}. {menu}")
        a("")
        seq = sorted(ps, key=lambda x: x["_po"])
        if menu == "공지사항":
            seq = sorted(ps, key=lambda x: BOARD_ORDER.get(x["_file"].replace(".json", ""), 9))
        for p in seq:
            a(f"### {p['_title']}")
            a("")
            a(f"- 출처: {p['url']} · 수집 상태: {p.get('status')}" + (f" · 메모: {ko(p['note'])}" if p.get("note") else ""))
            a("")
            if p.get("text"):
                a(clean_block(p["text"], p["_title"]))
                a("")
            done = set()
            for t in p.get("tabs") or []:
                a(f"#### 탭: {t['name']}")
                a("")
                tt = (t.get("text") or "").strip()
                if tt and tt not in (p.get("text") or ""):
                    a(clean_block(tt, t["name"]))
                    a("")
                elif tt:
                    a("(탭 글은 위 본문에 포함)")
                    a("")
                for al in t.get("alerts_on_click") or []:
                    a(f"- 탭을 누르면 뜨는 알림: \"{al}\"")
                srcs = set(t.get("images") or [])
                for it in by_page.get(p["url"], []):
                    if it["kind"] == "사진" and it.get("url") in srcs:
                        img_block(it, L)
                        done.add(id(it))
                if not tt and not srcs and not t.get("alerts_on_click"):
                    a("(탭 내용 없음)")
                a("")
            for it in by_page.get(p["url"], []):
                if it["kind"] == "첨부":
                    att_block(it, L)
            for it in by_page.get(p["url"], []):
                if it["kind"] == "사진" and id(it) not in done:
                    img_block(it, L)
            a("")
        if menu == "공지사항":
            for b in sorted(boards, key=lambda b: BOARD_ORDER.get(str(b.get("board_id")), 9)):
                a(f"### 게시판: {b['board']} ({len(b['posts'])}개 글)")
                a("")
                m = re.search(r"postCount=(\d+) but only (\d+)", b.get("note") or "")
                a(f"- 출처: {b['url']} · 글 목록은 사이트가 쓰는 공개 API로 확인하고, 각 글은 브라우저로 열어 화면 글자를 그대로 저장"
                  + (f" · 게시판 설정상 글 {m.group(1)}개지만 공개 목록에는 {m.group(2)}개만 나옴(비공개·삭제 글은 접근 불가)" if m else ""))
                a("")
                for x in b["posts"]:
                    a(f"#### [{b['board']}] {x.get('title') or '(제목 없음)'}")
                    a("")
                    a(f"- 글 번호 {x['id']} · 작성자 {x.get('author') or '-'} · 등록일 {x.get('date') or '-'} · {x['url']}" + (" · 고정글" if x.get("is_pinned") else ""))
                    a("")
                    body = x.get("body_html_text") or x.get("text") or ""
                    if body.strip():
                        a(beautify("\n".join(normalize_lines(body))))
                        a("")
                    for it in by_page.get(x["url"], []):
                        (att_block if it["kind"] == "첨부" else img_block)(it, L)
                    th = x.get("thumbnail")
                    if isinstance(th, dict) and not by_page.get(x["url"]):
                        a(f"- 🖼️ 이미지(미수집 · 용량 때문에 제외): {th.get('name')} — {th.get('url')}")
                    a("")
    # 부록: 디렉토리
    a("## 부록 A. 참가업체 디렉토리(e-소싱)")
    a("")
    for y, d in dirs.items():
        ents = d.get("entries", [])
        a(f"### {y}년 ({len(ents)}개 제품 · 기업 {len(d.get('companies', []))}개)")
        a("")
        a(f"- 출처: {d.get('url')} · {d.get('status')}" + (" · 제품 목록은 페이지가 쓰는 공개 API로 확인, 제품 상세 화면 글자는 그대로 저장. 기업 상세 페이지는 사이트에서 빈 화면이라 기업 기본 정보(회사명·홈페이지·국가·업종)만 API 값으로 보충 — 담당자 등 개인 정보는 제외" if ents else ""))
        a("")
        if not ents:
            a(f"> {d.get('list_page_text', '목록 없음')[:200]}")
            a("")
            continue
        if y == "2025":
            for e in ents:
                a(f"**{e.get('company')}** — {e.get('product')}  ")
                a(f"업종: {e.get('industry_type') or '-'} · 국가: {e.get('country') or '-'} · 홈페이지: {e.get('homepage') or '-'} · {e.get('detail_url')}")
                if e.get("description_ko"):
                    a("")
                    a(beautify("\n".join(normalize_lines(e["description_ko"]))))
                a("")
        else:
            comp = {}
            for e in ents:
                comp.setdefault(e.get("company"), []).append(e.get("product"))
            L.extend(mdtable(["회사명", "제품 수", "제품(앞 5개)"], [[c, len(v), ", ".join(filter(None, v[:5]))] for c, v in comp.items()]))
            a("")
    if ev:
        import datetime as _dt
        kst = _dt.timezone(_dt.timedelta(hours=9))
        ts = lambda v: _dt.datetime.fromtimestamp(v / 1000, kst).strftime("%Y-%m-%d %H:%M") if isinstance(v, (int, float)) else v
        a("## 부록 B. 체험/이벤트 목록")
        a("")
        a(f"- 출처: {ev.get('url')} · 수집 {ev.get('collected_at')}")
        a("")
        a("목록 화면 글자(원문):")
        a("")
        a(beautify("\n".join(normalize_lines(ev.get("list_page_text") or ""))))
        a("")
        for e in ev.get("entries", []):
            a(f"#### [{e.get('category')}] {e.get('title')}")
            a("")
            ds = ", ".join(f"{d.get('start')} ~ {d.get('end')}" for d in e.get("event_dates") or [])
            L.extend(mdtable(["항목", "값"], [["기업", e.get("company")], ["부스번호", e.get("booth")], ["일자", ds], ["대상", e.get("target")],
                                              ["참여 조건", e.get("participation_cond")], ["상세 내용", e.get("description")], ["상세 URL", e.get("detail_url")]]))
            a("")
            if "테스트" in (e.get("title") or ""):
                a("> ⚠️ 제목이 '테스트'인 글 — 사무국이 시험으로 올린 글로 보임. 실제 체험행사 안내로 쓰지 말 것(사무국 확인 필요).")
                a("")
        st = ev.get("settings_api") or {}
        if st:
            a("페이지가 쓰는 공개 설정값(화면에는 표시되지 않음 · 의미는 키 이름으로만 추정 → 사무국 확인 필요):")
            a("")
            rows = [["isUse", st.get("isUse")]]
            for d in st.get("submissionDeadlines") or []:
                rows.append([f"submissionDeadlines ({d.get('language')})", f"{ts(d.get('startDate'))} ~ {ts(d.get('endDate'))} (KST 변환)"])
            for d in st.get("updateRequestDates") or []:
                rows.append([f"updateRequestDate ({d.get('language')})", f"{ts(d.get('updateRequestDate'))} (KST 변환)"])
            rows.append(["categories", ", ".join(n["value"] for c in st.get("categories") or [] for n in c.get("names") or [] if n.get("language") == "ko")])
            L.extend(mdtable(["설정 키", "값"], rows))
            a("")
    a("## 부록 C. 제외·미수집 / 검증")
    a("")
    L.extend(mdtable(["자료", "수", "사유"], [[r[0], r[2], r[3]] for n in idx["not_collected"] if not str(n.get("reason", "")).startswith("fetch failed") for r in [nc_row(n)]]))
    nf = sum(1 for n in idx["not_collected"] if str(n.get("reason", "")).startswith("fetch failed"))
    a("")
    a(f"- 게시글에 삽입된 외부 언론사·블로그 이미지 {nf}개는 해당 사이트가 다운로드를 막아 주소만 기록.")
    v = idx.get("verification") or {}
    a(f"- 원문 대조: 모든 페이지·게시판 글의 저장 글자 수가 실제 화면 글자의 95% 이상(수집 시 검사). 원본 파일 {len([i for i in items if i['ok']])}개 sha256 일치.")
    a("- 보도자료·공지 첨부 중 깨진 링크(cdn2.micehub.com/home/null…) 파일은 같은 이름의 /home/2021/sourcing/Files/ 경로에서 받음 → 별도 검증 필요.")
    a("")
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(L))
    path = os.path.join(OUTDIR, "정제본", MD_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
    return path, len(text)


if __name__ == "__main__":
    idx, pages, boards, dirs, ev, man = load()
    EV_GLOBAL = ev
    items = build_items(pages, boards, man)
    print(build_raw(idx, pages, boards, dirs, ev, items))
    print(build_md(idx, pages, boards, dirs, ev, items))
