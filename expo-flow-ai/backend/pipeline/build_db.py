"""정제본·규칙·표 → expo.db (지식 DB) 빌드.

    python -m backend.pipeline.build_db            # data/db/expo.db 생성 + 점검 리포트
    python -m backend.pipeline.build_db --check    # DB를 쓰지 않고 점검만

원칙 (DB 계획서 3장)
- 파일이 원본, DB는 결과물: 매번 지우고 새로 만든다. 원본 파일 sha256을 build_sources에 기록한다.
- 모든 사실값·근거는 문서·위치·원문 인용을 갖는다. 인용은 빌드 때 원문에서 다시 찾아 quote_verified에 적는다.
- 모르면 '미확인', 다르면 충돌(conflicts)로 두고 값을 고르지 않는다.
- OCR 글자는 적재하되 검색에서 뺀다(searchable=0). 사람 전사는 '검수 전' 표시.

입력
- data/sources/coex/library/정제본/*.md           팀원 정제 코엑스 문서 8개 (+ README 제외)
- data/sources/coex/library/_source_metadata_supplement.json, _originals_manifest.json
- data/processed/master_manifest.json, chunks.jsonl, structured.json   기존 파이프라인(build.py) 결과
- data/raw/*.json                                  쪽 단위 원문(푸드위크 가이드, 코엑스 이용 안내서 추출본)
- data/sources/sourcing/homepage/*                 공식 홈페이지 2차 수집
- data/rules/*.json                                행사 규칙(조건·제출 항목·가격·충돌)
- data/sources/events.json, records/coex_lease_forms.json, data/eval/*.json
"""
import argparse
import glob
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA, "db", "expo.db")
SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
COEX_LIB = os.path.join(DATA, "sources", "coex", "library")
HP = os.path.join(DATA, "sources", "sourcing", "homepage")
MAX_CHARS = 1000
TODAY = dt.date.today().isoformat()

# 팀원 README: 사람이 그림을 보고 옮긴 쪽 (검수 필요 표시용)
HUMAN_PAGES = {
    "coex-exhibition-hall-users-guide": set(range(4, 9)) | set(range(14, 26)) | {35, 47, 48, 55, 62},
    "coex-media-gate-manual": set(range(3, 9)) | {10},
    "coex-service-partner-manual": {7},
    "coex-exbox-logistics-manual": set(range(1, 27)),   # 전 쪽 이미지 → Claude 그림 전사(2026-11-10), 팀 검수 필요
    "coex-floor-diagrams-2d": {1, 2, 3, 4},
    "coex-emergency-manual": set(range(1, 25)),   # 본문이 그림 → Claude 그림 전사(2026-11-10), 팀 검수 필요
}
# 코엑스 md의 audience → 검색 필터 값 통일
AUD_MAP = {"참가업체": "참가업체", "주최자": "주최자", "시공업체": "시공업체", "참관객": "참관객"}
# 기존 문서 목록(category) → audience/stage 자동 추정 (meta_auto=1)
CAT_AUD = {"매뉴얼": ["참가업체"], "FAQ": ["참가업체"], "부스 정보": ["참가업체"], "신청서 양식": ["참가업체"],
           "전시회 정보": ["참가업체", "참관객"], "전시홀 정보": ["주최자", "참가업체"], "협력업체": ["참가업체", "시공업체"],
           "배치도": ["참가업체", "참관객"], "공지": ["참가업체"]}
# 2차 홈페이지 수집 중 1차와 겹치는 페이지(1차본이 규칙·충돌 인용과 연결돼 있어 1차를 검색 대상으로)
HP_OVERLAP = {"sub-01", "sub-02", "sub-03", "sub-07", "sub-09", "sub-10", "sub-11", "sub-15", "sub-16", "booth", "sub-12"}
HP_TITLES = {"home.json": "메인(홈)", "product-directories.json": "참가업체 디렉토리(e-소싱)", "booth-events.json": "체험/이벤트",
             "tickets-2692.json": "입장권 구매 상세", "newsletters.json": "뉴스레터 구독", "privacy-policy.json": "개인정보처리방침",
             "terms-of-service.json": "이용약관", "email-prohibition.json": "이메일무단수집거부", "boards-136-FIELD8.json": "깨진 공지 링크",
             "company-directories-list.json": "참가기업 디렉토리 목록", "company-sign-in.json": "참가업체 로그인 화면",
             "sign-in.json": "로그인 화면", "submission-regist.json": "제출 등록 화면", "visit-buyer-regist.json": "방문 바이어 등록 화면"}

NUM_RE = re.compile(r"\d[\d,]*\d|\d")


