"""외부 연동 2단계(시연용 테스트 모드) — 구글(캘린더·Gmail·드라이브) OAuth 로그인 + 노션 내부 통합.

2026-11-19 시연자 요청: 화면에서 '구글로 연결' → 로그인 → 서버가 직접 일정·초안·폴더·노션 페이지를 만든다.
- 상업 서비스가 아니라 프로젝트 시연용. 구글 OAuth 앱은 '테스트' 상태로 두고, 동의 화면에 등록한 테스트 사용자만 로그인된다.
- 키는 모두 서버 환경 변수(Render)에만 둔다. 화면·응답·로그에 토큰을 내보내지 않는다.
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET   구글 클라우드 콘솔 'OAuth 클라이언트 ID(웹 애플리케이션)'
    INTEG_BASE_URL                           돌아올 주소의 앞부분. 예) https://expo-flow-ai.onrender.com
    NOTION_TOKEN                             노션 '내부 통합' 시크릿 (ntn_…)
    NOTION_PARENT_PAGE_ID                    새 페이지를 만들 노션 상위 페이지(그 페이지를 통합에 '연결'해 둬야 함)
- 로그인 정보(토큰)는 서버 메모리에만, 브라우저 쿠키(무작위 세션 ID)로 구분한다. 서버가 다시 시작되면 다시 연결해야 한다(무료 서버 특성).
- 권한은 최소로: calendar.events(일정 넣기) · gmail.compose(초안만, 보내지 않음) · drive.file(이 앱이 만든 파일만).
- 만드는 것에는 모두 [EXPO DESK] 표시를 붙이고, 한 번에 만들 수 있는 개수를 제한한다.
"""
import base64
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.mime.text import MIMEText

from .errors import ApiError, BadRequest

COOKIE = "ed_integ"
SCOPES = {
    "gcal": "https://www.googleapis.com/auth/calendar.events",
    "gmail": "https://www.googleapis.com/auth/gmail.compose",
    "gdrive": "https://www.googleapis.com/auth/drive.file",
}
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
NOTION_VER = "2022-06-28"
TAG = "[EXPO DESK]"
MAX_EVENTS, MAX_TODOS, MAX_TEXT = 10, 30, 2000
SESSION_TTL, STATE_TTL = 12 * 3600, 600

_lock = threading.Lock()
_sessions = {}      # sid -> {"google": {...토큰...}, "t": 마지막 사용 시각}
_states = {}        # state -> (sid, 만든 시각)


