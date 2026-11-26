"""외부 연동(시연용 테스트 모드) 검사 — 개발 서버를 임시 포트에 띄우고, 구글·노션 API는 가짜 응답으로 바꿔 끼운다.

    python tests/test_integ.py      (또는 pytest)

검사하는 것: 키가 없을 때의 안내 · 구글 로그인 시작(주소·권한·state) · 다른 브라우저의 state 거절 · 토큰 교환 후 연결 상태 ·
캘린더/Gmail/드라이브/노션 실행 요청 모양 · 응답에 토큰이 새지 않음 · 쿠키 없이 실행하면 409 · 연결 끊기.
2026-11-23 연결 유지: 서버 재시작(메모리 비움) 뒤에도 연결 유지 · 쿠키에 토큰 원문 없음 · 고친 쿠키 거절 · 끊으면 쿠키 지움.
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
SLIDES_OFF = [False]
NOTION_STATE = {"revoked": False, "pages": []}
TEAMS_HOOK = "https://prod-00.koreacentral.logic.azure.com/workflows/abc/triggers/manual/paths/invoke?sig=TEAMSSECRET"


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
        out = {"id": "evt12345678", "status": "confirmed", "htmlLink": "https://calendar.google.com/event?eid=x"}
        if "conferenceDataVersion=1" in url:
            out["hangoutLink"] = "https://meet.google.com/abc-defg-hij"
        return 200, out
    if "slides.googleapis.com" in url:
        if SLIDES_OFF[0]:
            return 403, {"error": {"message": "Google Slides API has not been used in project 1 before or it is disabled."}}
        return 200, {"slides": [{"objectId": "p"}]} if method == "GET" else {"replies": []}
    if url.startswith(integ.FIGMA_API):
        return 200, {"comments": [{"id": "1"}, {"id": "2"}]} if url.endswith("/comments") else {"name": "부스 시안 v3", "lastModified": "2026-11-24T10:00:00Z"}
    if url == TEAMS_HOOK:
        return 202, {}
    if "gmail" in url:
        return 200, {"id": "r-draft1234"}
    if "drive/v3" in url:
        return 200, {"id": "folder123", "webViewLink": "https://drive.google.com/drive/folders/folder123"}
    if url == integ.NOTION_TOKEN_URL:
        if body.get("code") != "good-notion":
            return 400, {"error": "invalid_grant"}
        return 200, {"access_token": "ntn_USERSECRET", "workspace_name": "내 워크스페이스", "bot_id": "b1"}
    if url == integ.NOTION_API + "search":
        if NOTION_STATE["revoked"]:
            return 401, {"message": "API token is invalid."}
        return 200, {"results": NOTION_STATE["pages"]}
    if "api.notion.com" in url:
        return 200, {"id": "page", "url": "https://www.notion.so/page"}
    if url == integ.REVOKE_URL:
        return 200, {}
    if url.startswith("https://hooks.slack.com/services/"):
        return 200, {"text": "ok"}
    if url.startswith(integ.BIZ_URL):
        return 200, {"status_code": "OK", "data": [
            {"b_no": "1234567890", "b_stt": "계속사업자", "b_stt_cd": "01", "tax_type": "부가가치세 일반과세자", "end_dt": ""},
            {"b_no": "2222222222", "b_stt": "", "b_stt_cd": "", "tax_type": "국세청에 등록되지 않은 사업자등록번호입니다.", "end_dt": ""}]}
    return 404, {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def client(jar=None):
    jar = jar if jar is not None else http.cookiejar.CookieJar()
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

    os.environ["NOTION_OPEN"] = "on"          # 노션은 시연 스위치가 켜졌을 때만
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "출입증 사전 등록"}, {"text": "주차권", "done": True}], "notes": ["전시 11.25–27"]})
    assert sc == 200 and CALLS[0][2]["Authorization"] == "Bearer ntn_x"
    kids = CALLS[0][3]["children"]
    assert [k["type"] for k in kids] == ["paragraph", "to_do", "to_do", "bulleted_list_item"] and kids[2]["to_do"]["checked"] is True
    os.environ.pop("NOTION_OPEN", None)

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


def keep_value(jar):
    return next((ck.value for ck in jar if ck.name == integ.KEEP_COOKIE), None)


def test_connection_survives_restart():
    setup_env(True)
    integ.HTTP["fn"] = fake
    jar = http.cookiejar.CookieJar()
    c = client(jar)
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    kv = keep_value(jar)
    assert kv and "REFRESH" not in kv and "SECRET" not in kv          # 쿠키에는 암호문만
    assert integ.unseal(kv)["rt"] == "1//REFRESH"

    integ._sessions.clear()                                            # 서버가 잠들었다 깨어남(메모리 비움)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["google"]["connected"] is True and st["google"]["kept"] is True and st["mode"] == "keep"
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs"})
    assert sc == 200 and CALLS[0][3]["grant_type"] == "refresh_token" and CALLS[1][2]["Authorization"] == "Bearer ya29.SECRET2"

    # 다른 서버 키로 만든 쿠키·고친 쿠키는 거절
    assert integ.unseal(kv[:-3] + ("AAA" if kv[-3:] != "AAA" else "BBB")) is None
    os.environ["INTEG_SECRET"] = "other-key"
    assert integ.unseal(kv) is None
    os.environ.pop("INTEG_SECRET")
    integ._sessions.clear()
    req = urllib.request.Request(BASE + "/api/integ/status", headers={"Cookie": integ.KEEP_COOKIE + "=" + kv[:-4] + "abcd"})
    st = json.loads(urllib.request.urlopen(req, timeout=10).read())
    assert st["google"]["connected"] is False

    # 구글에서 권한을 거두면(refresh 실패) 연결·쿠키 모두 정리
    integ._sessions.clear()
    integ.HTTP["fn"] = lambda m, u, h, b, f: (400, {"error": "invalid_grant"}) if u == integ.TOKEN_URL else fake(m, u, h, b, f)
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs"})
    assert sc == 409 and keep_value(jar) is None
    integ.HTTP["fn"] = fake

    # 끊기를 누르면 쿠키도 지운다
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    assert keep_value(jar)
    c("POST", "/api/integ/google/disconnect", {})
    assert keep_value(jar) is None
    integ._sessions.clear()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["google"]["connected"] is False


def _fresh():
    integ._daily.update({"day": "", "n": {}})
    os.environ.pop("NOTION_OPEN", None)
    os.environ.pop("INTEG_DAILY_MAX", None)


def test_notion_only_with_switch():
    """노션은 팀 키 하나를 같이 쓰므로, 시연 스위치(NOTION_OPEN)가 켜졌을 때만 실행한다(2026-11-23)."""
    setup_env(True)
    _fresh()
    integ.HTTP["fn"] = fake
    c = client()
    state = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + state)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["configured"] is True and st["notion"]["connected"] is False and st["notion"]["needs_switch"] is True
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})    # 구글 로그인만으로는 안 됨
    assert sc == 409 and r["detail"]["needs"] == "switch" and not CALLS
    os.environ["NOTION_OPEN"] = "on"
    stranger = client()
    sc, _, r = stranger("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 200
    _fresh()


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
    assert integ._daily["n"].get("gcal:sync") == 1      # 전부 건너뛴 요청은 세지 않는다
    sc, _, r = c("POST", "/api/integ/run", {"act": "gcal:sync", "events": []})
    assert sc == 400 and integ._daily["n"].get("gcal:sync") == 1      # 실패한 요청도 세지 않는다
    os.environ["INTEG_DAILY_MAX"] = "1"
    sc, _, r = c("POST", "/api/integ/run", ev)
    assert sc == 429 and r["detail"]["limit"] == 1
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdrive:docs"})    # 작업 종류마다 따로 센다
    assert sc == 200
    _fresh()


HOOK = "https://hooks.slack.com/services/T000/B000/SECRETHOOK"


def _keys(on=True):
    for k, v in {"SLACK_WEBHOOK_URL": HOOK, "BIZ_API_KEY": "BIZ+SECRET/KEY=="}.items():
        if on:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)
    os.environ.pop("SLACK_OPEN", None)


def test_slack_and_biz_not_configured():
    _keys(False)
    c = client()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["slack"]["configured"] is False and st["biz"]["configured"] is False
    for act in ("slack:share", "biz:check"):
        sc, _, r = c("POST", "/api/integ/run", {"act": act, "lines": ["x"], "nos": ["1234567890"]})
        assert sc == 409 and ("SLACK_WEBHOOK_URL" in r["error"] or "BIZ_API_KEY" in r["error"])


def test_slack_post():
    """Slack: 로그인 없이 서버 웹훅으로 글 1개. [EXPO DESK] 표시, 줄 수·길이 상한, 특수 표기 무력화, 웹훅 주소 비노출(2026-11-23)."""
    _keys(True)
    _fresh()
    integ.HTTP["fn"] = fake
    c = client()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["slack"] == {"configured": True, "connected": True, "needs_switch": False}
    assert HOOK not in json.dumps(st)
    CALLS.clear()
    lines = ["<!channel> 모두 확인 <https://evil.example|여기>"] + ["줄 %d " % i + "가" * 300 for i in range(15)]
    sc, _, r = c("POST", "/api/integ/run", {"act": "slack:share", "title": "오늘 할 일", "lines": lines})
    assert sc == 200 and r["ok"] and len(CALLS) == 1
    m, url, h, body = CALLS[0]
    assert url == HOOK and m == "POST" and body["unfurl_links"] is False
    text = body["text"]
    assert text.startswith("*[EXPO DESK] 오늘 할 일*") and text.count("\n• ") == integ.SLACK_LINES
    assert "<!channel>" not in text and "&lt;!channel&gt;" in text and "<https://" not in text
    assert max(len(x) for x in text.split("\n")) < 260
    assert HOOK not in json.dumps(r) and "SECRETHOOK" not in json.dumps(r)
    sc, _, r = c("POST", "/api/integ/run", {"act": "slack:review", "lines": []})
    assert sc == 400
    os.environ["SLACK_OPEN"] = "off"
    sc, _, st = c("GET", "/api/integ/status")
    assert st["slack"]["connected"] is False and st["slack"]["needs_switch"] is True
    sc, _, r = c("POST", "/api/integ/run", {"act": "slack:share", "lines": ["x"]})
    assert sc == 409 and r["detail"]["needs"] == "switch"
    os.environ.pop("SLACK_OPEN")
    for _ in range(integ.SLACK_DAILY - 1):     # 하루 10번까지
        assert c("POST", "/api/integ/run", {"act": "slack:share", "lines": ["x"]})[0] == 200
    sc, _, r = c("POST", "/api/integ/run", {"act": "slack:share", "lines": ["x"]})
    assert sc == 429 and r["detail"]["limit"] == integ.SLACK_DAILY
    _keys(False)
    _fresh()


def test_biz_check():
    """사업자 상태 조회: 숫자 10자리만·중복 제거·20건 상한, 키는 주소에만(인코딩) 들어가고 응답에는 번호 뒤 5자리와 상태만(2026-11-23)."""
    _keys(True)
    _fresh()
    integ.HTTP["fn"] = fake
    c = client()
    CALLS.clear()
    nos = ["123-45-67890", "1234567890", "222-22-22222", "abc", "12345"] + ["%010d" % (3000000000 + i) for i in range(30)]
    sc, _, r = c("POST", "/api/integ/run", {"act": "biz:check", "nos": nos})
    assert sc == 200 and len(CALLS) == 1
    m, url, h, body = CALLS[0]
    assert url.startswith(integ.BIZ_URL + "?serviceKey=") and "BIZ%2BSECRET%2FKEY%3D%3D" in url
    assert body["b_no"][:2] == ["1234567890", "2222222222"] and len(body["b_no"]) == integ.BIZ_MAX
    rows = r["rows"]
    assert rows[0] == {"no": "***-**-67890", "status": "계속사업자", "ok": True, "tax": "부가가치세 일반과세자", "end": ""}
    assert rows[1]["ok"] is False and "등록되지 않은" in rows[1]["status"]
    assert rows[2]["status"] == "조회 결과 없음"
    dump = json.dumps(r, ensure_ascii=False)
    assert "SECRET" not in dump and "1234567890" not in dump and "serviceKey" not in dump
    sc, _, r = c("POST", "/api/integ/run", {"act": "biz:check", "nos": ["abc", "123"]})
    assert sc == 400
    _keys(False)
    _fresh()


def _google(c):
    """구글 로그인까지 마친 클라이언트."""
    setup_env(True)
    _fresh()
    integ.HTTP["fn"] = fake
    st = connect(c)
    sc, h, _ = c("GET", "/api/integ/google/callback?code=good-code&state=" + st)
    assert sc == 302 and "integ=google" in h["Location"]


def test_google_docs_sheets_slides_meet():
    """2026-11-25 구글 도구 전체: 새 권한 없이(drive.file·calendar.events) 문서·시트·발표 자료·Meet 를 만든다.
    HTML·수식 주입을 막고, 토큰이 응답에 새지 않고, Slides API가 꺼져 있어도 빈 자료는 남는다."""
    c = client()
    _google(c)
    assert set(integ.GNEED.values()) <= set(integ.SCOPES)          # 새 권한을 요구하지 않는다
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdocs:new", "title": "검토 <b>결과</b>", "intro": "요약", "lines": ["<script>alert(1)</script>", "둘째 줄"],
                                            "rows": [["참가사", "서류"], ["A&B", "5/7"]]})
    assert sc == 200 and r["ok"] and len(CALLS) == 1
    m, url, h, body = CALLS[0]
    assert url == integ.UPLOAD_URL and h["Content-Type"].startswith("multipart/related; boundary=") and isinstance(body, bytes)
    txt = body.decode("utf-8")
    assert "application/vnd.google-apps.document" in txt and "[EXPO DESK] 검토 <b>결과</b>" in txt       # 메타데이터(JSON)에는 제목 그대로
    assert "<script>" not in txt and "&lt;script&gt;alert(1)&lt;/script&gt;" in txt and "A&amp;B" in txt
    assert "<h1>[EXPO DESK] 검토 &lt;b&gt;결과&lt;/b&gt;</h1>" in txt
    assert "SECRET" not in json.dumps(r)
    sc, _, r = c("POST", "/api/integ/run", {"act": "gdocs:new", "lines": []})
    assert sc == 400
    CALLS.clear()
    rows = [["참가사", "부스", "메모"], ["=HYPERLINK(\"http://evil\")", "+1", '따옴표 "안"'], ["@x", "-2", "정상"]] + [["줄%d" % i] * 12 for i in range(80)]
    sc, _, r = c("POST", "/api/integ/run", {"act": "gsheets:new", "title": "참가사 현황", "rows": rows})
    assert sc == 200 and r["links"][0]["u"].startswith("https://")
    txt = CALLS[0][3].decode("utf-8")
    csv = txt.split("text/csv; charset=UTF-8\r\n\r\n")[1].split("\r\n--ed")[0].split("\r\n")
    assert "application/vnd.google-apps.spreadsheet" in txt and len(csv) == integ.SHEET_ROWS
    assert csv[1] == '"\'=HYPERLINK(""http://evil"")","\'+1","따옴표 ""안"""' and csv[2].startswith('"\'@x","\'-2"')
    assert csv[3].count(",") == integ.SHEET_COLS - 1
    sc, _, r = c("POST", "/api/integ/run", {"act": "gsheets:new", "rows": [[], "x"]})
    assert sc == 400
    CALLS.clear()
    slides = [{"title": "장표 %d" % i, "lines": ["가", "나"]} for i in range(9)]
    sc, _, r = c("POST", "/api/integ/run", {"act": "gslides:new", "title": "주간 브리핑", "slides": slides})
    assert sc == 200 and r["filled"] is True and len(CALLS) == 3
    assert CALLS[0][3]["mimeType"] == "application/vnd.google-apps.presentation"
    reqs = CALLS[2][3]["requests"]
    assert sum(1 for x in reqs if "createSlide" in x) == integ.SLIDE_MAX and reqs[-1] == {"deleteObject": {"objectId": "p"}}
    SLIDES_OFF[0] = True
    sc, _, r = c("POST", "/api/integ/run", {"act": "gslides:new", "slides": slides[:1]})
    SLIDES_OFF[0] = False
    assert sc == 200 and r["filled"] is False and r["links"][0]["u"] and "has not been used" not in json.dumps(r)
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "gmeet:call", "title": "바이어 상담", "date": "2026-11-26", "time": "15:30"})
    assert sc == 200 and r["links"][0] == {"t": "Meet 열기", "u": "https://meet.google.com/abc-defg-hij"}
    m, url, h, body = CALLS[0]
    assert "sendUpdates=none" in url and "attendees" not in body and body["start"] == {"dateTime": "2026-11-26T15:30:00", "timeZone": "Asia/Seoul"}
    assert body["end"]["dateTime"] == "2026-11-26T16:00:00" and body["conferenceData"]["createRequest"]["conferenceSolutionKey"] == {"type": "hangoutsMeet"}
    for bad in ({"date": "2026-11-26", "time": "25:00"}, {"date": "11/26", "time": "10:00"}):
        assert c("POST", "/api/integ/run", dict(bad, act="gmeet:call"))[0] == 400
    assert client()("POST", "/api/integ/run", {"act": "gdocs:new", "lines": ["x"]})[0] == 409      # 로그인 안 한 브라우저
    setup_env(False)
    _fresh()


