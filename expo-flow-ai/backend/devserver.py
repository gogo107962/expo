"""패키지 설치 없이 바로 돌려보는 개발용 서버 (파이썬 표준 라이브러리만 사용).

실행: python -m backend.devserver   → http://127.0.0.1:8000
FastAPI 서버(backend/app.py)와 같은 API·같은 로직(core/service.py)을 쓴다.
"""
import json
import mimetypes
import os
import re
import sys
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .core.service import ROOT, Service

FRONT = os.path.join(ROOT, "frontend")
svc = Service()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        if p == "/api/events":
            return self._json(svc.events())
        if p == "/api/documents":
            return self._json(svc.documents())
        if p == "/api/stats":
            return self._json(svc.stats())
        if p == "/api/conflicts":
            return self._json(svc.conflicts(q.get("event_id", "")))
        if p == "/api/page":
            return self._json(svc.page(q.get("doc_id"), int(q.get("page", 0))))
        if p == "/api/questions":
            return self._json(svc.questions(q.get("status")))
        if p == "/api/notices":
            return self._json(svc.notices(q.get("event_id")))
        if p == "/api/event_info":
            return self._json(svc.event_info(q.get("event_id")))
        m = re.match(r"^/api/questions/(\d+)/draft$", p)
        if m:
            return self._json(svc.draft_answer(int(m.group(1))))
        return self._static(p)

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/api/documents/upload":
            return self._upload()
        data = json.loads(self._body() or b"{}")
        if p == "/api/ask":
            return self._json(svc.ask(data["question"], data["event_id"]))
        if p == "/api/checklist":
            return self._json(svc.checklist(data["event_id"], data.get("profile", {}), data.get("today")))
        if p == "/api/notices":
            return self._json(svc.add_notice(data["event_id"], data["title"], data["body"], data.get("author", "사무국")))
        m = re.match(r"^/api/questions/(\d+)/approve$", p)
        if m:
            return self._json(svc.approve(int(m.group(1)), data["answer"], data.get("answered_by", "사무국")))
        return self._json({"error": "not found"}, 404)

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
            return self._json({"error": "파일이 없습니다."}, 400)
        return self._json(svc.upload_pdf(file_name, file_data, fields.get("title", file_name),
                                         fields.get("event_id", "uploaded"), fields.get("event", ""),
                                         fields.get("doc_type", "참가업체 매뉴얼")))

    def _static(self, p):
        if p in ("", "/"):
            p = "/index.html"
        path = os.path.normpath(os.path.join(FRONT, p.lstrip("/")))
        if not path.startswith(FRONT) or not os.path.isfile(path):
            return self._json({"error": "not found"}, 404)
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(path)[0] or "application/octet-stream") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    port = int(os.environ.get("PORT", "8000"))
    print(f"EXPO FLOW AI devserver → http://127.0.0.1:{port}  (LLM: {svc.stats()['llm']})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
