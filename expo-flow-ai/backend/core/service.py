"""서버 종류(FastAPI / 표준 라이브러리)와 무관한 서비스 계층."""
import json
import os
import re
import subprocess
import tempfile
import uuid

from . import checklist, conflicts, qa
from .index import Index
from .store import Store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")


class Service:
    def __init__(self, db_path=None):
        self.index = Index()
        self.index.load_dir(os.path.join(DATA, "raw"))
        up = os.path.join(DATA, "uploaded")
        os.makedirs(up, exist_ok=True)
        for name in os.listdir(up):
            if name.endswith(".json"):
                with open(os.path.join(up, name), encoding="utf-8") as f:
                    self.index.add_document(json.load(f), rebuild=False)
        self.store = Store(db_path or os.path.join(DATA, "expoflow.db"))
        for d in self.store.approved_faq_docs() + self.store.notice_docs():
            self.index.add_document(d, rebuild=False)
        self.index.rebuild()
        self.rules = {}
        rdir = os.path.join(DATA, "rules")
        for name in os.listdir(rdir):
            with open(os.path.join(rdir, name), encoding="utf-8") as f:
                r = json.load(f)
                self.rules[r["event_id"]] = r
        self._conf_cache = {}

    # ----- 공통 -----
    def events(self):
        out = []
        for e in self.index.events():
            if e["event_id"].startswith("faq-"):
                continue
            r = self.rules.get(e["event_id"])
            out.append({**e, "has_checklist": bool(r), "period": r["period"] if r else None,
                        "role": "플랫폼 공통 규정" if e["event_id"] == "coex" else "행사"})
        return out

    def documents(self):
        return [{"doc_id": d["doc_id"], "title": d["title"], "short": d.get("short", d["title"]), "event_id": d["event_id"], "doc_type": d.get("doc_type"),
                 "pages": len(d["pages"]), "publisher": d.get("publisher"), "note": d.get("note")}
                for d in self.index.docs.values()]

    def conflicts(self, event_id):
        if event_id not in self._conf_cache:
            topics = self.rules.get(event_id, {}).get("topics", [])
            self._conf_cache[event_id] = conflicts.detect(self.index, event_id, topics) if topics else []
        return self._conf_cache[event_id]

    # ----- 참가기업 -----
    def ask(self, question, event_id, record=True):
        topics = self.rules.get(event_id, {}).get("topics", [])
        res = qa.answer(self.index, question, event_id, self.conflicts(event_id), topics)
        if res["status"] == "확인 필요" and record:
            res["question_id"] = self.store.add_question(event_id, question)
        return res

    def checklist(self, event_id, profile, today=None):
        r = self.rules.get(event_id)
        if not r:
            return {"error": "이 행사는 아직 체크리스트 규칙이 등록되지 않았습니다."}
        return checklist.build(r, profile, today)

    # ----- 사무국 -----
    def questions(self, status=None):
        return self.store.list_questions(status)

    def draft_answer(self, qid):
        """질문함 질문에 대해 사무국이 참고할 답변 초안(가까운 근거)을 만든다."""
        q = next((x for x in self.store.list_questions() if x["id"] == qid), None)
        if not q:
            return {"error": "질문이 없습니다."}
        hits = self.index.search(q["question"], event_id=q["event_id"], k=3)
        return {"question": q, "related": [{"doc_id": h["doc_id"], "title": h["title"], "page": h["page"], "text": h["text"][:300],
                                            "score": h["score"]} for h in hits]}

    def approve(self, qid, answer, answered_by="사무국"):
        self.store.approve(qid, answer, answered_by)
        self._refresh_derived()
        return {"ok": True}

    def event_info(self, event_id):
        """행사 첫 화면용 개요: 규칙 파일에 구조화한 값만 쓰고, 항목마다 근거 쪽을 함께 준다."""
        r = self.rules.get(event_id)
        if not r:
            return {"event_id": event_id, "error": "행사 개요가 아직 등록되지 않았습니다."}
        deadlines = sorted(({"name": i["name"], "deadline": i["deadline"], "level": i["level"], "pages": i["pages"]}
                            for i in r["items"] if i.get("deadline")), key=lambda x: x["deadline"])
        return {"event_id": event_id, "event": r["event"], "period": r["period"], "source_doc": r["source_doc"],
                "period_page": r.get("period_source_page"), "ems": r["ems"], "deadlines": deadlines}

    def notices(self, event_id):
        return self.store.list_notices(event_id)

    def add_notice(self, event_id, title, body, author="사무국"):
        nid = self.store.add_notice(event_id, title, body, author)
        self._refresh_derived()
        return {"ok": True, "id": nid, "indexed": True}

    def _refresh_derived(self):
        """승인 FAQ·공지처럼 화면에서 만들어지는 문서를 다시 색인한다."""
        self.index.docs = {k: v for k, v in self.index.docs.items() if not k.startswith(("faq-", "notice-"))}
        for d in self.store.approved_faq_docs() + self.store.notice_docs():
            self.index.add_document(d, rebuild=False)
        self.index.rebuild()
        self._conf_cache.clear()

    def upload_pdf(self, filename, data: bytes, title, event_id, event_name, doc_type):
        """PDF 업로드 → 쪽별 텍스트 추출 → 색인. 이미지만 있는 쪽은 건너뛰고 알려준다."""
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(data)
            path = f.name
        pages, skipped = [], []
        try:
            n = _page_count(path)
            for p in range(1, n + 1):
                t = _pdf_page_text(path, p)
                if len(t.replace(" ", "")) > 40:
                    pages.append({"page": p, "text": t})
                else:
                    skipped.append(p)
        finally:
            os.unlink(path)
        if not pages:
            return {"error": "텍스트를 추출할 수 없는 PDF입니다(이미지로만 된 문서는 OCR이 필요합니다).", "skipped": skipped}
        doc_id = re.sub(r"[^a-zA-Z0-9가-힣_-]+", "-", f"{event_id}-{title}")[:50] + "-" + uuid.uuid4().hex[:6]
        doc = {"doc_id": doc_id, "title": title, "event": event_name, "event_id": event_id, "year": 2026,
               "doc_type": doc_type, "publisher": "업로드", "note": f"원본 파일: {filename}", "pages": pages}
        with open(os.path.join(DATA, "uploaded", doc_id + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        self.index.add_document(doc)
        self._conf_cache.pop(event_id, None)
        return {"ok": True, "doc_id": doc_id, "pages_indexed": len(pages), "pages_skipped": skipped}

    def page(self, doc_id, page):
        return {"doc_id": doc_id, "page": page, "text": self.index.page_text(doc_id, page),
                "title": self.index.docs.get(doc_id, {}).get("title")}

    def stats(self):
        s = self.index.stats()
        s["llm"] = "on" if (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")) else "off (추출형 답변)"
        s["open_questions"] = len(self.store.list_questions("open"))
        return s


def _page_count(path):
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages)
    except Exception:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        return int(m.group(1)) if m else 0


def _pdf_page_text(path, p):
    try:
        out = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), "-layout", path, "-"],
                             capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            return re.sub(r"\s+", " ", out.stdout).strip()
    except FileNotFoundError:
        pass
    from pypdf import PdfReader
    return re.sub(r"\s+", " ", PdfReader(path).pages[p - 1].extract_text() or "").strip()