def test_teams_and_figma():
    """2026-11-25 Teams(웹훅)·Figma(읽기 전용): 키가 없으면 409, 엉뚱한 주소는 거절, 키·주소 비노출, 멘션·링크 표기 무력화."""
    _fresh()
    integ.HTTP["fn"] = fake
    c = client()
    for k in ("TEAMS_WEBHOOK_URL", "TEAMS_OPEN", "FIGMA_TOKEN", "FIGMA_FILE_KEY"):
        os.environ.pop(k, None)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["teams"]["configured"] is False and st["figma"]["configured"] is False
    assert c("POST", "/api/integ/run", {"act": "teams:share", "lines": ["x"]})[0] == 409
    assert c("POST", "/api/integ/run", {"act": "figma:design"})[0] == 409
    for bad in ("http://prod-00.koreacentral.logic.azure.com/x", "https://evil.example/hook", "https://logic.azure.com.evil.example/x", "https://169.254.169.254/latest"):
        os.environ["TEAMS_WEBHOOK_URL"] = bad
        assert integ.teams_ready() is False
    os.environ["TEAMS_WEBHOOK_URL"] = TEAMS_HOOK
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "teams:share", "title": "오늘 할 일", "lines": ["<at>everyone</at> [여기](https://evil.example)"] + ["줄 %d" % i for i in range(20)]})
    assert sc == 200 and len(CALLS) == 1 and CALLS[0][1] == TEAMS_HOOK
    card = CALLS[0][3]["attachments"][0]["content"]
    texts = [b["text"] for b in card["body"]]
    assert texts[0] == "[EXPO DESK] 오늘 할 일" and len(texts) == integ.SLACK_LINES + 2
    assert "<at>" not in texts[1] and "](" not in texts[1]
    assert "TEAMSSECRET" not in json.dumps(r) and "logic.azure.com" not in json.dumps(r)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["teams"]["connected"] is True and "TEAMSSECRET" not in json.dumps(st)
    os.environ["TEAMS_OPEN"] = "off"
    assert c("POST", "/api/integ/run", {"act": "teams:share", "lines": ["x"]})[0] == 409
    os.environ.pop("TEAMS_OPEN")
    os.environ["FIGMA_TOKEN"] = "figd_SECRETTOKEN"
    os.environ["FIGMA_FILE_KEY"] = "../../v1/me"
    assert integ.figma_ready() is False                      # 파일 키는 영문·숫자만
    os.environ["FIGMA_FILE_KEY"] = "AbCd1234XyZ"
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "figma:design"})
    assert sc == 200 and "부스 시안 v3" in r["result"] and "댓글 2개" in r["result"]
    assert all(x[0] == "GET" for x in CALLS) and CALLS[0][2]["X-Figma-Token"] == "figd_SECRETTOKEN"
    assert "SECRETTOKEN" not in json.dumps(r)
    for k in ("TEAMS_WEBHOOK_URL", "FIGMA_TOKEN", "FIGMA_FILE_KEY"):
        os.environ.pop(k, None)
    _fresh()


