"""HTTP 없이 API를 부르는 진입점 — 브라우저 안(Pyodide) 정적 데모와 테스트에서 쓴다.

    from backend.inproc import dispatch
    dispatch("GET", "/api/health")                      -> '{"status": 200, "body": {...}}'
    dispatch("POST", "/api/ask", '{"question": "...", "event_id": "sourcing2026"}')

devserver.py의 ROUTES 표를 그대로 쓰므로 경로·인자 처리가 서버와 같다. 응답은 JSON 문자열(status + body) — Pyodide에서
JS로 넘길 때 객체 변환 비용을 피하려고 문자열로 돌려준다. 파일 업로드(multipart)는 지원하지 않는다.
"""
import json
import re
import traceback
from urllib.parse import parse_qs, unquote, urlparse

from .core.errors import ApiError
from .devserver import ROUTES, get_service


def dispatch(method: str, url: str, body=None) -> str:
    u = urlparse(url)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    p = unquote(u.path)
    try:
        if isinstance(body, str):
            b = json.loads(body) if body.strip() else {}
        else:
            b = body or {}
        if not isinstance(b, dict):
            return json.dumps({"status": 400, "body": {"error": "본문은 JSON 객체여야 합니다.", "detail": None}}, ensure_ascii=False)
        for m, pat, fn in ROUTES:
            if m != method:
                continue
            mm = re.fullmatch(pat, p)
            if mm:
                return json.dumps({"status": 200, "body": fn(get_service(), mm.groups(), q, b)}, ensure_ascii=False, default=str)
        return json.dumps({"status": 404, "body": {"error": "없는 API 경로입니다.", "detail": {"path": p}}}, ensure_ascii=False)
    except ApiError as e:
        return json.dumps({"status": e.status, "body": e.body()}, ensure_ascii=False, default=str)
    except Exception as e:  # noqa: BLE001 — 형식만 맞춰 돌려주고 자취를 남긴다
        return json.dumps({"status": 500, "body": {"error": "서버 오류가 발생했습니다.", "detail": type(e).__name__ + ": " + traceback.format_exc()[-600:]}},
                          ensure_ascii=False)
