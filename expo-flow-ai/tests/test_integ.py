"""외부 연동(시연용 테스트 모드) 검사 — 개발 서버를 임시 포트에 띄우고, 구글·노션 API는 가짜 응답으로 바꿔 끼운다.

    python tests/test_integ.py      (또는 pytest)

검사하는 것: 키가 없을 때의 안내 · 구글 로그인 시작(주소·권한·state) · 다른 브라우저의 state 거절 · 토큰 교환 후 연결 상태 ·
캘린더/Gmail/드라이브/노션 실행 요청 모양 · 응답에 토큰이 새지 않음 · 쿠키 없이 실행하면 409 · 연결 끊기.
"""
import http.cookiejar
import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["RATE_LIMIT"] = "off"
from backend import devserver  # noqa: E402
from backend.core import integ  # noqa: E402

SERVER = devserver.serve(0)
BASE = "http://127.0.0.1:%d" % SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()

CALLS = []


def fake(method, url, headers, body, form):
    CALLS.append((method, url, headers or {}, body))
    if url == integ.TOKEN_URL:
        if body.get("grant_type") == "refresh_token":
            return 200, {"access_token": "ya29.SECRET2", "expires_in": 3599}
        if body.get("code") != "good-code":
            return 400, {"error": "invalid_grant"}
        return 200, {"access_token": "ya29.SECRET", "refresh_token": "1//REFRESH", "expires_in": 3599,
                     "scope": " ".join(integ.SCOPES.values())}
    if "calendar/v3" in url:
        return 200, {"id": "evt12345678", "status": "confirmed", "htmlLink": "https://calendar.google.com/event?eid=x"}
    if "gmail" in url:
        return 200, {"id": "r-draft1234"}
    if "drive/v3" in url:
        return 200, {"id": "folder123", "webViewLink": "https://drive.google.com/drive/folders/folder123"}
    if "api.notion.com" in url:
        return 200, {"id": "page", "url": "https://www.notion.so/page"}
    if url == integ.REVOKE_URL:
        return 200, {}
    return 404, {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def client():
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect)

    def call(method, path, body=None):
        req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Content-Type": "application/json"})
        try:
            r = op.open(req, timeout=10)
            raw = r.read()
            return r.status, r.headers, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, e.headers, (json.loads(raw) if raw else {})
    return call


def setup_env(on=True):
    for k, v in {"GOOGLE_CLIENT_ID": "cid.apps.googleusercontent.com", "GOOGLE_CLIENT_SECRET": "sec", "INTEG_BASE_URL": "https://demo.example",
                 "NOTION_TOKEN": "ntn_x", "NOTION_PARENT_PAGE_ID": "abc123"}.items():
        if on:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


def test_not_configured():
    setup_env(False)
    c = client()
    sc, _, st = c("GET", "/api/integ/status")
    assert sc == 200 and st["google"]["configured"] is False and st["notion"]["configured"] is False
    sc, _, err = c("GET", "/api/integ/google/start")
    assert sc == 400 and "GOOGLE_CLIENT_ID" in err["error"]
    sc, _, err = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": []})
    assert sc == 409


def connect(c):
    sc, h, _ = c("GET", "/api/integ/google/start?apps=gcal,gmail,gdrive")
    assert sc == 302
    loc = urllib.parse.urlparse(h["Location"])
    qs = dict(urllib.parse.parse_qsl(loc.query))
    assert loc.netloc == "accounts.google.com"
    assert qs["redirect_uri"] == "https://demo.example/api/integ/google/callback"
    assert set(qs["scope"].split()) == set(integ.SCOPES.values())
    return qs["state"]