def test_notion_oauth():
    """2026-11-26 노션 정식 연결: 내 노션 계정으로 로그인 → 내가 고른 페이지 아래에만 만든다. 스위치 없이 계속 유지,
    토큰 비노출, 구글용 state 와 섞이지 않음, 다른 브라우저는 못 씀, 노션에서 끊기면 쿠키도 지움."""
    setup_env(True)
    _fresh()
    integ.HTTP["fn"] = fake
    NOTION_STATE.update({"revoked": False, "pages": [
        {"id": "db-child", "parent": {"type": "database_id"}},
        {"id": "trashed", "parent": {"type": "workspace"}, "in_trash": True},
        {"id": "page-ok-1", "parent": {"type": "workspace"}},
        {"id": "page-ok-2", "parent": {"type": "page_id"}}]})
    for k in ("NOTION_CLIENT_ID", "NOTION_CLIENT_SECRET"):
        os.environ.pop(k, None)
    c = client()
    sc, _, err = c("GET", "/api/integ/notion/start")
    assert sc == 400 and "NOTION_CLIENT_ID" in err["error"]
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["oauth"] is False and st["notion"]["needs_switch"] is True       # 키가 없으면 예전 방식 그대로

    os.environ.update({"NOTION_CLIENT_ID": "ncid", "NOTION_CLIENT_SECRET": "NSECRET"})
    jar = http.cookiejar.CookieJar()
    c = client(jar)
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"] == {"configured": True, "connected": False, "oauth": True, "mine": False, "workspace": "", "needs_switch": False}
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 409 and r["detail"]["needs"] == "login"

    def start(cl):
        sc, h, _ = cl("GET", "/api/integ/notion/start")
        loc = urllib.parse.urlparse(h["Location"])
        qs = dict(urllib.parse.parse_qsl(loc.query))
        assert sc == 302 and loc.netloc == "api.notion.com" and loc.path == "/v1/oauth/authorize"
        assert qs["client_id"] == "ncid" and qs["owner"] == "user" and qs["redirect_uri"] == "https://demo.example/api/integ/notion/callback"
        assert "NSECRET" not in h["Location"]
        return qs["state"]

    state = start(c)
    other = client()
    sc, h, _ = other("GET", "/api/integ/notion/callback?code=good-notion&state=" + state)      # 다른 브라우저
    assert h["Location"] == "/desk/?integ=expired#apps"
    gstate = connect(c)
    sc, h, _ = c("GET", "/api/integ/notion/callback?code=good-notion&state=" + gstate)         # 구글용 state 를 노션에
    assert h["Location"] == "/desk/?integ=expired#apps"
    state = start(c)
    sc, h, _ = c("GET", "/api/integ/google/callback?code=good-code&state=" + state)            # 노션용 state 를 구글에
    assert h["Location"] == "/desk/?integ=expired#apps"
    state = start(c)
    sc, h, _ = c("GET", "/api/integ/notion/callback?code=bad&state=" + state)
    assert h["Location"] == "/desk/?integ=error#apps"
    state = start(c)
    CALLS.clear()
    sc, h, _ = c("GET", "/api/integ/notion/callback?code=good-notion&state=" + state)
    assert sc == 302 and h["Location"] == "/desk/?integ=notion#apps"
    assert CALLS[0][1] == integ.NOTION_TOKEN_URL and CALLS[0][2]["Authorization"].startswith("Basic ") and CALLS[0][3]["grant_type"] == "authorization_code"
    keep = [x for x in jar if x.name == integ.KEEP_COOKIE][0].value
    assert "ntn_USERSECRET" not in keep and "NSECRET" not in keep

    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["connected"] is True and st["notion"]["mine"] is True and st["notion"]["workspace"] == "내 워크스페이스"
    assert "ntn_USERSECRET" not in json.dumps(st)

    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "출입증"}]})
    assert sc == 200 and r["ok"] and [x[1] for x in CALLS] == [integ.NOTION_API + "search", integ.NOTION_API + "pages"]
    assert all(x[2]["Authorization"] == "Bearer ntn_USERSECRET" for x in CALLS)                 # 팀 키가 아니라 내 토큰
    assert CALLS[1][3]["parent"] == {"page_id": "page-ok-1"}                                    # DB 속·휴지통 페이지는 건너뜀
    assert "ntn_" not in json.dumps(r, ensure_ascii=False)
    CALLS.clear()
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "둘째"}]})
    assert sc == 200 and len(CALLS) == 1                                                       # 고른 자리는 기억

    # 다른 브라우저는 내 노션을 쓰지 못한다
    sc, _, r = other("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 409

    # 서버 재시작(메모리 비움) 뒤에도 쿠키로 유지
    integ._sessions.clear()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["connected"] is True and st["notion"]["workspace"] == "내 워크스페이스"

    # 고친 쿠키는 거절
    bad = client()
    req = urllib.request.Request(BASE + "/api/integ/status", headers={"Cookie": "%s=%s" % (integ.KEEP_COOKIE, keep[:-3] + "AAA")})
    assert json.loads(urllib.request.urlopen(req, timeout=10).read())["notion"]["connected"] is False

    # 고른 페이지가 하나도 없으면 안내
    integ._sessions.clear()
    NOTION_STATE["pages"] = []
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 409 and r["detail"]["needs"] == "page"

    # 구글을 끊어도 노션은 남는다
    gstate = connect(c)
    c("GET", "/api/integ/google/callback?code=good-code&state=" + gstate)
    c("POST", "/api/integ/google/disconnect", {})
    integ._sessions.clear()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["google"]["connected"] is False and st["notion"]["connected"] is True

    # 노션 쪽에서 연결이 끊겼으면(401) 쿠키도 지우고 다시 연결하라고 안내
    NOTION_STATE["revoked"] = True
    sc, _, r = c("POST", "/api/integ/run", {"act": "notion:tasks", "todos": [{"text": "x"}]})
    assert sc == 409 and r["detail"]["needs"] == "login"
    integ._sessions.clear()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["connected"] is False

    # 끊기
    NOTION_STATE.update({"revoked": False, "pages": [{"id": "page-ok-1", "parent": {"type": "workspace"}}]})
    state = start(c)
    c("GET", "/api/integ/notion/callback?code=good-notion&state=" + state)
    sc, _, r = c("POST", "/api/integ/notion/disconnect", {})
    assert sc == 200
    integ._sessions.clear()
    sc, _, st = c("GET", "/api/integ/status")
    assert st["notion"]["connected"] is False
    for k in ("NOTION_CLIENT_ID", "NOTION_CLIENT_SECRET"):
        os.environ.pop(k, None)
    _fresh()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print("통과 %d개" % n)
