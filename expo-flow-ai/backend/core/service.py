"""서버 종류(FastAPI / 표준 라이브러리)와 무관한 서비스 계층.

데이터 원본은 expo.db(지식 DB, 읽기 전용)다. 사용자가 만드는 데이터(질문함·공지·승인 FAQ·업로드 문서)는
expoflow.db(store.py)와 data/uploaded에 두고, 서버가 켜질 때 검색 색인에 덧붙인다.
"""
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import date

from . import checklist, conflicts, qa, rules
from .db import KnowledgeDB
from .errors import BadRequest, NotFound
from .index import Index
from .store import Store

MAX_QUESTION_CHARS = 500
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")


class Service:
    def __init__(self, db_path=None, knowledge_db=None):
        self.db = KnowledgeDB(knowledge_db)
        self.index = Index()
        self.index.add_db_chunks(self.db.chunks_for_index())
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
        # 규칙 파일은 충돌 자동 탐지용 topics(별칭)만 쓴다. 항목·가격·충돌은 DB에서.
        self.topics = {}
        rdir = os.path.join(DATA, "rules")
        for name in os.listdir(rdir):
            with open(os.path.join(rdir, name), encoding="utf-8") as f:
                r = json.load(f)
                self.topics[r["event_id"]] = r.get("topics", [])
        self._conf_cache = {}
        self._events = {e["event_id"]: e for e in self.db.events()}

    # ----- 검증 도우미 -----
    def _event(self, event_id, need_rules=False):
        ev = self._events.get(event_id or "")
        if not ev:
            raise NotFound(f"등록되지 않은 행사입니다: {event_id!r}", {"known": sorted(self._events)})
        if need_rules and not ev["has_rules"]:
            raise BadRequest("이 행사는 아직 판정 규칙이 등록되지 않았습니다.", {"event_id": event_id})
        return ev

    @staticmethod
    def _today(today):
        if not today:
            return None
        try:
            return date.fromisoformat(today).isoformat()
        except ValueError:
            raise BadRequest("today는 YYYY-MM-DD 형식이어야 합니다.", {"today": today})

    @staticmethod
    def _text(value, name, max_len):
        v = (value or "").strip()
        if not v:
            raise BadRequest(f"{name}이(가) 비어 있습니다.")
        if len(v) > max_len:
            raise BadRequest(f"{name}은(는) {max_len}자 이하여야 합니다.", {"length": len(v)})
        return v

    def _conditions(self, event_id, conditions):
        clean, errors = rules.coerce_conditions(conditions or {}, self.db.conditions(event_id))
        if errors:
            raise BadRequest("조건 값 형식이 맞지 않습니다.", {"errors": errors})
        return clean

    def health(self):
        bi = self.db.build_info()
        return {"ok": True, "version": "0.3", "knowledge_db": {"built_at": bi.get("built_at"), "documents": int(bi.get("rows.documents") or 0), "chunks": int(bi.get("rows.chunks") or 0)},
                "chunks_indexed": len(self.index.chunks), "events": sorted(self._events),
                "llm": "on" if (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")) else "off (추출형 답변)"}

    # ----- 공통 -----
    def events(self):
        counts = {}
        for d in self.db.q("SELECT event_scope, COUNT(*) n FROM documents GROUP BY event_scope"):
            counts[d["event_scope"]] = d["n"]
        out = []
        for e in self.db.events():
            if e["event_id"] not in counts:
                continue
            out.append({"event_id": e["event_id"], "event": e["name"], "has_checklist": bool(e["has_rules"]),
                        "period": f"{e['period_start']} ~ {e['period_end']}" if e.get("period_start") else None,
                        "role": "플랫폼 공통 규정" if e["event_id"] == "coex" else ("지난 회차" if e["event_id"] == "sourcing2025" else "행사"),
                        "documents": counts[e["event_id"]]})
        return out

    def documents(self, event_id=None):
        if event_id:
            self._event(event_id)
        rows = self.db.documents(event_id)
        out = [{"doc_id": d["doc_id"], "title": d["title"], "short": d["title"], "event_id": d["event_scope"], "doc_type": d["doc_type"],
                "audience": d["audience"], "source_url": d["source_url"], "source_posted": d["source_posted"], "version": d["source_version"],
                "validation_status": d["validation_status"], "superseded_by": d["superseded_by"], "chunks": d["chunks"], "note": d["note"]}
               for d in rows]
        for d in self.index.docs.values():   # 업로드·공지·승인 FAQ
            out.append({"doc_id": d["doc_id"], "title": d["title"], "short": d.get("short", d["title"]), "event_id": d["event_id"],
                        "doc_type": d.get("doc_type"), "pages": len(d["pages"]), "publisher": d.get("publisher"), "note": d.get("note"),
                        "validation_status": "미검수(사용자 입력)"})
        return out

    def conflicts(self, event_id):
        """DB에 확정된 충돌(사람이 정리) + 업로드·공지 문서에서 자동 탐지한 후보."""
        self._event(event_id)
        if event_id not in self._conf_cache:
            fixed = [{**c, "origin": "DB(검수됨)"} for c in self.db.conflicts(event_id)]
            topics = self.topics.get(event_id, [])
            auto = conflicts.detect(self.index, event_id, topics) if topics and self.index.docs else []
            self._conf_cache[event_id] = fixed + [{**c, "origin": "자동 후보(확정 전)"} for c in auto]
        return self._conf_cache[event_id]

    # ----- 참가기업 -----
    def ask(self, question, event_id, record=True, include_archive=False, session=None):
        import time
        t0 = time.time()
        self._event(event_id)
        question = self._text(question, "질문", MAX_QUESTION_CHARS)
        topics = self.topics.get(event_id, [])
        res = qa.answer(self.index, question, event_id, self.conflicts(event_id), topics, include_archive=include_archive)
        # 충돌은 두 경로로만 붙인다 (검색된 청크 어딘가에 값이 있다는 이유만으로는 붙이지 않는다 — 모든 답이 '확인 필요'가 되는 것을 막음)
        #  1) 질문 자체가 충돌 주제를 가리킴 (예: '부대시설 사용 신청서 필수인가요' → facility_level)
        #  2) 답에 실제로 인용한 문장 안에 충돌 값(출처 인용문)이 들어 있음
        extra = list(self.db.conflicts_for_question(event_id, question))
        ids = {c["conflict_id"] for c in extra}
        used_text = " ".join(e.get("sentence", "") for e in res.get("evidence", [])) + " " + (res.get("answer") or "")
        used_docs = {e.get("doc_id") for e in res.get("evidence", [])}
        if used_docs:
            for c in self.db.conflicts_for_chunks([{"doc_id": d, "content": used_text} for d in used_docs if d]):
                if c["conflict_id"] not in ids:
                    extra.append(c); ids.add(c["conflict_id"])
        seen = {c.get("conflict_id") or c["topic"] for c in res.get("conflicts", [])}
        for c in extra:
            if c["conflict_id"] not in seen:
                res["conflicts"].append({**c, "origin": "DB(검수됨)"})
        if res["conflicts"] and res["status"] == "근거 있음":
            res["status"] = "사무국 확인 필요"
            res["answer"] += "\n\n⚠ 관련 항목의 값이 공식 문서마다 다릅니다. 임의로 고르지 않으니 아래 출처를 보고 사무국에 확인하세요."
        if res["status"] == "확인 필요" and record:
            res["question_id"] = self.store.add_question(event_id, question)
        res["elapsed_ms"] = int((time.time() - t0) * 1000)
        if record:
            res["log_id"] = self.store.log_ask(event_id, question, res, res["elapsed_ms"], session)
        return res

    def feedback(self, log_id, feedback, note=None):
        if feedback not in ("ok", "wrong", "partial"):
            raise BadRequest("feedback는 ok / wrong / partial 중 하나여야 합니다.", {"feedback": feedback})
        if not self.store.feedback(int(log_id), feedback, (note or "")[:500] or None):
            raise NotFound("기록이 없습니다.", {"log_id": log_id})
        return {"ok": True}

    def ask_log(self, event_id=None, limit=200):
        if event_id:
            self._event(event_id)
        return {"stats": self.store.ask_stats(event_id), "rows": self.store.ask_log(event_id, min(int(limit or 200), 1000))}

    def judge(self, event_id, conditions=None, plan_text=None, today=None):
        self._event(event_id, need_rules=True)
        today = self._today(today)
        conditions = self._conditions(event_id, conditions)
        extracted = {}
        if plan_text:
            plan_text = self._text(plan_text, "계획 문장", 2000)
            extracted, why = rules.extract_conditions(plan_text, self.db.conditions(event_id))
            for k, v in extracted.items():
                conditions.setdefault(k, v)
            extracted = {k: {"value": v, "because": why.get(k)} for k, v in extracted.items()}
        res = checklist.judge(self.db, event_id, conditions, today)
        res["extracted_conditions"] = extracted
        res["condition_defs"] = self.db.conditions(event_id)
        return res

    def checklist(self, event_id, profile, today=None):
        self._event(event_id, need_rules=True)
        return checklist.build(self.db, event_id, self._conditions(event_id, profile), self._today(today))

    def items(self, event_id):
        """행사 제출 항목 전체(조건식·근거·마감 사실/충돌). 판정 전 '무엇이 있는지' 보여줄 때 쓴다."""
        self._event(event_id, need_rules=True)
        out = []
        for it in self.db.items(event_id):
            out.append({"id": it["item_id"], "name": it["name"], "level": it["level"], "phase": it["phase"], "condition": it["condition_expr"],
                        "where": it["where_to_submit"], "role": it["submitter_role"], "note": it["note"], "form_id": it["form_id"],
                        "evidence": it["evidence"],
                        "deadline": ({"status": it["deadline_conflict"]["status"], "candidates": it["deadline_conflict"]["values"]} if it["deadline_conflict"]
                                     else {"date": it["deadline"]["value_norm"], "raw": it["deadline"]["value_raw"]} if it["deadline"] else None)})
        return out

    def conditions(self, event_id):
        self._event(event_id, need_rules=True)
        return self.db.conditions(event_id)

    def forms(self, event_id=None, item_id=None):
        if event_id:
            self._event(event_id)
        rows = self.db.forms(event_id)
        if item_id:
            rows = [r for r in rows if r.get("related_item") == item_id]
        return rows

    def chunk(self, chunk_id):
        c = self.db.chunk(chunk_id)
        if not c:
            raise NotFound("청크가 없습니다.", {"chunk_id": chunk_id})
        return c

    def eval_summary(self):
        """최근 평가 실행 결과(행사·세트별 최신 1건)."""
        rows = self.db.q("SELECT run_id, at, config AS summary FROM eval_runs ORDER BY at DESC")
        latest = {}
        for r in rows:
            sm = json.loads(r["summary"])
            key = (sm.get("event"), sm.get("set"))
            if key not in latest:
                latest[key] = {"run_id": r["run_id"], "at": r["at"], **sm}
        return sorted(latest.values(), key=lambda x: (x["event"] or "", x["set"] or ""))

    # ----- 사무국 -----
    def questions(self, status=None):
        return self.store.list_questions(status)

    def draft_answer(self, qid):
        q = next((x for x in self.store.list_questions() if x["id"] == qid), None)
        if not q:
            raise NotFound("질문이 없습니다.", {"qid": qid})
        hits = self.index.search(q["question"], event_id=q["event_id"], k=3)
        return {"question": q, "related": [{"doc_id": h["doc_id"], "title": h["title"], "page": h.get("page"), "heading_path": h.get("heading_path"),
                                            "text": h["text"][:300], "score": h["score"]} for h in hits]}

    def approve(self, qid, answer, answered_by="사무국"):
        q = next((x for x in self.store.list_questions() if x["id"] == qid), None)
        if not q:
            raise NotFound("질문이 없습니다.", {"qid": qid})
        answer = self._text(answer, "답변", 4000)
        self.store.approve(qid, answer, (answered_by or "사무국").strip()[:50])
        self._refresh_derived()
        return {"ok": True}

    def event_info(self, event_id):
        ev = self._event(event_id)
        deadlines = []
        for it in (self.db.items(event_id) if ev["has_rules"] else []):
            if it["deadline_conflict"]:
                c = it["deadline_conflict"]
                deadlines.append({"name": it["name"], "level": it["level"], "deadline": None, "candidates": c["values"],
                                  "status": c["status"], "sources": c["sources"]})
            elif it["deadline"]:
                d = it["deadline"]
                deadlines.append({"name": it["name"], "level": it["level"], "deadline": d["value_norm"], "status": d["validation_status"],
                                  "sources": [{"doc_id": d["doc_id"], "title": d["ref_title"], "loc": d["loc"], "quote": d["quote"]}]})
        deadlines.sort(key=lambda x: x["deadline"] or "9999")
        return {"event_id": event_id, "event": ev["name"], "period": f"{ev['period_start']} ~ {ev['period_end']}" if ev.get("period_start") else None,
                "venue": ev.get("venue"), "hall": ev.get("hall"), "organizer": ev.get("organizer"), "ems": {"url": ev.get("ems_url")},
                "deadlines": deadlines, "conflicts": len(self.db.conflicts(event_id, include_platform=False))}

    def notices(self, event_id):
        return self.store.list_notices(event_id)

    def add_notice(self, event_id, title, body, author="사무국"):
        self._event(event_id)
        title = self._text(title, "제목", 200)
        body = self._text(body, "본문", 5000)
        nid = self.store.add_notice(event_id, title, body, (author or "사무국").strip()[:50])
        self._refresh_derived()
        return {"ok": True, "id": nid, "indexed": True}

    def _refresh_derived(self):
        self.index.docs = {k: v for k, v in self.index.docs.items() if not k.startswith(("approved-faq-", "notice-"))}
        for d in self.store.approved_faq_docs() + self.store.notice_docs():
            self.index.add_document(d, rebuild=False)
        self.index.rebuild()
        self._conf_cache.clear()

    def upload_pdf(self, filename, data: bytes, title, event_id, event_name, doc_type):
        self._event(event_id)
        title = self._text(title, "문서 제목", 200)
        if not (filename or "").lower().endswith(".pdf") or not data[:5] == b"%PDF-":
            raise BadRequest("PDF 파일만 업로드할 수 있습니다.", {"filename": filename})
        if len(data) > MAX_UPLOAD_BYTES:
            raise BadRequest("파일이 너무 큽니다(20MB 이하).", {"bytes": len(data)})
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
            raise BadRequest("텍스트를 추출할 수 없는 PDF입니다(이미지로만 된 문서는 OCR이 필요합니다).", {"skipped": skipped})
        doc_id = re.sub(r"[^a-zA-Z0-9가-힣_-]+", "-", f"{event_id}-{title}")[:50] + "-" + uuid.uuid4().hex[:6]
        doc = {"doc_id": doc_id, "title": title, "event": event_name, "event_id": event_id, "year": 2026,
               "doc_type": doc_type, "publisher": "업로드", "note": f"원본 파일: {filename} · 미검수", "pages": pages}
        with open(os.path.join(DATA, "uploaded", doc_id + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        self.index.add_document(doc)
        self._conf_cache.pop(event_id, None)
        return {"ok": True, "doc_id": doc_id, "pages_indexed": len(pages), "pages_skipped": skipped}

    def page(self, doc_id, page):
        title = self.index.docs.get(doc_id, {}).get("title")
        if title is None:
            d = self.db.one("SELECT title FROM documents WHERE doc_id=?", doc_id)
            if not d:
                raise NotFound("문서가 없습니다.", {"doc_id": doc_id})
            title = d["title"]
        return {"doc_id": doc_id, "page": page, "text": self.index.page_text(doc_id, page), "title": title}

    def stats(self):
        s = self.index.stats()
        s["llm"] = "on" if (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")) else "off (추출형 답변)"
        s["open_questions"] = len(self.store.list_questions("open"))
        s["knowledge_db"] = self.db.build_info()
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