def test_google_flow_and_runs():
    setup_env(True)
    integ.HTTP["fn"] = fake
    c = client()
    state = connect(c)
    # 다른 브라우저(쿠키 없음)에서 state를 쓰면 거절
    other = client()
    sc, h, _ = other("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    assert sc == 302 and h["Location"] == "/desk/?integ=expired#apps"
    state = connect(c)
    sc, h, _ = c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    assert sc == 302 and h["Location"] == "/desk/?integ=google#apps", h["Location"]
    sc, _, st = c("GET", "/api/integ/status")
    assert st["google"]["connected"] is True and st["google"]["apps"] == ["gcal", "gdrive", "gmail"]
    assert "SECRET" not in json.dumps(st) and "REFRESH" not in json.dumps(st)

    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gcal:sync", "events": [{"title": "유선 인터넷 신청", "date": "2026-11-20"}, {"title": "출입증", "date": "2026-11-25"}]})
    assert sc == 200 and r["ok"] and len(r["steps"]) == 2, r
    m, url, hd, body = CALLS[0]
    assert m == "POST" and "calendars/primary/events" in url and hd["Authorization"] == "Bearer ya29.SECRET"
    assert body["summary"].startswith("[EXPO DESK]") and body["start"] == {"date": "2026-11-20"} and body["end"] == {"date": "2026-11-21"}
    assert "SECRET" not in json.dumps(r)

    sc, _, r = c("POST", "/api/integ/run", {"act": "gcal:sync", "events": [{"title": "x", "date": "11/20"}]})
    assert sc == 400

    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gmail:send", "subject": "초청 안내", "body": "안녕하세요"})
    assert sc == 200 and "drafts" in CALLS[0][1] and "raw" in CALLS[0][3]["message"]
    assert not any("send" in x[1] for x in CALLS)      # 초안만, 보내지 않는다

    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs", "name": "제출 서류"})
    assert sc == 200 and r["links"][0]["u"].endswith("folder123")

    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "출입증 사전 등록"}, {"text": "주차권", "done": True}], "notes": ["전시 11.25–27"]})
    assert sc == 200 and CALLS[0][2]["Authorization"] == "Bearer ntn_x"
    kids = CALLS[0][3]["children"]
    assert [k["type"] for k in kids] == ["paragraph", "to_do", "to_do", "bulleted_list_item"] and kids[2]["to_do"]["checked"] is True

    sc, _, r = c("POST", "/api/integ/run", {"act": "kakao:due"})
    assert sc == 400

    # 다른 사람(다른 쿠키)은 내 구글 연결을 쓰지 못한다
    sc, _, r = other("POST", "/api/integ/run", {"act": "gcal:sync", "events": [{"title": "x", "date": "2026-11-20"}]})
    assert sc == 409

    # 만료되면 refresh 토큰으로 갱신
    sid = [k for k, v in integ._sessions.items() if v.get("google")][0]
    integ._sessions[sid]["google"]["exp"] = 0
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs"})
    assert sc == 200 and CALLS[0][1] == integ.TOKEN_URL and CALLS[0][3]["grant_type"] == "refresh_token"

    sc, _, r = c("POST", "/api/integ/google/disconnect", {})
    assert sc == 200
    sc, _, st = c("GET", "/api/integ/status")
    assert st["google"]["connected"] is False


def test_upstream_error_is_reported():
    setup_env(True)
    c = client()
    integ.HTTP["fn"] = fake
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    integ.HTTP["fn"] = lambda m, u, h, b, f: (403, {"error": {"message": "Calendar API has not been used in project"}})
    sc, _, r = c("POST", "/api/integ/run", {"act": "gcal:sync", "events": [{"title": "x", "date": "2026-11-20"}]})
    assert sc == 502 and r["detail"]["status"] == 403 and "Calendar API" in r["detail"]["message"]
    integ.HTTP["fn"] = fake


def _fresh():
    integ._daily.update({"day": "", "n": {}})
    os.environ.pop("NOTION_OPEN", None)
    os.environ.pop("INTEG_DAILY_MAX", None)


def test_notion_needs_google_login():
    """노션은 팀 키 하나를 같이 쓰므로, 구글 로그인을 마친 브라우저만 실행한다(2026-11-23)."""
    setup_env(True)
    _fresh()
    integ.HTTP["fn"] = fake
    stranger = client()
    sc, _, st = stranger("GET", "/api/integ/status")
    assert st["notion"]["configured"] is True and st["notion"]["connected"] is False and st["notion"]["needs_google"] is True
    CALLS.clear()
    sc, _, r = stranger("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 409 and r["detail"]["needs"] == "google" and not CALLS
    os.environ["NOTION_OPEN"] = "on"          # 시연 직전 스위치
    sc, _, r = stranger("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 200
    _fresh()
    c = client()
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["connected"] is True
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 200


def test_daily_cap_and_duplicate_events():
    setup_env(True)
    _fresh()
    integ.HTTP["fn"] = fake
    c = client()
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    ev = {"act": "gcal:sync", "events": [{"title": "출입증 사전 등록", "date": "2026-11-25"}, {"title": "주차권", "date": "2026-11-26"}]}
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", ev)
    assert sc == 200 and len(CALLS) == 2 and r["skipped"] == 0
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", ev)        # 리허설로 다시 눌러도 겹겹이 쌓이지 않는다
    assert sc == 200 and not CALLS and r["skipped"] == 2 and "이미" in r["result"]
    os.environ["INTEG_DAILY_MAX"] = "2"
    _fresh_n = dict(integ._daily["n"])
    assert _fresh_n.get("gcal:sync") == 2
    sc, _, r = c("POST", "/api/integ/run", ev)
    assert sc == 429 and r["detail"]["limit"] == 2
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs"})    # 작업 종류마다 따로 센다
    assert sc == 200
    _fresh()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print("통과 %d개" % n)
