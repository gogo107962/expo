"""패키지 설치 없이 바로 돌려보는 개발용 서버 (파이썬 표준 라이브러리만 사용).

실행: python -m backend.devserver   → http://127.0.0.1:8000   (PORT 환경변수로 포트 변경)
FastAPI 서버(backend/app.py)와 같은 경로·같은 로직(core/service.py)·같은 오류 형식을 쓴다.
tests/test_api.py 가 이 서버를 띄워 전 API를 검사한다.
"""
import json
import mimetypes
import os
import posixpath
import re
import sys
import threading
import time
import traceback
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .core.errors import ApiError, BadRequest, NotFound

MAX_BODY = 8 * 1024 * 1024            # JSON 요청 본문 상한(제출 전 점검 파일 5MB를 base64로 실으면 약 6.7MB)
MAX_UPLOAD_BODY = 28 * 1024 * 1024    # 관리자 로우데이터 업로드(파일 20MB + 폼)


class TooLarge(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(413, message, detail)


class TooMany(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(429, message, detail)


# ---- 요청 횟수 제한(공개 배포에서만): 챗봇 질문·제출 전 점검을 한 곳에서 잇달아 보내 LLM 크레딧·CPU를 쓰게 하는 것을 줄인다.
#      IP별 한도 + 전체 한도 두 겹이다. IP는 X-Forwarded-For 맨 앞 값이라 보내는 쪽이 꾸밀 수 있다 — 그래서 꾸며도 못 넘는 전체 한도를 함께 둔다.
#      서버 안에서 직접 묻는 평가(/api/eval/answers)는 HTTP를 거치지 않아 세지 않는다. 로컬(127.0.0.1)에서는 꺼져 있다(RATE_LIMIT=on 이면 켬).
RATE_PATHS = {"/api/integ/run": "integ", "/api/ask": "ask", "/api/precheck": "precheck", "/api/precheck/ai": "precheck_ai", "/api/mail/draft": "mail_ai"}
_rate_lock = threading.Lock()
_rate_hits = {}


def _rate_int(name, default):
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


def rate_enabled():
    v = os.environ.get("RATE_LIMIT", "").lower()
    return v == "on" or (v != "off" and is_hosted())


def rate_check(ip, bucket, now=None, per_ip=None, total=None, window=60.0):
    """window초 안에 같은 IP가 per_ip번, 모두 합쳐 total번을 넘으면 TooMany(429). 넘지 않으면 이번 요청을 센다."""
    now = time.monotonic() if now is None else now
    per_ip = per_ip or _rate_int("RATE_PER_MIN", 20)
    total = total or _rate_int("RATE_TOTAL_PER_MIN", 90)
    with _rate_lock:
        if len(_rate_hits) > 5000:      # 꾸민 IP로 표를 부풀리는 것을 막는다: 지난 것부터 비운다
            for k in [k for k, v in _rate_hits.items() if not v or now - v[-1] > window]:
                del _rate_hits[k]
            if len(_rate_hits) > 5000:
                _rate_hits.clear()
        for key, cap in (((bucket, "*"), total), ((bucket, ip), per_ip)):
            q = _rate_hits.setdefault(key, [])
            while q and now - q[0] > window:
                q.pop(0)
            if len(q) >= cap:
                raise TooMany("요청이 너무 많아요. 1분쯤 뒤에 다시 시도해 주세요.", {"retry_after_sec": int(window - (now - q[0])) + 1})
        _rate_hits[(bucket, "*")].append(now)
        _rate_hits[(bucket, ip)].append(now)
from .core.service import ROOT, Service

FRONT = os.path.join(ROOT, "frontend")
svc = None


def get_service():
    global svc
    if svc is None:
        svc = Service()
    return svc


def _int(v, name):
    try:
        return int(v)
    except (TypeError, ValueError):
        raise BadRequest(f"{name}은(는) 정수여야 합니다.", {name: v})


def _need(data, *keys):
    missing = [k for k in keys if k not in data]
    if missing:
        raise BadRequest("필수 항목이 없습니다.", {"missing": missing})


# (메서드, 경로 정규식) → 핸들러(svc, 경로그룹, 쿼리, 본문)
ROUTES = [
    ("GET", r"/api/health", lambda s, g, q, b: s.health()),
    ("GET", r"/api/events", lambda s, g, q, b: s.events()),
    ("GET", r"/api/event_info", lambda s, g, q, b: s.event_info(q.get("event_id"))),
    ("GET", r"/api/schedule", lambda s, g, q, b: s.schedule(q.get("event_id") or "sourcing2026")),
    ("GET", r"/api/precheck/types", lambda s, g, q, b: s.precheck_types(q.get("event_id") or "sourcing2026")),
    ("GET", r"/api/precheck/stats", lambda s, g, q, b: s.precheck_stats(q.get("event_id") or "sourcing2026")),
    ("POST", r"/api/mail/draft", lambda s, g, q, b: s.mail_draft(b.get("event_id") or "sourcing2026", b.get("kind"), b.get("instruction"), b.get("subject"), b.get("body"), b.get("sender"), b.get("cats"))),
    ("POST", r"/api/precheck/ai", lambda s, g, q, b: s.precheck_ai(b.get("log_id"))),
    ("POST", r"/api/precheck/share", lambda s, g, q, b: s.precheck_share(b.get("log_id"), b.get("company"), b.get("booth"))),
    ("POST", r"/api/precheck", lambda s, g, q, b: s.precheck(b.get("event_id") or "sourcing2026", b.get("type"), b.get("filename") or "", b.get("content_b64"), b.get("text"))),
    ("GET", r"/api/documents/uploads", lambda s, g, q, b: s.uploads()),
    ("DELETE", r"/api/documents/uploads/([^/]+)", lambda s, g, q, b: s.remove_upload(g[0])),
    ("GET", r"/api/documents/([^/]+)", lambda s, g, q, b: s.document(g[0])),
    ("GET", r"/api/documents", lambda s, g, q, b: s.documents(q.get("event_id"), q.get("q"), q.get("category"), q.get("include_hidden") in ("1", "true"))),
    ("GET", r"/api/library", lambda s, g, q, b: s.library_summary(q.get("event_id"))),
    ("GET", r"/api/chunk", lambda s, g, q, b: s.chunk(q.get("chunk_id", ""))),
    ("GET", r"/api/page", lambda s, g, q, b: s.page(q.get("doc_id"), _int(q.get("page"), "page"))),
    ("GET", r"/api/conflicts", lambda s, g, q, b: s.conflicts(q.get("event_id"))),
    ("GET", r"/api/forms", lambda s, g, q, b: s.forms(q.get("event_id"), q.get("item_id"))),
    ("GET", r"/api/stats", lambda s, g, q, b: s.stats()),
    ("GET", r"/api/eval/answers", lambda s, g, q, b: s.answer_eval(run=q.get("run") in ("1", "true"), force=q.get("force") in ("1", "true"))),
    ("GET", r"/api/eval", lambda s, g, q, b: s.eval_summary()),
    ("GET", r"/api/partners", lambda s, g, q, b: s.partners(q.get("q"), q.get("category"))),
    ("GET", r"/api/facts", lambda s, g, q, b: s.facts(q.get("event_id"), q.get("q"), q.get("kind"), q.get("origin"), _int(q.get("limit") or "300", "limit"))),
    ("GET", r"/api/items", lambda s, g, q, b: s.items(q.get("event_id"))),
    ("GET", r"/api/conditions", lambda s, g, q, b: s.conditions(q.get("event_id"))),
    ("GET", r"/api/questions", lambda s, g, q, b: s.questions(q.get("status"))),
    ("GET", r"/api/questions/(\d+)/draft", lambda s, g, q, b: s.draft_answer(int(g[0]))),
    ("GET", r"/api/notices", lambda s, g, q, b: s.notices(q.get("event_id"))),
    ("POST", r"/api/ask", lambda s, g, q, b: (_need(b, "question", "event_id"), s.ask(b["question"], b["event_id"], include_archive=bool(b.get("include_archive")), session=b.get("session"), conditions=b.get("conditions"), today=b.get("today"), prev=b.get("prev"), role=b.get("role")))[1]),
    ("POST", r"/api/ask_log/(\d+)/feedback", lambda s, g, q, b: (_need(b, "feedback"), s.feedback(int(g[0]), b["feedback"], b.get("note")))[1]),
    ("GET", r"/api/ask_log", lambda s, g, q, b: s.ask_log(q.get("event_id"), q.get("limit", 200))),
    ("POST", r"/api/judge", lambda s, g, q, b: (_need(b, "event_id"), s.judge(b["event_id"], b.get("conditions"), b.get("plan_text"), b.get("today")))[1]),
    ("GET", r"/api/profile", lambda s, g, q, b: s.profile(q.get("session", ""), q.get("event_id"))),
    ("PUT", r"/api/profile", lambda s, g, q, b: (_need(b, "session", "event_id"), s.set_profile(b["session"], b["event_id"], b.get("conditions") or {}))[1]),
    ("GET", r"/api/todo", lambda s, g, q, b: s.todos(q.get("session", ""), q.get("event_id"))),
    ("PUT", r"/api/todo", lambda s, g, q, b: (_need(b, "session", "event_id", "item_id", "done"), s.set_todo(b["session"], b["event_id"], b["item_id"], b["done"], b.get("note")))[1]),
    ("GET", r"/api/workflow", lambda s, g, q, b: s.workflow(q.get("space"))),
    ("PUT", r"/api/workflow", lambda s, g, q, b: (_need(b, "data"), s.set_workflow(b.get("space"), b["data"], b.get("role")))[1]),
    ("GET", r"/api/my_tasks", lambda s, g, q, b: s.my_tasks(q.get("session", ""), q.get("event_id"))),
    ("POST", r"/api/my_tasks", lambda s, g, q, b: (_need(b, "session", "event_id", "date", "title"), s.add_my_task(b["session"], b["event_id"], b["date"], b["title"]))[1]),
    ("DELETE", r"/api/my_tasks/(\d+)", lambda s, g, q, b: s.delete_my_task(q.get("session", ""), q.get("event_id"), int(g[0]))),
    ("POST", r"/api/checklist", lambda s, g, q, b: (_need(b, "event_id"), s.checklist(b["event_id"], b.get("profile", {}), b.get("today")))[1]),
    ("POST", r"/api/notices", lambda s, g, q, b: (_need(b, "event_id", "title", "body"), s.add_notice(b["event_id"], b["title"], b["body"], b.get("author", "사무국")))[1]),
    ("POST", r"/api/questions/(\d+)/approve", lambda s, g, q, b: (_need(b, "answer"), s.approve(int(g[0]), b["answer"], b.get("answered_by", "사무국")))[1]),
]


# ---- 관리자 보호: 환경변수 ADMIN_PASSWORD 가 있으면(공개 배포) 관리자 화면·관리 API는 HTTP Basic 인증을 요구한다.
#      로컬에서 변수 없이 띄우면 전처럼 열려 있다. 아이디는 아무거나, 비밀번호만 본다.
_ADMIN_API = [
    ("POST", r"/api/documents/upload"), ("GET", r"/api/documents/uploads"), ("DELETE", r"/api/documents/uploads/[^/]+"),
    ("POST", r"/api/notices"), ("GET", r"/api/questions"), ("GET", r"/api/questions/\d+/draft"),
    ("POST", r"/api/questions/\d+/approve"), ("GET", r"/api/ask_log"),
]


def is_admin_path(method, path, query=None):
    if path == "/admin" or path.startswith("/admin/"):
        return True
    # 배포본 답 평가를 '돌리는' 것은 LLM을 84회 안팎 쓴다 → 관리자만. 결과를 읽는 것(run 없이)은 열어 둔다.
    if method == "GET" and path == "/api/eval/answers" and (query or {}).get("run") in ("1", "true"):
        return True
    return any(m == method and re.fullmatch(pat, path) for m, pat in _ADMIN_API)


def is_hosted():
    """공개 배포 환경인가(Render 또는 HOST 를 바깥으로 연 경우)."""
    return bool(os.environ.get("RENDER")) or os.environ.get("HOST", "127.0.0.1") not in ("127.0.0.1", "localhost")


def admin_disabled():
    """공개 배포인데 ADMIN_PASSWORD 가 없으면 관리자 기능을 아예 끈다(열어 두지 않는다)."""
    return is_hosted() and not os.environ.get("ADMIN_PASSWORD")


def admin_ok(auth_header):
    """로컬에서 ADMIN_PASSWORD 없이 띄우면 통과. 비밀번호가 있으면 Authorization: Basic 의 비밀번호가 같아야 한다."""
    pw = os.environ.get("ADMIN_PASSWORD")
    if not pw:
        return not is_hosted()
    if not auth_header or not auth_header.lower().startswith("basic "):
        return False
    try:
        import base64
        import hmac
        given = base64.b64decode(auth_header[6:].strip()).decode("utf-8", "replace").split(":", 1)[-1]
        return hmac.compare_digest(given.encode(), pw.encode())
    except Exception:
        return False


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def end_headers(self):      # 모든 응답에 붙이는 보안 헤더
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")      # 첫 화면이 같은 사이트의 /lite/ 를 프레임으로 끼워 쓰므로 SAMEORIGIN
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("Content-Length 가 숫자가 아닙니다.")
        if n < 0 or n > (MAX_UPLOAD_BODY if self.path.split("?")[0] == "/api/documents/upload" else MAX_BODY):
            raise TooLarge("요청이 너무 큽니다.", {"bytes": n})      # 본문을 읽기 전에 거절한다(메모리 512MB 서버)
        return self.rfile.read(n) if n else b""

    def _dispatch(self, method):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = unquote(u.path)
        if not p.startswith("/api/"):      # '/desk/../admin/' · '/./admin/' 처럼 꼬아 쓴 경로를 먼저 펴서 관리자 경로 검사를 피하지 못하게 한다
            p = posixpath.normpath(p) + ("/" if p.endswith("/") and p != "/" else "")
            p = "/" + p.lstrip("/")
        if is_admin_path(method, p, q) and not admin_ok(self.headers.get("Authorization")):
            off = admin_disabled()
            body = json.dumps({"error": "이 배포본에서는 관리자 기능이 꺼져 있습니다. 켜려면 환경변수 ADMIN_PASSWORD 를 설정하세요." if off else "관리자 비밀번호가 필요합니다.", "detail": None}, ensure_ascii=False).encode("utf-8")
            self.send_response(403 if off else 401)
            if not off:
                self.send_header("WWW-Authenticate", 'Basic realm="EXPO FLOW AI admin", charset="UTF-8"')
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        try:
            if method == "POST" and p in RATE_PATHS and rate_enabled():
                xff = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                rate_check((xff or self.client_address[0])[:64], RATE_PATHS[p])
            if method == "PUT" and p == "/api/workflow" and rate_enabled():      # 2026-11-23 공유 업무 상태 쓰기: 화면이 동작마다 올리므로 한도를 넉넉히(IP 분당 60 · 전체 180)
                xff = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                rate_check((xff or self.client_address[0])[:64], "workflow", per_ip=60, total=180)
            if method == "POST" and p == "/api/documents/upload":
                return self._upload()
            if p.startswith("/api/integ/"):      # 2026-11-19 외부 연동(시연용 테스트 모드): 쿠키·이동(302)이 필요해 따로 처리
                return self._integ(method, p, q)
            fm = re.fullmatch(r"/api/documents/([^/]+)/file", p)
            if method == "GET" and fm:
                return self._file(get_service().original(fm.group(1)))
            if method == "GET" and p == "/api/eval/answers.csv":      # 마지막 평가의 문항별 답 전문(사람 판정용). 읽기는 공개 — 평가 질문에 대한 챗봇 답뿐이다.
                from .eval import answers as _ans
                got = _ans.answers_csv()
                if not got:
                    raise NotFound("아직 돌린 평가가 없습니다. 서버가 다시 시작되면 결과가 지워집니다 — 관리자가 /api/eval/answers?run=1 로 먼저 돌려야 합니다.")
                data, fin = got
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", 'attachment; filename="eval_answers.csv"')
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            body = {}
            if method in ("POST", "PUT"):
                try:
                    body = json.loads(self._body() or b"{}")
                except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):      # 지나치게 깊이 겹친 JSON도 여기서 400
                    raise BadRequest("본문이 JSON이 아닙니다.")
                if not isinstance(body, dict):
                    raise BadRequest("본문은 JSON 객체여야 합니다.")
            for m, pat, fn in ROUTES:
                if m != method:
                    continue
                mm = re.fullmatch(pat, p)
                if mm:
                    return self._json(fn(get_service(), mm.groups(), q, body))
            if p.startswith("/api/"):
                raise NotFound("없는 API 경로입니다.", {"path": p})
            if method == "GET":
                return self._static(p)
            raise NotFound("없는 API 경로입니다.", {"path": p})
        except ApiError as e:
            if e.status in (413, 429):
                self.close_connection = True      # 본문을 읽지 않고 거절했으므로 연결을 닫는다
            return self._json(e.body(), e.status)
        except Exception as e:  # 서버 오류: 형식만 맞춰 돌려주고 로그에 남긴다
            traceback.print_exc()
            return self._json({"error": "서버 오류가 발생했습니다. 로그를 확인하세요.", "detail": type(e).__name__}, 500)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _integ(self, method, p, q):
        from http.cookies import SimpleCookie
        from .core import integ
        ck = SimpleCookie()
        try:
            ck.load(self.headers.get("Cookie") or "")
        except Exception:
            pass
        sid, s, fresh = integ.session(ck[integ.COOKIE].value if integ.COOKIE in ck else None,
                                      ck[integ.KEEP_COOKIE].value if integ.KEEP_COOKIE in ck else None)
        secure = (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" or is_hosted()      # 배포(https)에서는 Secure 쿠키
        cookie = integ.cookie_header(sid, secure) if fresh else None

        def cookies():
            if cookie:
                self.send_header("Set-Cookie", cookie)
            kv = integ.take_keep(s)          # 2026-11-23 연결 유지 쿠키(새로 쓰기·연장·지우기)
            if kv is not None:
                self.send_header("Set-Cookie", integ.keep_header(kv, secure))

        def go(location):
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Cache-Control", "no-store")
            cookies()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def js(obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            cookies()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        try:
            if method == "GET" and p == "/api/integ/status":
                return js(integ.status(s))
            if method == "GET" and p == "/api/integ/google/start":
                return go(integ.google_start(sid, q.get("apps")))
            if method == "GET" and p == "/api/integ/google/callback":
                return go("/desk/" + integ.google_callback(sid, s, q.get("code"), q.get("state"), q.get("error")))
            if method == "POST" and p == "/api/integ/google/disconnect":
                return js(integ.google_disconnect(s))
            if method == "GET" and p == "/api/integ/notion/start":
                return go(integ.notion_start(sid))
            if method == "GET" and p == "/api/integ/notion/callback":
                return go("/desk/" + integ.notion_callback(sid, s, q.get("code"), q.get("state"), q.get("error")))
            if method == "POST" and p == "/api/integ/notion/disconnect":
                return js(integ.notion_disconnect(s))
            if method == "POST" and p == "/api/integ/run":
                try:
                    body = json.loads(self._body() or b"{}")
                except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
                    raise BadRequest("본문이 JSON이 아닙니다.")
                if not isinstance(body, dict):
                    raise BadRequest("본문은 JSON 객체여야 합니다.")
                return js(integ.run(s, body.get("act"), body))
            raise NotFound("없는 API 경로입니다.", {"path": p})
        except ApiError as e:
            return js(e.body(), e.status)

    def _upload(self):
        ctype = self.headers.get("Content-Type", "")
        raw = b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + self._body()
        msg = BytesParser(policy=default).parsebytes(raw)
        fields, file_name, file_data = {}, None, None
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if part.get_filename():
                file_name, file_data = part.get_filename(), part.get_payload(decode=True)
            else:
                fields[name] = (part.get_payload(decode=True) or b"").decode("utf-8", "replace").strip()
        if not file_data:
            raise BadRequest("파일이 없습니다.")
        return self._json(get_service().upload_pdf(file_name, file_data, fields.get("title", file_name),
                                                   fields.get("event_id", ""), fields.get("event", ""),
                                                   fields.get("doc_type", "참가업체 매뉴얼"), fields.get("source_url") or None))

    def _file(self, o):
        """원문 파일을 그대로 보낸다(PDF·이미지는 브라우저 안에서 열림 → #page=N 으로 쪽 이동). 큰 파일도 메모리에 올리지 않고 흘려보낸다."""
        import shutil
        from urllib.parse import quote
        size = os.path.getsize(o["path"])
        self.send_response(200)
        self.send_header("Content-Type", o["mime"])
        self.send_header("Content-Length", str(size))
        self.send_header("Content-Disposition", ("inline" if o["inline"] else "attachment") + "; filename*=UTF-8''" + quote(o["name"]))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Robots-Tag", "noindex, nofollow")   # 검색엔진에 원문이 잡히지 않게
        self.end_headers()
        try:
            with open(o["path"], "rb") as f:
                shutil.copyfileobj(f, self.wfile, 256 * 1024)
        except (BrokenPipeError, ConnectionResetError):
            pass   # 보는 사람이 창을 닫은 경우

    def _static(self, p):
        if p == "/robots.txt":   # 팀 데모라 검색엔진 수집을 막는다
            body = b"User-agent: *\nDisallow: /\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p in ("", "/", "/index.html"):   # 첫 화면은 EXPO DESK 연결판. 초기 프로토타입(v0.x)은 /legacy/ 로 옮겼다.
            self.send_response(302)
            self.send_header("Location", "/desk/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if p in ("/desk", "/lite", "/admin", "/legacy"):   # 끝에 / 가 없으면 상대 경로(app.js 등)가 깨진다
            self.send_response(302)
            self.send_header("Location", p + "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        path = os.path.normpath(os.path.join(FRONT, p.lstrip("/")))
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")   # /desk/ → frontend/desk/index.html (전체 데모 v3), /lite/ → 서버 연결판
        if not path.startswith(FRONT) or not os.path.isfile(path):
            return self._json({"error": "not found"}, 404)
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(path)[0] or "application/octet-stream") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")   # 코드를 새로 받았는데 브라우저가 옛 app.js를 보여주는 일을 막는다
        self.end_headers()
        self.wfile.write(body)


def serve(port, host="127.0.0.1"):
    return ThreadingHTTPServer((host, port), Handler)


def load_dotenv():
    """expo-flow-ai/.env (KEY=VALUE, 저장소에 올리지 않는 파일)를 읽어 환경변수로 넣는다 — 내 PC에서 LLM 키를 쓸 때. 이미 있는 변수는 덮지 않는다."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main():
    load_dotenv()
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST") or ("0.0.0.0" if os.environ.get("RENDER") else "127.0.0.1")   # Render 에서는 자동으로 바깥에 연다
    hosted = is_hosted()
    st = get_service().health()
    kd = st.get("knowledge_db", {})
    base = os.environ.get("RENDER_EXTERNAL_URL") or f"http://127.0.0.1:{port}"
    print(f"EXPO FLOW AI devserver v{st.get('version')}  ·  지식 DB 문서 {kd.get('documents')} · 청크 {kd.get('chunks')}  ·  LLM: {get_service().stats()['llm']}", flush=True)
    print(f"  참가사 화면(EXPO DESK v3) {base}/desk/   ← 첫 화면(/ 로 열어도 여기로 이동)")
    print(f"  서버 연결판(Lite v2)    {base}/lite/")
    print(f"  관리자                  {base}/admin/" + ("   (ADMIN_PASSWORD 필요)" if os.environ.get("ADMIN_PASSWORD") else ("   (꺼짐 — 켜려면 환경변수 ADMIN_PASSWORD 설정)" if hosted else "")))
    print(f"  초기 프로토타입(v0.x)   {base}/legacy/")
    n_orig = len(get_service().originals())
    print(f"  원문 파일(PDF 등) 연결 {n_orig}건" + ("" if n_orig >= 20 or hosted else "  ← Library '원문 열기'를 쓰려면: python scripts\\link_originals.py  (Downloads의 OneDrive zip을 풀지 않고 찾아 연결)"))
    print("  끄기: Ctrl + C", flush=True)
    if not hosted and os.environ.get("NO_BROWSER") != "1":
        try:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{port}/desk/")
        except Exception:
            pass
    serve(port, host).serve_forever()


if __name__ == "__main__":
    main()
