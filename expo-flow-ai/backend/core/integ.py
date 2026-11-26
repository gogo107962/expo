"""외부 연동 2단계 — 구글(캘린더·Gmail·드라이브) OAuth 로그인 + 노션 내부 통합.

2026-11-19 시연자 요청: 화면에서 '구글로 연결' → 로그인 → 서버가 직접 일정·초안·폴더·노션 페이지를 만든다.
- 구글 OAuth 앱은 '프로덕션(게시)' 상태, 구글 심사 없이 사용(확인하지 않은 앱 화면, 계정 100개까지). '테스트' 상태면 7일 뒤 로그인이 만료된다.
- 키는 모두 서버 환경 변수(Render)에만 둔다. 화면·응답·로그에 토큰을 내보내지 않는다.
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET   구글 클라우드 콘솔 'OAuth 클라이언트 ID(웹 애플리케이션)'
    INTEG_BASE_URL                           돌아올 주소의 앞부분. 예) https://expo-flow-ai.onrender.com
    NOTION_TOKEN                             노션 '내부 통합' 시크릿 (ntn_…)
    NOTION_PARENT_PAGE_ID                    새 페이지를 만들 노션 상위 페이지(그 페이지를 통합에 '연결'해 둬야 함)
- 로그인 정보(토큰)는 서버 메모리에만, 브라우저 쿠키(무작위 세션 ID)로 구분한다.
- 2026-11-23 연결 유지: 서버가 잠들거나 다시 켜져도 끊기지 않게, 구글 refresh 토큰을 서버 키로 암호화·서명해 브라우저 쿠키
  (ed_integ_keep, HttpOnly·Secure, 180일, 쓸 때마다 연장)에 둔다. 브라우저 스크립트는 읽지 못하고, 서버 키 없이는 풀거나 고칠 수 없다.
  서버 키는 INTEG_SECRET(없으면 GOOGLE_CLIENT_SECRET에서 따로 뽑아 씀). 각 브라우저(사람)는 자기 계정 연결만 갖는다. DB가 필요 없다.
  암호화: 표준 라이브러리만 — HMAC-SHA256 키 흐름(CTR 방식) + HMAC-SHA256 서명(encrypt-then-MAC), 키는 용도별로 나눔.
- 권한은 최소로: calendar.events(일정 넣기) · gmail.compose(초안만, 보내지 않음) · drive.file(이 앱이 만든 파일만).
- 만드는 것에는 모두 [EXPO DESK] 표시를 붙이고, 한 번에 만들 수 있는 개수를 제한한다.

2026-11-23 시연 리스크 보강:
- 노션은 서버의 팀 키 하나를 같이 쓰므로, 이 브라우저에서 구글 로그인(테스트 사용자)을 마친 사람만 실행한다.
  (NOTION_OPEN=on 이면 구글 로그인 없이도 허용 — 시연 직전 잠깐만 쓰는 스위치)
- 서버 전체 하루 실행 상한: 작업 종류마다 INTEG_DAILY_MAX(기본 30)번. 넘으면 429.
- 같은 브라우저에서 같은 일정(제목+날짜)을 다시 넣으면 건너뛴다(리허설 때 캘린더에 겹겹이 쌓이지 않게).
- 외부 호출 한 번의 대기 시간은 12초까지.

2026-11-23 연동 3단계 — Slack·사업자등록 상태 조회(둘 다 키형, 로그인 없음):
    SLACK_WEBHOOK_URL    Slack 앱 'EXPO DESK'의 Incoming Webhook 주소(https://hooks.slack.com/services/…). 정해 둔 채널 하나에만 글을 쓴다.
    SLACK_OPEN           off 로 두면 Slack 실행을 막는다(기본 on). 팀 채널이 도배되면 끈다.
    BIZ_API_KEY          공공데이터포털 '국세청_사업자등록정보 진위확인 및 상태조회' 일반 인증키(Decoding)
- Slack은 작업마다 하루 10번까지. 글은 서버가 정해진 모양(제목 + 줄 10개)으로만 만든다. <,>,& 를 바꿔 @channel·링크 같은 특수 표기가 동작하지 않게 한다.
- 사업자 조회는 읽기만 한다(저장 없음). 한 번에 20건, 숫자 10자리만. 응답·기록에는 번호 뒤 5자리만 남긴다.
- 웹훅 주소와 인증키는 응답·실행 기록·오류 메시지 어디에도 내보내지 않는다.

2026-11-25 연동 4단계 — 구글 도구 전체 + 무료·심사 없는 연동(사용자 지시: 유료·플랫폼 심사가 필요한 것은 목업으로만 둔다):
- 구글 문서·스프레드시트·프레젠테이션·Meet 를 **새 권한 없이** 붙인다. 문서·시트·발표 자료는 drive.file(이 앱이 만든 파일만),
  Meet 는 calendar.events 로 만든다. 그래서 이미 연결한 사람은 다시 로그인하지 않아도 된다.
    gdocs:new     HTML을 드라이브에 올리며 구글 문서로 바꾼다(제목·줄·표). 글자는 모두 html.escape.
    gsheets:new   CSV를 올리며 스프레드시트로 바꾼다. =,+,-,@ 로 시작하는 칸은 수식으로 실행되지 않게 ' 를 붙인다.
    gslides:new   빈 발표 자료를 만들고, Slides API가 켜져 있으면 장표(제목+내용)를 채운다. 꺼져 있으면 빈 자료만 남긴다.
    gmeet:call    Meet 링크가 달린 30분 일정을 만든다. 참석자를 넣지 않고 초대 메일도 보내지 않는다(sendUpdates=none).
- Teams(웹훅)·Figma(읽기 전용)는 키형. 키가 없으면 화면이 목업으로 보인다.
    TEAMS_WEBHOOK_URL   Teams 채널의 '웹후크 요청을 받으면 채널에 게시' 워크플로 주소. 허용한 호스트만 받는다.
    TEAMS_OPEN          off 로 두면 Teams 실행을 막는다(기본 on). 하루 10번.
    FIGMA_TOKEN         Figma 개인 액세스 토큰(파일 읽기·댓글 읽기 권한만)
    FIGMA_FILE_KEY      보여 줄 Figma 파일의 키(주소 /design/<키>/…). 파일 이름·수정 시각·댓글 수만 읽는다.
- 지도·길안내는 키 없이 지도 앱 주소만 여는 방식이라 서버를 거치지 않는다(화면에서 바로).

2026-11-26 노션 정식 연결(사용자 지시: 노션도 구글처럼 붙어 있어야 한다):
    NOTION_CLIENT_ID, NOTION_CLIENT_SECRET   노션 '공개 통합'의 OAuth 클라이언트 ID·시크릿
- 화면에서 '노션 로그인으로 연결' → 사용자가 자기 노션에서 EXPO DESK가 쓸 페이지를 고른다 → 그 페이지 아래에만 새 페이지를 만든다.
- 팀 키 하나를 같이 쓰지 않으므로 NOTION_OPEN 스위치 없이 계속 붙어 있다. 토큰은 구글과 같은 암호화 쿠키(ed_integ_keep)에 둔다.
- 이 키가 없으면 예전 방식(팀 키 + NOTION_OPEN 스위치)으로 그대로 동작한다.
"""
import base64
import hashlib
import html
import hmac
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
KEEP_COOKIE = "ed_integ_keep"
KEEP_TTL = 180 * 86400
SCOPES = {
    "gcal": "https://www.googleapis.com/auth/calendar.events",
    "gmail": "https://www.googleapis.com/auth/gmail.compose",
    "gdrive": "https://www.googleapis.com/auth/drive.file",
}
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
NOTION_AUTH_URL = "https://api.notion.com/v1/oauth/authorize"
NOTION_TOKEN_URL = "https://api.notion.com/v1/oauth/token"
NOTION_API = "https://api.notion.com/v1/"
NOTION_VER = "2022-06-28"
TAG = "[EXPO DESK]"
SLACK_LINES, BIZ_MAX, SLACK_DAILY = 10, 20, 10
BIZ_URL = "https://api.odcloud.kr/api/nts-businessman/v1/status"
LIVE_ACTS = ("gcal:sync", "gmail:send", "gdrive:docs", "notion:tasks", "slack:share", "slack:review", "biz:check",
             "gdocs:new", "gsheets:new", "gslides:new", "gmeet:call", "teams:share", "figma:design")