def J(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def jl(x):
    return json.dumps(x, ensure_ascii=False) if x is not None else None


def squash(s):
    return re.sub(r"\s+", "", s or "")


_TITLE = r"(?:선임부장|부장|차장|과장|대리|주임|책임|팀장|매니저|수석|선임|사원|실장|이사)"
_PERSON = re.compile(r"(?<![가-힣])([가-힣]{2,4})(\s)(" + _TITLE + r")(?![가-힣])")   # '홍길동 주임' — 이름과 직책 사이에 공백이 있을 때만
_MOBILE = re.compile(r"01[016789]-?\d{3,4}-?\d{4}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GENERIC_MAIL = ("info", "venue", "sipremium", "contact", "help", "support", "admin", "webmaster", "sales", "office")
PII_LOG = {"lines": 0, "names": 0, "mobiles": 0, "emails": 0}


def redact_person_contacts(text):
    """개인정보 원칙: '성명 + 직책'이 적힌 줄(담당자 연락망)에서 이름·휴대폰·개인 이메일을 가린다. 부서 대표번호(02-…)와 직책·담당 업무는 남긴다.
    회사 대표번호로 실린 번호(협력업체 명부의 전화 칸)는 사람 이름과 함께 있지 않으면 건드리지 않는다.
    연락처가 같은 줄이 아니라 위아래 두 줄 안('• 담당자 …' 다음 줄의 '• 연락처 …', '• 이메일 …')에 있어도 같은 담당자 묶음으로 본다."""
    lines = (text or "").split("\n")

    def contact(line):
        return bool(_MOBILE.search(line)) or any(m.split("@")[0].lower() not in _GENERIC_MAIL for m in _EMAIL.findall(line))

    def name(m):
        PII_LOG["names"] += 1
        return "○○○" + m.group(2) + m.group(3)

    def mail(m):
        if m.group(0).split("@")[0].lower() in _GENERIC_MAIL:
            return m.group(0)
        PII_LOG["emails"] += 1
        return "(개인 이메일 가림)"

    def hide_contacts(line):
        line, n = _MOBILE.subn("010-****-****", line)
        PII_LOG["mobiles"] += n
        return _EMAIL.sub(mail, line)

    src = list(lines)          # 판정은 고치기 전 글로 한다(앞줄에서 가린 연락처 때문에 다음 줄 판정이 달라지지 않게)
    name_rows, contact_rows = [], set()
    for i, line in enumerate(src):
        if not _PERSON.search(line):
            continue
        # 연락처(휴대폰·개인 이메일)가 같은 줄이나 위아래 두 줄 안에 있을 때만 '성명 직책'으로 본다
        # — '안전관리 책임', '주차장'처럼 직책 낱말이 든 일반 문장을 건드리지 않게
        near = [k for k in range(max(0, i - 2), min(i + 3, len(src))) if contact(src[k])]
        if near:
            name_rows.append(i)
            contact_rows.update(near)
    for i in name_rows:
        PII_LOG["lines"] += 1
        lines[i] = _PERSON.sub(name, lines[i])
    for k in sorted(contact_rows):
        lines[k] = hide_contacts(lines[k])
    return "\n".join(lines)


_LIST_HEAD = re.compile(r"^\s*(?:[•·▪■□○●◦※*▶▷►\-–—]|\(?\d{1,2}[.)]|[①-⑳]|[가-하][.)]|#{1,6}\s)")


def _keep_break(prev, nxt):
    """긴 문단을 다시 이을 때 이 줄바꿈을 살릴지: 표 줄, 목록 머리(•, -, 1., ①…), 문장이 끝난 줄, 숫자로 끝난 줄 뒤만 살린다.
    글 중간에서 폭 때문에 끊긴 줄(단어 사이)은 예전처럼 빈칸으로 잇는다."""
    p, n = prev.rstrip(), nxt.lstrip()
    if p.endswith("|") or n.startswith("|"):
        return True
    if _LIST_HEAD.match(n):
        return True
    return bool(re.search(r"[.!?。:：)\]」』”\"]$|[다요음함됨임]$|[\d%]$", p))   # 끝이 숫자·%인 줄은 표의 한 행('항목 12 34%')


BRK = "\x1e"   # split_long(mark=True)이 '원문에서 줄바꿈이던 자리(표·목록·문장 끝)'에 남기는 표식. 검색용 글에서는 빈칸, 화면용 글에서는 줄바꿈이 된다


def split_long(text, limit=MAX_CHARS, mark=False):
    """문단 경계로 나누고, 그래도 길면 문장 경계로 나눈다.
    긴 문단은 문장·줄을 빈칸으로 이어 붙인다(검색·답변용 글은 예전 그대로). mark=True면 원문에서 줄바꿈이던 자리에 BRK 표식을 남겨,
    Library 화면용 글(display)에서 표·목록의 줄을 되살릴 수 있게 한다 — 나누는 자리는 같다."""
    if len(text) <= limit:
        return [text]
    out, buf = [], ""
    for para in re.split(r"\n{2,}", text):
        if len(buf) + len(para) + 2 <= limit:
            buf = (buf + "\n\n" + para) if buf else para
        else:
            if buf:
                out.append(buf)
            if len(para) <= limit:
                buf = para
            else:
                buf = ""
                # 문장·줄 경계로 나눠 빈칸으로 잇는다. mark=True면 원문에서 줄바꿈이던 자리(표·목록·문장 끝)에 표식을 남긴다
                parts = re.split(r"((?<=[.다요음함됨임])\s+|\n)", para)
                for k in range(0, len(parts), 2):
                    sent = parts[k]
                    sep = BRK if (mark and k > 0 and "\n" in parts[k - 1] and _keep_break(parts[k - 2], sent)) else " "
                    if len(buf) + len(sent) + 1 <= limit:
                        buf = (buf + sep + sent) if buf else sent
                    else:
                        if buf:
                            out.append(buf)
                        buf = sent
    if buf:
        out.append(buf)
    final = []
    for o in out:  # 문장 경계도 없는 긴 덩어리는 글자 수로 자른다
        while len(o) > limit + 200:
            final.append(o[:limit]); o = o[limit:]
        final.append(o)
    return final


class Build:
    def __init__(self, check_only=False):
        self.check_only = check_only
        self.built_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.rows = defaultdict(list)       # table -> rows(dict)
        self.sources = []                   # (path, sha)
        self.checks = []                    # (no, name, result, detail)
        self.doc_text = {}                  # doc_id -> 전체 원문(인용 검증용)
        self.doc_ids = set()
        self.raw_to_doc = {}                # raw path -> document_id
        self.events = {}

    # ------------------------------------------------------------ helpers
    def src(self, path):
        self.sources.append((os.path.relpath(path, ROOT), sha(path)))
        return path

    def add(self, table, **row):
        self.rows[table].append(row)
        return row

    def add_doc(self, **d):
        d.setdefault("source_url", "미확인")
        d.setdefault("source_posted", "미확인")
        d.setdefault("meta_auto", 0)
        d.setdefault("superseded_by", None)
        for k in ("audience", "stage", "topics", "halls"):
            if isinstance(d.get(k), list):
                d[k] = jl(d[k])
        self.doc_ids.add(d["doc_id"])
        return self.add("documents", **d)

    def add_chunks(self, doc_id, pieces, review_status, content_type_default="본문", searchable=1):
        """pieces: [{heading_path, page_from, page_to, loc, content, content_type?, human?}]"""
        n = 0
        text_acc = []
        for p in pieces:
            parts = split_long(p["content"], mark=True)
            cp, full, cur = p.get("cpages"), None, 0
            if cp and len(parts) > 1:
                full = re.sub(r"\s", "", p["content"])
                if len(full) != len(cp):
                    full = None
            for raw in parts:
                pf, pt = p.get("page_from"), p.get("page_to")
                if full:   # 2026-11-23: 나뉜 조각은 그 조각 글이 실제로 있던 쪽으로(절 전체 쪽 범위 대신). 글은 그대로
                    c = re.sub(r"\s", "", raw.replace(BRK, ""))
                    i = full.find(c, cur) if c else -1
                    if i >= 0:
                        pf, pt, cur = cp[i], cp[i + len(c) - 1], i + len(c)
                part = redact_person_contacts(raw.replace(BRK, " "))          # 검색·답변용: 예전과 같은 글
                shown = redact_person_contacts(raw.replace(BRK, "\n")) if BRK in raw else None   # 화면용: 줄바꿈을 되살린 글
                n += 1
                ct = p.get("content_type") or content_type_default
                self.add("chunks", chunk_id=f"{doc_id}#{n:03d}", doc_id=doc_id, seq=n, heading_path=p.get("heading_path"),
                         page_from=pf, page_to=pt, loc=p.get("loc"), content=part, display=shown,
                         content_type=ct, human_transcribed=1 if p.get("human") else 0,
                         review_status=p.get("review_status") or review_status,
                         searchable=0 if ct == "OCR" else (p.get("searchable", searchable)), char_count=len(part))
                text_acc.append(part)
        self.doc_text[doc_id] = "\n".join(text_acc)
        return n

    # ------------------------------------------------------------ 1. events
    def load_events(self):
        ev = J(self.src(os.path.join(DATA, "sources", "events.json")))["events"]
        rules_ids = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(DATA, "rules")) if f != "coex_common.json"}
        for e in ev:
            self.events[e["event_id"]] = e
            yr = None
            m = re.search(r"(20\d\d)", (e.get("start") or "") + e["name"])
            if m:
                yr = int(m.group(1))
            self.add("events", event_id=e["event_id"], name=e["name"], series=e.get("series"), year=yr,
                     period_start=e.get("start"), period_end=e.get("end"), venue=e.get("venue"), hall=e.get("hall"),
                     organizer=e.get("organizer"), homepage=e.get("homepage"), ems_url=None,
                     has_rules=1 if e["event_id"] in rules_ids else 0, note=e.get("note"))
        # 지난 회차
        self.events["sourcing2025"] = {"name": "소싱인마켓 2025 (지난 회차)"}
        self.add("events", event_id="sourcing2025", name="소싱인마켓 2025 (지난 회차)", series="sourcing", year=2025,
                 period_start="2025-11-26", period_end="2025-11-28", venue="코엑스", hall="Hall C", organizer=None,
                 homepage=None, ems_url=None, has_rules=0, note="2025 회차 자료(현재 기준 아님) — 비교용, 기본 검색 제외")

    # ------------------------------------------------------------ 2. coex md
    def load_coex_md(self):
        sup = J(self.src(os.path.join(COEX_LIB, "_source_metadata_supplement.json")))
        supmap = {d["doc_id"]: d for d in sup["documents"]}
        man = J(self.src(os.path.join(COEX_LIB, "_originals_manifest.json")))
        orig = {os.path.basename(f["path"]): f for f in man["files"]}
        d = os.path.join(COEX_LIB, "정제본")
        for name in sorted(os.listdir(d)):
            if not name.endswith(".md") or name == "README.md":
                continue
            path = self.src(os.path.join(d, name))
            txt = open(path, encoding="utf-8").read()
            m = re.match(r"^---\n(.*?)\n---\n(.*)$", txt, re.S)
            meta = {}
            for line in m.group(1).split("\n"):
                if ":" in line:
                    k, v = line.split(":", 1)
                    v = v.strip()
                    if v.startswith("[") and v.endswith("]"):
                        v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
                    meta[k.strip()] = v
            body = m.group(2)
            doc_id = meta["doc_id"]
            s = supmap.get(doc_id, {})
            srcfile = meta.get("source_file", "")
            o = orig.get(srcfile) or orig.get(srcfile.replace(".docx", ".pdf"))
            stage = meta.get("stage")
            if isinstance(stage, str):
                stage = [stage]
            self.add_doc(doc_id=doc_id, event_scope="coex", title=meta["title"], source_owner=meta.get("source_owner", "코엑스"),
                         doc_type=meta.get("doc_type", "문서"), audience=meta.get("audience"), stage=stage,
                         topics=meta.get("topics"), halls=meta.get("halls"), source_file=srcfile,
                         source_url=meta.get("source_url") or s.get("source_url", "미확인"),
                         source_posted=meta.get("source_posted") or s.get("source_posted", "미확인"),
                         source_version=meta.get("source_version") or meta.get("source_date", "미확인"),
                         collected_at=meta.get("converted", "미확인"), validation_status=meta.get("validation_status") or "원문 대조 완료(팀원 변환)",
                         cleaned_path=os.path.relpath(path, ROOT), raw_sha256=o["sha256"] if o else None,
                         origin="coex_md", note=meta.get("conversion_notes"))
            vs = meta.get("validation_status") or "원문 대조 완료"
            self.add_chunks(doc_id, self._sections(body, doc_id, vs), vs)

    def _sections(self, body, doc_id, doc_status="원문 대조 완료"):
        """##/### 절 단위. <!-- p.N --> 또는 제목 안 (p.N)으로 쪽 추적. 표는 통째로."""
        human = HUMAN_PAGES.get(doc_id, set())
        pieces, h2, h3, cur, page, p_from = [], "", "", [], None, None
        cur_pg = []   # 2026-11-23: cur 의 줄마다 그 줄이 있던 쪽 — 긴 절이 여러 조각으로 나뉠 때 조각마다 실제 쪽을 매기려고
        last_content_page = None
        lines = body.split("\n")

        def flush():
            text = "\n".join(cur).strip()
            if not text or re.fullmatch(r"(#+\s*)+", text):
                return
            pf, pt = p_from, (last_content_page if last_content_page is not None else page)   # 마지막 본문 줄이 있던 쪽까지
            hp = " > ".join(x for x in (h2, h3) if x)
            is_table = text.count("|") > 6 and "---" in text
            pages = set(range(pf or 0, (pt or pf or 0) + 1)) if pf else set()
            is_ocr = "[OCR 전사" in hp
            is_nav = bool(re.search(r"\(간지\)|\d쪽 표지$|\d쪽 목차", hp))      # 간지·표지·목차 쪽: 제목만 있어 답이 될 수 없다 → 문서에는 두고 검색에서 뺀다
            piece = {"heading_path": hp, "page_from": pf, "page_to": pt, "content": f"[{hp}]\n{text}" if hp else text,
                     "content_type": "OCR" if is_ocr else ("표" if is_table else "본문"), "human": bool(pages & human),
                     "review_status": "OCR 전사 · 검토 전(검색 제외)" if is_ocr else ("간지·표지·목차(검색 제외)" if is_nav else ("사람 검수 필요(그림 전사)" if pages & human else doc_status))}
            if is_nav:
                piece["searchable"] = 0
            if pf:   # 글자(빈칸 뺀)마다 쪽 번호: 머리 [hp] 와 쪽 표식 앞 줄은 시작 쪽
                cp = [pf] * len(re.sub(r"\s", "", f"[{hp}]")) if hp else []
                for l, pg in zip(cur, cur_pg):
                    cp += [pg or pf] * len(re.sub(r"\s", "", l))
                piece["cpages"] = cp
            pieces.append(piece)

        for ln in lines:
            pm = re.match(r"\s*<!-- p\.(\d+) -->", ln)
            if pm:
                page = int(pm.group(1))
                if p_from is None:
                    p_from = page
                continue
            hm = re.match(r"^(#{2,3}) (.+)$", ln)
            if hm:
                flush()
                cur, cur_pg, p_from = [], [], page
                last_content_page = None
                title = hm.group(2).strip()
                tm = re.search(r"\(p\.(\d+)(?:\s*[~–-]\s*(\d+))?\)\s*$", title)
                if tm:   # (p.N) 또는 (p.N~M): 절은 N쪽에서 시작해 M쪽까지
                    p_from = int(tm.group(1)); page = int(tm.group(2) or tm.group(1))
                    title = title[:tm.start()].strip()
                if hm.group(1) == "##":
                    h2, h3 = title, ""
                else:
                    h3 = title
                continue
            cur.append(ln)
            cur_pg.append(page)
            if ln.strip():
                last_content_page = page
        flush()
        return pieces

    # ------------------------------------------------------------ 3. manifest + chunks.jsonl
    def load_manifest(self):
        man = J(self.src(os.path.join(DATA, "processed", "master_manifest.json")))
        cat = J(self.src(os.path.join(DATA, "processed", "raw_catalog.json")))
        raw_path = {r["raw_id"]: r.get("path") for r in cat["raw_documents"]}
        chunks = [json.loads(l) for l in open(self.src(os.path.join(DATA, "processed", "chunks.jsonl")), encoding="utf-8")]
        by_doc = defaultdict(list)
        for c in chunks:
            by_doc[c["document_id"]].append(c)
        self._apply_table_fixes(by_doc)
        for d in man["documents"]:
            did = d["document_id"]
            if did.startswith("sourcing2026-"):
                scope = "sourcing2026"
            elif did.startswith("sourcing2025-"):
                scope = "sourcing2025"
            elif did.startswith("coex-"):
                scope = "coex"
            elif did.startswith("faq-"):
                scope = did[4:]
            elif did.startswith("foodweek2026"):
                scope = "foodweek2026"
            else:
                scope = "coex"
            if scope not in self.events:
                self.checks.append((0, "event_scope", "경고", f"{did}: 행사 {scope} 가 events.json에 없음 → coex로"))
                scope = "coex"
            p = raw_path.get(d["raw_id"])
            if p:
                self.raw_to_doc[p.replace("data/sources/", "")] = did
            aud = CAT_AUD.get(d["category"], ["참가업체"])
            src_file = None   # 첨부 PDF·HWP 추출본(JSON)은 원본 파일명을 기록해 Library '원문 열기'(data/originals)와 잇는다
            if p and "attachments" in p and p.endswith(".json") and os.path.exists(os.path.join(ROOT, p)):
                try:
                    src_file = J(os.path.join(ROOT, p)).get("name") or None
                except Exception:
                    src_file = None
            # 같은 원본을 두 번 정제한 문서: 기준본을 가리키고 검색에서 뺀다
            sup = {"coex-manual-hall-guide-2026": "coex-exhibition-hall-users-guide", "foodweek2026-manual-guide": "foodweek2026-guide"}.get(did)
            self.add_doc(doc_id=did, event_scope=scope, title=d["page_title"], source_owner=d["operator"], doc_type=d["category"],
                         audience=aud, stage=None, topics=[d["subcategory"]] if d.get("subcategory") else None,
                         halls=[d["facility"]] if d.get("facility") else None, source_file=src_file,
                         source_url=d.get("source_url") or "미확인", source_version=d["version"], collected_at=d["collected_at"],
                         validation_status=(d["validation_status"] + (" · 표 교정(숫자 보존 확인 · 사람 검수 전)" if did in self.table_fixed_docs else "")) if not sup else f"중복 정제본 — {sup}로 대체(검색 제외)", cleaned_path=None, raw_sha256=None, meta_auto=1,
                         superseded_by=sup, origin="manifest", note="; ".join(d.get("notes") or []) or None)
            pieces = []
            for c in by_doc.get(did, []):
                pf = pt = None
                lm = re.match(r"(\d+)쪽(?:~(\d+)쪽)?", c.get("loc") or "")
                if lm:
                    pf, pt = int(lm.group(1)), int(lm.group(2) or lm.group(1))
                human = c["source_type"].startswith("이미지 전사")
                ct = "사람 전사" if human else ("표" if c["content"].count("|") > 6 else "본문")
                pieces.append({"heading_path": c.get("section"), "page_from": pf, "page_to": pt,
                               "loc": None if lm else c.get("loc"), "content": c["content"], "content_type": ct, "human": human,
                               "review_status": c["validation_status"],
                               "searchable": 0 if (scope == "sourcing2025" or sup) else 1})
            self.add_chunks(did, pieces, "원문 대조 완료")
        self.manifest_not_collected = man.get("not_collected", [])

    def _apply_table_fixes(self, by_doc):
        """깨진 표 교정(data/sources/sourcing/corrections/table_fixes.json): 문서의 본문 청크를 이어 붙여 find→replace 한 뒤 다시 나눈다.
        - find가 본문에 없으면 원본이 바뀐 것 → 적용하지 않고 점검 12 실패.
        - find와 replace의 숫자 묶음이 다르면 값이 더해지거나 빠진 것 → 적용하지 않고 점검 12 실패.
        이미지 전사 청크는 건드리지 않고 본문 청크 뒤에 그대로 둔다."""
        self.table_fix_log = []
        self.table_fixed_docs = set()
        path = os.path.join(DATA, "sources", "sourcing", "corrections", "table_fixes.json")
        if not os.path.exists(path):
            return
        fixes = J(self.src(path)).get("fixes", [])
        digits = lambda t: sorted(re.findall(r"\d+", t))
        by_fix = defaultdict(list)
        for f in fixes:
            if f.get("loc"):
                self._apply_loc_fix(by_doc, f, digits)
            else:
                by_fix[f["doc_id"]].append(f)
        for did, fl in by_fix.items():
            cs = by_doc.get(did) or []
            body = [c for c in cs if not c["source_type"].startswith("이미지 전사")]
            rest = [c for c in cs if c["source_type"].startswith("이미지 전사")]
            if not body:
                self.table_fix_log.append((did, "실패", "본문 청크 없음"))
                continue
            head = re.match(r"^\[[^\]\n]*\]", body[0]["content"])
            text = "\n".join(re.sub(r"^\[[^\]\n]*\]\n?", "", c["content"], count=1) for c in body)
            ok = True
            for f in fl:
                if f["find"] not in text:
                    self.table_fix_log.append((did, "실패", "find가 본문에 없음: " + f["find"][:40].replace("\n", " ")))
                    ok = False
                elif digits(f["find"]) != digits(f["replace"]):
                    self.table_fix_log.append((did, "실패", "숫자가 달라짐: " + f["find"][:40].replace("\n", " ")))
                    ok = False
                else:
                    text = text.replace(f["find"], f["replace"], 1)
            if not ok:
                continue
            status = " / ".join(dict.fromkeys(x for c in body for x in c["validation_status"].split(" / "))) + " / 표 교정(숫자 보존 확인 · 사람 검수 전)"
            tmpl = dict(body[0])
            new = []
            for part in split_long(text, MAX_CHARS - (len(head.group(0)) + 1 if head else 0), mark=True):   # 표식은 add_chunks에서 검색용(빈칸)·화면용(줄바꿈)으로 갈린다
                c = dict(tmpl)
                c["content"] = ((head.group(0) + "\n") if head else "") + part.strip()
                c["validation_status"] = status
                new.append(c)
            by_doc[did] = new + rest
            self.table_fixed_docs.add(did)
            self.table_fix_log.append((did, "적용", f"{len(fl)}곳 · 본문 청크 {len(body)}→{len(new)}"))

    GLYPH = re.compile(r"\[\[그림 전사: (.+?)\]\]")

    def _apply_loc_fix(self, by_doc, f, digits):
        """쪽(loc) 단위 교정: 그 쪽 청크 하나만 바꾸고 쪽 번호·청크 순서는 그대로 둔다(카탈로그형 PDF처럼 글자 순서가 섞인 쪽).
        - replace 안의 [[그림 전사: …]] 는 원문 글자층에 없는(그림으로만 있는) 글자다. 숫자 비교에서 빼고, 청크에 '그림 글자 전사' 표시를 남긴다.
        - section 이 있으면 목차 제목으로 쓴다."""
        did, loc = f["doc_id"], f["loc"]
        cs = by_doc.get(did) or []
        c = next((x for x in cs if x.get("loc") == loc and not x["source_type"].startswith("이미지 전사")), None)
        if not c:
            self.table_fix_log.append((did, "실패", f"{loc} 청크 없음"))
            return
        head = re.match(r"^\[[^\]\n]*\]", c["content"])
        text = re.sub(r"^\[[^\]\n]*\]\n?", "", c["content"], count=1)
        plain = self.GLYPH.sub("", f["replace"])
        if f["find"] not in text:
            self.table_fix_log.append((did, "실패", f"{loc} find가 본문에 없음: " + f["find"][:40].replace("\n", " ")))
            return
        a, b = Counter(digits(f["find"])), Counter(digits(plain))
        dropped = a - b
        # 원문 글자층에 같은 글자가 겹쳐 찍힌 쪽(dedup=true)만, replace에도 남아 있는 숫자의 '중복분'을 빼는 것을 허용한다
        if (b - a) or (dropped and not (f.get("dedup") and all(k in b for k in dropped))):
            self.table_fix_log.append((did, "실패", f"{loc} 숫자가 달라짐"))
            return
        glyph = bool(self.GLYPH.search(f["replace"]))
        rep = self.GLYPH.sub(lambda m: m.group(1) + " ※그림 글자 전사", f["replace"])
        c["content"] = ((head.group(0) + "\n") if head else "") + text.replace(f["find"], rep, 1).strip()
        c["validation_status"] = c["validation_status"] + " / 표 교정(숫자 보존 확인" + (" · 일부 그림 글자 전사" if glyph else "") + " · 사람 검수 전)"
        if f.get("section"):
            c["section"] = f["section"]
        self.table_fixed_docs.add(did)
        self.table_fix_log.append((did, "적용", f"{loc} 쪽 단위" + (" · 그림 글자 전사 포함" if glyph else "") + (f" · 겹쳐 찍힌 숫자 {sum(dropped.values())}개 제거" if dropped else "")))

    def apply_layout_fixes(self):
        """줄 정리(data/sources/corrections/layout_fixes.json): 도면·디자인 쪽처럼 글자가 낱말 단위로 흩어진 청크를
        '항목 | 값' 표나 이어진 문장으로 다시 적는다. 모든 출처(매니페스트·코엑스 md·홈페이지)에 청크 단위로 적용한다.
        ★ Library 화면용 글(chunks.display)만 바꾼다. 검색·답변이 쓰는 content는 그대로 둔다(답이 달라지지 않게).
        - chunk(순번)의 화면용 글에 find가 그대로 있어야 한다. 없으면 원본이 바뀐 것 → 적용하지 않고 점검 15 실패.
        - find와 replace의 숫자 묶음이 같아야 한다(값을 더하거나 빼지 않음). dedup=true면 겹쳐 찍힌 중복 숫자만 뺄 수 있다.
        - replace 안의 [[그림 전사: …]]는 글자층에 없는 그림 글자다(숫자 비교 제외, 표시를 남김).
        - respace=true면 벌어진 숫자를 붙인 것이라 숫자 낱자 단위로 비교한다."""
        self.layout_fix_log = []
        self.layout_fixed_docs = set()
        path = os.path.join(DATA, "sources", "corrections", "layout_fixes.json")
        if not os.path.exists(path):
            return
        by_id = {c["chunk_id"]: c for c in self.rows["chunks"]}
        for f in J(self.src(path)).get("fixes", []):
            did = f["doc_id"]
            cid = f"{did}#{int(f['chunk']):03d}"
            c = by_id.get(cid)
            if not c:
                self.layout_fix_log.append((cid, "실패", "청크 없음")); continue
            shown = c.get("display") or c["content"]
            if f["find"] not in shown:
                self.layout_fix_log.append((cid, "실패", "find가 본문에 없음: " + f["find"][:40].replace("\n", " "))); continue
            plain = self.GLYPH.sub("", f["replace"])
            # respace=true: 원본 글자층에서 숫자 사이가 벌어진 것("2.8 7 m")을 붙인 경우 → 숫자 낱자 단위로 비교
            pat = r"\d" if f.get("respace") else r"\d+"
            a, b = Counter(re.findall(pat, f["find"])), Counter(re.findall(pat, plain))
            dropped = a - b
            if (b - a) or (dropped and not (f.get("dedup") and all(k in b for k in dropped))):
                self.layout_fix_log.append((cid, "실패", "숫자가 달라짐: " + f["find"][:40].replace("\n", " "))); continue
            rep = self.GLYPH.sub(lambda m: m.group(1) + " ※그림 글자 전사", f["replace"])
            c["display"] = shown.replace(f["find"], rep, 1).strip()
            self.layout_fixed_docs.add(did)
            self.layout_fix_log.append((cid, "적용", ""))
        tag = " · 줄 정리(화면용 글 · 숫자 보존 확인 · 사람 검수 전)"
        for d in self.rows["documents"]:
            if d["doc_id"] in self.layout_fixed_docs and tag not in (d.get("validation_status") or ""):
                d["validation_status"] = (d.get("validation_status") or "") + tag
        # 2026-11-16: 화면용 글의 '바로가기' 같은 글자에 원본 페이지의 실제 링크를 붙인다(layout_fixes.json의 links).
        # - url은 source 파일(수집 원본 json)에 그대로 있어야 한다. 글자·숫자는 바꾸지 않는다(링크 주소의 숫자는 비교 제외).
        for f in J(self.src(path)).get("links", []):
            cid = f"{f['doc_id']}#{int(f['chunk']):03d}"
            c = by_id.get(cid)
            if not c:
                self.layout_fix_log.append((cid, "실패", "청크 없음(링크)")); continue
            shown = c.get("display") or c["content"]
            src_txt = open(os.path.join(DATA, "sources", f["source"]), encoding="utf-8").read() if f.get("source") else ""
            urls = re.findall(r"\]\((https?://[^)\s]+)\)", f["replace"])
            plain = re.sub(r"\[([^\]]*)\]\(https?://[^)\s]+\)", r"\1", f["replace"])
            if f["find"] not in shown:
                self.layout_fix_log.append((cid, "실패", "find가 본문에 없음(링크)")); continue
            if any(u not in src_txt for u in urls):
                self.layout_fix_log.append((cid, "실패", "링크 주소가 수집 원본에 없음")); continue
            if Counter(re.findall(r"\d+", f["find"])) != Counter(re.findall(r"\d+", plain)):
                self.layout_fix_log.append((cid, "실패", "숫자가 달라짐(링크)")); continue
            c["display"] = shown.replace(f["find"], f["replace"], 1)
            self.layout_fix_log.append((cid, "적용", ""))
        # 2026-11-16: 글자 인식(OCR)이 깨진 쪽을 원본 쪽 그림을 보고 다시 옮긴 화면용 글(page_retranscriptions.json).
        # ★ 'OCR 전사 · 검토 전(검색 제외)' 청크에만 쓴다 → 검색·답변에는 영향이 없다. content는 그대로 둔다.
        self.retranscribed_docs = set()
        path2 = os.path.join(DATA, "sources", "corrections", "page_retranscriptions.json")
        if os.path.exists(path2):
            for f in J(self.src(path2)).get("pages", []):
                did = f["doc_id"]
                cid = f"{did}#{int(f['chunk']):03d}"
                c = by_id.get(cid)
                if not c:
                    self.layout_fix_log.append((cid, "실패", "청크 없음(다시 옮김)")); continue
                if not str(c.get("review_status") or "").startswith("OCR 전사"):
                    self.layout_fix_log.append((cid, "실패", "OCR 전사 청크가 아님(다시 옮김은 OCR 쪽에만)")); continue
                head = f"[{f['page']}쪽{' 계속' if f.get('cont') else ''} · 원본 쪽 그림을 보고 다시 옮김 · 사람 검수 전]"
                c["display"] = head + "\n" + f["text"].strip()
                self.retranscribed_docs.add(did)
                self.layout_fix_log.append((cid, "적용", ""))
        # 2026-11-18: 목록 표의 'URL' 칸을 없애고, 파일 이름(없으면 첫 칸)을 누르면 바로 내려받게 한다(화면용 글만).
        # - 주소는 그 줄의 URL 칸 값 그대로. 한 칸에 파일이 여럿이면 둘째부터는 forms 표의 주소 중 파일 이름이 같은 것만 붙인다(없으면 글자만).
        from urllib.parse import unquote
        form_urls = {}
        for f in self.rows.get("forms", []):
            u = f.get("source_url") or ""
            if u.startswith("http"):
                form_urls[unquote(u.rsplit("/", 1)[-1])] = u
        tbl_head = {}
        for c in self.rows["chunks"]:
            if c["doc_id"] not in ("coex-table-lease-forms", "coex-table-floor-plans"):
                continue
            shown = c.get("display") or c["content"]
            lines = re.split(r"(?<=\|)\s+(?=\|)", shown) if "\n|" not in shown and shown.count("| |") else shown.split("\n")
            out, head, changed = [], tbl_head.get(c["doc_id"]), False   # 이어지는 조각은 앞 조각의 머리줄을 그대로 쓴다
            for ln in lines:
                pre = ""
                m = re.match(r"^(\[[^\]]*\]\s*)(\|.*)$", ln)
                if m:
                    pre, ln = m.group(1), m.group(2)
                    out.append(pre.strip())
                if not ln.strip().startswith("|"):
                    out.append(ln); continue
                cells = [x.strip() for x in ln.strip().strip("|").split("|")]
                if "URL" in cells:
                    head = cells; tbl_head[c["doc_id"]] = cells; out.append("| " + " | ".join(x for x in cells if x != "URL") + " |"); changed = True; continue
                if set(ln.strip()) <= set("|-: "):
                    out.append("|" + "---|" * ((len(head) - 1) if head else len(cells))); continue
                url = cells[-1] if cells and cells[-1].startswith("http") else ""
                if not url:
                    out.append(ln); continue
                keep = cells[:-1]
                ti = head.index("파일") if head and "파일" in head else 0
                parts = [x.strip() for x in keep[ti].split(" / ")] if ti else [keep[ti]]
                linked = []
                for i, part in enumerate(parts):
                    u = url if i == 0 else form_urls.get(part) or form_urls.get(re.sub(r"\.[A-Za-z0-9]+$", "", parts[0]) + part if part.startswith(".") else "")
                    linked.append(f"[{part}]({u})" if u else part)
                keep[ti] = " / ".join(linked)
                out.append("| " + " | ".join(keep) + " |"); changed = True
            if changed:
                new = "\n".join(out)
                nourl = lambda t: re.sub(r"https?://\S+", "", re.sub(r"\]\(https?://[^)\s]+\)", "]", t))
                if Counter(re.findall(r"\d+", nourl(shown))) == Counter(re.findall(r"\d+", nourl(new))):
                    c["display"] = new; self.layout_fix_log.append((c["chunk_id"], "적용", ""))
                else:
                    self.layout_fix_log.append((c["chunk_id"], "실패", "숫자가 달라짐(파일 링크)"))
        # 2026-11-16: 쪽 번호뿐인 조각 제목('3쪽')을 내용을 읽고 붙인 소제목으로(chunk_titles.json) — 화면 표시용 display_title만 채운다
        path3 = os.path.join(DATA, "sources", "corrections", "chunk_titles.json")
        if os.path.exists(path3):
            for did, tt in J(self.src(path3)).get("titles", {}).items():
                for seq, title in tt.items():
                    cid = f"{did}#{int(seq):03d}"
                    c = by_id.get(cid)
                    if not c:
                        self.layout_fix_log.append((cid, "실패", "청크 없음(소제목)")); continue
                    c["display_title"] = title
        tag2 = " · 깨진 쪽 다시 옮김(화면용 글 · 원본 쪽 그림 기준 · 사람 검수 전)"
        for d in self.rows["documents"]:
            if d["doc_id"] in self.retranscribed_docs and tag2 not in (d.get("validation_status") or ""):
                d["validation_status"] = (d.get("validation_status") or "") + tag2

    # ------------------------------------------------------------ 4. data/raw (쪽 단위 json)
    # ------------------------------------------------------------ 검색용 조각 손보기 (2026-11-22)
    SHORT_MIN = 80
    UNFLATTEN = False     # 눌린 표 줄 나누기를 모든 조각에 하면 'Hall A 구역별 면적' 답이 바뀌어, 머리줄을 붙인 표 조각(잘린 표의 뒷부분)에만 한다(2026-11-23)
    _SEP = re.compile(r"\|(?:\s*:?-{3,}:?\s*\|)+")

    def _table_head(self, text):
        """조각 글에서 마지막 표 머리줄('| 가 | 나 | |---|---|')을 찾아 돌려준다. 없으면 None."""
        last = None
        for m in self._SEP.finditer(text):
            n = m.group(0).count("-") and len(re.findall(r"-{3,}", m.group(0)))
            pre = text[:m.start()].rstrip()
            if not pre.endswith("|"):
                continue
            cells = pre.split("|")[:-1][-n:]
            if len(cells) != n or n < 2 or any(not x.strip() or len(x) > 40 for x in cells):
                continue
            last = "|" + "|".join(cells) + "| |" + "---|" * n
        return last

    def _unflatten_table(self, text):
        """줄바꿈이 사라진 마크다운 표 한 줄을 행마다 나눈다. 머리줄(구분선 바로 앞)에서 칸 수 n을 알고,
        그 뒤 칸들이 n칸 + 빈 칸 1개씩 정확히 되풀이될 때만 나눈다(빈 칸이 섞인 표는 건드리지 않는다). 글자는 그대로, 공백만 줄바꿈으로."""
        out = []
        for line in text.split("\n"):
            m = self._SEP.search(line)
            st = line.strip()
            if not (m and st.startswith("|") and st.count("|") > 12):
                out.append(line)
                continue
            n = len(re.findall(r"-{3,}", m.group(0)))
            pre, rest = line[:m.end()], line[m.end():].strip()
            if not rest.startswith("|"):
                out.append(line)
                continue
            cells = rest.strip()[1:].split("|")                    # '| a | b | | c | d |' → [' a ', ' b ', ' ', ' c ', ' d ', '']
            rows, ok, k = [], True, 0
            while k < len(cells):
                row = cells[k:k + n]
                if len(row) < n:
                    ok = ok and all(not x.strip() for x in row)    # 끝의 빈 조각
                    break
                rows.append(row)
                k += n
                if k < len(cells):
                    if cells[k].strip():
                        ok = False
                        break
                    k += 1
            if not ok or len(rows) < 2:
                out.append(line)
                continue
            out.append(pre)
            out.extend("|" + "|".join(r) + "|" for r in rows)
        t = "\n".join(out)
        return t if re.sub(r"\s", "", t) == re.sub(r"\s", "", text) else text

    def tune_search_chunks(self):
        """검색·답변용 글(content)만 손본다. 조각 번호·쪽·Library 화면 글(display)은 그대로 둔다.
        1) 표가 길어 잘린 조각은 둘째 조각부터 머리줄이 없다 → 같은 절(heading_path)의 바로 앞 머리줄을 앞에 붙인다.
        2) 문서 제목 한 줄('# 제목')뿐인 조각은 검색에서만 뺀다 — 제목은 모든 조각과 함께 색인된다.
           (다른 짧은 조각을 다음 조각에 합치는 것도 해 봤지만, 합친 조각이 길어져 검색 순위가 밀리면서
            '화물출입구 규격' 정답이 보류로 바뀌어 하지 않는다 — 2026-11-22 전후 비교)
        숫자는 붙인 머리줄·옮긴 글 말고는 바뀌지 않는다(빌드 점검이 확인)."""
        by_doc = defaultdict(list)
        for c in self.rows["chunks"]:
            by_doc[c["doc_id"]].append(c)
        self.tune_log = {"table_head": [], "short_merge": []}
        for doc_id, L in by_doc.items():
            L.sort(key=lambda c: c["seq"])
            head = None; head_path = object()
            for c in L:
                t = c["content"]
                h = self._table_head(t)
                body = re.sub(r"^\[[^\]\n]*\]\s*", "", t.lstrip())
                if h is None and c["searchable"] and body.startswith("|") and head and c.get("heading_path") == head_path:
                    if c.get("display") is None:
                        c["display"] = t                      # Library 화면 글은 예전 그대로
                    pre = t[:len(t) - len(body)]
                    c["content"] = (pre.rstrip() + " " if pre.strip() else "") + head + " " + body
                    c["char_count"] = len(c["content"])
                    self.tune_log["table_head"].append(c["chunk_id"])
                if h:
                    head, head_path = h, c.get("heading_path")
            for c in L:                                        # 한 줄로 눌린 표('| a | b | | c | d |')를 줄마다 나눈다(2026-11-23)
                if c["searchable"] and (self.UNFLATTEN or c["chunk_id"] in self.tune_log["table_head"]):
                    t2 = self._unflatten_table(c["content"])
                    if t2 != c["content"]:
                        if c.get("display") is None:
                            c["display"] = c["content"]
                        c["content"] = t2
                        c["char_count"] = len(t2)
                        self.tune_log.setdefault("unflatten", []).append(c["chunk_id"])
            for i, c in enumerate(L):
                if not c["searchable"] or len(c["content"]) >= self.SHORT_MIN:
                    continue
                one = c["content"].strip()
                if one.startswith("# ") and "\n" not in one:    # 문서 제목 한 줄: 제목은 모든 조각과 함께 색인되므로 검색에서만 뺀다
                    c["searchable"] = 0
                    self.tune_log["short_merge"].append((c["chunk_id"], None))
                    continue

    def load_raw(self):
        d = os.path.join(DATA, "raw")
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json"):
                continue
            doc = J(self.src(os.path.join(d, name)))
            did = doc["doc_id"]
            sup = "coex-exhibition-hall-users-guide" if did == "coex2026-hall-guide" else None
            self.add_doc(doc_id=did, event_scope=doc["event_id"], title=doc["title"], source_owner=doc.get("publisher", "미확인"),
                         doc_type=doc.get("doc_type", "매뉴얼"), audience=["참가업체"], stage=None, topics=None, halls=None,
                         source_file=None, source_version=str(doc.get("year", "미확인")), collected_at="2026-10-30",
                         validation_status="원문 대조 완료" if not sup else "팀원 정제본으로 대체(검색 제외)",
                         superseded_by=sup, cleaned_path=os.path.relpath(os.path.join(d, name), ROOT), raw_sha256=None,
                         meta_auto=1, origin="raw_json", note=doc.get("note"))
            pieces = [{"heading_path": None, "page_from": p["page"], "page_to": p["page"], "content": p["text"],
                       "content_type": "본문", "searchable": 0 if sup else 1} for p in doc["pages"] if p["text"].strip()]
            self.add_chunks(did, pieces, "원문 대조 완료")

    # ------------------------------------------------------------ 4b. EXPO DESK 데모 지식(AISAP 데이터셋)
    AISAP_OVERLAP = {"coex-parking-information": "coex-web-parking-information", "coex-facilities-information": "coex-web-facilities-information"}
    AISAP_STATUS = {"source_verified": "원문 대조 완료(화면 글자)", "vision_extracted_needs_review": "도면 판독(검토 전)", "needs_review": "검토 전"}

    @staticmethod
    def aisap_lines(text, title=""):
        """2026-11-23: AISAP 홀 상세·도면 판독 글은 '위치: 1층; 주요용도: …; 규모: …'처럼 한 문단에 다 이어져 있어,
        답변이 한 항목만 뽑지 못하고 엉뚱한 문장을 고르는 일이 있었다(Hall B 세부규격·더플라츠 114부스 등).
        Library 화면(lite kbFmt)과 같은 자리에서 줄만 나눈다 — 글자는 하나도 바꾸지 않고 공백을 줄바꿈으로만 바꾼다(빌드 점검이 확인).
        세부규격 표의 줄(' / 구분 X')은 한 줄씩, 각 줄 앞에 문서 제목(예: 'Hall B')을 붙이지 않는다 — 맥락 줄 '[코엑스 Hall B · …]'이 이미 맨 앞에 있다."""
        body, memo = text, ""
        m = re.search(r"\s*\[(?:검증 메모|확인 필요)\]", text)
        if m:                                                                    # 메모는 통째로 한 줄(문장으로 쪼개면 '[검증 메모]' 표시가 없는 줄이 답 후보가 된다)
            body, memo = text[:m.start()], text[m.start():].strip()
        t = body
        head = re.match(r"(코엑스 [^.;:\n]{2,60}?(?: > [^.;:\n]{1,30})?(?: 표| 및 레이아웃)?)\.\s+", t)
        if head and (" > " in head.group(1) or head.group(1).endswith((" 표", "및 레이아웃", "개요"))):
            t = "### " + head.group(1) + "\n" + t[head.end():]                   # 절 제목 줄 → 아래 항목·표 줄의 맥락(소제목)
        t = re.sub(r";\s+", ";\n", t)                                            # 항목(; )마다
        t = re.sub(r"(?<=[^\d\s.][.])\s+(?=\S)", "\n", t)                        # 문장 끝(숫자 뒤 점 '1.5' '2026. 8.'은 제외)
        t = re.sub(r"\s+/\s+(?=(?:구분|회의실명) )", " /\n", t)                     # 세부규격 표 줄
        t = re.sub(r"\s+(?=[②③④⑤⑥⑦⑧⑨⑩] )", "\n", t)                         # 화물출입구 ②③④
        t = re.sub(r"(?<=규격 — 도면 표기 그대로\(W=폭, H=높이\):)\s+(?=①)", "\n", t)
        t = re.sub(r"\n{2,}", "\n", t).strip() + ("\n" + memo if memo else "")
        k = lambda x: re.sub(r"[\s#]", "", x)
        assert k(t) == k(text) or (head and k(t) == k(text).replace(head.group(1).replace(" ", "") + ".", head.group(1).replace(" ", ""), 1)), "aisap_lines: 글자가 바뀌면 안 된다"
        return t

    def load_aisap(self):
        """팀원 데모(EXPO DESK)의 AISAP 정제 데이터셋 19문서 71청크. 코엑스 홀 A~D·더플라츠·CAD 도면은 팀 DB에 없던 자료라 가져온다.
        주차·시설정보 2문서는 팀 정제본과 겹치므로 검색 제외(문서 목록에는 남김)."""
        f = os.path.join(DATA, "sources", "coex", "aisap", "knowledge.json")
        if not os.path.exists(f):
            return
        k = J(self.src(f))
        by_doc = defaultdict(list)
        for c in k["chunks"]:
            by_doc[c["doc"]].append(c)
        cf = os.path.join(DATA, "sources", "coex", "aisap", "_drawing_checks.json")
        ck = J(self.src(cf)) if os.path.exists(cf) else {}
        checks = ck.get("docs", {})
        checks_by = ("사람 확인 " + str(ck["human_checked"])) if ck.get("human_checked") else f"Claude {ck.get('checked_at', '')}, 사람 확인 전"
        for d in k["docs"]:
            did = f"aisap-{d['id']}"
            dup = self.AISAP_OVERLAP.get(d["id"])
            is_dwg = d["ds"] == "dwg"
            chk = checks.get(d["id"])   # 원본 도면 대조 기록(_drawing_checks.json)
            chk_status = None
            if chk:
                chk_status = ("도면 판독 · 원본 도면 대조 일치(" + checks_by + ")") if chk["result"] == "일치" else ("도면 판독 · " + chk["result"])
            url = d["url"] if d["url"].startswith("http") else None
            self.add_doc(doc_id=did, event_scope="coex", title=f"코엑스 {d['title']} ({d['type']})", source_owner="코엑스",
                         doc_type="도면" if is_dwg else "시설 안내", audience=["참가업체", "주최사", "시공업체"], stage=["준비"],
                         topics=[d.get("cat"), d.get("facility")], halls=[d["facility"]] if d.get("facility") else None,
                         source_file=None if url else d["url"], source_url=url or "미확인(데모 저장소 파일)",
                         source_posted=d.get("year") or "미확인", source_version=f"수집 {d['date']} · AISAP 데이터셋",
                         collected_at=d["date"], validation_status=chk_status or self.AISAP_STATUS.get(d["status"], d["status"]),
                         cleaned_path="data/sources/coex/aisap/knowledge.json", raw_sha256=None, meta_auto=1, origin="aisap_demo",
                         note=" · ".join(x for x in [("팀 정제본 " + dup + " 과 겹쳐 검색 제외") if dup else None,
                                                     ("도면 그림을 AI가 읽어 적은 글(판독 결과). 원본 도면과 대조: " + chk["checked"] + (" · " + chk["remark"] if chk.get("remark") else "")) if chk
                                                     else ("도면 그림을 AI가 읽어 적은 글(판독 결과), 수치는 원본 도면 확인 필요" if is_dwg else None)] if x) or None)
            pieces = []
            for c in by_doc.get(d["id"], []):
                pieces.append({"heading_path": c.get("sec"), "page_from": c.get("page"), "page_to": c.get("page"),
                               "loc": c.get("img") or c.get("file") or None,
                               "content": f"[코엑스 {d['title']} · {c.get('sec') or ''}]\n{self.aisap_lines(c['text'].strip(), d['title'])}",
                               "content_type": "도면 판독" if is_dwg else "본문", "searchable": 0 if dup else 1,
                               "review_status": chk_status or self.AISAP_STATUS.get(c.get("status"), c.get("status"))})
            self.add_chunks(did, pieces, chk_status or self.AISAP_STATUS.get(d["status"], d["status"]))

    # ------------------------------------------------------------ 4c. 소싱인마켓 팀 수집본 v1.3 (교차검증용)
    TEAM_SEARCHABLE = {"sim2026-pdf-ems-manual"}   # 우리 정제본에 없는 EMS 화면 4~15쪽 교정본만 검색 대상. 나머지는 참고(검색 제외)

    def load_team_v13(self):
        """팀원이 같은 매뉴얼을 독립적으로 수집·정제한 세트(23문서 177청크). 같은 쪽이 두 번 검색되지 않도록
        EMS 매뉴얼만 검색에 넣고 나머지는 searchable=0으로 적재해 교차검증·Library 참고용으로 쓴다."""
        base = os.path.join(DATA, "sources", "sourcing", "team_v13")
        f = os.path.join(base, "전체_청크.jsonl")
        if not os.path.exists(f):
            return
        self.src(f)
        rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
        by_doc = defaultdict(list)
        for r in rows:
            by_doc[r["document_id"]].append(r)
        for did, chs in by_doc.items():
            m = chs[0]
            doc_id = f"team-{did}"
            searchable = 1 if did in self.TEAM_SEARCHABLE else 0
            self.add_doc(doc_id=doc_id, event_scope="sourcing2026", title=f"[팀 수집본 v1.3] {m.get('page_title') or did}",
                         source_owner="소싱인마켓 2026 사무국", doc_type={"공지": "공지", "FAQ": "FAQ"}.get(m.get("document_type"), m.get("document_type") or "매뉴얼"),
                         audience=["참가업체"], stage=None, topics=[m.get("category"), m.get("subcategory")], halls=["코엑스 C홀"],
                         source_file="data/sources/sourcing/team_v13/전체_청크.jsonl", source_url=m.get("source_url") or "미확인",
                         source_posted="미확인", source_version=m.get("version") or "v1.3-2026-11-04", collected_at=m.get("collected_at") or "2026-11-02",
                         validation_status=m.get("validation_status") or "미확인", cleaned_path="data/sources/sourcing/team_v13/문서별/",
                         raw_sha256=None, meta_auto=1, origin="team_v13",
                         note=("EMS 화면 4~15쪽 OCR 교정본 — 우리 정제본에 없는 내용이라 검색 대상" if searchable else "우리 정제본과 같은 원문을 팀원이 독립 정제한 것 → 교차검증·참고용, 검색 제외"))
            # 수집자가 덧붙인 해설·기획 메모 절('… (Enriched, 수집자 작성)')은 공식 문서 내용이 아니므로 검색에서 뺀다
            # (2026-11-12: "EMS가 뭐예요?"에 '대시보드의 D-day·진행률 기능은 EMS와 중복됨'이 답 후보로 올라오는 것을 확인)
            own = lambda c: bool(re.search(r"수집자 작성|Enriched", c.get("section") or ""))
            pieces = [{"heading_path": c.get("section"), "page_from": None, "page_to": None, "loc": c.get("chunk_id"),
                       "content": c["content"], "content_type": "수집자 메모" if own(c) else "본문", "searchable": 0 if own(c) else searchable,
                       "review_status": c.get("validation_status") or "미확인"} for c in chs]
            self.add_chunks(doc_id, pieces, m.get("validation_status") or "미확인")


    # 팀 수집본의 출처 간 불일치 C1~C17 → 우리 known_conflicts id (2026-11-10 대조, C14는 우리 본문에 없어 미연결)
    TEAM_CONFLICT_MAP = {"C1": "apply_deadline", "C2": "balance_deadline", "C3": "facility_level", "C4": "facility_deadline",
                         "C5": "teardown_time", "C6": "sign_indep", "C7": "entry_fee", "C8": "deposit_basis", "C9": "booth_height_assembly",
                         "C10": "booth_height_premium", "C11": "pixel_type", "C12": "md_max", "C13": "directory_deadline",
                         "C15": "parking_phone", "C16": "indep_construction_listed", "C17": "apply_deadline"}

    def _team_line_quote(self, doc_id, sv, nv):
        """OCR 원문 속성값(sv)과 같은 숫자·단어를 담은 청크 본문 행을 찾는다. 숫자 토큰(4자 이상 또는 날짜) 전부 + 한글 머리말이 있어야 한다."""
        toks = set(re.findall(r"\d{4}-\d{2}-\d{2}|\d{4,}", sv))
        if isinstance(nv, dict):
            toks |= {str(v) for v in nv.values() if isinstance(v, (int, str)) and re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{4,}", str(v))}
        head = re.sub(r"\s+", "", "".join(re.findall(r"[가-힣]+", sv)[:1]))
        kor = [w for w in re.findall(r"[가-힣]+", squash(sv)) if len(w) >= 2]
        if not toks and sum(map(len, kor)) < 6:
            return None
        for line in self.doc_text.get(doc_id, "").splitlines():
            sq = squash(line).replace(",", "")
            if not toks:
                if all(w in sq for w in kor):
                    return re.sub(r"^\|\s*\d+\s*\|\s*", "", line.strip()).strip("| ")[:120]
                continue
            if all(t in sq for t in toks) and (not head or head[:2] in sq):
                line = re.sub(r"^\|\s*\d+\s*\|\s*", "", line.strip()).strip("| ")
                return line[:120]
        return None

    def load_team_attributes(self):
        """팀 수집본의 정형 속성(문서별/*_정형데이터.json, 200개)을 facts로 적재한다. 원문 인용(source_value)은 verify_quotes가
        같은 팀 청크 본문과 대조한다. 담당자·협력업체 연락처 속성과 sim2026-contacts 문서는 개인정보 원칙에 따라 넣지 않는다."""
        base = os.path.join(DATA, "sources", "sourcing", "team_v13", "문서별")
        if not os.path.isdir(base):
            return
        n_total = n_skip = 0
        for f in sorted(glob.glob(os.path.join(base, "*", "*_정형데이터.json"))):
            d = J(self.src(f))
            did = d.get("document_id")
            doc_id = f"team-{did}"
            if did == "sim2026-contacts" or doc_id not in self.doc_ids:
                n_skip += len(d.get("attributes", []))
                continue
            for i, a in enumerate(d.get("attributes", []), 1):
                n_total += 1
                field = a.get("field") or ""
                if re.search(r"연락처|문의처|담당자|전화|이메일", field):
                    n_skip += 1
                    continue
                nv = a.get("normalized_value")
                unit = a.get("unit") or ""
                sv = str(a.get("source_value") or "")
                if "KRW" in unit or re.search(r"원\b|원\)|원 \|", sv) and re.search(r"\d{1,3}(,\d{3})+", sv):
                    kind = "금액"
                elif re.search(r"\d{4}[.\-] ?\d{1,2}[.\-] ?\d{1,2}|\d{1,2}/\d{1,2}|기한|마감|기간|일정", field + sv):
                    kind = "날짜"
                elif re.search(r"규격|크기|높이|폭|사이즈|넓이|면적|하중|m\b|mm", field + unit):
                    kind = "규격"
                elif re.search(r"필수|대상|조건|서류|주체", field):
                    kind = "조건"
                else:
                    kind = "수치" if isinstance(nv, (int, float)) else "기타"
                tcid = a.get("conflict_id")
                our = self.TEAM_CONFLICT_MAP.get(tcid) if tcid else None
                if tcid == "C17":   # EMS 화면 신청 가능 기간은 신청서별로 다른 주제 → 참가신청·부대시설만 우리 충돌에 붙인다
                    our = "apply_deadline" if "참가신청" in field else ("facility_deadline" if "부대시설" in field else None)
                status = a.get("validation_status") or "미확인"
                if tcid and not our:
                    status += " · 우리 충돌 목록에 미연결"
                fid = f"team:{did}:{i:02d}"
                quote = sv
                if squash(sv)[:60] not in squash(self.doc_text.get(doc_id, "")):
                    # 이미지 OCR 원문(글자 사이 공백·오인식)을 그대로 적은 속성은 교정된 청크 본문의 같은 행을 인용으로 쓴다
                    line = self._team_line_quote(doc_id, sv, nv)
                    if line:
                        quote = line
                        status += " · 인용은 교정본 행"
                self.add("facts", fact_id=fid, event_scope="sourcing2026", topic=field, kind=kind, value_raw=sv,
                         value_norm=json.dumps(nv, ensure_ascii=False) if isinstance(nv, (dict, list)) else (str(nv) if nv is not None else None),
                         unit=a.get("unit"), doc_id=doc_id, ref_key=None, ref_title=f"[팀 수집본 v1.3] {did}",
                         loc=a.get("source_layer"), quote=quote, validation_status=status, origin="team_v13")
                if our:
                    cid = f"sourcing2026:{our}"
                    if any(c["conflict_id"] == cid for c in self.rows["conflicts"]):
                        self.add("conflict_facts", conflict_id=cid, fact_id=fid)
        self.team_attr_stats = (n_total, n_skip)

    # ------------------------------------------------------------ 5. homepage
    def load_homepage(self):
        idx = J(self.src(os.path.join(HP, "_index.json")))
        for p in idx["pages"]:
            if p["file"].startswith(("directory_", "booth_events")):
                continue
            j = J(self.src(os.path.join(HP, p["file"])))
            key = p["file"].replace(".json", "")
            did = f"hp2026-{key}"
            title = HP_TITLES.get(p["file"]) or re.sub(r"\s*-\s*소싱인마켓 2026$", "", j.get("title") or key)
            overlap = key in HP_OVERLAP
            minor = p["menu"] in ("기타", "추가 발견")
            searchable = 0 if (overlap or minor) else 1
            note = ("1차 수집본(sourcing2026-web-*)과 겹쳐 검색 제외" if overlap else ("로그인·약관 등 보조 화면, 검색 제외" if minor else None))
            self.add_doc(doc_id=did, event_scope="sourcing2026", title=f"공식 홈페이지 · {p['menu']} › {title}",
                         source_owner="소싱인마켓 2026 사무국", doc_type="전시회 정보", audience=["참가업체", "참관객"], stage=None,
                         topics=[p["menu"], title], halls=["코엑스 C홀"], source_file=None, source_url=p["url"],
                         source_version="2026회차 · 수집 2026-11-03", collected_at="2026-11-03",
                         validation_status=j.get("status", "수집 완료"), cleaned_path="data/processed/homepage/정제본/sourcing-in-market-2026-homepage.md",
                         raw_sha256=None, meta_auto=1, origin="homepage_page", note=note)
            text = j.get("text") or ""
            for t in j.get("tabs") or []:
                if t.get("text") and t["text"] not in text:
                    text += f"\n\n[탭: {t['name']}]\n{t['text']}"
            pieces = [{"heading_path": f"{p['menu']} > {title}", "loc": p["url"], "content": f"[공식 홈페이지 · {p['menu']} › {title}]\n{text.strip()}",
                       "content_type": "본문", "searchable": searchable}] if text.strip() else []
            self.add_chunks(did, pieces, "원문 대조 완료(화면 글자)")
        for b in idx["boards"]:
            j = J(self.src(os.path.join(HP, b["file"])))
            bname = j["board"]
            did = f"hp2026-board-{b['file'].replace('.json', '').replace('board_', '')}"
            main = bname == "공지사항"
            self.add_doc(doc_id=did, event_scope="sourcing2026", title=f"공식 홈페이지 · 게시판 {bname}", source_owner="소싱인마켓 2026 사무국",
                         doc_type="공지" if main else "게시판", audience=["참가업체"], stage=None, topics=[bname], halls=None,
                         source_file=None, source_url=j["url"], source_version="2026회차 · 수집 2026-11-03", collected_at="2026-11-03",
                         validation_status="수집 완료", cleaned_path="data/processed/homepage/정제본/sourcing-in-market-2026-homepage.md",
                         raw_sha256=None, meta_auto=1, origin="homepage_post",
                         note=f"글 {len(j['posts'])}개. " + ("2026년 글만 기본 검색" if main else "참가 준비 업무와 관련 약함 → 기본 검색 제외"))
            pieces = []
            for x in j["posts"]:
                body = (x.get("body_html_text") or x.get("text") or "").strip()
                if len(body) < 30:
                    continue
                date = (x.get("date") or "")[:10]
                sch = 1 if (main and date.startswith("2026")) else 0
                body = re.sub(r"01[016789]-?\d{3,4}-?\d{4}", "01X-****-****", body)  # 게시글 속 휴대폰 번호 가림(개인정보 원칙)
                pieces.append({"heading_path": f"{bname} > {x.get('title')}", "loc": x["url"],
                               "content": f"[{bname} · {x.get('title')} · {date}]\n{body}", "content_type": "본문", "searchable": sch})
            self.add_chunks(did, pieces, "원문 대조 완료(화면 글자)")
        for yr in ("2025", "2024"):
            f = os.path.join(HP, f"directory_{yr}.json")
            if not os.path.exists(f):
                continue
            for e in J(self.src(f)).get("entries", []):
                self.add("directory", event_scope=f"sourcing{yr}", year=int(yr),
                         company=e.get("company"), company_eng=e.get("company_eng"), product=e.get("product"), product_eng=e.get("product_eng"),
                         industry=e.get("industry_type"), country=e.get("country"), homepage=e.get("homepage"),
                         description=e.get("description_ko"), detail_url=e.get("detail_url"))

    # ------------------------------------------------------------ 6. rules → conditions / items / evidence / facts / conflicts
    def load_rules(self):
        d = os.path.join(DATA, "rules")
        for name in sorted(os.listdir(d)):
            if name == "coex_common.json":   # 코엑스 공통 충돌은 load_coex_conflicts가 처리
                continue
            r = J(self.src(os.path.join(d, name)))
            ev = r["event_id"]
            refs = r.get("refs", {})
            if "source_doc" in r and "manual" not in refs:
                refs["manual"] = {"file": None, "title": r["source_doc"], "owner": "주최사", "doc_id": r["source_doc"]}
            if ev in self.events and r.get("ems"):
                for row in self.rows["events"]:
                    if row["event_id"] == ev:
                        row["ems_url"] = r["ems"].get("url")
            for k, c in (r.get("conditions") or {}).items():
                self.add("conditions", event_id=ev, cond_key=k, label=c["label"],
                         type="number" if c.get("type") == "number" else ("enum" if c.get("values") else "bool"), options=jl(c.get("values")))
            for cf in r.get("known_conflicts", []):
                cid = f"{ev}:{cf['id']}"
                self.add("conflicts", conflict_id=cid, event_scope=ev, topic=cf["topic"], kind=cf["kind"],
                         status=cf.get("status", "사무국 확인 필요"), decided_value=None, decided_by=None, decided_at=None, note=cf.get("note"))
                for i, s in enumerate(cf["sources"], 1):
                    fid = f"{cid}#{i}"
                    self._fact(fid, ev, cf["topic"], cf["kind"], s, refs, "rules")
                    self.add("conflict_facts", conflict_id=cid, fact_id=fid)
            for it in r["items"]:
                expr = it.get("when", "always")
                expr = {"always_optional": "always"}.get(expr, expr)
                cands = it.get("deadline_candidates") or []
                dfid = dcid = None
                known_cf = next((c for c in r.get("known_conflicts", []) if c["id"].startswith(it["id"]) and c.get("kind") == "날짜"), None)
                if known_cf:
                    dcid = f"{ev}:{known_cf['id']}"   # 같은 항목의 날짜 충돌이 정리돼 있으면 그것을 가리킨다
                elif it.get("deadline") and not cands:
                    dfid = f"{ev}:{it['id']}:deadline"
                    s0 = (it.get("sources") or [{}])[0]
                    self._fact(dfid, ev, f"{it['name']} 마감", "날짜",
                               {"value": it["deadline"], "ref": s0.get("ref", "manual"), "loc": s0.get("loc", (it.get("pages") or [None])[0]), "quote": None},
                               refs, "rules", norm=it["deadline"], status="규칙 파일 값(원문 쪽 참조)")
                elif cands:
                    # 후보가 여럿: 같은 주제의 known_conflict가 있으면 그것을, 없으면 새 충돌을 만든다
                    match = next((c for c in r.get("known_conflicts", []) if c["id"].startswith(it["id"]) and c.get("kind") == "날짜"), None)
                    if match and len({c["date"] for c in cands}) > 1:
                        dcid = f"{ev}:{match['id']}"
                    elif len({c["date"] for c in cands}) > 1:
                        dcid = f"{ev}:{it['id']}_deadline"
                        self.add("conflicts", conflict_id=dcid, event_scope=ev, topic=f"{it['name']} 마감", kind="날짜",
                                 status="사무국 확인 필요", decided_value=None, decided_by=None, decided_at=None, note="규칙 파일 deadline_candidates")
                        for i, c in enumerate(cands, 1):
                            fid = f"{dcid}#{i}"
                            self._fact(fid, ev, f"{it['name']} 마감", "날짜", c | {"value": c.get("value") or c["date"]}, refs, "rules", norm=c["date"])
                            self.add("conflict_facts", conflict_id=dcid, fact_id=fid)
                    else:
                        dfid = f"{ev}:{it['id']}:deadline"
                        c = cands[0]
                        self._fact(dfid, ev, f"{it['name']} 마감", "날짜", c | {"value": c.get("value") or c["date"]}, refs, "rules", norm=c["date"])
                # 부스 유형별 마감(시공사가 달라 날짜가 다름): 유형마다 사실값을 만들고 {유형: fact_id}로 가리킨다
                by_booth = {}
                for booth, c in (it.get("deadline_by_booth") or {}).items():
                    bfid = f"{ev}:{it['id']}:deadline:{booth}"
                    self._fact(bfid, ev, f"{it['name']} 마감({booth}부스)", "날짜", c | {"value": c.get("value") or c["date"]}, refs, "rules", norm=c["date"])
                    by_booth[booth] = bfid
                lvl_cf = next((c for c in r.get("known_conflicts", []) if c.get("kind") == "필수 여부"
                               and (it["id"] in c.get("items", []) or (not c.get("items") and c["id"].startswith(it["id"])))), None)
                self.add("requirement_items", item_id=it["id"], event_id=ev, phase=it.get("phase"), name=it["name"], level=it["level"],
                         condition_expr=expr, where_to_submit=it.get("where"), submitter_role=it.get("role", "참가기업"),
                         form_id=None, deadline_fact_id=dfid, deadline_conflict_id=dcid,
                         level_conflict_id=f"{ev}:{lvl_cf['id']}" if lvl_cf else None, note=it.get("note"),
                         deadline_rule=it.get("deadline_rule"), deadline_by_booth=jl(by_booth) if by_booth else None, deadline_note=it.get("deadline_note"))
                srcs = it.get("sources") or [{"ref": "manual", "loc": p, "quote": None} for p in it.get("pages", [])]
                for s in srcs:
                    self._evidence(ev, it["id"], s, refs)
            for x in r.get("facts", []):   # 행사 단일 사실값(사무국 대표 연락처 등) — 충돌이 아닌 값
                self._fact(f"{ev}:{x['id']}", ev, x["topic"], x["kind"], x, refs, "rules", norm=x.get("value_norm"), unit=x.get("unit"))
            pr = r.get("prices") or {}
            for k, v in pr.items():
                if isinstance(v, (int, float)):
                    self._fact(f"{ev}:price:{k}", ev, f"단가 {k}", "금액", {"value": str(v), "ref": None, "quote": None}, refs, "rules",
                               norm=str(int(v)), unit="KRW", status="규칙 파일 값")
                elif isinstance(v, dict) and k == "booth":
                    for bt, pv in v.items():
                        for tier, amt in pv.items():
                            self._fact(f"{ev}:price:booth:{bt}:{tier}", ev, f"부스비 {bt} {tier}", "금액", {"value": str(amt), "ref": "hp_booth", "quote": None},
                                       refs, "rules", norm=str(int(amt)), unit="KRW", status="규칙 파일 값")
                elif isinstance(v, dict) and k == "extra":
                    for nm, amt in v.items():
                        self._fact(f"{ev}:price:extra:{nm}", ev, f"단가 {nm}", "금액", {"value": str(amt), "ref": None, "quote": None}, refs, "rules",
                                   norm=str(int(amt)), unit="KRW", status="규칙 파일 값")

    def _resolve_ref(self, ref, refs):
        if not ref:
            return None, None
        info = refs.get(ref) or {}
        if info.get("doc_id") and info["doc_id"] in self.doc_ids:
            return info["doc_id"], info.get("title")
        f = info.get("file")
        if f:
            did = self.raw_to_doc.get(f) or self.raw_to_doc.get("sourcing/" + f)
            if did:
                return did, info.get("title")
        return None, info.get("title")

    def _fact(self, fid, ev, topic, kind, s, refs, origin, norm=None, unit=None, status=None):
        did, title = self._resolve_ref(s.get("ref"), refs)
        quote = s.get("quote")
        self.add("facts", fact_id=fid, event_scope=ev, topic=topic, kind=kind, value_raw=str(s.get("value") or s.get("date")),
                 value_norm=norm, unit=unit, doc_id=did, ref_key=s.get("ref"), ref_title=title, loc=str(s.get("loc")) if s.get("loc") is not None else None,
                 quote=quote, validation_status=status or ("원문 인용 있음" if quote else "인용 없음"), origin=origin)

    def _evidence(self, ev, item_id, s, refs):
        did, title = self._resolve_ref(s.get("ref"), refs)
        self.add("evidence", event_id=ev, item_id=item_id, doc_id=did, ref_key=s.get("ref"), ref_title=title,
                 loc=str(s.get("loc")) if s.get("loc") is not None else None, quote=s.get("quote") or "(쪽 참조만)", quote_verified=0)

    # ------------------------------------------------------------ 7. structured.json → facts / halls / partners
    def load_structured(self):
        s = J(self.src(os.path.join(DATA, "processed", "structured.json")))
        for i, row in enumerate(s.get("일정", []), 1):
            self.add("facts", fact_id=f"structured:schedule:{i}", event_scope="sourcing2026", topic=row["항목"], kind="날짜",
                     value_raw=row["source_value"], value_norm=row.get("normalized_value"), unit=None, doc_id=row.get("document_id") if row.get("document_id") in self.doc_ids else None,
                     ref_key=None, ref_title=row.get("근거 문서"), loc=str(row.get("위치")) if row.get("위치") else None, quote=row["source_value"],
                     validation_status=row["validation_status"], origin="structured")
        for i, row in enumerate(s.get("비용", []), 1):
            self.add("facts", fact_id=f"structured:price:{i}", event_scope="sourcing2026", topic=f"{row['구분']} {row['항목']}", kind="금액",
                     value_raw=row["source_value"], value_norm=str(row.get("normalized_value")), unit=f"KRW/{row.get('단위')}" if row.get("단위") else "KRW",
                     doc_id=row.get("document_id") if row.get("document_id") in self.doc_ids else None, ref_key=None, ref_title=row.get("근거 문서"),
                     loc=str(row.get("위치")) if row.get("위치") else None, quote=row["source_value"], validation_status=row["validation_status"], origin="structured")
        for h in s.get("전시홀", []):
            self.add("halls", hall=h["facility"], floor=h.get("floor_source"), area_raw=h.get("area_source_value"), area_m2=h.get("area_m2_normalized"),
                     capacity_raw=h.get("capacity_source_value"), booth_capacity=h.get("booth_capacity_normalized"), use=h.get("use_source_value"),
                     doc_id=h.get("document_id") if h.get("document_id") in self.doc_ids else None, source_url=h.get("source_url"), validation_status=h.get("validation_status"))
        # 협력업체(코엑스 전시장 등록업체): 2026-11-16 사용자가 준 엑셀을 옮긴 data/sources/coex_partners_2026.json 이 있으면 그것을 싣는다(707개사).
        # 없으면 예전처럼 정제본(structured.json, 705개사)을 싣는다.
        pj = os.path.join(DATA, "sources", "coex_partners_2026.json")
        if os.path.exists(pj):
            pd = J(self.src(pj))
            doc = "sourcing2026-att-coex-designated-firms-2026" if "sourcing2026-att-coex-designated-firms-2026" in self.doc_ids else None
            for c in pd.get("categories", []):
                for it in c.get("items", []):
                    self.add("partners", category=c["category"], company=it["company"], phone_raw=it.get("phone") or None, phone=it.get("phone") or None,
                             homepage=it.get("homepage") or None, doc_id=doc, source_url=None)
        else:
            for p in s.get("협력업체", []):
                self.add("partners", category=p["분류"], company=p["회사명"], phone_raw=p.get("연락처(source_value)"), phone=p.get("연락처(normalized)"),
                         homepage=p.get("홈페이지"), doc_id=p.get("document_id") if p.get("document_id") in self.doc_ids else None, source_url=p.get("source_url"))

    # ------------------------------------------------------------ 8. 임대료 요율표 → facts
    def load_rental_table(self):
        did = "coex-hall-rental-rates-2026"
        if did not in self.doc_text:
            return
        txt = open(os.path.join(COEX_LIB, "정제본", f"{did}.md"), encoding="utf-8").read()
        sec = None
        n = 0
        for ln in txt.split("\n"):
            if ln.startswith("## "):
                sec = "임대료" if "임대료" in ln else ("관리비 예치금" if "관리비" in ln else None)
                cols = None
                continue
            if sec and ln.startswith("|"):
                cells = [c.strip() for c in ln.strip("|").split("|")]
                if cells[0] == "Hall":
                    cols = cells
                    continue
                if cells[0].startswith("---") or not cols:
                    continue
                hall = cells[0]
                for ci, val in enumerate(cells[1:], 1):
                    if ci >= len(cols):
                        break
                    m = re.match(r"([\d,]+)", val)
                    if not m:
                        continue
                    n += 1
                    col = cols[ci]
                    kind = "수치" if col.startswith("임대면적") else "금액"
                    self.add("facts", fact_id=f"coex:rental:{n}", event_scope="coex", topic=f"2026 {sec} · {hall} · {col}", kind=kind,
                             value_raw=val, value_norm=m.group(1).replace(",", ""), unit="m²" if kind == "수치" else "KRW/홀·일(VAT별도)",
                             doc_id=did, ref_key=None, ref_title="2026년 코엑스 전시장 임대료 및 관리비 요율표", loc=None, quote=ln.strip(),
                             validation_status="원문 표(DOCX)와 일치", origin="rental_table")

    # ------------------------------------------------------------ 9. 급배수 조문 충돌(코엑스 공통)
    def load_coex_conflicts(self):
        f = os.path.join(DATA, "rules", "coex_common.json")
        if not os.path.exists(f):
            return
        r = J(self.src(f))
        for cf in r.get("known_conflicts", []):
            cid = f"coex:{cf['id']}"
            self.add("conflicts", conflict_id=cid, event_scope="coex", topic=cf["topic"], kind=cf["kind"], status="사무국 확인 필요",
                     decided_value=None, decided_by=None, decided_at=None, note=cf.get("note"))
            for i, s in enumerate(cf["sources"], 1):
                fid = f"{cid}#{i}"
                self.add("facts", fact_id=fid, event_scope="coex", topic=cf["topic"], kind=cf["kind"], value_raw=s["value"], value_norm=None, unit=None,
                         doc_id=s.get("doc_id") if s.get("doc_id") in self.doc_ids else None, ref_key=None, ref_title=s.get("title"),
                         loc=s.get("loc"), quote=s.get("quote"), validation_status="원문 인용 있음", origin="rules")
                self.add("conflict_facts", conflict_id=cid, fact_id=fid)
        for x in r.get("facts", []):   # 충돌이 아닌 코엑스 공통 단일 사실값(ExBox 요금·규격 등)
            self.add("facts", fact_id=f"coex:{x['id']}", event_scope="coex", topic=x["topic"], kind=x["kind"], value_raw=x["value"],
                     value_norm=x.get("value_norm"), unit=x.get("unit"), doc_id=x.get("doc_id") if x.get("doc_id") in self.doc_ids else None,
                     ref_key=None, ref_title=next((d["title"] for d in self.rows["documents"] if d["doc_id"] == x.get("doc_id")), None),
                     loc=str(x["loc"]) if x.get("loc") is not None else None, quote=x.get("quote"), validation_status="원문 인용 있음", origin="rules")

    # ------------------------------------------------------------ 10. forms
    def load_forms(self):
        lf = J(self.src(os.path.join(DATA, "sources", "records", "coex_lease_forms.json")))
        for i, rec in enumerate(lf["records"], 1):
            self.add("forms", form_id=f"coex-form-{i:02d}", event_scope="coex", name=rec["양식명"], submitter="주최자·시공업체(목록 기준, 항목별 확인 필요)",
                     submit_to="코엑스 홀매니저실", related_item=None, fields=None, file_name=rec.get("파일"), file_sha256=None,
                     source_url=rec.get("URL"), posted=rec.get("게시일"), note="코엑스 BUSINESS 신청서·신고서 목록")
        man = J(os.path.join(COEX_LIB, "_originals_manifest.json"))
        ff_path = os.path.join(COEX_LIB, "_form_fields.json")
        ff = J(self.src(ff_path))["forms"] if os.path.exists(ff_path) else {}   # scripts/extract_form_fields.py 결과(sha256 → fields)
        n = 0
        for f in man["files"]:
            if f["group"] != "신청서 및 신고서" or not f["path"].lower().endswith((".docx", ".xlsx", ".hwp", ".doc")):
                continue
            n += 1
            base = os.path.basename(f["path"])
            who = "시공업체" if any(k in base for k in ("현장대리인", "자체시공", "작업신고", "기술지원")) else ("참가기업·주최자" if "카페테리아" in base else "주최자")
            fields = (ff.get(f["sha256"]) or {}).get("fields")
            rel = next((v for k, v in (("자체시공", "self_build"), ("작업신고", "self_build"), ("위험물", "hazardous"), ("시간외", "overtime"),
                                        ("기술지원신청", "facility")) if k in base), None)
            self.add("forms", form_id=f"coex-file-{n:02d}", event_scope="coex", name=re.sub(r"^\d+_\s*", "", os.path.splitext(base)[0]), submitter=who,
                     submit_to="코엑스 홀매니저실", related_item=rel, fields=jl(fields) if fields else None, file_name=f["path"], file_sha256=f["sha256"], source_url=None,
                     posted=None, note="팀 공유 zip 서식 파일 · " + ("기재 항목 자동 추출(검토 전)" if fields else "기재 항목 미추출"))
        # 소싱인마켓 신청서 양식 문서 (hwp 2종은 정제본 텍스트의 '라벨:' 줄을 기재 항목으로 뽑는다)
        related = {"sourcing2026-att-hwp-coex-work-report": "self_build", "sourcing2026-att-hwp-self-construction-pledge": "self_build",
                   "sourcing2026-att-ems-manual-2026": "facility", "sourcing2026-manual-03": "facility", "sourcing2026-manual-23": "badge"}
        for row in self.rows["documents"]:
            if row["origin"] == "manifest" and row["doc_type"] == "신청서 양식" and row["event_scope"] == "sourcing2026":
                fields = None
                if row["doc_id"].startswith("sourcing2026-att-hwp"):
                    text = self.doc_text.get(row["doc_id"], "")
                    labs = []
                    for m in re.finditer(r"(?:^|\n|■\s*|\*\*\s*)([가-힣A-Za-z() ]{2,14}?)\s*[:：]", text):
                        lab = m.group(1).strip()
                        if lab and lab not in labs and not lab.startswith("전화"):
                            labs.append(lab)
                    fields = labs or None
                self.add("forms", form_id=f"form-{row['doc_id']}", event_scope="sourcing2026", name=row["title"], submitter="참가기업",
                         submit_to="소싱인마켓 EMS / 사무국", related_item=related.get(row["doc_id"]), fields=jl(fields) if fields else None,
                         file_name=None, file_sha256=None, source_url=row["source_url"], posted=None,
                         note="정제본 문서로 적재됨(documents 참조)" + (" · 기재 항목은 원문 '라벨:' 줄에서 자동 추출(검토 전)" if fields else ""))

        self._dedupe_forms()

    def _dedupe_forms(self):
        """같은 서식이 '코엑스 BUSINESS 웹 목록'과 '팀 공유 파일' 두 경로로 들어온 것을 하나로 묶는다(지우지 않고 duplicate_of로 표시).
        이름에서 공백·기호·숫자와 '양식/코엑스/전문전시장/작업신고' 같은 꾸밈말을 뺀 것이 같으면 같은 서식으로 본다.
        대표 = 기재 항목·파일이 있는 쪽. 웹 목록의 URL·게시일은 대표에 옮겨 적는다."""
        def key(name):
            k = re.sub(r"[^가-힣A-Za-z]", "", name or "")
            return re.sub(r"양식|코엑스|전문전시장|작업신고|서식", "", k)
        groups = defaultdict(list)
        for f in self.rows["forms"]:
            f.setdefault("duplicate_of", None)
            if f["event_scope"] == "coex":
                groups[key(f["name"])].append(f)
        self.form_dups = 0
        for k, fs in groups.items():
            if len(fs) < 2 or not k:
                continue
            fs.sort(key=lambda f: (0 if f.get("fields") else 1, 0 if f.get("file_sha256") else 1, f["form_id"]))
            main = fs[0]
            for d in fs[1:]:
                d["duplicate_of"] = main["form_id"]
                self.form_dups += 1
                if not main.get("source_url") and d.get("source_url"):
                    main["source_url"] = d["source_url"]
                if not main.get("posted") and d.get("posted"):
                    main["posted"] = d["posted"]
            main["note"] = (main.get("note") or "") + f" · 같은 서식 {len(fs) - 1}건을 묶음(웹 목록·공유 파일)"

    # ------------------------------------------------------------ 11. eval
    def load_eval(self):
        files = [("dev", "questions.json"), ("holdout", "holdout.json")]
        for fn in sorted(os.listdir(os.path.join(DATA, "eval"))):
            m = re.match(r"(.+)_(questions|holdout)\.json$", fn)
            if m:
                files.append(("dev" if m.group(2) == "questions" else "holdout", fn))
        for setname, fname in files:
            f = os.path.join(DATA, "eval", fname)
            if not os.path.exists(f):
                continue
            e = J(self.src(f))
            for i, q in enumerate(e["items"], 1):
                qt = q.get("type") or ("근거없음" if q.get("expect") == "abstain" else "정상")
                extra = {k: q[k] for k in ("conflict_id", "note") if q.get(k)}
                self.add("eval_questions", qid=f"{e['event_id']}-{setname}-{i:02d}", event_id=e["event_id"], set_name=setname, qtype=qt,
                         question=q["q"], conditions=jl(extra) if extra else None, expect=q.get("expect", "answer"), gold_refs=jl(q.get("gold")))

    # ------------------------------------------------------------ 12. quote verification + checks
    def verify_quotes(self):
        ok = tot = 0
        for e in self.rows["evidence"]:
            if e["quote"] == "(쪽 참조만)":
                continue
            tot += 1
            t = self.doc_text.get(e["doc_id"]) if e["doc_id"] else None
            if t and squash(e["quote"])[:60] in squash(t):
                e["quote_verified"] = 1; ok += 1
        fk = ft = 0
        for f in self.rows["facts"]:
            if not f["quote"] or not f["doc_id"]:
                continue
            ft += 1
            t = self.doc_text.get(f["doc_id"])
            if t and squash(f["quote"])[:60] in squash(t):
                fk += 1
            else:
                f["validation_status"] += " · 인용 원문 미확인"
        self.quote_stats = (ok, tot, fk, ft)

    def run_checks(self):
        docs = self.rows["documents"]; chunks = self.rows["chunks"]
        by_doc = Counter(c["doc_id"] for c in chunks)
        c = []
        # 1 머리말 필수
        bad = [d["doc_id"] for d in docs if not d["source_url"] or not d["source_version"] or not d["validation_status"]]
        c.append((1, "머리말 필수 필드", "통과" if not bad else "실패", f"빈 값 문서 {len(bad)}개 {bad[:5]}"))
        # 2 청크 길이
        over = [x["chunk_id"] for x in chunks if x["char_count"] > MAX_CHARS + 200]
        empty = [x["chunk_id"] for x in chunks if x["char_count"] == 0]
        c.append((2, f"청크 길이 ≤ {MAX_CHARS}(+200 허용)·빈 청크 0", "통과" if not over and not empty else "경고", f"초과 {len(over)}개, 빈 청크 {len(empty)}개"))
        # 3 청크 없는 문서
        nochunk = [d["doc_id"] for d in docs if by_doc[d["doc_id"]] == 0]
        c.append((3, "청크 없는 문서", "통과" if not nochunk else "경고", f"{len(nochunk)}개 {nochunk[:6]}"))
        # 4 코엑스 md 글자 보존
        detail = []
        worst = 100
        for d in docs:
            if d["origin"] != "coex_md":
                continue
            md = open(os.path.join(ROOT, d["cleaned_path"]), encoding="utf-8").read()
            body = re.sub(r"^---.*?---", "", md, count=1, flags=re.S)
            body = re.sub(r"<!-- p\.\d+ -->", "", body)
            src_n = len(squash(re.sub(r"^#{1,4} .*$", "", body, flags=re.M)))
            got = sum(len(squash(re.sub(r"^\[[^\n]*\]\n", "", x["content"]))) for x in chunks if x["doc_id"] == d["doc_id"])
            ratio = got / src_n * 100 if src_n else 0
            worst = min(worst, ratio)
            detail.append(f"{d['doc_id']} {ratio:.0f}%")
        c.append((4, "코엑스 md → 청크 글자 보존율 ≥ 90%", "통과" if worst >= 90 else "실패", "; ".join(detail)))
        # 5 외래키·참조
        did = {d["doc_id"] for d in docs}
        sup_bad = [d["doc_id"] for d in docs if d["superseded_by"] and d["superseded_by"] not in did]
        ev_ids = {e["event_id"] for e in self.rows["events"]}
        sc_bad = [d["doc_id"] for d in docs if d["event_scope"] not in ev_ids]
        fid = {f["fact_id"] for f in self.rows["facts"]}
        cf_bad = [x for x in self.rows["conflict_facts"] if x["fact_id"] not in fid]
        c.append((5, "참조 무결성(superseded_by·event_scope·conflict_facts)", "통과" if not (sup_bad or sc_bad or cf_bad) else "실패",
                  f"superseded {sup_bad}, scope {sc_bad}, conflict_facts {len(cf_bad)}"))
        # 6 인용 검증
        ok, tot, fk, ft = self.quote_stats
        c.append((6, "근거·사실값 인용이 원문에 있음", "통과" if ok == tot and fk == ft else "경고", f"evidence {ok}/{tot}, facts {fk}/{ft}"))
        # 7 OCR 검색 제외
        ocr_s = [x["chunk_id"] for x in chunks if x["content_type"] == "OCR" and x["searchable"]]
        c.append((7, "OCR 청크 검색 제외", "통과" if not ocr_s else "실패", f"{len(ocr_s)}개"))
        # 12 표 교정(table_fixes): 모두 적용됐고 숫자가 보존됐는지
        tf = getattr(self, "table_fix_log", [])
        bad_tf = [f"{d}: {m}" for d, st, m in tf if st != "적용"]
        self._check12 = (12, "깨진 표 교정이 원문에 그대로 적용됨(숫자 보존)", "통과" if not bad_tf else "실패",
                         (f"{len({d for d, st, _ in tf if st == '적용'})}개 문서 적용 " + "; ".join(f"{d} {m}" for d, st, m in tf if st == "적용")) if not bad_tf else "; ".join(bad_tf))
        # 8 조건식 키 존재
        conds = defaultdict(set)
        for r in self.rows["conditions"]:
            conds[r["event_id"]].add(r["cond_key"])
        bad = []
        for it in self.rows["requirement_items"]:
            for key in re.findall(r"[a-z_]+", it["condition_expr"]):
                if key in ("always", "in", "and", "or", "not"):
                    continue
                if key not in conds[it["event_id"]]:
                    bad.append(f"{it['event_id']}.{it['item_id']}:{key}")
        c.append((8, "조건식 키가 conditions에 있음", "통과" if not bad else "경고", f"없는 키 {len(bad)}개 {bad[:8]}"))
        # 9 중복 청크(검색 대상)
        seen, dup = {}, []
        for x in chunks:
            if not x["searchable"]:
                continue
            k = squash(x["content"])[:300]
            if k in seen:
                dup.append((x["chunk_id"], seen[k])); x["searchable"] = 0
            else:
                seen[k] = x["chunk_id"]
        c.append((9, "검색 대상 중복 청크", "통과" if not dup else "경고", f"{len(dup)}개를 검색 제외 처리 {dup[:3]}"))
        # 13 기본 검색 범위: data/config/search_scope.json 에 적힌 문서는 검색에서 뺀다(문서·청크는 그대로 남아 Library에서 열린다)
        scope_f = os.path.join(DATA, "config", "search_scope.json")
        archived = {}
        if os.path.exists(scope_f):
            scope = J(self.src(scope_f))
            reasons = {a["doc_id"]: a["reason"] for a in scope.get("archive", [])}
            for x in chunks:
                if x["doc_id"] in reasons and x["searchable"]:
                    x["searchable"] = 0
                    archived[x["doc_id"]] = archived.get(x["doc_id"], 0) + 1
            for d in self.rows["documents"]:
                if d["doc_id"] in archived:
                    d["note"] = ((d.get("note") or "") + " · " if d.get("note") else "") + "기본 검색 제외(search_scope.json): " + reasons[d["doc_id"]]
            unknown = sorted(set(reasons) - {d["doc_id"] for d in self.rows["documents"]})
            c.append((13, "기본 검색 범위(search_scope.json)", "통과" if not unknown else "경고",
                      f"{len(archived)}개 문서 {sum(archived.values())}청크를 검색 제외" + (f" · 없는 문서 ID {unknown}" if unknown else "")))
        # 14 Library 문서 요약(data/sources/library_summaries.json): 요약 속 숫자 묶음이 모두 그 문서 본문에 있는지(요약이 값을 지어내지 않았는지)
        sum_f = os.path.join(DATA, "sources", "library_summaries.json")
        if os.path.exists(sum_f):
            sums = J(self.src(sum_f)).get("summaries", {})
            by_doc_text = defaultdict(list)
            for x in chunks:
                by_doc_text[x["doc_id"]].append(x["content"])
            for d in self.rows["documents"]:          # 제목·행사의 숫자('소싱인마켓 2026')도 문서에 있는 글로 본다
                if d["doc_id"] in by_doc_text:
                    by_doc_text[d["doc_id"]].append((d["title"] or "") + " " + (d["event_scope"] or ""))   # 행사 ID(sourcing2026)의 연도
            bad_sum, no_doc = [], []
            for did, txt in sums.items():
                if did not in by_doc_text:
                    no_doc.append(did); continue
                have = set(re.findall(r"\d+", "\n".join(by_doc_text[did])))
                miss = [n for n in re.findall(r"\d+", txt) if n not in have]
                if miss:
                    bad_sum.append(f"{did}: {miss[:4]}")
            c.append((14, "Library 요약의 숫자가 문서 본문에 있음", "통과" if not bad_sum and not no_doc else "실패",
                      f"요약 {len(sums)}개" + (f" · 본문에 없는 숫자 {bad_sum[:5]}" if bad_sum else "") + (f" · 없는 문서 {no_doc[:5]}" if no_doc else "")))
        # 10 개인정보 패턴(담당자 휴대폰·이메일)
        pii = [x["chunk_id"] for x in chunks if re.search(r"01[016789]-?\d{3,4}-?\d{4}", x["content"]) and x["doc_id"].startswith("hp2026-board")]
        person = [x["chunk_id"] for x in chunks if x["searchable"] and _PERSON.search(x["content"]) and (_MOBILE.search(x["content"]) or any(
            m.split("@")[0].lower() not in _GENERIC_MAIL for m in _EMAIL.findall(x["content"])) and "○○○" not in x["content"])]
        firm_mobile = [x["chunk_id"] for x in chunks if x["searchable"] and re.search(r"01[016789]-\d{3,4}-\d{4}", x["content"])]
        c.append((10, "개인정보: 담당자(성명+직책) 줄의 이름·휴대폰·개인 이메일 가림", "통과" if not pii and not person else "경고",
                  f"가린 줄 {PII_LOG['lines']}(이름 {PII_LOG['names']} · 휴대폰 {PII_LOG['mobiles']} · 이메일 {PII_LOG['emails']}), 게시글 휴대폰 {len(pii)}개 청크. "
                  f"사람 이름 없이 회사 전화 칸에 실린 휴대폰 번호 {len(firm_mobile)}개 청크는 그대로 둠(공식 협력업체 명부·매뉴얼 협력업체 표 — 팀 결정 필요)"))
        # 11 홈페이지 1차(sourcing2026-web-*) vs 2차(hp2026-*) 수집본 본문 비교 — 숫자·날짜가 다르면 공지 변경 가능성
        import difflib
        text_of = defaultdict(str)
        for x in chunks:
            text_of[x["doc_id"]] += " " + x["content"]
        num_re = re.compile(r"\d{1,3}(?:,\d{3})+|\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}|\d{1,2}[./]\d{1,2}\s*\([월화수목금토일]\)|\d+(?:\.\d+)?\s*(?:원|%|m|kw|톤)|\b\d{1,3}\s*(?:개사|부스)")
        self.hp_diff = []
        for key in sorted(HP_OVERLAP):
            a_id = "faq-sourcing2026" if key == "sub-12" else f"sourcing2026-web-{key}"
            b_id = f"hp2026-{key}"
            a, b = squash(text_of.get(a_id, "")), squash(text_of.get(b_id, ""))
            if not a or not b:
                self.hp_diff.append({"key": key, "a": a_id, "b": b_id, "ratio": None, "only_a": [], "only_b": [], "note": "한쪽 본문 없음"})
                continue
            ratio = difflib.SequenceMatcher(None, a[:20000], b[:20000]).ratio()
            ra, rb = re.sub(r"\s+", " ", text_of.get(a_id, "")), re.sub(r"\s+", " ", text_of.get(b_id, ""))
            na, nb = {x.replace(" ", "") for x in num_re.findall(ra)}, {x.replace(" ", "") for x in num_re.findall(rb)}
            self.hp_diff.append({"key": key, "a": a_id, "b": b_id, "ratio": round(ratio, 3), "only_a": sorted(na - nb)[:12], "only_b": sorted(nb - na)[:12]})
        flagged = [d for d in self.hp_diff if d["only_a"] or d["only_b"]]
        c.append((11, "홈페이지 1차·2차 수집본 숫자·날짜 일치", "통과" if not flagged else "경고",
                  f"{len(flagged)}/{len(self.hp_diff)}쪽에서 한쪽에만 있는 수치 발견 → build_report '홈페이지 수집본 비교' 참고"))
        c.append(self._check12)
        lf = getattr(self, "layout_fix_log", [])
        bad_lf = [f"{d}: {m}" for d, st, m in lf if st != "적용"]
        c.append((15, "흩어진 줄 정리가 청크에 그대로 적용됨(숫자 보존)", "통과" if not bad_lf else "실패",
                  f"{len(lf)}곳 · {len(getattr(self, 'layout_fixed_docs', ()))}개 문서" if not bad_lf else "; ".join(bad_lf[:8])))
        self.checks = [x for x in self.checks if x[0] != 0] + c
        self.warn0 = [x for x in self.checks if x[0] == 0]

    # ------------------------------------------------------------ write
    def write(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(DB_PATH + ext):
                os.remove(DB_PATH + ext)
        con = sqlite3.connect(DB_PATH)
        con.executescript(open(SCHEMA, encoding="utf-8").read())
        order = ["events", "documents", "chunks", "conditions", "requirement_items", "evidence", "facts", "conflicts", "conflict_facts",
                 "forms", "partners", "halls", "directory", "eval_questions"]
        for t in order:
            rows = self.rows[t]
            if not rows:
                continue
            cols = list(rows[0].keys())
            if t == "documents":   # 자기 참조(superseded_by)는 전부 넣은 뒤 채운다
                con.executemany(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                [[None if c == "superseded_by" else r.get(c) for c in cols] for r in rows])
                con.executemany("UPDATE documents SET superseded_by=? WHERE doc_id=?", [(r["superseded_by"], r["doc_id"]) for r in rows if r.get("superseded_by")])
                continue
            con.executemany(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [[r.get(c) for c in cols] for r in rows])
        con.executemany("INSERT INTO build_sources VALUES (?,?,?)", [(self.built_at, p, s) for p, s in self.sources])
        con.executemany("INSERT INTO build_checks VALUES (?,?,?,?,?)", [(self.built_at, *x) for x in self.checks])
        info = {"schema_version": "1", "max_chunk_chars": str(MAX_CHARS), "built_by": "backend/pipeline/build_db.py"}
        for t in order:
            info[f"rows.{t}"] = str(len(self.rows[t]))
        info["rows.chunks_searchable"] = str(sum(1 for x in self.rows["chunks"] if x["searchable"]))
        tl = getattr(self, "tune_log", None)
        if tl:
            info["search_tune"] = f"표 머리줄 붙임 {len(tl['table_head'])} · 눌린 표 줄 나눔 {len(tl.get('unflatten', []))} · 제목 줄 검색 제외 {len(tl['short_merge'])}"
        con.executemany("INSERT INTO build_info VALUES (?,?,?)", [(self.built_at, k, v) for k, v in info.items()])
        con.commit()
        con.close()

    def report(self):
        # 빌드 시각은 적지 않는다(expo.db build_info에 있음). 이 파일은 git에 올라가 있어서, 시각이 들어가면 빌드할 때마다
        # 내용이 바뀌어 팀원의 git pull이 "local changes would be overwritten"으로 막힌다 → 같은 원본이면 같은 내용이 되게 한다.
        L = ["# expo.db 빌드 리포트", "", "빌드 시각은 `expo.db`의 `build_info` 표(또는 `/api/health`)에서 확인.", ""]
        L.append("| 테이블 | 행 수 |")
        L.append("|---|---|")
        for t in ["events", "documents", "chunks", "conditions", "requirement_items", "evidence", "facts", "conflicts", "conflict_facts",
                  "forms", "partners", "halls", "directory", "eval_questions"]:
            L.append(f"| {t} | {len(self.rows[t])} |")
        ch = self.rows["chunks"]
        L += ["", f"검색 대상 청크: {sum(1 for x in ch if x['searchable'])} / {len(ch)}",
              f"내용 종류: {dict(Counter(x['content_type'] for x in ch))}",
              f"사람 전사 청크: {sum(1 for x in ch if x['human_transcribed'])}",
              f"문서 출처별: {dict(Counter(d['origin'] for d in self.rows['documents']))}",
              f"행사별 문서: {dict(Counter(d['event_scope'] for d in self.rows['documents']))}",
              f"사실값 출처별: {dict(Counter(f['origin'] for f in self.rows['facts']))}"
              + (f" (팀 정형 속성 {self.team_attr_stats[0]}개 중 연락처·담당자 {self.team_attr_stats[1]}개 제외)" if getattr(self, 'team_attr_stats', None) else ""),
              "", "## 점검", "", "| # | 점검 | 결과 | 내용 |", "|---|---|---|---|"]
        for no, name, res, det in self.checks:
            L.append(f"| {no} | {name} | {res} | {det} |")
        for x in self.warn0:
            L.append(f"| - | {x[1]} | {x[2]} | {x[3]} |")
        if getattr(self, "hp_diff", None):
            L += ["", "## 홈페이지 수집본 비교 (1차 2026-10 vs 2차 2026-11-03)", "",
                  "한쪽에만 있는 수치는 공지 변경·표기 차이·수집 범위 차이 중 하나다. 값이 바뀐 것이면 규칙 파일(known_conflicts) 또는 정제본 갱신 대상.", "",
                  "| 페이지 | 1차 문서 | 2차 문서 | 유사도 | 1차에만 있는 수치 | 2차에만 있는 수치 |", "|---|---|---|---|---|---|"]
            for d in self.hp_diff:
                L.append(f"| {d['key']} | {d['a']} | {d['b']} | {d['ratio'] if d['ratio'] is not None else d.get('note')} | "
                         f"{', '.join(d['only_a']) or '-'} | {', '.join(d['only_b']) or '-'} |")
        L += ["", f"원본 파일 {len(self.sources)}개 sha256 기록(build_sources)."]
        return "\n".join(L)

    def run(self):
        self.load_events(); self.load_coex_md(); self.load_manifest(); self.load_raw(); self.load_aisap(); self.load_team_v13(); self.load_homepage()
        self.load_rules(); self.load_team_attributes(); self.load_structured(); self.load_rental_table(); self.load_coex_conflicts(); self.load_forms(); self.load_eval()
        self.apply_layout_fixes()
        self.tune_search_chunks()
        self.verify_quotes(); self.run_checks()
        rep = self.report()
        if not self.check_only:
            self.write()
            with open(os.path.join(DATA, "db", "build_report.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(rep)
        return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    print(Build(check_only=a.check).run())