class NotConnected(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(409, message, detail)


class Upstream(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(502, message, detail)


def _env(k):
    return (os.environ.get(k) or "").strip().strip("\"'").strip()


def google_ready():
    return bool(_env("GOOGLE_CLIENT_ID") and _env("GOOGLE_CLIENT_SECRET") and _env("INTEG_BASE_URL"))


def notion_ready():
    return bool(_env("NOTION_TOKEN") and _env("NOTION_PARENT_PAGE_ID"))


def redirect_uri():
    return _env("INTEG_BASE_URL").rstrip("/") + "/api/integ/google/callback"


# ---------- 외부 HTTP (테스트에서 바꿔 끼운다) ----------
def _http(method, url, headers=None, body=None, form=False):
    """(상태 코드, JSON 또는 {}) 를 돌려준다. 네트워크 오류는 Upstream."""
    data = None
    h = dict(headers or {})
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Upstream("외부 서비스에 연결하지 못했습니다.", {"reason": type(e).__name__})


HTTP = {"fn": _http}


def _call(method, url, headers=None, body=None, form=False):
    return HTTP["fn"](method, url, headers, body, form)


# ---------- 세션 ----------
def _gc(now):
    for k in [k for k, v in _sessions.items() if now - v.get("t", 0) > SESSION_TTL]:
        _sessions.pop(k, None)
    for k in [k for k, v in _states.items() if now - v[1] > STATE_TTL]:
        _states.pop(k, None)


def session(sid):
    """쿠키의 세션 ID로 세션을 찾는다. 없거나 모르는 값이면 새로 만든다. (세션 ID, 세션, 새로 만들었는지)"""
    now = time.time()
    with _lock:
        _gc(now)
        if sid and sid in _sessions:
            s = _sessions[sid]
            s["t"] = now
            return sid, s, False
        sid = secrets.token_urlsafe(24)
        s = _sessions[sid] = {"t": now}
        return sid, s, True


def cookie_header(sid, secure=True):
    return "%s=%s; Path=/api/integ; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (COOKIE, sid, SESSION_TTL, "; Secure" if secure else "")


def status(s):
    g = s.get("google") or {}
    return {
        "google": {"configured": google_ready(), "connected": bool(g.get("access_token")), "apps": sorted(g.get("apps", []))},
        "notion": {"configured": notion_ready(), "connected": notion_ready()},
        "mode": "test",
    }


# ---------- 구글 OAuth ----------
def google_start(sid, apps):
    if not google_ready():
        raise BadRequest("구글 연동 키가 서버에 없습니다. GOOGLE_CLIENT_ID·GOOGLE_CLIENT_SECRET·INTEG_BASE_URL 을 환경 변수에 넣어 주세요.")
    apps = [a for a in (apps or "gcal,gmail,gdrive").split(",") if a in SCOPES] or list(SCOPES)
    state = secrets.token_urlsafe(24)
    with _lock:
        _states[state] = (sid, time.time(), apps)
    q = {
        "client_id": _env("GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": " ".join(SCOPES[a] for a in apps), "state": state, "access_type": "offline",
        "prompt": "consent", "include_granted_scopes": "true",
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def google_callback(sid, s, code, state, error=None):
    """로그인 후 돌아온 code를 토큰으로 바꾼다. 돌려줄 화면 주소(해시)를 돌려준다."""
    if error:
        return "?integ=denied#apps"
    with _lock:
        st = _states.pop(state or "", None)
    if not st or st[0] != sid or time.time() - st[1] > STATE_TTL:
        return "?integ=expired#apps"      # 다른 브라우저에서 시작했거나 오래된 요청(CSRF 방지)
    if not code:
        return "?integ=error#apps"
    sc, tok = _call("POST", TOKEN_URL, body={
        "code": code, "client_id": _env("GOOGLE_CLIENT_ID"), "client_secret": _env("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": redirect_uri(), "grant_type": "authorization_code"}, form=True)
    if sc != 200 or not tok.get("access_token"):
        return "?integ=error#apps"
    granted = set((tok.get("scope") or "").split())
    s["google"] = {
        "access_token": tok["access_token"], "refresh_token": tok.get("refresh_token"),
        "exp": time.time() + int(tok.get("expires_in") or 3600) - 60,
        "apps": [a for a, u in SCOPES.items() if u in granted] or st[2],
    }
    return "?integ=google#apps"


def google_disconnect(s):
    g = s.pop("google", None)
    if g and g.get("access_token"):
        try:
            _call("POST", REVOKE_URL, body={"token": g.get("refresh_token") or g["access_token"]}, form=True)
        except ApiError:
            pass
    return {"ok": True}


def _gtoken(s, app):
    g = s.get("google") or {}
    if not g.get("access_token"):
        raise NotConnected("구글에 연결되어 있지 않습니다. 연동 센터에서 '구글로 연결'을 눌러 주세요.")
    if app not in g.get("apps", []):
        raise NotConnected("이 작업에 필요한 권한을 허용하지 않았습니다. 다시 연결하면서 허용해 주세요.", {"app": app})
    if time.time() > g.get("exp", 0):
        if not g.get("refresh_token"):
            s.pop("google", None)
            raise NotConnected("구글 연결 시간이 지났습니다. 다시 연결해 주세요.")
        sc, tok = _call("POST", TOKEN_URL, body={
            "refresh_token": g["refresh_token"], "client_id": _env("GOOGLE_CLIENT_ID"),
            "client_secret": _env("GOOGLE_CLIENT_SECRET"), "grant_type": "refresh_token"}, form=True)
        if sc != 200 or not tok.get("access_token"):
            s.pop("google", None)
            raise NotConnected("구글 연결 시간이 지났습니다. 다시 연결해 주세요.")
        g["access_token"] = tok["access_token"]
        g["exp"] = time.time() + int(tok.get("expires_in") or 3600) - 60
    return g["access_token"]


# ---------- 실행 ----------
def _t(x, n=200):
    return str(x or "").replace("\r", " ").strip()[:n]


def _day(d):
    d = _t(d, 10)
    if len(d) != 10 or d[4] != "-" or d[7] != "-" or not (d[:4] + d[5:7] + d[8:]).isdigit():
        raise BadRequest("날짜 형식이 YYYY-MM-DD 가 아닙니다.", {"date": d})
    return d


def _next(d):
    import datetime
    return (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()


class _Log:
    def __init__(self):
        self.steps = []

    def __call__(self, tool, inp, fn):
        t0 = time.time()
        sc, res = fn()
        ms = int((time.time() - t0) * 1000)
        ok = 200 <= sc < 300
        self.steps.append({"tool": tool, "in": inp, "ms": ms, "ok": ok, "status": sc})
        if not ok:
            msg = (res.get("error") or {}).get("message") if isinstance(res.get("error"), dict) else res.get("message")
            raise Upstream("외부 서비스가 요청을 거절했습니다.", {"tool": tool, "status": sc, "message": _t(msg, 200)})
        return res


def run(s, act, body):
    act = _t(act, 40)
    log = _Log()
    if act == "gcal:sync":
        tok = _gtoken(s, "gcal")
        evs = (body.get("events") or [])[:MAX_EVENTS]
        if not evs:
            raise BadRequest("넣을 일정이 없습니다.")
        out = []
        for e in evs:
            d = _day(e.get("date"))
            title = "%s %s" % (TAG, _t(e.get("title"), 120))
            res = log("calendar.events.insert", {"summary": title, "date": d}, lambda: _call(
                "POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events?sendUpdates=none",
                {"Authorization": "Bearer " + tok},
                {"summary": title, "description": _t(e.get("note"), MAX_TEXT) or "EXPO DESK 세부 일정표에서 보냄",
                 "start": {"date": d}, "end": {"date": _next(d)}, "transparency": "transparent",
                 "reminders": {"useDefault": False}}))
            log.steps[-1]["out"] = "status: %s · id %s…" % (res.get("status", "confirmed"), _t(res.get("id"), 8))
            out.append({"t": d + " " + _t(e.get("title"), 40), "u": res.get("htmlLink")})
        return {"ok": True, "act": act, "steps": log.steps, "result": "구글 캘린더에 일정 %d개를 넣었어요" % len(out), "links": out[:3]}
    if act == "gmail:send":
        tok = _gtoken(s, "gmail")
        subj = "%s %s" % (TAG, _t(body.get("subject"), 150))
        msg = MIMEText(_t(body.get("body"), MAX_TEXT), "plain", "utf-8")
        msg["Subject"] = subj
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        res = log("gmail.drafts.create", {"subject": subj, "to": "(비워 둠)"}, lambda: _call(
            "POST", "https://gmail.googleapis.com/gmail/v1/users/me/drafts", {"Authorization": "Bearer " + tok}, {"message": {"raw": raw}}))
        log.steps[-1]["out"] = "임시보관함 초안 1통 · 보내지 않음 · id %s…" % _t(res.get("id"), 8)
        return {"ok": True, "act": act, "steps": log.steps, "result": "Gmail 임시보관함에 초안을 만들었어요 (보내지 않음)",
                "links": [{"t": "Gmail 임시보관함 열기", "u": "https://mail.google.com/mail/#drafts"}]}
    if act == "gdrive:docs":
        tok = _gtoken(s, "gdrive")
        name = "%s %s" % (TAG, _t(body.get("name") or "제출 서류 보관함", 100))
        res = log("drive.files.create", {"name": name, "mimeType": "folder"}, lambda: _call(
            "POST", "https://www.googleapis.com/drive/v3/files?fields=id,webViewLink", {"Authorization": "Bearer " + tok},
            {"name": name, "mimeType": "application/vnd.google-apps.folder"}))
        log.steps[-1]["out"] = "폴더 1개 생성 · id %s…" % _t(res.get("id"), 8)
        return {"ok": True, "act": act, "steps": log.steps, "result": "드라이브에 폴더를 만들었어요",
                "links": [{"t": "드라이브 폴더 열기", "u": res.get("webViewLink") or "https://drive.google.com/drive/my-drive"}]}
    if act == "notion:tasks":
        if not notion_ready():
            raise NotConnected("노션 연동 키가 서버에 없습니다. NOTION_TOKEN·NOTION_PARENT_PAGE_ID 를 환경 변수에 넣어 주세요.")
        todos = (body.get("todos") or [])[:MAX_TODOS]
        title = "%s %s" % (TAG, _t(body.get("title") or "우리 회사 할 일 체크리스트", 100))
        blocks = [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": "EXPO DESK 세부 일정표에서 보낸 체크리스트예요."}}]}}]
        blocks += [{"object": "block", "type": "to_do", "to_do": {"checked": bool(x.get("done")), "rich_text": [{"type": "text", "text": {"content": _t(x.get("text"), 200)}}]}} for x in todos]
        for line in (body.get("notes") or [])[:10]:
            blocks.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": _t(line, 200)}}]}})
        res = log("notion.pages.create", {"title": title, "todos": len(todos)}, lambda: _call(
            "POST", "https://api.notion.com/v1/pages",
            {"Authorization": "Bearer " + _env("NOTION_TOKEN"), "Notion-Version": NOTION_VER},
            {"parent": {"page_id": _env("NOTION_PARENT_PAGE_ID")}, "properties": {"title": {"title": [{"text": {"content": title}}]}}, "children": blocks}))
        log.steps[-1]["out"] = "페이지 1개 생성 · 할 일 %d개" % len(todos)
        return {"ok": True, "act": act, "steps": log.steps, "result": "노션에 체크리스트 페이지를 만들었어요",
                "links": [{"t": "노션 페이지 열기", "u": res.get("url") or "https://www.notion.so"}]}
    raise BadRequest("지원하지 않는 연동 작업입니다.", {"act": act, "supported": ["gcal:sync", "gmail:send", "gdrive:docs", "notion:tasks"]})