GNEED = {"gdocs": "gdrive", "gsheets": "gdrive", "gslides": "gdrive", "gmeet": "gcal"}   # 새 구글 도구가 쓰는 기존 권한
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,webViewLink"
DOC_LINES, SHEET_ROWS, SHEET_COLS, SLIDE_MAX = 40, 50, 8, 6
TEAMS_HOSTS = (".webhook.office.com", ".logic.azure.com", ".api.powerplatform.com")
FIGMA_API = "https://api.figma.com/v1/files/"
MAX_EVENTS, MAX_TODOS, MAX_TEXT = 10, 30, 2000
SESSION_TTL, STATE_TTL = 12 * 3600, 600
HTTP_TIMEOUT = 12

_lock = threading.Lock()
_sessions = {}      # sid -> {"google": {...토큰...}, "t": 마지막 사용 시각}
_states = {}        # state -> (sid, 만든 시각)
_daily = {"day": "", "n": {}}     # 오늘 날짜, 작업 종류 -> 실행 횟수 (서버 전체)


class NotConnected(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(409, message, detail)


class Upstream(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(502, message, detail)


class TooMany(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(429, message, detail)


def _env(k):
    return (os.environ.get(k) or "").strip().strip("\"'").strip()


def google_ready():
    return bool(_env("GOOGLE_CLIENT_ID") and _env("GOOGLE_CLIENT_SECRET") and _env("INTEG_BASE_URL"))


def notion_ready():
    return bool(_env("NOTION_TOKEN") and _env("NOTION_PARENT_PAGE_ID"))


def notion_oauth_ready():
    """2026-11-26 노션 '공개 통합'(OAuth) 키가 있으면, 사용자가 자기 노션 계정으로 직접 연결한다(구글과 같은 방식)."""
    return bool(_env("NOTION_CLIENT_ID") and _env("NOTION_CLIENT_SECRET") and _env("INTEG_BASE_URL"))


def notion_redirect_uri():
    return _env("INTEG_BASE_URL").rstrip("/") + "/api/integ/notion/callback"


def notion_open():
    return _env("NOTION_OPEN").lower() in ("1", "on", "true", "yes")


def slack_ready():
    return _env("SLACK_WEBHOOK_URL").startswith("https://hooks.slack.com/services/")


def slack_allowed():
    return slack_ready() and _env("SLACK_OPEN").lower() not in ("0", "off", "false", "no")


def biz_ready():
    return bool(_env("BIZ_API_KEY"))


def teams_ready():
    """https 이고 Teams 웹훅이 쓰는 호스트일 때만(환경 변수에 엉뚱한 주소가 들어가도 서버가 거기로 글을 보내지 않게)."""
    u = urllib.parse.urlparse(_env("TEAMS_WEBHOOK_URL"))
    return u.scheme == "https" and bool(u.hostname) and any(u.hostname.endswith(h) for h in TEAMS_HOSTS)


def teams_allowed():
    return teams_ready() and _env("TEAMS_OPEN").lower() not in ("0", "off", "false", "no")


def figma_ready():
    k = _env("FIGMA_FILE_KEY")
    return bool(_env("FIGMA_TOKEN")) and k.isalnum() and len(k) <= 64


def daily_max():
    try:
        return max(1, int(_env("INTEG_DAILY_MAX") or 30))
    except ValueError:
        return 30


def notion_allowed(s):
    """노션 키가 있고 시연 스위치(NOTION_OPEN)가 켜졌을 때만. 구글 앱을 '게시' 상태로 두면 아무 구글 계정이나
    로그인되므로 구글 로그인 여부로는 팀 노션을 지킬 수 없다(2026-11-23 김하영 리뷰)."""
    return notion_ready() and notion_open()


def _count(act, add=False):
    """서버 전체에서 오늘 이 작업을 몇 번 성공했는지. add=False면 상한만 확인, add=True면 성공 1번을 더한다.
    서버 메모리라 재시작하면 0부터 다시 센다(무료 서버는 디스크도 재배포 때 지워짐)."""
    today = time.strftime("%Y-%m-%d")
    with _lock:
        if _daily["day"] != today:
            _daily["day"], _daily["n"] = today, {}
        n = _daily["n"].get(act, 0)
        if add:
            _daily["n"][act] = n + 1
        elif n >= _limit(act):
            raise TooMany("오늘 이 연동 작업은 더 실행할 수 없어요(하루 상한). 'MCP 실행 기록'으로 보여 주세요.", {"act": act, "limit": _limit(act)})


def _limit(act):
    """Slack은 팀 채널이 도배되지 않게 작업마다 하루 10번까지(INTEG_DAILY_MAX가 더 작으면 그 값)."""
    return min(daily_max(), SLACK_DAILY) if act.startswith(("slack:", "teams:")) else daily_max()


def redirect_uri():
    return _env("INTEG_BASE_URL").rstrip("/") + "/api/integ/google/callback"


# ---------- 외부 HTTP (테스트에서 바꿔 끼운다) ----------
def _http(method, url, headers=None, body=None, form=False):
    """(상태 코드, JSON 또는 {}) 를 돌려준다. 네트워크 오류는 Upstream."""
    data = None
    h = dict(headers or {})
    if isinstance(body, (bytes, bytearray)):      # 2026-11-25 드라이브 올리기(multipart/related): 호출하는 쪽이 Content-Type 을 준다
        data = bytes(body)
    elif body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
            raw = r.read()
            return r.status, _parse(raw)
    except urllib.error.HTTPError as e:
        try:
            return e.code, _parse(e.read())
        except OSError:
            return e.code, {}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Upstream("외부 서비스에 연결하지 못했습니다.", {"reason": type(e).__name__})


def _parse(raw):
    """JSON이 아니면(예: Slack 웹훅의 'ok') 글자 그대로 text 에 담는다."""
    if not raw:
        return {}
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else {"data": v}
    except ValueError:
        return {"text": raw.decode("utf-8", "replace")[:200]}


HTTP = {"fn": _http}


def _call(method, url, headers=None, body=None, form=False):
    return HTTP["fn"](method, url, headers, body, form)


# ---------- 연결 유지(암호화 쿠키) ----------
def _master():
    k = _env("INTEG_SECRET") or _env("GOOGLE_CLIENT_SECRET")
    return hashlib.sha256(b"expo-desk/integ-keep/v1|" + k.encode()).digest() if k else None


def _stream(key, nonce, n):
    out, i = b"", 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        i += 1
    return out[:n]


def seal(obj):
    """dict → 암호화·서명한 문자열. 서버 키가 없으면 None."""
    m = _master()
    if not m:
        return None
    ek, mk = hmac.new(m, b"enc", hashlib.sha256).digest(), hmac.new(m, b"mac", hashlib.sha256).digest()
    pt = json.dumps(obj, separators=(",", ":")).encode()
    nonce = secrets.token_bytes(16)
    ct = bytes(a ^ b for a, b in zip(pt, _stream(ek, nonce, len(pt))))
    tag = hmac.new(mk, b"\x01" + nonce + ct, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(b"\x01" + nonce + ct + tag).decode().rstrip("=")


def unseal(tok):
    """seal()의 반대. 서명이 안 맞거나·오래됐거나·형식이 틀리면 None."""
    m = _master()
    if not m or not tok or len(tok) > 3000:
        return None
    try:
        raw = base64.urlsafe_b64decode(tok + "=" * (-len(tok) % 4))
    except (ValueError, TypeError):
        return None
    if len(raw) < 1 + 16 + 32 or raw[0] != 1:
        return None
    nonce, ct, tag = raw[1:17], raw[17:-32], raw[-32:]
    ek, mk = hmac.new(m, b"enc", hashlib.sha256).digest(), hmac.new(m, b"mac", hashlib.sha256).digest()
    if not hmac.compare_digest(tag, hmac.new(mk, b"\x01" + nonce + ct, hashlib.sha256).digest()):
        return None
    try:
        obj = json.loads(bytes(a ^ b for a, b in zip(ct, _stream(ek, nonce, len(ct)))))
    except ValueError:
        return None
    if not isinstance(obj, dict) or time.time() - float(obj.get("t") or 0) > KEEP_TTL:
        return None
    return obj


def _keep(s):
    """지금 구글·노션 연결을 쿠키로 남기라고 표시한다(응답 때 devserver가 Set-Cookie). 남길 것이 없으면 쿠키를 지운다."""
    g, n = s.get("google") or {}, s.get("notion") or {}
    obj = {}
    if g.get("refresh_token"):
        obj.update({"rt": g["refresh_token"], "apps": g.get("apps", [])})
    if n.get("access_token"):
        obj.update({"nt": n["access_token"], "nw": _t(n.get("workspace"), 60)})
    if not obj:
        s["_keep_out"] = ""      # 빈 값 = 쿠키 지우기
        return
    obj["t"] = int(time.time())
    v = seal(obj)
    if v:
        s["_keep_out"] = v


def _forget(s):
    """구글 연결만 지운다(노션 연결은 쿠키에 그대로 둔다)."""
    s.pop("google", None)
    _keep(s)


def _forget_notion(s):
    s.pop("notion", None)
    _keep(s)


def keep_header(value, secure=True):
    age = KEEP_TTL if value else 0
    return "%s=%s; Path=/api/integ; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (KEEP_COOKIE, value, age, "; Secure" if secure else "")


def take_keep(s):
    """응답에 실을 연결 유지 쿠키 값(없으면 None, 지우기면 '')."""
    return s.pop("_keep_out", None)


# ---------- 세션 ----------
def _gc(now):
    for k in [k for k, v in _sessions.items() if now - v.get("t", 0) > SESSION_TTL]:
        _sessions.pop(k, None)
    for k in [k for k, v in _states.items() if now - v[1] > STATE_TTL]:
        _states.pop(k, None)


def session(sid, keep=None):
    """쿠키의 세션 ID로 세션을 찾는다. 없거나 모르는 값이면 새로 만든다. (세션 ID, 세션, 새로 만들었는지)
    keep: 연결 유지 쿠키. 메모리에 구글 연결이 없으면(서버 재시작 등) 여기서 되살린다."""
    now = time.time()
    with _lock:
        _gc(now)
        if sid and sid in _sessions:
            s = _sessions[sid]
            s["t"] = now
            fresh = False
        else:
            sid = secrets.token_urlsafe(24)
            s = _sessions[sid] = {"t": now}
            fresh = True
        if keep and not s.get("google"):
            k = unseal(keep)
            if k and k.get("rt"):
                s["google"] = {"access_token": None, "refresh_token": k["rt"], "exp": 0,
                               "apps": [a for a in (k.get("apps") or []) if a in SCOPES]}
        if keep and not s.get("notion"):
            k = unseal(keep)
            if k and k.get("nt"):
                s["notion"] = {"access_token": str(k["nt"]), "workspace": _t(k.get("nw"), 60)}
        return sid, s, fresh


def cookie_header(sid, secure=True):
    return "%s=%s; Path=/api/integ; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (COOKIE, sid, SESSION_TTL, "; Secure" if secure else "")


def status(s):
    g = s.get("google") or {}
    return {
        "google": {"configured": google_ready(), "connected": bool(g.get("access_token") or g.get("refresh_token")),
                   "apps": sorted(g.get("apps", [])), "kept": bool(g.get("refresh_token") and _master())},
        "notion": _notion_status(s),
        "slack": {"configured": slack_ready(), "connected": slack_allowed(), "needs_switch": slack_ready() and not slack_allowed()},
        "biz": {"configured": biz_ready(), "connected": biz_ready()},
        "teams": {"configured": teams_ready(), "connected": teams_allowed(), "needs_switch": teams_ready() and not teams_allowed()},
        "figma": {"configured": figma_ready(), "connected": figma_ready()},
        "mode": "keep" if _master() else "test",
    }


def _notion_status(s):
    """노션 연결 상태. 내 계정으로 연결(OAuth)했으면 그것이 먼저, 아니면 팀 키(스위치가 켜졌을 때만)."""
    n = s.get("notion") or {}
    mine = bool(n.get("access_token"))
    team = notion_allowed(s)
    return {"configured": notion_oauth_ready() or notion_ready(), "connected": mine or team,
            "oauth": notion_oauth_ready(), "mine": mine, "workspace": _t(n.get("workspace"), 60) if mine else "",
            "needs_switch": not mine and not notion_oauth_ready() and notion_ready() and not team}


# ---------- 노션 OAuth (2026-11-26) ----------
def notion_start(sid):
    if not notion_oauth_ready():
        raise BadRequest("노션 연결 키가 서버에 없습니다. NOTION_CLIENT_ID·NOTION_CLIENT_SECRET·INTEG_BASE_URL 을 환경 변수에 넣어 주세요.")
    state = secrets.token_urlsafe(24)
    with _lock:
        _states[state] = (sid, time.time(), "notion")
    q = {"client_id": _env("NOTION_CLIENT_ID"), "redirect_uri": notion_redirect_uri(), "response_type": "code",
         "owner": "user", "state": state}
    return NOTION_AUTH_URL + "?" + urllib.parse.urlencode(q)


def notion_callback(sid, s, code, state, error=None):
    """노션 로그인 후 돌아온 code를 토큰으로 바꾼다. 돌려줄 화면 주소를 돌려준다."""
    with _lock:
        st = _states.pop(state or "", None)
    if error:
        return "?integ=denied#apps"
    if not st or st[0] != sid or st[2] != "notion" or time.time() - st[1] > STATE_TTL:
        return "?integ=expired#apps"      # 다른 브라우저에서 시작했거나·구글용 요청이거나·오래된 요청
    if not code:
        return "?integ=error#apps"
    basic = base64.b64encode((_env("NOTION_CLIENT_ID") + ":" + _env("NOTION_CLIENT_SECRET")).encode()).decode()
    sc, tok = _call("POST", NOTION_TOKEN_URL, {"Authorization": "Basic " + basic, "Notion-Version": NOTION_VER},
                    {"grant_type": "authorization_code", "code": _t(code, 400), "redirect_uri": notion_redirect_uri()})
    if sc != 200 or not tok.get("access_token"):
        return "?integ=error#apps"
    s["notion"] = {"access_token": str(tok["access_token"]), "workspace": _t(tok.get("workspace_name"), 60)}
    _keep(s)
    return "?integ=notion#apps"


def notion_disconnect(s):
    """이 브라우저의 노션 연결을 지운다. (노션 쪽 권한은 노션 설정 → 내 연결에서 완전히 끊을 수 있다)"""
    _forget_notion(s)
    return {"ok": True}


def _notion_parent(s, log):
    """내 노션에서 새 페이지를 넣을 자리: 연결할 때 사용자가 고른 페이지 가운데 첫 번째(데이터베이스 속 페이지는 건너뜀)."""
    n = s["notion"]
    if n.get("parent"):
        return n["parent"]
    res = log("notion.search", {"object": "page"}, lambda: _call(
        "POST", NOTION_API + "search", {"Authorization": "Bearer " + n["access_token"], "Notion-Version": NOTION_VER},
        {"filter": {"property": "object", "value": "page"}, "page_size": 20}))
    pages = [x for x in (res.get("results") or []) if isinstance(x, dict) and not x.get("archived") and not x.get("in_trash")
             and (x.get("parent") or {}).get("type") in ("workspace", "page_id")]
    log.steps[-1]["out"] = "쓸 수 있는 페이지 %d개" % len(pages)
    if not pages:
        raise NotConnected("노션에서 EXPO DESK가 쓸 페이지를 하나도 고르지 않았어요. 다시 연결하면서 페이지를 하나 골라 주세요.", {"needs": "page"})
    n["parent"] = _t(pages[0].get("id"), 40)
    return n["parent"]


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
    if not st or st[0] != sid or st[2] == "notion" or time.time() - st[1] > STATE_TTL:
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
    _keep(s)
    return "?integ=google#apps"


def google_disconnect(s):
    g = s.get("google")
    _forget(s)
    if g and (g.get("refresh_token") or g.get("access_token")):
        try:
            _call("POST", REVOKE_URL, body={"token": g.get("refresh_token") or g["access_token"]}, form=True)
        except ApiError:
            pass
    return {"ok": True}


def _gtoken(s, app):
    g = s.get("google") or {}
    if not (g.get("access_token") or g.get("refresh_token")):
        raise NotConnected("구글에 연결되어 있지 않습니다. 연동 센터에서 '구글로 연결'을 눌러 주세요.")
    if app not in g.get("apps", []):
        raise NotConnected("이 작업에 필요한 권한을 허용하지 않았습니다. 다시 연결하면서 허용해 주세요.", {"app": app})
    if not g.get("access_token") or time.time() > g.get("exp", 0):
        if not g.get("refresh_token"):
            _forget(s)
            raise NotConnected("구글 연결 시간이 지났습니다. 다시 연결해 주세요.")
        sc, tok = _call("POST", TOKEN_URL, body={
            "refresh_token": g["refresh_token"], "client_id": _env("GOOGLE_CLIENT_ID"),
            "client_secret": _env("GOOGLE_CLIENT_SECRET"), "grant_type": "refresh_token"}, form=True)
        if sc != 200 or not tok.get("access_token"):
            _forget(s)          # 사용자가 구글에서 권한을 거뒀거나 토큰이 무효 → 쿠키도 지운다
            raise NotConnected("구글 연결이 해제됐습니다. 다시 연결해 주세요.", {"reason": "refresh_failed"})
        g["access_token"] = tok["access_token"]
        g["exp"] = time.time() + int(tok.get("expires_in") or 3600) - 60
        if tok.get("refresh_token"):
            g["refresh_token"] = tok["refresh_token"]
        _keep(s)                # 쓸 때마다 180일 연장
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
    out = _run(s, act, body)
    if out.get("ok") and out.get("act") in LIVE_ACTS and not (out.get("act") == "gcal:sync" and not out.get("links") and out.get("skipped")):
        _count(out["act"], add=True)      # 성공한 실행만 센다(전부 건너뛴 캘린더 요청은 빼고)
    return out


def _run(s, act, body):
    act = _t(act, 40)
    log = _Log()
    if act in LIVE_ACTS:
        if act in ("slack:share", "slack:review"):
            if not slack_ready():
                raise NotConnected("Slack 웹훅 주소가 서버에 없습니다. SLACK_WEBHOOK_URL 을 환경 변수에 넣어 주세요.")
            if not slack_allowed():
                raise NotConnected("Slack 실행 스위치(SLACK_OPEN)가 꺼져 있어요. 'MCP 실행 기록'으로 보여 주세요.", {"needs": "switch"})
        elif act == "biz:check":
            if not biz_ready():
                raise NotConnected("사업자등록 조회 키가 서버에 없습니다. BIZ_API_KEY 를 환경 변수에 넣어 주세요.")
        elif act == "teams:share":
            if not teams_ready():
                raise NotConnected("Teams 웹훅 주소가 서버에 없습니다. TEAMS_WEBHOOK_URL 을 환경 변수에 넣어 주세요.")
            if not teams_allowed():
                raise NotConnected("Teams 실행 스위치(TEAMS_OPEN)가 꺼져 있어요.", {"needs": "switch"})
        elif act == "figma:design":
            if not figma_ready():
                raise NotConnected("Figma 키가 서버에 없습니다. FIGMA_TOKEN·FIGMA_FILE_KEY 를 환경 변수에 넣어 주세요.")
        elif act == "notion:tasks" and (s.get("notion") or {}).get("access_token"):
            pass                            # 내 노션 계정으로 연결됨
        elif act == "notion:tasks":
            if notion_oauth_ready():
                raise NotConnected("노션에 연결되어 있지 않습니다. 연동 센터에서 '노션 로그인으로 연결'을 눌러 주세요.", {"needs": "login"})
            if not notion_ready():
                raise NotConnected("노션 연동 키가 서버에 없습니다. NOTION_CLIENT_ID·NOTION_CLIENT_SECRET 를 환경 변수에 넣어 주세요.")
            if not notion_allowed(s):
                raise NotConnected("노션은 시연할 때만 켜 두는 스위치(NOTION_OPEN)가 켜져 있을 때 실행돼요. 'MCP 실행 기록'으로 보여 주세요.", {"needs": "switch"})
        else:
            _gtoken(s, GNEED.get(act.split(":")[0], act.split(":")[0]))
        _count(act)
    if act == "gcal:sync":
        tok = _gtoken(s, "gcal")
        evs = (body.get("events") or [])[:MAX_EVENTS]
        if not evs:
            raise BadRequest("넣을 일정이 없습니다.")
        sent = s.setdefault("sent", set())
        out, skipped = [], 0
        for e in evs:
            d = _day(e.get("date"))
            key = d + "|" + _t(e.get("title"), 120)
            if key in sent:
                skipped += 1
                continue
            title = "%s %s" % (TAG, _t(e.get("title"), 120))
            res = log("calendar.events.insert", {"summary": title, "date": d}, lambda: _call(
                "POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events?sendUpdates=none",
                {"Authorization": "Bearer " + tok},
                {"summary": title, "description": _t(e.get("note"), MAX_TEXT) or "EXPO DESK 세부 일정표에서 보냄",
                 "start": {"date": d}, "end": {"date": _next(d)}, "transparency": "transparent",
                 "reminders": {"useDefault": False}}))
            log.steps[-1]["out"] = "status: %s · id %s…" % (res.get("status", "confirmed"), _t(res.get("id"), 8))
            sent.add(key)
            out.append({"t": d + " " + _t(e.get("title"), 40), "u": res.get("htmlLink")})
        msg = "구글 캘린더에 일정 %d개를 넣었어요" % len(out) if out else "이미 넣은 일정이라 새로 넣지 않았어요"
        if out and skipped:
            msg += " (이미 넣은 %d개는 건너뜀)" % skipped
        return {"ok": True, "act": act, "steps": log.steps, "result": msg, "links": out[:3], "skipped": skipped}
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
        todos = (body.get("todos") or [])[:MAX_TODOS]
        title = "%s %s" % (TAG, _t(body.get("title") or "우리 회사 할 일 체크리스트", 100))
        blocks = [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": _t(body.get("intro"), 200) or "EXPO DESK 세부 일정표에서 보낸 체크리스트예요."}}]}}]
        blocks += [{"object": "block", "type": "to_do", "to_do": {"checked": bool(x.get("done")), "rich_text": [{"type": "text", "text": {"content": _t(x.get("text"), 200)}}]}} for x in todos]
        for line in (body.get("notes") or [])[:20]:
            blocks.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": _t(line, 200)}}]}})
        mine = (s.get("notion") or {}).get("access_token")
        try:
            token, parent = (mine, _notion_parent(s, log)) if mine else (_env("NOTION_TOKEN"), _env("NOTION_PARENT_PAGE_ID"))
            res = log("notion.pages.create", {"title": title, "todos": len(todos)}, lambda: _call(
                "POST", NOTION_API + "pages",
                {"Authorization": "Bearer " + token, "Notion-Version": NOTION_VER},
                {"parent": {"page_id": parent}, "properties": {"title": {"title": [{"text": {"content": title}}]}}, "children": blocks}))
        except Upstream as e:
            if mine and (e.detail or {}).get("status") == 401:
                _forget_notion(s)           # 사용자가 노션에서 연결을 끊었거나 토큰이 무효 → 쿠키도 지운다
                raise NotConnected("노션 연결이 해제됐습니다. 다시 연결해 주세요.", {"needs": "login"})
            if mine and (e.detail or {}).get("status") in (403, 404):
                s["notion"].pop("parent", None)     # 고른 페이지가 지워졌을 수 있다 → 다음에 다시 찾는다
            raise
        log.steps[-1]["out"] = "페이지 1개 생성 · 할 일 %d개" % len(todos)
        return {"ok": True, "act": act, "steps": log.steps, "result": "노션에 체크리스트 페이지를 만들었어요" if todos else "노션에 페이지를 만들었어요",
                "links": [{"t": "노션 페이지 열기", "u": res.get("url") or "https://www.notion.so"}]}
    if act in ("slack:share", "slack:review"):
        title = "%s %s" % (TAG, _esc(_t(body.get("title") or ("오늘 할 일" if act == "slack:share" else "참가사 서류 검토 결과"), 100)))
        lines = [_esc(_t(x, 200)) for x in (body.get("lines") or [])[:SLACK_LINES] if _t(x)]
        if not lines:
            raise BadRequest("채널에 올릴 내용이 없습니다.")
        text = "*%s*\n%s\n_EXPO DESK에서 보냄_" % (title, "\n".join("• " + x for x in lines))
        log("slack.webhook.post", {"channel": "(웹훅에 정해 둔 채널)", "title": title, "lines": len(lines)}, lambda: _call(
            "POST", _env("SLACK_WEBHOOK_URL"), {}, {"text": text, "unfurl_links": False, "unfurl_media": False}))
        log.steps[-1]["out"] = "채널에 글 1개 · %d줄" % len(lines)
        return {"ok": True, "act": act, "steps": log.steps, "result": "Slack 채널에 글을 올렸어요",
                "links": [{"t": "Slack 열기", "u": "https://app.slack.com/client"}]}
    if act == "biz:check":
        nos, rows = [], {}
        for x in (body.get("nos") or [])[:BIZ_MAX * 2]:
            d = "".join(ch for ch in str(x or "") if ch.isdigit())
            if len(d) == 10 and d not in nos:
                nos.append(d)
        nos = nos[:BIZ_MAX]
        if not nos:
            raise BadRequest("사업자번호(숫자 10자리)를 1개 이상 넣어 주세요.")
        url = BIZ_URL + "?serviceKey=" + urllib.parse.quote(_env("BIZ_API_KEY"), safe="")
        res = log("nts.businessman.status", {"b_no": "%d건" % len(nos)}, lambda: _call("POST", url, {}, {"b_no": nos}))
        for r in res.get("data") or []:
            if isinstance(r, dict):
                rows[str(r.get("b_no") or "")] = r
        out = []
        for n in nos:
            r = rows.get(n) or {}
            st = _t(r.get("b_stt"), 20) or _t(r.get("tax_type"), 60) or "조회 결과 없음"
            out.append({"no": _mask(n), "status": st, "ok": r.get("b_stt_cd") == "01",
                        "tax": _t(r.get("tax_type"), 60) if r.get("b_stt") else "", "end": _t(r.get("end_dt"), 8)})
        good = sum(1 for x in out if x["ok"])
        log.steps[-1]["out"] = "%d건 조회 · 계속사업자 %d건" % (len(out), good)
        return {"ok": True, "act": act, "steps": log.steps, "result": "사업자 %d건을 국세청에서 조회했어요 (계속사업자 %d건)" % (len(out), good),
                "rows": out, "links": []}
    if act in ("gdocs:new", "gsheets:new"):
        tok = _gtoken(s, "gdrive")
        doc = act == "gdocs:new"
        name = "%s %s" % (TAG, _t(body.get("title") or ("정리 문서" if doc else "정리 표"), 100))
        rows = _rows(body.get("rows"))
        if doc:
            lines = [_t(x, 300) for x in (body.get("lines") or [])[:DOC_LINES] if _t(x)]
            if not lines and not rows:
                raise BadRequest("문서에 넣을 내용이 없습니다.")
            media = _doc_html(name, _t(body.get("intro"), 300), lines, rows)
            mime, src = "application/vnd.google-apps.document", "text/html"
        else:
            if not rows:
                raise BadRequest("표에 넣을 내용이 없습니다.")
            media = _csv(rows)
            mime, src = "application/vnd.google-apps.spreadsheet", "text/csv"
        ctype, data = _multipart({"name": name, "mimeType": mime}, src, media)
        res = log("drive.files.create", {"name": name, "변환": "구글 문서" if doc else "스프레드시트", "줄": len(rows) if not doc else len(lines) + len(rows)},
                  lambda: _call("POST", UPLOAD_URL, {"Authorization": "Bearer " + tok, "Content-Type": ctype}, data))
        log.steps[-1]["out"] = "%s 1개 생성 · id %s…" % ("문서" if doc else "시트", _t(res.get("id"), 8))
        return {"ok": True, "act": act, "steps": log.steps, "result": "구글 문서를 만들었어요" if doc else "구글 스프레드시트를 만들었어요",
                "links": [{"t": "문서 열기" if doc else "시트 열기", "u": res.get("webViewLink") or "https://drive.google.com/drive/my-drive"}]}
    if act == "gslides:new":
        tok = _gtoken(s, "gdrive")
        name = "%s %s" % (TAG, _t(body.get("title") or "브리핑 자료", 100))
        slides = []
        for x in (body.get("slides") or [])[:SLIDE_MAX]:
            if isinstance(x, dict) and _t(x.get("title")):
                slides.append((_t(x.get("title"), 100), "\n".join(_t(l, 160) for l in (x.get("lines") or [])[:6] if _t(l))))
        if not slides:
            raise BadRequest("발표 자료에 넣을 장표가 없습니다.")
        auth = {"Authorization": "Bearer " + tok}
        res = log("drive.files.create", {"name": name, "mimeType": "presentation"}, lambda: _call(
            "POST", "https://www.googleapis.com/drive/v3/files?fields=id,webViewLink", auth,
            {"name": name, "mimeType": "application/vnd.google-apps.presentation"}))
        pid = _t(res.get("id"), 80)
        log.steps[-1]["out"] = "발표 자료 1개 생성 · id %s…" % pid[:8]
        link = res.get("webViewLink") or "https://docs.google.com/presentation/"
        filled = False
        try:      # 장표 채우기는 Slides API가 켜져 있을 때만. 실패해도 빈 발표 자료는 남는다.
            base = "https://slides.googleapis.com/v1/presentations/" + urllib.parse.quote(pid, safe="")
            cur = log("slides.presentations.get", {"fields": "slides.objectId"}, lambda: _call("GET", base + "?fields=slides.objectId", auth))
            old = [_t(x.get("objectId"), 60) for x in (cur.get("slides") or []) if isinstance(x, dict) and x.get("objectId")]
            log.steps[-1]["out"] = "기존 장표 %d장 확인" % len(old)
            reqs = []
            for i, (ttl, txt) in enumerate(slides):
                sid = "ed_s%d" % i
                reqs.append({"createSlide": {"objectId": sid, "slideLayoutReference": {"predefinedLayout": "TITLE_AND_BODY"}, "placeholderIdMappings": [
                    {"layoutPlaceholder": {"type": "TITLE", "index": 0}, "objectId": sid + "_t"},
                    {"layoutPlaceholder": {"type": "BODY", "index": 0}, "objectId": sid + "_b"}]}})
                reqs.append({"insertText": {"objectId": sid + "_t", "text": ttl}})
                if txt:
                    reqs.append({"insertText": {"objectId": sid + "_b", "text": txt}})
            reqs += [{"deleteObject": {"objectId": o}} for o in old]
            log("slides.presentations.batchUpdate", {"장표": len(slides)}, lambda: _call("POST", base + ":batchUpdate", auth, {"requests": reqs}))
            log.steps[-1]["out"] = "장표 %d장 채움" % len(slides)
            filled = True
        except Upstream:
            log.steps[-1]["out"] = "장표 채우기는 건너뜀 (Slides API 꺼짐 또는 거절)"
        return {"ok": True, "act": act, "steps": log.steps, "filled": filled,
                "result": "구글 프레젠테이션에 장표 %d장을 만들었어요" % len(slides) if filled else "빈 구글 프레젠테이션을 만들었어요 (장표 채우기는 Slides API를 켜면 돼요)",
                "links": [{"t": "발표 자료 열기", "u": link}]}
    if act == "gmeet:call":
        tok = _gtoken(s, "gcal")
        d = _day(body.get("date"))
        hm = _t(body.get("time") or "14:00", 5)
        if len(hm) != 5 or hm[2] != ":" or not (hm[:2] + hm[3:]).isdigit() or not (0 <= int(hm[:2]) <= 23 and 0 <= int(hm[3:]) <= 59):
            raise BadRequest("시간 형식이 HH:MM 이 아닙니다.", {"time": hm})
        import datetime
        t0 = datetime.datetime.fromisoformat("%sT%s:00" % (d, hm))
        t1 = t0 + datetime.timedelta(minutes=30)
        title = "%s %s" % (TAG, _t(body.get("title") or "화상 상담", 120))
        res = log("calendar.events.insert", {"summary": title, "start": "%s %s" % (d, hm), "meet": True}, lambda: _call(
            "POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events?conferenceDataVersion=1&sendUpdates=none",
            {"Authorization": "Bearer " + tok},
            {"summary": title, "description": _t(body.get("note"), MAX_TEXT) or "EXPO DESK에서 만든 화상 상담 일정",
             "start": {"dateTime": t0.isoformat(), "timeZone": "Asia/Seoul"}, "end": {"dateTime": t1.isoformat(), "timeZone": "Asia/Seoul"},
             "reminders": {"useDefault": False},
             "conferenceData": {"createRequest": {"requestId": secrets.token_hex(8), "conferenceSolutionKey": {"type": "hangoutsMeet"}}}}))
        meet = res.get("hangoutLink") if str(res.get("hangoutLink") or "").startswith("https://meet.google.com/") else None
        log.steps[-1]["out"] = "일정 1개 · Meet 링크 %s" % ("생성" if meet else "준비 중")
        return {"ok": True, "act": act, "steps": log.steps, "result": "Meet 링크가 달린 30분 일정을 만들었어요 (초대 메일은 보내지 않음)",
                "links": [l for l in ({"t": "Meet 열기", "u": meet}, {"t": "캘린더에서 보기", "u": res.get("htmlLink")}) if l["u"]]}
    if act == "teams:share":
        title = "%s %s" % (TAG, _t(body.get("title") or "오늘 할 일", 100))
        lines = [_t(x, 200) for x in (body.get("lines") or [])[:SLACK_LINES] if _t(x)]
        if not lines:
            raise BadRequest("채널에 올릴 내용이 없습니다.")
        card = {"type": "AdaptiveCard", "$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "version": "1.4", "body":
                [{"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium", "wrap": True}]
                + [{"type": "TextBlock", "text": "• " + _plain(x), "wrap": True, "spacing": "Small"} for x in lines]
                + [{"type": "TextBlock", "text": "EXPO DESK에서 보냄", "isSubtle": True, "size": "Small", "spacing": "Medium"}]}
        log("teams.webhook.post", {"channel": "(웹훅에 정해 둔 채널)", "title": title, "lines": len(lines)}, lambda: _call(
            "POST", _env("TEAMS_WEBHOOK_URL"), {}, {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "content": card}]}))
        log.steps[-1]["out"] = "채널에 카드 1개 · %d줄" % len(lines)
        return {"ok": True, "act": act, "steps": log.steps, "result": "Teams 채널에 글을 올렸어요", "links": [{"t": "Teams 열기", "u": "https://teams.microsoft.com/"}]}
    if act == "figma:design":
        key = _env("FIGMA_FILE_KEY")
        h = {"X-Figma-Token": _env("FIGMA_TOKEN")}
        f = log("figma.files.get", {"file": key[:4] + "…", "depth": 1}, lambda: _call("GET", FIGMA_API + key + "?depth=1", h))
        log.steps[-1]["out"] = "파일 '%s' · 마지막 수정 %s" % (_t(f.get("name"), 60), _t(f.get("lastModified"), 10))
        c = log("figma.comments.list", {"file": key[:4] + "…"}, lambda: _call("GET", FIGMA_API + key + "/comments", h))
        n = len(c.get("comments") or [])
        log.steps[-1]["out"] = "댓글 %d개" % n
        return {"ok": True, "act": act, "steps": log.steps, "result": "Figma 시안 '%s'을(를) 확인했어요 (댓글 %d개, 읽기만)" % (_t(f.get("name"), 60), n),
                "links": [{"t": "Figma에서 시안 열기", "u": "https://www.figma.com/design/" + key}]}
    raise BadRequest("지원하지 않는 연동 작업입니다.", {"act": act, "supported": list(LIVE_ACTS)})


def _rows(v):
    """표 내용: 줄 50개 × 칸 8개 × 칸마다 200자까지. 글자만 받는다."""
    out = []
    for r in (v or [])[:SHEET_ROWS]:
        if isinstance(r, (list, tuple)):
            cells = [_t(c, 200).replace("\n", " ") for c in r[:SHEET_COLS]]
            if any(cells):
                out.append(cells)
    return out


def _cell(c):
    """스프레드시트 수식 주입 막기: =, +, -, @ 로 시작하는 칸은 글자로만 읽히게 ' 를 붙인다."""
    if c[:1] in ("=", "+", "-", "@", "\t"):
        c = "'" + c
    return '"' + c.replace('"', '""') + '"'


def _csv(rows):
    return "\r\n".join(",".join(_cell(c) for c in r) for r in rows)


def _doc_html(title, intro, lines, rows):
    e = html.escape
    h = ["<html><head><meta charset=\"utf-8\"></head><body>", "<h1>%s</h1>" % e(title)]
    if intro:
        h.append("<p>%s</p>" % e(intro))
    if lines:
        h.append("<ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in lines))
    if rows:
        h.append("<table border=\"1\" cellpadding=\"4\">%s</table>" % "".join(
            "<tr>%s</tr>" % "".join(("<th>%s</th>" if i == 0 else "<td>%s</td>") % e(c) for c in r) for i, r in enumerate(rows)))
    h.append("<p><i>EXPO DESK에서 만든 문서</i></p></body></html>")
    return "".join(h)


def _multipart(meta, ctype, text):
    """드라이브 올리기용 multipart/related 본문. 경계 글자는 무작위."""
    b = "ed" + secrets.token_hex(12)
    body = ("--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n%s\r\n--%s\r\nContent-Type: %s; charset=UTF-8\r\n\r\n%s\r\n--%s--\r\n"
            % (b, json.dumps(meta, ensure_ascii=False), b, ctype, text, b))
    return "multipart/related; boundary=" + b, body.encode("utf-8")


def _plain(x):
    """Teams 카드 글에서 마크다운 링크·멘션 표기가 동작하지 않게 한다."""
    for ch in ("[", "]", "<", ">", "*", "_", "`", "@"):
        x = x.replace(ch, " ")
    return x


def _esc(x):
    """Slack 특수 표기(<!channel>, <링크|글>)가 동작하지 않게 바꾼다."""
    return x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _mask(n):
    return "***-**-" + n[5:]
