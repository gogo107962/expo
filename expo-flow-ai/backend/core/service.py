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

from . import basics, checklist, conflicts, embed, glossary, llm, qa, rules, spell, talk
from .db import KnowledgeDB
from .errors import BadRequest, NotFound
from .index import Index
from .store import Store

MAX_QUESTION_CHARS = 500


def _jloads(v):
    try:
        return json.loads(v) if isinstance(v, str) else v
    except ValueError:
        return v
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
        self._overview = {}      # 행사별 '행사 정보' 표(basics.overview) — 처음 물을 때 찾아 둔다
        self._events = {e["event_id"]: e for e in self.db.events()}
        self.index.set_event_halls(self._events.values())
        if embed.default_on():      # 임베딩을 켠 서버: 첫 질문이 느리지 않게 모델을 뒤에서 미리 올린다(실패하면 키워드 검색으로 계속)
            import threading
            threading.Thread(target=lambda: self.index.search("전시 준비", hybrid=None), daemon=True).start()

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
        except (ValueError, TypeError):      # 글이 아닌 값(숫자 등)도 400으로 돌려준다
            raise BadRequest("today는 YYYY-MM-DD 형식이어야 합니다.", {"today": today})

    @staticmethod
    def _text(value, name, max_len):
        if value is not None and not isinstance(value, str):
            raise BadRequest(f"{name}은(는) 글자여야 합니다.", {"type": type(value).__name__})
        v = (value or "").strip()
        if not v:
            raise BadRequest(f"{name}이(가) 비어 있습니다.")
        if len(v) > max_len:
            raise BadRequest(f"{name}은(는) {max_len}자 이하여야 합니다.", {"length": len(v)})
        return v

    def _conditions(self, event_id, conditions):
        if conditions is not None and not isinstance(conditions, dict):
            raise BadRequest("조건은 {조건키: 값} 꼴이어야 합니다.", {"type": type(conditions).__name__})
        clean, errors = rules.coerce_conditions(conditions or {}, self.db.conditions(event_id))
        if errors:
            raise BadRequest("조건 값 형식이 맞지 않습니다.", {"errors": errors})
        return clean

    def health(self):
        bi = self.db.build_info()
        return {"ok": True, "version": "0.9", "knowledge_db": {"built_at": bi.get("built_at"), "documents": int(bi.get("rows.documents") or 0), "chunks": int(bi.get("rows.chunks") or 0)},
                "chunks_indexed": len(self.index.chunks), "events": sorted(self._events),
                "llm": llm.label(), "llm_status": llm.status(),
                "ai_features": {"precheck": llm.enabled() and llm.feature_on("precheck"), "mail": llm.enabled() and llm.feature_on("mail")},      # 2026-11-19 롤백 스위치 상태(AI_PRECHECK·AI_MAIL)
                "search": self._search_mode(), "embeddings": embed.status()}

    def _search_mode(self):
        """지금 질문 검색에 쓰는 방식(화면·health 표시용)."""
        if not embed.default_on():
            return "bm25 (키워드)"
        st = embed.status()
        if st["error"] or not st["model_files"]:
            return "bm25 (키워드) — 임베딩 켜짐 설정이지만 쓸 수 없음: " + (st["error"] or "모델 파일 없음")
        return "hybrid (키워드 + 임베딩)" if self.index.hybrid_ready() else "bm25 (키워드) — 벡터 저장소 없음"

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

    # Library 분류: 문서 종류(doc_type)·제목으로 6갈래. 원문 분류 체계는 바꾸지 않고 화면용 묶음만 붙인다.
    LIB_CATEGORIES = ["공지·일정", "신청 안내·서식", "매뉴얼·규정·FAQ", "행사 정보", "코엑스 시설·도면", "기타"]

    @staticmethod
    def _lib_category(d):
        t, title, scope = d.get("doc_type") or "", d.get("title") or "", d.get("event_id") or ""
        if t in ("공지", "게시판") or any(k in title for k in ("일정", "사전등록일", "장치공사일", "전시일", "철거일", "공지")):
            return "공지·일정"
        if t in ("신청서 양식", "주의사항·확인서 양식") or any(k in title for k in ("신청", "신고", "서약")):
            return "신청 안내·서식"
        if t in ("매뉴얼", "규정", "전시장 규정", "안내서", "가이드", "가이드라인", "FAQ", "승인 FAQ", "요율표"):
            return "매뉴얼·규정·FAQ"
        if scope == "coex" and t in ("시설 안내", "도면", "전시홀 정보", "배치도"):
            return "코엑스 시설·도면"
        if t in ("전시회 정보", "부스 정보", "배치도", "협력업체", "전시홀 정보"):
            return "행사 정보"
        return "기타"

    def documents(self, event_id=None, q=None, category=None, include_hidden=False):
        """문서 목록. q=키워드(제목·주제·본문), category=Library 분류. 검색 제외 문서(superseded·겹침)는 include_hidden일 때만."""
        if event_id:
            self._event(event_id)
        rows = self.db.documents(event_id)
        origs = self.originals()
        out = [{"doc_id": d["doc_id"], "title": d["title"], "short": d["title"], "event_id": d["event_scope"], "doc_type": d["doc_type"],
                "audience": d["audience"], "topics": d.get("topics"), "source_url": d["source_url"], "source_posted": d["source_posted"], "version": d["source_version"],
                "validation_status": d["validation_status"], "superseded_by": d["superseded_by"], "chunks": d["chunks"], "note": d["note"],
                "chunks_searchable": d["chunks_searchable"], "original": d["doc_id"] in origs,
                "hidden": bool(d["superseded_by"]) or not d["chunks_searchable"]}   # 검색 대상 청크가 없으면 Library 기본 목록에서 숨김
               for d in rows]
        for d in self.index.docs.values():   # 업로드·공지·승인 FAQ
            out.append({"doc_id": d["doc_id"], "title": d["title"], "short": d.get("short", d["title"]), "event_id": d["event_id"],
                        "doc_type": d.get("doc_type"), "pages": len(d["pages"]), "publisher": d.get("publisher"), "note": d.get("note"),
                        "validation_status": "미검수(사용자 입력)", "hidden": False})
        for d in out:
            d["category"] = self._lib_category(d)
            o = origs.get(d["doc_id"])
            if o:   # Library 카드에서 바로 열 수 있게 파일명·확장자도 준다
                d["original_name"] = o.get("name")
                d["original_ext"] = os.path.splitext(o.get("file") or "")[1].lstrip(".").lower()
        if not include_hidden:
            out = [d for d in out if not d["hidden"]]
        if category:
            out = [d for d in out if d["category"] == category]
        if q:
            q = self._text(q, "검색어", 100)
            words = [w for w in re.split(r"\s+", q.lower()) if w]
            def _hay(d):
                return (d["title"] + " " + " ".join(d.get("topics") or []) + " " + (d.get("doc_type") or "")).lower()
            hit_title = [d for d in out if all(w in _hay(d) for w in words)]
            ids = {d["doc_id"] for d in hit_title}
            # 본문 검색: BM25 상위 청크의 문서를 뒤에 붙인다
            for h in self.index.search(q, event_id=event_id or "sourcing2026", k=30):
                if h["doc_id"] not in ids:
                    m = next((d for d in out if d["doc_id"] == h["doc_id"]), None)
                    if m:
                        m = dict(m); m["match"] = "본문: " + h["text"][:120].replace("\n", " ")
                        hit_title.append(m); ids.add(h["doc_id"])
            out = hit_title
        return out

    def document(self, doc_id):
        """문서 상세: 머리말 + 청크 목차(절·쪽·앞부분). Library에서 열람할 때 쓴다."""
        d = self.db.one("SELECT * FROM documents WHERE doc_id=?", doc_id)
        if d:
            for k in ("audience", "stage", "topics", "halls"):
                d[k] = _jloads(d[k])
            chunks = self.db.q("SELECT chunk_id, seq, heading_path, display_title, page_from, page_to, loc, content_type, review_status, searchable, substr(COALESCE(display, content), 1, 240) preview FROM chunks WHERE doc_id=? ORDER BY seq", doc_id)
            d["category"] = self._lib_category({"doc_type": d["doc_type"], "title": d["title"], "event_id": d["event_scope"]})
            info = self.originals().get(doc_id)
            if info:
                d["original_url"] = f"/api/documents/{doc_id}/file"
                d["original_name"] = info["name"]
                d["original_inline"] = info["file"].lower().endswith((".pdf", ".png", ".jpg", ".jpeg"))
                d["original_ext"] = info["file"].rsplit(".", 1)[-1].lower()
            d["overview"] = self._doc_overview(d, chunks)
            return {"doc": d, "chunks": chunks, "n_chunks": len(chunks), "n_searchable": sum(1 for c in chunks if c["searchable"])}
        u = self.index.docs.get(doc_id)
        if not u:
            raise NotFound("문서가 없습니다.", {"doc_id": doc_id})
        return {"doc": {"doc_id": doc_id, "title": u["title"], "event_scope": u["event_id"], "doc_type": u.get("doc_type"), "source_url": u.get("source_url"),
                        "validation_status": "미검수(사용자 입력)", "note": u.get("note")},
                "chunks": [{"chunk_id": f"{doc_id}#{p['page']}", "seq": i + 1, "heading_path": None, "page_from": p["page"], "page_to": p["page"],
                            "content_type": "본문", "review_status": "미검수", "searchable": 1, "preview": p["text"][:240]} for i, p in enumerate(u["pages"])],
                "n_chunks": len(u["pages"]), "n_searchable": len(u["pages"])}

    _sum_cache = (None, {})

    def _doc_overview(self, d, chunks):
        """Library '한 줄 요약': data/sources/library_summaries.json 의 문서 요약(문서 전체를 읽고 쓴 2~3문장).
        요약 속 숫자는 빌드 점검 14가 문서 본문과 대조한다. 요약이 없는 문서는 None(화면은 기존 정보 줄)."""
        path = os.path.join(DATA, "sources", "library_summaries.json")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return None
        if self._sum_cache[0] != mt:
            with open(path, encoding="utf-8") as f:
                j = json.load(f)
            self._sum_cache = (mt, {"summaries": j.get("summaries", {}), "status": j.get("status", "")})
        t = self._sum_cache[1]["summaries"].get(d["doc_id"])
        return {"text": t, "basis": self._sum_cache[1]["status"]} if t else None

    # ----- 원문 파일(data/originals, 저장소 밖) -----
    _orig_cache = (None, {})

    def originals(self):
        """scripts/link_originals.py 가 만든 _index.json {doc_id: {file, name, bytes, sha256}}. 파일이 바뀌면 다시 읽는다."""
        path = os.path.join(DATA, "originals", "_index.json")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return {}
        if self._orig_cache[0] != mt:
            with open(path, encoding="utf-8") as f:
                self._orig_cache = (mt, json.load(f))
        return self._orig_cache[1]

    def original(self, doc_id):
        """원문 파일 경로·이름·MIME. 없으면 NotFound."""
        info = self.originals().get(doc_id)
        path = os.path.join(DATA, "originals", info["file"]) if info else None
        if not info or not os.path.isfile(path):
            raise NotFound("이 문서의 원문 파일이 서버에 없습니다. 팀 공유 폴더로 scripts/link_originals.py 를 실행하세요.", {"doc_id": doc_id})
        ext = os.path.splitext(info["file"])[1].lower()
        mime = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ".hwp": "application/x-hwp", ".hwpx": "application/hwp+zip"}.get(ext, "application/octet-stream")
        return {"path": path, "name": info["name"], "mime": mime, "bytes": info.get("bytes"), "inline": ext in (".pdf", ".png", ".jpg", ".jpeg")}

    def library_summary(self, event_id):
        """Library 탭 건수."""
        docs = self.documents(event_id)
        docs += [d for d in self.documents("coex") if d["doc_id"] not in {x["doc_id"] for x in docs}] if event_id != "coex" else []
        counts = {c: 0 for c in self.LIB_CATEGORIES}
        for d in docs:
            counts[d["category"]] += 1
        return {"event_id": event_id, "total": len(docs), "categories": counts}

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
    def ask(self, question, event_id, record=True, include_archive=False, session=None, conditions=None, today=None, prev=None, _part=False, role=None):
        """role='operator'(운영사)면 코엑스 공통 문서(이용안내서·시설 규정)를 행사 문서보다 앞세워 찾는다. 다른 역할은 그대로."""
        if _part:
            return self._ask(question, event_id, record, include_archive, session, conditions, today, prev, _part=True)
        if role != "operator":
            return self._ask(question, event_id, record, include_archive, session, conditions, today, prev)
        self.index.ctx.prefer_platform = True
        try:
            res = self._ask(question, event_id, False, include_archive, session, conditions, today, prev)
        finally:
            self.index.ctx.prefer_platform = False
        if res.get("status") == "확인 필요":      # 코엑스 문서를 앞세웠더니 답을 못 찾았으면 보통 순서(행사 문서 우선)로 다시 찾는다
            return self._ask(question, event_id, record, include_archive, session, conditions, today, prev)
        if record:
            res["log_id"] = self.store.log_ask(event_id, question, res, res.get("elapsed_ms") or 0, session)
        return res

    def _ask(self, question, event_id, record=True, include_archive=False, session=None, conditions=None, today=None, prev=None, _part=False):
        """③ 근거 질의응답. conditions(참가 조건)가 오면 (1) 부스 유형을 검색어에 보태고 (2) 질문이 가리키는 제출 항목의
        조건별 판정을 함께 돌려준다(applied_conditions·related_items). 조건이 없으면 조건 없이 답하고 그 사실을 표시한다."""
        import time
        t0 = time.time()
        ev = self._event(event_id)
        question = self._text(question, "질문", MAX_QUESTION_CHARS)
        topics = self.topics.get(event_id, [])
        cond = self._conditions(event_id, conditions) if conditions else {}
        defs = {d["cond_key"]: d for d in self.db.conditions(event_id)} if ev["has_rules"] else {}
        applied = [{"key": k, "label": defs[k]["label"] if k in defs else k, "value": v} for k, v in cond.items() if v is not None and v != ""]
        chat = talk.smalltalk(question, re.sub(r"\s*\(.*\)\s*$", "", ev.get("name") or "") or None, event_id)
        if chat:
            # 인사·사용법처럼 문서를 찾을 일이 아닌 말: 근거 검색 없이 안내만 한다(사무국 질문함에 넣지 않는다)
            res = {"status": "안내", "mode": "chat", "answer": chat["answer"], "evidence": [], "citations": [], "conflicts": [], "direct": None,
                   "direct_kind": "chat", "chat_kind": chat["kind"], "suggestions": chat["suggestions"], "tier": None,
                   "applied_conditions": applied, "related_items": [], "debug": {"reason": "인사·사용법"}}
            res["elapsed_ms"] = int((time.time() - t0) * 1000)
            if record:
                res["log_id"] = self.store.log_ask(event_id, question, res, res["elapsed_ms"], session)
            return res
        pa = self._partner_answer(question)
        if pa:
            # 협력업체(코엑스 전시장 등록업체) 명단을 찾는 말: 명단에서 그대로 보여 준다(LLM·문서 검색 없이, 추천하지 않는다)
            res = {"status": "안내", "mode": "chat", "answer": pa, "evidence": [], "citations": [], "conflicts": [], "direct": None,
                   "direct_kind": "chat", "chat_kind": "partners", "suggestions": [], "tier": None, "applied_conditions": applied, "related_items": [], "debug": {"reason": "협력업체 명단"}}
            res["elapsed_ms"] = int((time.time() - t0) * 1000)
            if record:
                res["log_id"] = self.store.log_ask(event_id, question, res, res["elapsed_ms"], session)
            return res
        if not _part:
            # 한 번에 두 가지를 묻는 말("출입증은 언제 받고 주차는 어디에 해요?")은 물음 단위로 나눠 따로 답하고 한 답으로 묶는다
            multi = self._ask_parts(question, event_id, ev, record, include_archive, session, conditions, today, prev, t0)
            if multi:
                return multi
        asked = question
        question = talk.strip_greeting(question)      # "안녕하세요, 출입증은…" → 인사는 떼고 찾는다(공지 인사말에 걸리지 않게)
        question = re.sub(r"(?<=[가-힣])(은|는)요(?=[?？!.\s]*$)", r"\1", question)      # "주차는요?" → "주차는?" (낱말 뒤 '요'가 붙어 검색어가 깨지지 않게)
        interpreted = None
        if talk._norm(question) in self._BARE_CONTACT:
            question = asked = interpreted = "사무국 연락처 알려줘"      # '전화번호', '연락처'만 던진 말은 사무국 연락처를 찾는 것으로 이해한다(이해한 문장을 화면에 보여 준다)
            prev = None
        if prev:
            # 이어 묻는 질문("그럼 독립부스는요?", "마감은 언제예요?"): 같은 대화의 앞 질문과 합쳐 한 문장으로 만든다. 어떻게 이해했는지는 응답(interpreted)에 그대로 싣는다.
            # 앞 질문이 행사 기본 정보(언제·어디서)였으면 합치지 않는다 — '전시회'를 다른 주제로 바꿔 끼우면 말이 안 된다.
            prev = prev.strip()[:MAX_QUESTION_CHARS] if isinstance(prev, str) else ""      # 앞 질문은 참고용: 형식이 이상하면 없는 것으로 본다(오류로 막지 않는다)
            if prev and not basics.asked(prev, ev.get("name")):
                opts = [o for c in (self.db.conditions(event_id) if ev["has_rules"] else []) for o in (c.get("options") or [])]
                interpreted = talk.followup(question, prev, opts)
            if interpreted:
                question = asked = interpreted[:MAX_QUESTION_CHARS]
        search_q = question
        if cond.get("booth") and str(cond["booth"]) not in question:
            search_q = f"{cond['booth']}부스 {question}"   # 부스 유형별 규정이 먼저 걸리도록
        res = (self._event_basics(question, event_id, ev) or self._ems_intro(question, event_id, ev)
               or qa.answer(self.index, search_q, event_id, self.conflicts(event_id), topics, include_archive=include_archive))
        corrected = []
        if res["status"] == "확인 필요" and not (res.get("debug") or {}).get("reason"):
            # 문서에 없는 낱말 때문에 보류한 경우: 그 낱말이 문서 낱말과 자모 하나 차이인 오타면("츌입증" → "출입증") 고쳐서 한 번 더 찾는다.
            # 고쳐서 답이 나올 때만 쓰고, 무엇을 무엇으로 고쳤는지 응답(corrected)에 싣는다.
            vocab = None
            q2 = question
            for w, kind in (res.get("debug") or {}).get("missing") or []:
                if kind is None and w in q2:
                    vocab = vocab or self.index.vocabulary(event_id)
                    fix = spell.suggest(w, vocab)
                    if fix:
                        q2 = q2.replace(w, fix)
                        corrected.append({"from": w, "to": fix})
            if corrected:
                s2 = f"{cond['booth']}부스 {q2}" if cond.get("booth") and str(cond["booth"]) not in q2 else q2
                res2 = self._event_basics(q2, event_id, ev) or qa.answer(self.index, s2, event_id, self.conflicts(event_id), topics, include_archive=include_archive)
                if res2["status"] != "확인 필요":
                    res, question, search_q = res2, q2, s2
                else:
                    corrected = []
        res["applied_conditions"] = applied
        res["related_items"] = []
        if ev["has_rules"] and cond:
            from .text import word_tokens
            qw = set(word_tokens(question))
            j = checklist.judge(self.db, event_id, cond)
            generic = {"신청", "신청서", "제출", "등록", "납부", "신고", "신고서", "사용", "확인서", "추가", "서류", "필수", "부스", "현장", "온라인", "기업", "제품"}
            for it in j["items"]:
                nw = [w for w in word_tokens(it["name"]) if len(w) >= 2]
                hit = [w for w in nw if w in qw or any(x.startswith(w) or w.startswith(x) for x in qw if len(x) >= 2)]
                distinct = [w for w in hit if w not in generic]
                if distinct and (len(hit) >= 2 or len(nw) <= 2):   # 고유어(부대시설·출입증·잔금…)가 하나는 맞아야 관련 항목으로 본다
                    res["related_items"].append({"id": it["id"], "name": it["name"], "judgement": it["judgement"], "dday": it["dday"],
                                                 "deadline": it["deadline"], "where": it["where"], "role": it["role"]})
        # 충돌은 두 경로로만 붙인다 (검색된 청크 어딘가에 값이 있다는 이유만으로는 붙이지 않는다 — 모든 답이 '확인 필요'가 되는 것을 막음)
        #  1) 질문 자체가 충돌 주제를 가리킴 (예: '부대시설 사용 신청서 필수인가요' → facility_level)
        #  2) 답에 실제로 인용한 문장 안에 충돌 값(출처 인용문)이 들어 있음
        extra = list(self.db.conflicts_for_question(event_id, question))
        topic_conf = list(extra)      # 질문 주제 자체가 '문서마다 다른 값'인 경우
        ids = {c["conflict_id"] for c in extra}
        used_text = " ".join(e.get("sentence", "") for e in res.get("evidence", [])) + " " + (res.get("answer") or "")
        used_docs = {e.get("doc_id") for e in res.get("evidence", [])}
        if used_docs:
            for c in self.db.conflicts_for_chunks([{"doc_id": d, "content": used_text} for d in used_docs if d]):
                if c["conflict_id"] not in ids:
                    extra.append({**c, "via": "evidence"}); ids.add(c["conflict_id"])      # 인용한 근거 문장에 값이 있어서 붙은 것 — 최종 답에 그 값이 없으면 _tidy에서 뺀다
        seen = {c.get("conflict_id") or c["topic"] for c in res.get("conflicts", [])}
        for c in extra:
            if c["conflict_id"] not in seen:
                res["conflicts"].append({**c, "origin": "DB(검수됨)"})
        if res["conflicts"] and res["status"] == "근거 있음":
            res["_warned"] = True
            res["status"] = "사무국 확인 필요"
            names = list(dict.fromkeys(c["topic"] for c in res["conflicts"] if c.get("topic")))[:2]
            what = " · ".join(f"「{t}」" for t in names) if names else "관련 항목"
            res["answer"] += f"\n\n⚠ {what}의 값이 공식 문서마다 다릅니다. 임의로 고르지 않으니 아래 출처를 보고 사무국에 확인하세요."
        ctx = res.pop("_ctx", [])
        dbg = res.get("debug") or {}
        if (res["status"] == "확인 필요" and glossary.expand(question) and not dbg.get("reason")
                and not qa._missing_terms(self.index, question, event_id, True)):       # 임베딩을 끈 서버에서도 같은 기준(구어 표현은 빼고 '문서에 없는 낱말'을 본다)
            # 문서 문장으로는 근거가 약해 보류한 구어 질문: 사전이 이어 준 용어로 '검수된 값'(규칙 판정·사실값·문서마다 다른 값)을 찾을 수 있으면
            # 보류하지 않고 그 값을 '관련 문서 내용'으로 보여 준다(문서 문장은 붙이지 않는다). 문서에 없는 낱말이 있거나 범위 밖 질문이면 하지 않는다.
            alt = {"status": "근거 있음", "mode": "extractive", "answer": qa.related_lead(question) + "\n", "evidence": [], "citations": [], "conflicts": [],
                   "direct": None, "tier": "relaxed", "debug": {**dbg, "rescued": "검수된 값"}, "applied_conditions": applied, "related_items": res.get("related_items", [])}
            self._related_structured(alt, question, event_id, ev, cond)
            if alt.get("related_head") in ("rule", "fact", "conflict"):
                res = alt
        if res["status"] == "확인 필요" and not dbg.get("reason") and ev["has_rules"] and self._LIST_Q.search(question) and self._list_only(question, event_id):
            # "독립부스는 뭘 준비해야 해요?"처럼 제출 항목 목록을 묻는 질문: 문서 문장 검색이 보류해도 규칙 판정(검수된 제출 항목 표)으로 답할 수 있다.
            # 질문에 부스 유형과 '서류·준비·제출' 같은 말만 있을 때만 한다("점심은 뭘 준비해 줘요?"에는 하지 않는다).
            alt = {"status": "근거 있음", "mode": "extractive", "answer": "", "evidence": [], "citations": [], "conflicts": [], "direct": None, "tier": "strict",
                   "debug": {**dbg, "rescued": "규칙 판정"}, "applied_conditions": applied, "related_items": res.get("related_items", [])}
            self._structured_direct(alt, question, event_id, ev, cond, [])
            if alt.get("direct_kind") == "rule":
                res = alt
        if res["status"] != "확인 필요" and ((res.get("debug") or {}).get("rescued") or res.get("direct_kind") == "event"):
            pass                                      # 위에서 이미 검수된 값(또는 행사 정보 표)으로 답을 만들었다
        elif res["status"] != "확인 필요":
            if res.get("tier") != "relaxed":
                self._structured_direct(res, question, event_id, ev, cond, topic_conf)
                if res.get("direct_kind") is None and glossary.expand(question):
                    # 키워드 판정은 통과했지만 '딱 맞는 문장'도, 규칙·사실값 머리말도 못 만든 경우: 사전이 이어 준 문서 용어로 다시 골라 '관련 문서 내용'으로 낸다.
                    # 다시 고른 결과가 있으면 그것을 쓰고(주제어가 든 조각만 남는다), 없으면 처음 고른 문장을 그대로 관련 내용으로 보여 준다.
                    again = qa.answer(self.index, search_q, event_id, self.conflicts(event_id), topics, include_archive=include_archive, force_relaxed=True)
                    if again["status"] != "확인 필요" and again.get("tier") == "relaxed":
                        ctx = again.pop("_ctx", [])      # LLM에 줄 근거도 다시 고른 조각으로 바꾼다(출처 번호가 어긋나지 않게)
                        keep = {k: res[k] for k in ("applied_conditions", "related_items")}
                        confs = res["conflicts"]
                        res.clear(); res.update(again); res.update(keep)
                        seen_c = {c.get("conflict_id") or c["topic"] for c in res["conflicts"]}
                        res["conflicts"] += [c for c in confs if (c.get("conflict_id") or c["topic"]) not in seen_c]
                        if res["conflicts"] and res["status"] == "근거 있음":
                            res["status"] = "사무국 확인 필요"
                    else:
                        lead0, _, rest = res["answer"].partition("\n")
                        res["answer"] = qa.related_lead(question) + "\n" + rest
                    res["tier"] = "relaxed"
                    self._related_structured(res, question, event_id, ev, cond)
                elif res.get("direct_kind") == "quote" and glossary.expand(question):
                    # 문서 문장을 직접 답으로 골랐지만, 사전이 이어 준 용어("나머지 참가비" → 잔금)로 보면 검수된 규칙·사실값이 있는 경우:
                    # 검색 순위에 따라 달라지는 문장보다 검수된 값을 앞에 둔다(배포본 실측: 이 질문에 조기신청·일반신청 마감 문장이 직접 답으로 나갔다).
                    alt = {**res, "conflicts": list(res["conflicts"]), "answer": qa.related_lead(question) + "\n" + res["answer"], "tier": "relaxed"}
                    self._related_structured(alt, question, event_id, ev, cond)
                    if alt.get("related_head") in ("rule", "fact"):
                        res.clear(); res.update(alt)
                    else:
                        # 사전이 질문을 특정 문서 용어로 이어 줬는데("부스 종류" → 부스유형) 직접 답으로 고른 문장의 조각에 그 용어가 없으면,
                        # 그 문장은 낱말만 겹친 것일 수 있다 → 용어가 든 조각에서 다시 골라 '관련 문서 내용'으로 낸다(다시 고른 것이 없으면 그대로 둔다).
                        spec = [g for g in glossary.groups(question) if not all(t in qa._GROUP_GENERIC for t in g)]
                        ev0 = (res.get("evidence") or [{}])[0]
                        body = re.sub(r"\s+", "", ((ev0.get("heading_path") or "") + (self.chunk_text(ev0.get("chunk_id")) or ev0.get("sentence") or "")).lower())
                        if spec and any(not any(t.lower().replace(" ", "") in body for t in g) for g in spec):
                            again = qa.answer(self.index, search_q, event_id, self.conflicts(event_id), topics, include_archive=include_archive, force_relaxed=True)
                            if again["status"] != "확인 필요" and again.get("tier") == "relaxed":
                                ctx = again.pop("_ctx", [])
                                keep = {k: res[k] for k in ("applied_conditions", "related_items")}
                                res.clear(); res.update(again); res.update(keep)
                                self._related_structured(res, question, event_id, ev, cond)
            else:
                self._related_structured(res, question, event_id, ev, cond)
            if llm.enabled() and ctx:
                self._llm_compose(res, question, ev, ctx, applied)
        if res["status"] != "확인 필요" and res.get("direct_kind") == "quote":
            # 직접 답이 문장이 아니라 표 한 줄·제목+값("전기 단상 220V (24시간) — 단가(원) 80,000")이면 한 줄 안내를 앞에 붙여 읽기 쉽게 한다
            first, sep, rest = res["answer"].partition("\n")
            if not rest.startswith("•") and not self._SENTENCE_END.search(re.sub(r"\s*\[\d+\]\s*$", "", first)):
                res["answer"] = "공식 문서에는 이렇게 적혀 있어요.\n• " + first + sep + rest
        if res["status"] != "확인 필요":
            self._mark_past_dates(res, question, ev, self._today(today))
        # 말투만 구어체(해요체)로: 문장 끝 어미만 바꾼다. 근거 카드의 원문(evidence)은 그대로 둔다.
        # LLM이 쓴 답도 같은 말투로 맞춘다(해요체로 쓰라고 시키지만 '~습니다'가 섞여 나올 때를 대비).
        res["answer"] = talk.to_haeyo(res["answer"])
        self._tidy(res)
        if not str(res.get("mode") or "").startswith("llm"):
            res["style"] = "구어체(문장 끝 어미만 바꿈 · 근거 원문은 그대로)"
        if interpreted:
            res["interpreted"] = interpreted
        if corrected:
            res["corrected"] = corrected
        if res["status"] == "확인 필요" and record:
            res["question_id"] = self.store.add_question(event_id, asked)
        res["elapsed_ms"] = int((time.time() - t0) * 1000)
        if record:
            res["log_id"] = self.store.log_ask(event_id, asked, res, res["elapsed_ms"], session)
        return res

    _WARN_SPLIT = "\n\n⚠"
    _SKIP_CHAT = {"greet", "thanks", "ack", "verify", "vague", "empty"}
    _KEEP_CHAT = {"ems_state", "action", "handoff"}

    def _ask_parts(self, question, event_id, ev, record, include_archive, session, conditions, today, prev, t0):
        """한 번에 여러 가지를 묻는 말을 조각별로 답해 하나로 묶는다. 나눌 말이 아니거나, 조각 가운데 인사·막연한 말이 있거나, 어느 조각에도 답하지 못하면 None(평소대로 통째로 찾는다).
        - 조각마다 평소와 똑같은 경로(검색·검수된 값·보류 기준)를 탄다. 답하지 못한 조각은 그 조각만 보류로 적고 질문함에 넣는다.
        - 출처 번호는 조각 순서대로 이어 붙여 다시 매긴다."""
        import time
        opts = [o for c in (self.db.conditions(event_id) if ev["has_rules"] else []) for o in (c.get("options") or [])]
        parts = talk.split_compound(question, opts)
        if not parts:
            return None
        name = re.sub(r"\s*\(.*\)\s*$", "", ev.get("name") or "") or None
        chats = [talk.smalltalk(p, name, event_id) for p, _ in parts]
        kinds = [(c or {}).get("kind") for c in chats]
        if any(k and k not in self._SKIP_CHAT and k not in self._KEEP_CHAT for k in kinds):
            return None                                     # 사용법·외국어 안내처럼 그 말 하나에만 답해야 하는 말이 섞여 있으면 나누지 않는다
        if all(k in self._SKIP_CHAT for k in kinds):
            return self.ask(parts[0][0], event_id, record=record, session=session, _part=True)      # 인사만 여러 번 한 말("안녕하세요? 감사합니다?") → 첫 말에 답한다
        # 인사·"이거 맞아요?" 같은 말은 빼고, 묻는 말과 '따로 안내할 말'(EMS 상태·대신 해 달라·상담원 연결)만 남긴다
        parts = [(p, carried, c if k in self._KEEP_CHAT else None) for (p, carried), k, c in zip(parts, kinds, chats) if not k or k in self._KEEP_CHAT]
        if len(parts) == 1 and len(kinds) > 1:
            return self.ask(parts[0][0], event_id, record=record, include_archive=include_archive, session=session, conditions=conditions, today=today, prev=prev, _part=True)
        if len(parts) < 2 or all(c for _, _, c in parts):
            return None
        done = []
        for n, (p, carried, chat) in enumerate(parts):
            if chat:
                # "내 서류 제출됐어? 그리고 출입증은 언제 받아?" — 앞 조각에는 'EMS 상태는 볼 수 없다'는 안내를, 뒤 조각에는 문서 답을 한다
                done.append((p, {"status": "안내", "mode": "chat", "answer": chat["answer"], "evidence": [], "citations": [], "conflicts": [], "direct_kind": "chat", "tier": None}))
                continue
            r = self.ask(p, event_id, record=False, include_archive=include_archive, session=session, conditions=conditions, today=today, prev=prev if n == 0 else None, _part=True)
            if r.get("mode") == "chat" or (carried and r["status"] == "확인 필요"):
                return None                                 # 앞 조각의 주제를 이어받은 조각에 답하지 못했다 → 같은 주제를 두 가지로 물은 말이므로 통째로 찾는 편이 낫다
            done.append((r.get("interpreted") or p, r))
        if all(r["status"] in ("확인 필요", "안내") for _, r in done):
            return None
        heads = [re.sub(r"\s*\[\d+\]", "", "\n".join([ln for ln in r["answer"].split("\n") if ln.strip() and "문서와 표현이 달라" not in ln][:2]))      # 답의 첫 두 줄(안내 한 줄 + 첫 내용)
                 for _, r in done if r["status"] not in ("확인 필요", "안내")]
        if len(set(heads)) < len(heads):
            return None                                     # 조각들이 같은 답으로 모인다(같은 항목의 마감과 제출처를 함께 물은 경우 등) → 나누지 않고 한 답으로
        marks, off, blocks, warn = "①②③", 0, [], ""
        out = {"status": "근거 있음", "mode": "extractive", "evidence": [], "citations": [], "conflicts": [], "direct": None, "direct_kind": "multi", "intent": None,
               "tier": "strict", "applied_conditions": done[0][1].get("applied_conditions", []), "related_items": [], "parts": [], "debug": {"reason": None, "split": len(done)}}
        for i, (q, r) in enumerate(done):
            a = r["answer"]
            if self._WARN_SPLIT in a:
                a, w = a.split(self._WARN_SPLIT, 1)
                warn = warn or self._WARN_SPLIT + w
            held = r["status"] == "확인 필요"
            if held and record:
                out.setdefault("question_id", self.store.add_question(event_id, q))      # 답하지 못한 조각만 사무국 질문함에
            a = re.sub(r"\[(\d+)\]", lambda m, off=off: f"[{int(m.group(1)) + off}]", a)
            blocks.append(f"{marks[i]} {q}\n{a}")
            out["evidence"] += [{**e, "cite": e["cite"] + off} if isinstance(e.get("cite"), int) else e for e in r.get("evidence") or []]
            out["citations"] += r.get("citations") or []
            off += len(r.get("citations") or [])
            have = {c.get("conflict_id") or c.get("topic") for c in out["conflicts"]}
            out["conflicts"] += [c for c in r.get("conflicts") or [] if (c.get("conflict_id") or c.get("topic")) not in have]
            ids = {x["id"] for x in out["related_items"]}
            out["related_items"] += [x for x in r.get("related_items") or [] if x["id"] not in ids]
            if r["status"] == "사무국 확인 필요":
                out["status"] = "사무국 확인 필요"
            if r.get("tier") == "relaxed":
                out["tier"] = "relaxed"
            if str(r.get("mode") or "").startswith("llm"):
                out["mode"] = "llm"
            if r.get("style"):
                out["style"] = r["style"]
            out["parts"].append({"question": q, "status": r["status"], "direct_kind": r.get("direct_kind"), "mode": r.get("mode"), "tier": r.get("tier")})
        out["answer"] = "\n\n".join(blocks) + (warn if out["conflicts"] else "")
        out["elapsed_ms"] = int((time.time() - t0) * 1000)
        if record:
            out["log_id"] = self.store.log_ask(event_id, question, out, out["elapsed_ms"], session)
        return out

    def _bare_keyword(self, question, event_id):
        """물음 없이 낱말 한두 개만 던진 말인가("출입증", "잔금?", "출입증 신청"). 부스 유형 이름('독립부스')은 제외 — 그 말은 부스 설명을 찾는 쪽이 낫다."""
        from . import compose
        t = re.sub(r"[\s?？!.~요]+$", "", question.strip())
        if not t or len(t) > 12 or len(t.split()) > 2 or re.search(r"언제|어디|얼마|어떻게|뭐|무엇|왜|되나|돼|해도|가능|있나|없나|인가", t):
            return False
        words = compose.qwords(t)
        opts = tuple(o for c in self.db.conditions(event_id) for o in (c.get("options") or []))
        return bool(words) and len(words) <= 2 and not (opts and any(w.startswith(opts) for w in words))

    _LIST_WORDS = {"서류", "제출", "준비", "준비물", "필수", "신청서", "항목", "목록", "내야", "내요", "내는", "챙겨", "챙길", "챙겨야", "해야", "지금", "전부", "모두", "전체", "꼭", "반드시", "참가기업", "참가업체"}

    def _list_only(self, question, event_id):
        """질문이 '제출 항목 목록'만 묻는가: 핵심어가 부스 유형(조건 선택지)과 서류·준비·제출 같은 말뿐이다."""
        opts = tuple(o for c in self.db.conditions(event_id) for o in (c.get("options") or []))
        for w in qa._content_words(question):
            if w in self._LIST_WORDS or any(w.startswith(x) for x in ("준비", "제출", "챙기", "챙겨", "뭐", "뭘", "무엇")) or (opts and w.startswith(opts)):
                continue
            return False
        return True

    def chunk_text(self, chunk_id):
        """색인에 있는 조각의 본문(없으면 None)."""
        if not chunk_id:
            return None
        if getattr(self, "_chunk_by_id_n", None) != len(self.index.chunks):
            self._chunk_by_id = {c["id"]: c for c in self.index.chunks}
            self._chunk_by_id_n = len(self.index.chunks)
        c = self._chunk_by_id.get(chunk_id)
        return c.get("text") if c else None

    _EMS_Q = re.compile(r"^(ems|이엠에스)((가|는|란|이란|이|은|라는게|라는건)?(뭐|뭔|무엇|무슨|어떤)[가-힣]{0,6}|란|이란)?$", re.I)

    def _ems_intro(self, question, event_id, ev):
        """"EMS가 뭐예요?": 이 서비스가 답마다 'EMS에서 확인하세요'라고 하므로, EMS가 무엇인지는 그 행사의 EMS 매뉴얼(문서 이름과 차례)로 답한다.
        EMS 주소가 등록된 행사에서만, EMS 매뉴얼 문서가 색인에 있을 때만 한다. 그 밖에는 None(평소 검색으로)."""
        if not self._EMS_Q.match(talk._norm(question)) or "ems" not in (ev.get("ems_url") or "").lower():
            return None
        chunks = [c for c in self.index.chunks if c.get("event_id") == event_id and c.get("searchable", True) and "EMS" in (c.get("title") or "") and "매뉴얼" in (c.get("title") or "")]
        if not chunks:
            return None
        official = [c for c in chunks if not (c.get("title") or "").startswith("[팀 수집본")] or chunks
        first = official[0]
        steps = []
        for c in chunks:                      # 차례: 매뉴얼의 절 제목 가운데 신청·제출·등록 단계만(제목 글자 그대로)
            leaf = (c.get("heading_path") or "").split(">")[-1].strip()
            leaf = re.sub(r"^\d+(-\d+)?\.\s*", "", re.sub(r"\s*\(\d+(~\d+)?쪽\)\s*$", "", leaf))
            if leaf and re.search(r"\(필수\)|\(선택\)|신청서 제출|계정 만들기", leaf) and leaf not in steps:
                steps.append(leaf)
        title = re.sub(r"\.pdf$", "", re.sub(r"^\[팀 수집본[^\]]*\]\s*", "", first.get("title") or "EMS 매뉴얼"))
        text = (f"EMS는 이 행사의 온라인 참가신청 시스템이에요. 공식 문서 이름은 「{title}」이에요. [1]\n"
                + f"• 주소: {ev['ems_url']}\n"
                + ("• 매뉴얼에 나오는 단계: " + " → ".join(steps[:10]) + "\n" if steps else "")
                + "• 저는 EMS에 연결돼 있지 않아서 제출·승인 상태는 볼 수 없어요. 상태는 EMS에서 직접 확인해 주세요.")
        cite = qa._cite(first) | {"score": 0}
        return {"status": "근거 있음", "mode": "extractive", "answer": text, "evidence": [{"sentence": title, "display": title, "cite": 1, **qa._cite(first)}], "citations": [cite],
                "direct": text.split("\n")[0], "direct_kind": "event", "intent": "what", "tier": "strict", "conflicts": [], "debug": {"reason": None, "basics": ["EMS"], "retrieval": "EMS 매뉴얼 차례"}}

    def _event_basics(self, question, event_id, ev):
        """행사 기본 정보 질문(언제·어디서·주최): 그 행사 문서의 '행사 정보' 표 행을 그대로 답한다. 해당 없으면 None(평소 검색으로)."""
        name = re.sub(r"\s*\(.*\)\s*$", "", ev.get("name") or "") or "이 행사"
        keys = basics.asked(question, ev.get("name"))
        if not keys:
            return None
        if event_id not in self._overview:
            self._overview[event_id] = basics.overview(self.index.chunks, event_id)
        rows = self._overview[event_id]
        text, used = basics.answer(rows, keys, name)
        if not text:
            return None
        chunk = rows[used[0]][1]
        cite = qa._cite(chunk) | {"score": 0}
        evidence = [{"sentence": f"{k} | {rows[k][0]}", "display": f"{k}: {rows[k][0]}", "cite": 1, **qa._cite(chunk)} for k in used]
        return {"status": "근거 있음", "mode": "extractive", "answer": text, "evidence": evidence, "citations": [cite], "direct": text.split("\n")[0],
                "direct_kind": "event", "intent": "when" if used[0] == "기간" else "where", "tier": "strict", "conflicts": [],
                "debug": {"reason": None, "basics": used, "retrieval": "행사 정보 표"}}

    _BARE_CONTACT = {"전화번호", "연락처", "문의처", "번호", "이메일", "메일", "메일주소", "이메일주소", "사무국", "사무국번호", "사무국전화", "사무국연락처", "사무국전화번호", "문의", "문의하기", "어디로문의", "어디로문의해요"}

    _SENTENCE_END = re.compile(r"(니다|세요|어요|아요|해요|돼요|예요|에요|이다|한다|된다|있다|없다|[음임함됨것오죠])[.!?)\]\"”’'\s]*$|[.!?]\s*$")

    # ---- 답 먼저: 규칙(제출 항목 판정)·출처별 값 차이로 만들 수 있는 답은 문서 문장보다 앞에 둔다 ----
    _LIST_Q = re.compile(r"(어떤|무슨|뭐|뭘|무엇).{0,14}(서류|신청서|제출|내야|준비)|(서류|제출 ?항목|신청서)[가-힣 ]{0,10}(뭐|뭘|무엇|어떤(?! ?(언어|말로|양식|형식|파일|방법|식으로))|목록|알려)|필수 ?(서류|제출)|뭘 내")
    _WHO_SUBMITS = re.compile(r"누가|누구|직접 ?(내|제출)|우리(가|예요)|시공업체(가|예요)")
    _SUBMIT_Q = re.compile(r"신청|제출|마감|기한|내야|필수|납부|등록|언제까지|신고(?!서)|(?<![가-힣])(내요|내나요|내면|내는|낼)")
    _RECEIVE_Q = re.compile(r"받|수령|교부|배포|찾")
    _CONF_GENERIC = {"마감", "기한", "일반", "시간", "여부", "기간", "신청", "제출", "수정", "필수", "등록", "표기", "명칭", "제공"}   # 충돌 주제 이름에서 주제를 가르지 못하는 말
    _GENERIC = {"신청", "신청서", "제출", "등록", "납부", "신고", "신고서", "사용", "확인서", "추가", "서류", "필수", "부스", "현장", "온라인", "기업", "제품"}

    def _structured_direct(self, res, question, event_id, ev, cond, topic_conflicts, orig=None):
        """res["answer"] 맨 앞에 '직접 답'을 붙인다. 만들 수 있을 때만:
        (1) '○○부스는 뭘 내야 해?' → 규칙 판정 목록, (2) 특정 제출 항목의 필수 여부·마감·제출처, (3) 질문 주제의 값이 문서마다 다름."""
        from . import compose
        from .text import word_tokens
        intent = res.get("intent") or compose.intent_of(question)[0]
        head, cites = None, []

        def cite(evd):
            res["citations"].append({"doc_id": evd.get("doc_id"), "title": evd.get("title") or evd.get("ref_title") or evd.get("doc_id"), "page": evd.get("loc"),
                                     "loc": evd.get("loc"), "chunk_id": None, "event_id": event_id, "quote": evd.get("quote"), "review_status": "규칙 근거 인용문 대조 완료" if evd.get("verified") else None})
            return len(res["citations"])

        if ev["has_rules"]:
            j = None
            if self._LIST_Q.search(question):
                found, _ = rules.extract_conditions(question, self.db.conditions(event_id))
                c2 = {**found, **{k: v for k, v in cond.items() if v not in (None, "")}}
                j = checklist.judge(self.db, event_id, c2)
                must = [i for i in j["items"] if i["judgement"] in ("필수", "조건부 필수(해당)")]
                unsure = [i for i in j["items"] if i["judgement"] == "필수 여부 확인 필요"]
                ask = [i for i in j["items"] if i["judgement"] == "추가 질문"]
                who = f"{c2['booth']}부스 " if c2.get("booth") else ""
                if must:
                    nums = {i["id"]: cite(i["evidence"][0]) for i in must[:4] if i.get("evidence") and len(res["citations"]) < 8}
                    line = lambda i: f"• {i['name']}" + (f" [{nums[i['id']]}]" if i["id"] in nums else "")
                    extra = [i for i in must if i["judgement"] == "조건부 필수(해당)"]
                    base = [i for i in must if i["judgement"] != "조건부 필수(해당)"]
                    if extra and base:
                        head = (f"{who or '말씀하신 조건 '}기준으로 꼭 내야 하는 항목은 모두 {len(must)}가지입니다.\n"
                                f"조건 때문에 추가되는 항목 {len(extra)}가지\n" + "\n".join(line(i) for i in extra)
                                + f"\n모든 참가기업이 내는 항목 {len(base)}가지\n" + "\n".join(line(i) for i in base))
                    else:
                        head = f"{who or '모든 참가기업 '}기준으로 꼭 내야 하는 항목은 {len(must)}가지입니다.\n" + "\n".join(line(i) for i in must)
                    if unsure:
                        head += "\n\n필수 여부가 문서마다 달라 사무국 확인이 필요한 항목: " + ", ".join(i["name"] for i in unsure)
                    if ask:
                        head += f"\n조건(위험물·중량물·보세·자체시공 등)에 따라 더 생길 수 있는 항목이 {len(ask)}가지 있어요 — AI 사전 점검에서 조건을 답하면 정해집니다."
                    if not c2.get("booth"):
                        head += "\n부스 유형을 알려주시면 부스별 필수 항목까지 포함해 다시 정리해 드려요."
                    head += "\n\n※ 실제 제출·승인 여부는 EMS에서 확인하세요(이 서비스는 EMS 제출 상태를 알 수 없습니다)."
            elif ((intent in ("when", "must", "where") or self._WHO_SUBMITS.search(question)) and self._SUBMIT_Q.search(question) and not self._RECEIVE_Q.search(question)) or self._bare_keyword(question, event_id):
                # '누가 제출하나요?'도 제출 항목 질문이다: 규칙의 "○○ 참가기업은 꼭 내야 하는 항목"이 곧 누가 내는지에 대한 답이다
                # (2026-11-12 문서 대조: '독립부스 참가사 필수 제출'이 적힌 조각이 검색 상위에 들지 않아 "누가 내는지 확인하지 못했어요"라고 답함)
                bare = self._bare_keyword(question, event_id)      # '출입증', '잔금?'처럼 낱말만 던진 말: 그 제출 항목의 필수 여부·마감·제출처를 먼저 보여 준다
                qw = set(word_tokens(question))
                found, _ = rules.extract_conditions(question, self.db.conditions(event_id))      # 질문에 적힌 부스 유형 등('조립부스 그래픽…')
                if bare:
                    found = {}        # 낱말만 던진 말('위험물')에서는 조건을 읽어 내지 않는다 — '위험물을 들여온다'고 말한 것이 아니다
                j = checklist.judge(self.db, event_id, {**found, **{k: v for k, v in cond.items() if v not in (None, "")}})
                best = None
                qw_o = set(word_tokens(orig)) if orig else qw       # 사전이 보탠 말을 뺀, 사용자가 실제로 쓴 낱말
                # 행사 이름의 앞부분과 같은 낱말('e-소싱'의 '소싱' ↔ 소싱인마켓)은 질문 낱말과 똑같을 때만 맞은 것으로 본다
                # — "하이 소싱피칭 신청은 언제까지예요?"의 '소싱피칭'이 '소싱'에 걸려 온라인 디렉토리(e-소싱) 항목이 답 머리로 나갔다(2026-11-16).
                ev_stem = re.sub(r"[^가-힣A-Za-z]", "", ev.get("name") or "")
                near = lambda w, ws: w in ws or (not ev_stem.startswith(w) and any(x.startswith(w) or w.startswith(x) for x in ws if len(x) >= 2 and x not in self._GENERIC))
                for it in j["items"]:
                    # 낱말만 던진 말은 항목 이름의 괄호 속 낱말('부대시설 사용 신청(전기·인터넷…)'의 전기)로는 맞추지 않는다 — '전기'는 값(단가)을 묻는 말일 가능성이 크다
                    nw = [w for w in word_tokens(re.sub(r"\([^)]*\)", " ", it["name"]) if bare else it["name"]) if len(w) >= 2]
                    hit = [w for w in nw if near(w, qw)]
                    distinct = [w for w in hit if w not in self._GENERIC]
                    # 순위: 항목 고유어가 많이 맞은 것 → 그중 사용자가 직접 쓴 말로 맞은 것 → 맞은 낱말 수.
                    # ('부스비'가 '부스'에 걸려 잔금 항목이 뽑히던 것, 사전이 보탠 '독립부스·장치공사'만으로 엉뚱한 항목이 뽑히는 것을 막는다)
                    key = (len(distinct), len([w for w in distinct if near(w, qw_o)]), len(hit))
                    if distinct and (best is None or key > best[0]):
                        best = (key, it)
                if best:
                    it = best[1]
                    jm = {"필수": "모든 참가기업이 내야 하는 필수 항목입니다", "조건부 필수(해당)": "해당하는 참가기업은 꼭 내야 하는 항목입니다" if found and not any(cond.get(k) not in (None, "") for k in found) else "입력하신 조건에서는 필수 항목입니다",
                          "추가 질문": "조건에 해당하면 필수가 되는 항목입니다(해당 여부는 AI 사전 점검에서 확인)", "선택": "선택 항목입니다",
                          "필수 여부 확인 필요": "필수 여부가 문서마다 달라 사무국 확인이 필요한 항목입니다", "해당 없음": "입력하신 조건에서는 해당하지 않는 항목입니다"}
                    n = cite(it["evidence"][0]) if it.get("evidence") else None
                    verdict = jm.get(it["judgement"], it["judgement"])
                    if it["level"] == "선택" and it["judgement"] in ("추가 질문", "선택"):
                        verdict = "선택 항목입니다(필요한 경우에만 신청)"
                    head = f"「{it['name']}」{self._eun(it['name'])} {verdict}." + (f" [{n}]" if n else "")
                    lc = it.get("level_conflict") or {}
                    if it["judgement"] == "필수 여부 확인 필요" and lc.get("sources"):
                        # 무엇이 어떻게 다른지 보여 준다(값은 문서에 적힌 그대로, 어느 쪽이 맞는지는 고르지 않는다)
                        by = {}
                        for sc in lc["sources"]:
                            t = re.split(r" · | — ", sc.get("title") or sc.get("doc_id") or "")[-1].strip()
                            if str(sc.get("loc") or "").isdigit():
                                t += f" {sc['loc']}쪽"
                            by.setdefault(sc["value"], []).append(t)
                        head += "\n• 필수 여부: 문서마다 다르게 적혀 있어요 — " + " / ".join(
                            f"‘{v}’({', '.join(dict.fromkeys(t for t in ts if t))})" if any(ts) else f"‘{v}’" for v, ts in by.items()) + ". 어느 쪽이 맞는지는 정하지 않았어요."
                    dl = it.get("deadline") or {}
                    if dl.get("candidates"):
                        head += f"\n• 마감: 문서마다 다르게 적혀 있어요 ({' / '.join(dl['candidates'])}) — 하나로 정하지 않았으니 사무국에 확인하세요."
                    elif dl.get("date"):
                        m = cite(dl["source"]) if dl.get("source") and len(res["citations"]) < 8 else None
                        raw = dl.get("raw") or dl["date"]
                        head += f"\n• 마감: {dl['date']}" + (f" ({raw})" if raw != dl["date"] and not raw.startswith(dl["date"]) else "") + (f" — {dl['booth']}부스 기준" if dl.get("booth") else "") + (f" [{m}]" if m else "")
                    elif dl.get("by_booth"):
                        head += "\n• 마감: 부스 유형마다 달라요 — " + ", ".join(f"{b}부스 {x['date']}" for b, x in dl["by_booth"].items())
                    elif dl.get("rule"):
                        head += f"\n• 기한: {dl['rule']} (날짜가 아니라 기준일에 따라 정해지는 기한이에요)"
                    else:
                        head += "\n• 마감: 이 항목만의 마감일은 공식 문서에서 확인하지 못했어요 — 사무국 확인이 필요합니다."
                    if dl.get("rule") and (dl.get("candidates") or dl.get("date") or dl.get("by_booth")):
                        head += f"\n• 함께 적힌 기한: {dl['rule']}"
                    if dl.get("note"):
                        head += f"\n• 참고: {dl['note']}"
                    if it.get("where"):
                        head += f"\n• 제출하는 곳: {it['where']}"
                    head += "\n※ 제출·승인 여부는 EMS에서 직접 확인하세요."
        kinds = {"when": ("날짜", "시간"), "price": ("금액",), "size": ("사양", "수치"), "must": ("필수 여부",), "contact": ("연락처",)}.get(intent, ())
        topic_conflicts = [c for c in topic_conflicts if c.get("kind") in kinds]     # 질문이 묻는 종류(날짜·금액·규격…)의 값이 다를 때만 맨 앞에 올린다
        # 추출형이 첫 줄로 고른 문장 안에 '문서마다 다른 값'이 들어 있으면(예: 입장료 10,000 vs 20,000) 그 값을 단정하지 않고 출처별 값을 먼저 보여준다
        # 단, 그 '다른 값'의 주제가 질문과 닿아 있을 때만(주제의 고유어가 질문에 있음) — '조기신청 마감' 질문에 '일반 참가신청 마감' 차이를,
        # '세금계산서' 질문에 '잔금 납부 마감' 차이를 답 머리로 올리지 않는다(그런 차이는 아래 출처별 값 표와 경고문으로만 붙는다).
        dtxt = re.sub(r"\D", "", res.get("direct") or "")
        qw_c = set(word_tokens(question))
        for c in res.get("conflicts") or []:
            if c.get("kind") in kinds and c not in topic_conflicts and dtxt:
                vals = {re.sub(r"\D", "", str(sc.get("value") or "")) for sc in c.get("sources") or []}
                tw = [w for w in word_tokens(c["topic"].replace("(", " ").replace(")", " ")) if w not in self._CONF_GENERIC and len(w) >= 2]
                on_topic = any(w in qw_c or any(x.startswith(w) or w.startswith(x) for x in qw_c if len(x) >= 2) for w in tw)
                if on_topic and any(len(v) >= 3 and v in dtxt for v in vals):
                    topic_conflicts.append(c)
        if head is None and intent == "price" and not topic_conflicts:
            head = self._fact_direct(question, event_id, cite) or self._booth_price_table(question, event_id, cite)
        if head is None and intent == "contact" and not topic_conflicts:            # 연락처가 문서마다 다르면(주차 고객센터) 아래 '출처별 값'이 먼저다
            head = self._fact_direct(question, event_id, cite, kind="연락처")
        if head is None and orig is not None and intent in ("price", "contact") and not topic_conflicts:
            # 구어 질문("다친 사람이 생기면 어디로 전화해요?" → 응급·환자·의무실): 사전이 이어 준 용어가 사실값 주제에 들어 있으면 그 값을 보여 준다
            head = self._fact_direct(question, event_id, cite, kind="연락처" if intent == "contact" else "금액", groups=glossary.groups(orig))
        if head is None and topic_conflicts:
            c = topic_conflicts[0]
            by = {}
            srcs = c.get("sources") or []
            one_doc = len({(sc.get("title") or sc.get("doc_id") or "") for sc in srcs}) == 1      # 한 문서 안에서 쪽마다 값이 다른 경우: 쪽을 적어야 구별된다
            for sc in srcs:
                # 문서 이름의 마지막 마디를 24자까지. 괄호 안의 ' · '에서는 자르지 않고, 자른 끝에 괄호가 열린 채 남으면 괄호 앞까지만 쓴다
                # ('코엑스 3F Hall C 평면도(2024년 도면 · 판독본)'이 '판독본)'으로 나오던 것 — 11/18)
                t = re.split(r" · (?![^()]*\))", sc.get("title") or sc.get("doc_id") or "")[-1][:24]
                if t.count("(") > t.count(")"):
                    t = t[:t.rfind("(")].rstrip()
                by.setdefault(sc["value"], []).append(t + (f" {sc['loc']}쪽" if one_doc and t and str(sc.get("loc") or "").isdigit() else ""))
            if len(by) >= 2:
                head = f"「{c['topic']}」{self._eun(c['topic'])} 공식 문서마다 다르게 적혀 있어 하나로 답할 수 없어요.\n" + "\n".join(
                    f"• {v} — {', '.join(dict.fromkeys(t for t in ts if t))}" for v, ts in by.items()) + "\n어느 값이 맞는지는 사무국 확인이 필요합니다."
        if head:
            body = res["answer"].replace("\n\n함께 확인할 내용\n", "\n")
            body = re.sub(r"^질문에 딱 맞는 문장은 찾지 못했어요\. 가장 가까운 공식 문서 내용은 아래와 같습니다\.\n", "", body)
            warn = ""
            if "\n\n⚠" in body:
                body, warn = body.split("\n\n⚠", 1)
                warn = "" if "문서마다 다르게" in head else "\n\n⚠" + warn
            lines = [ln if ln.startswith("• ") else "• " + ln for ln in body.split("\n") if ln.strip()]
            res["answer"] = head + ("\n\n문서에서 찾은 관련 내용\n" + "\n".join(lines) if lines else "") + warn
            res["direct"] = head.split("\n")[0]
            res["direct_kind"] = "fact" if head.startswith("공식 자료에 적힌") else "rule" if "※" in head else "conflict"
        else:
            res["direct_kind"] = "quote" if res.get("direct") else None

    @staticmethod
    def _bullets(text):
        """덧붙임 글의 줄 모양을 맞춘다: 두 줄 이상이면 모든 줄을 '• '로 시작하게(':'로 끝나 아래 목록을 여는 줄은 그대로)."""
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if len(lines) < 2:
            return "\n".join(lines)
        return "\n".join(ln if ln.startswith(("•", "-", "※", "⚠")) or ln.endswith(":") else "• " + ln for ln in lines)

    _CITE_RUN = re.compile(r"(?:\[\d{1,2}\])+")

    def _tidy(self, res):
        """답 글의 겉모양만 다듬는다(내용·근거는 바꾸지 않는다).
        - 검수된 값(규칙·사실값)을 앞에 둔 답에서는 '확정 답은 아니에요' 안내를 빼고 질문을 어떻게 이해했는지만 남긴다.
        - 출처 번호를 답에 나온 순서대로 [1], [2], … 로 다시 매긴다(근거 목록도 같은 순서로).
        - '…요 [1].' 과 '…요. [1]' 이 섞이지 않게 뒤쪽 모양으로 맞추고, 빈 줄이 셋 이상 이어지지 않게 한다."""
        ans = res.get("answer") or ""
        # 2026-11-17: 답과 상관없는 문서 차이 경고는 붙이지 않는다 — 근거 문장 때문에 붙은 차이는, 최종 답 글에 그 값이 하나라도 있을 때만 남긴다
        warned = res.pop("_warned", False)
        body = re.sub(r"\n*⚠ [^\n]*사무국에 확인하세요\.", "", ans)
        flat = re.sub(r"\s", "", body)
        def shown(c):
            for sc in c.get("sources") or []:
                v, qt = re.sub(r"\s", "", str(sc.get("value") or "")), re.sub(r"\s", "", str(sc.get("quote") or ""))[:20]
                if (len(v) >= 2 and v in flat) or (len(qt) >= 8 and qt in flat):
                    return True
            # 값이 글로 된 차이(값에 숫자가 없음)는 LLM이 다른 말로 옮겨 적으면 위 글자 대조에 걸리지 않는다 → 주제의 핵심 낱말(둘 이상)이 답에 모두 나오면 그 차이를 다룬 답으로 본다.
            # — 2026-11-18 배포본: "기본부스 벽면에 타카나 피스를 써도 되나요?"의 LLM 답이 "흔적 없는 양면테이프를 먼저 붙이고…"만 적고, '양면테이프 사용 불가'와 다르다는 표시가 떨어졌다.
            vals = [str(sc.get("value") or "") for sc in c.get("sources") or []]
            if vals and not any(re.search(r"\d", v) for v in vals):
                from .text import word_tokens
                tw = [w for w in word_tokens(re.sub(r"[()]", " ", c.get("topic") or "")) if len(w) >= 2 and w not in self.db._CONFLICT_GENERIC]
                if len(tw) >= 2 and all(w in flat for w in tw):
                    return True
            return False
        # 경고 줄 때문에 '사무국 확인 필요'가 된 답(warned)은 질문 낱말로 붙은 차이도 같은 기준으로 본다
        kept = [c for c in res.get("conflicts") or [] if shown(c) or (not warned and c.get("via") != "evidence")]
        if len(kept) != len(res.get("conflicts") or []):
            res["conflicts"] = kept
            if warned:
                had = body != ans          # 경고 줄이 답에 실제로 붙어 있었을 때만 다시 쓴다(LLM이 정리한 답에는 없을 수 있다)
                ans = body
                if kept and had:
                    names = list(dict.fromkeys(c["topic"] for c in kept if c.get("topic")))[:2]
                    ans += "\n\n⚠ " + (" · ".join(f"「{t}」" for t in names) or "관련 항목") + "의 값이 공식 문서마다 달라요. 임의로 고르지 않으니 아래 출처를 보고 사무국에 확인하세요."
                elif not kept:
                    res["status"] = "근거 있음"
        if res.get("related_head") in ("rule", "fact") or res.get("direct_kind") in ("rule", "fact"):
            ans = re.sub(r"(이해하고 찾았어요\.) 문서와 표현이 달라 확정 답은 아니에요 — 관련된 공식 문서 내용이니 근거 문서를 함께 확인해 주세요\.", r"\1", ans)
            ans = re.sub(r"^문서와 표현이 달라 확정 답은 아니에요 — 관련된 공식 문서 내용이니 근거 문서를 함께 확인해 주세요\.\n", "", ans)
        ans = re.sub(r"[ \t]+((?:\[\d{1,2}\])+)([.!?])(?=\s|$)", r"\2 \1", ans)
        ans = re.sub(r"\n{3,}", "\n\n", ans).strip()
        cites = res.get("citations") or []
        order = []
        for m in re.finditer(r"\[(\d{1,2})\]", ans):
            n = int(m.group(1))
            if 1 <= n <= len(cites) and n not in order:
                order.append(n)
        rest = [n for n in range(1, len(cites) + 1) if n not in order]
        new = {old: i + 1 for i, old in enumerate(order + rest)}
        if order and any(k != v for k, v in new.items()):
            sub = lambda t: re.sub(r"\[(\d{1,2})\]", lambda m: f"[{new.get(int(m.group(1)), int(m.group(1)))}]", t)
            ans = sub(ans)
            if isinstance(res.get("direct"), str):
                res["direct"] = sub(res["direct"])
            res["citations"] = [cites[old - 1] for old in order + rest]
            for e in res.get("evidence") or []:
                if isinstance(e.get("cite"), int) and e["cite"] in new:
                    e["cite"] = new[e["cite"]]
        res["answer"] = ans

    _DEADLINE_Q = re.compile(r"마감|기한|까지|납부|제출 ?기간|신청 ?기간")
    _DATE_PATS = [re.compile(r"(?<!\d)(20\d\d)\s?[-./]\s?(\d{1,2})\s?[-./]\s?(\d{1,2})(?!\d)"),          # 2026-10-23, 2026. 10. 30.
                  re.compile(r"(?<!\d)()(\d{1,2})월\s?(\d{1,2})일"),                                    # 10월 23일
                  re.compile(r"(?<![\d.\-/])()(\d{1,2})[./](\d{1,2})(?![\d./]|\s?(?:m|M|㎡|㎜|㎝|kw|kW|KW|kg|KG|Kg|%|원|만|배|점|톤|평|인치|t(?:ons?)?\b|[VAW]\b))")]   # 10.23, 10/31

    def _mark_past_dates(self, res, question, ev, today):
        """마감·기한을 묻는 질문의 답 머리에 기준일보다 앞선 날짜가 있으면 '이미 지난 날짜'라고 덧붙인다.
        기준일 = 화면이 보낸 today(데모 화면 기준일) 없으면 오늘. 기간의 시작일('2026-02-13 ~')은 세지 않는다. 날짜 값은 바꾸지 않는다."""
        ans = res.get("answer") or ""
        head = re.split(r"\n\n(?:함께 확인할 내용|문서에서 찾은 관련 내용|덧붙임|⚠)", ans)[0]
        if not (self._DEADLINE_Q.search(question) or "마감" in head):
            return
        ref = date.fromisoformat(today) if today else date.today()
        try:
            year = int(str(ev.get("period_start") or ev.get("year") or ref.year)[:4])
        except ValueError:
            year = ref.year
        past, spans = [], []
        for pat in self._DATE_PATS:
            for m in pat.finditer(head):
                if any(a <= m.start() < b for a, b in spans):
                    continue
                spans.append(m.span())
                if re.match(r"\s*[)\]]?\s*(?:\([^)]{1,4}\))?\s*(?:\d{1,2}:\d{2})?\s*[~∼-]\s*\d", head[m.end():m.end() + 16]):
                    continue                              # 기간의 시작일
                if re.match(r"\s*\)?\s*대조", head[m.end():m.end() + 8]):
                    continue                              # '(2026-11-10 대조)' — 마감이 아니라 문서를 대조한 날짜
                try:
                    d = date(int(m.group(1) or year), int(m.group(2)), int(m.group(3)))
                except ValueError:
                    continue
                label = f"{d.month}월 {d.day}일"
                if d < ref and label not in past:
                    past.append(label)
        if not past:
            return
        note = f"\n※ 기준일({ref.month}월 {ref.day}일)로 보면 {', '.join(past)}은 이미 지난 날짜예요. 지금도 접수·수정이 되는지는 사무국에 확인하세요."
        res["answer"] = head + note + ans[len(head):]
        res["past_dates"] = past

    def _related_structured(self, res, question, event_id, ev, cond):
        """구어체 질문(느슨한 판정): 사전이 이어 준 문서 용어를 붙인 질문으로 규칙 판정·검수된 사실값·'문서마다 다른 값'을 찾아 관련 내용 맨 위에 올린다.
        값 자체는 검수된 것이지만 '질문을 그 주제로 이해한 것'은 추정이므로 화면에는 계속 '관련 문서 내용 · 답 확정 아님'으로 나간다."""
        q2 = question + " " + " ".join(glossary.expand(question))
        lead, _, body = res["answer"].partition("\n")
        warn = ""
        if "\n\n⚠" in body:
            body, warn = body.split("\n\n⚠", 1)
            warn = "\n\n⚠" + warn
        topic_conf = list(self.db.conflicts_for_question(event_id, q2))
        seen = {c.get("conflict_id") for c in res.get("conflicts", [])}
        for c in topic_conf:
            if c["conflict_id"] not in seen:
                res["conflicts"].append({**c, "origin": "DB(검수됨)"})
        tmp = {**res, "answer": "", "direct": None, "citations": res["citations"], "conflicts": res["conflicts"]}
        n_cit = len(res["citations"])
        self._structured_direct(tmp, q2, event_id, ev, cond, topic_conf, orig=question)
        head = tmp["answer"].split("\n\n문서에서 찾은 관련 내용\n")[0].strip() if tmp.get("direct_kind") in ("rule", "fact", "conflict") else ""
        from . import compose
        if head.startswith("공식 자료에 적힌 금액") and compose.intent_of(question)[0] == "when":
            head = ""      # 날짜를 묻는 말("…며칠에 끝나요?")에 금액표를 머리로 올리지 않는다 — 아래 문서 문장(조기신청 마감 2026. 8. 7.)이 답이다(2026-11-12 문서 대조에서 확인)
        if head and tmp.get("direct_kind") == "rule" and re.search(r"꼭 내야 하는 항목은 (?:모두 )?\d+가지", head.split("\n")[0]) and not self._list_only(question, event_id) \
                and not rules.extract_conditions(question, self.db.conditions(event_id))[0]:
            # 느슨하게 찾은 답에서는 '제출 항목 목록'을 머리로 올리지 않는다 — 질문이 다른 주제("점심은 뭘 준비해 줘요?")인데 '뭘 준비'라는 말만으로
            # "꼭 내야 하는 항목 6가지"가 맨 위에 오고, 정작 찾은 내용(사무국 답변)은 아래로 밀렸다(11/17 임베딩을 켠 테스트에서 확인).
            # 부스 유형·조건만 묻는 질문("독립부스는 뭘 준비해야 해요?", "위험물은 어떤 서류를 내요?")은 그대로 목록으로 답한다.
            head = ""
            del res["citations"][n_cit:]      # 목록을 만들며 붙인 출처도 함께 뺀다
        if head:
            res["answer"] = lead + "\n" + head + ("\n\n문서에서 찾은 관련 내용\n" + body.strip() if body.strip() else "") + ("" if "문서마다 다르게" in head else warn)
            res["related_head"] = tmp["direct_kind"]
            if res["conflicts"] and res["status"] == "근거 있음":
                res["status"] = "사무국 확인 필요"
        res["direct"], res["direct_kind"] = None, "related"

    def _llm_compose(self, res, question, ev, ctx, applied):
        """LLM으로 답을 정리해 res["answer"]를 바꾼다. 검사(llm.check)에 걸리거나 오류면 추출형 답을 그대로 둔다.
        - 규칙·사실값·출처별 값으로 만든 확정 답(rule/fact/conflict)이 있으면 그 답은 그대로 두고 '덧붙임'만 LLM이 쓴다.
        - 그 밖에는 LLM이 근거로 답 전체를 쓴다. LLM이 '근거부족'이라고 하면 추출형 답(가장 가까운 내용)을 유지한다."""
        kind = res.get("direct_kind")
        answer0 = res["answer"]
        warn = ""
        if "\n\n⚠" in answer0:
            answer0, warn = answer0.split("\n\n⚠", 1)
            warn = "\n\n⚠" + warn
        # 검수된 값으로 만든 답 머리(규칙 판정·사실값·출처별 값)는 LLM이 다시 쓰지 않는다. 구어 질문(관련 문서)에 붙인 머리(related_head)도 마찬가지다
        # — 2026-11-12 배포본 측정: 이 머리를 LLM이 통째로 다시 쓰면서 '10.23 / 10.30' 같은 출처별 값이 "문서마다 달라요" 한마디로 줄었다.
        verified = kind in ("rule", "fact", "conflict") or (kind == "related" and res.get("related_head") in ("rule", "fact", "conflict"))
        head = answer0.split("\n\n문서에서 찾은 관련 내용\n")[0] if verified else None
        conflicts = []
        # LLM에는 답에 붙은 충돌뿐 아니라, LLM이 읽게 될 근거 본문 안에 값이 들어 있는 충돌도 모두 알려 준다(화면의 출처별 값 표에는 더하지 않는다).
        # — 배포본에서 '잔금 납부 마감은 10월 30일'처럼 근거 한 곳의 값을 덧붙임에 단정해 쓴 것을 확인(이 값은 문서마다 10.23 / 10.30으로 다르다).
        known = {c.get("conflict_id") for c in res.get("conflicts") or []}
        ctx_text = "\n".join(t for _, _, t in ctx)
        try:
            more = [c for c in self.db.conflicts_for_chunks([{"doc_id": d, "content": ctx_text} for d in {c.get("doc_id") for c in res.get("citations") or []} if d])
                    if c.get("conflict_id") not in known]
        except Exception:  # noqa: BLE001 — 충돌 조회가 실패해도 답은 만든다
            more = []
        # 인용한 문서가 충돌 출처 문서가 아니어도, 근거 본문이 그 항목을 다루고(주제 낱말 둘 이상) 그 값 가운데 하나를 담고 있으면 알려 준다.
        # — 배포본: "타카 써도 돼요?"에 알파·프리미엄 부스 매뉴얼의 '합판 손궤비 50,000원/장'만 보고 단정(조립부스 매뉴얼에는 70,000원과 50,000원이 함께 적혀 있다).
        try:
            from .text import word_tokens
            flat_ctx, digits_ctx = re.sub(r"\s+", "", ctx_text), re.sub(r"[,\s]", "", ctx_text)
            have = known | {c.get("conflict_id") for c in more}
            for c in self.db.conflicts(ev.get("event_id")):
                if c.get("conflict_id") in have:
                    continue
                tw = [w for w in word_tokens(re.sub(r"[()]", " ", c.get("topic") or "")) if len(w) >= 2]
                vals_d = {re.sub(r"\D", "", str(sc.get("value") or "")) for sc in c.get("sources") or []} - {""}
                if sum(1 for w in tw if w in flat_ctx) >= min(2, len(tw)) and any(len(v) >= 4 and v in digits_ctx for v in vals_d):
                    more.append(c)
        except Exception:  # noqa: BLE001
            pass
        for c in list(res.get("conflicts") or []) + more:
            vals = [(sc.get("value"), (sc.get("title") or sc.get("doc_id") or "")[:30]) for sc in (c.get("sources") or []) if sc.get("origin") != "team_v13"]
            if len({v for v, _ in vals}) >= 2:
                conflicts.append({"topic": c.get("topic"), "values": vals[:6]})
        # 장소에 홀까지 적는다(예: '코엑스 Hall C (3층)') — 홀을 주지 않으면 홀별 값이 나오는 질문에 LLM이 "이 행사가 열리는 홀이 어디인지는 확인하지 못했어요"라고 덧붙였다(운영사 답, 11/17)
        ev_line = f"{ev.get('name') or ev.get('event_id')} ({' '.join(x for x in (ev.get('venue'), ev.get('hall')) if x)} {ev.get('period_start') or ''}~{ev.get('period_end') or ''})"
        user = llm.build_user(question, ev_line, ctx, confirmed=head,
                              conflicts=conflicts, conditions=applied, supplement=bool(head))
        text = llm.call(user, max_tokens=350 if head else 700)
        if text is None:
            st = llm.status()
            res["mode"] = "extractive" + (f" (LLM 미사용: {st['last_error']})" if st.get("last_error") else "")
            return
        text = llm.clean(text)
        text0 = text      # 거르기 전 글 — 앞 문장이 걸러져 홀로 남은 '그로 인한…' 문장을 찾는 데 쓴다(_drop_dangling)
        if text.replace(".", "").strip() == llm.NO_ANSWER or text.startswith(llm.NO_ANSWER):
            res["mode"] = "extractive (LLM: 덧붙일 내용 없음)" if head else "extractive (LLM: 근거가 질문에 답하지 못함)"
            if not head and res.get("tier") == "relaxed":
                # 구어 질문으로 찾은 '관련 문서 내용'(확정 아님)을 LLM도 "질문에 답하지 못한다"고 봤다 → 낱말만 겹친 내용일 가능성이 높으므로 내놓지 않고 보류한다
                # (예: "부스에서 물건 팔아도 되나요?"에 전시품 배치 규정). 검수된 답 머리가 있는 답은 여기 오지 않는다.
                res.update(status="확인 필요", mode="none (LLM: 관련 문서가 질문에 답하지 못함)", evidence=[], citations=[], conflicts=[], direct=None, direct_kind=None,
                           answer="이 내용은 등록된 공식 문서에서 찾지 못했어요. 추측해서 답하지 않고, 질문을 사무국 질문함에 전달해 둘게요.")
                res["debug"] = {**(res.get("debug") or {}), "reason": "관련 문서가 질문에 답하지 못함"}
                return
            if not head and res.get("direct"):      # 추출형이 '직접 답'이라 내놓은 문장도 LLM은 답이 아니라고 봤다 → 단정하지 않는 문구로 낮춘다
                body = answer0.replace("\n\n함께 확인할 내용\n", "\n")
                lines = [ln if ln.startswith("• ") else "• " + ln for ln in body.split("\n") if ln.strip()]
                res["answer"] = "질문에 딱 맞는 문장은 찾지 못했어요. 가장 가까운 공식 문서 내용은 아래와 같습니다.\n" + "\n".join(lines) + warn
                res["direct"], res["direct_kind"] = None, None
            return
        # 근거 조각의 제목(라벨)도 LLM이 읽는다 → 제목에 있는 숫자(예: '2024년 도면')를 옮겨 적은 답을 '근거에 없는 숫자'로 버리지 않는다(운영사 화물출입구 답, 11/17)
        allowed = question + "\n" + ev_line + "\n" + (head or "") + "\n" + "\n".join(f"{lb}\n{t}" for _, lb, t in ctx) + "\n" + " ".join(
            f"{v} {src}" for c in conflicts for v, src in c["values"])      # 출처 이름도 LLM이 읽는다(예: '평면도(2024년 도면 · 판독본)')
        ok, why = llm.check(text, allowed, max(n for n, _, _ in ctx))
        if ok and conflicts and not head:
            # 문서마다 다른 값을 LLM이 하나만 골라 단정하지 않았는지: 충돌 값 가운데 하나만 답에 나오면 버린다
            for c in conflicts:
                vs = {re.sub(r"\D", "", str(v))[:8] for v, _ in c["values"]} - {""}
                hit = {v for v in vs if v and v in re.sub(r"\D", "", text)}
                if len(vs) >= 2 and len(hit) == 1 and "확인" not in text:
                    ok, why = False, f"문서마다 다른 값({c['topic']}) 중 하나만 단정"
        if not ok:
            llm.note_rejected()
            res["mode"] = f"extractive (LLM 답변 폐기: {why})"
            return
        # 문서에 없는 짐작("…일 가능성이 높아요", "…로 보여요")이 든 문장은 뺀다. 문서가 그렇게 적은 표현은 남긴다(llm.drop_guesses).
        text, n_guess = llm.drop_guesses(text, "\n".join(t for _, _, t in ctx))
        if n_guess:
            res["debug"] = {**(res.get("debug") or {}), "llm_guess_sentences_dropped": n_guess}
        # '문서마다 다른 값'(글로 된 값)의 한쪽만 적은 문장도 뺀다 — 값은 확정 답·출처별 값 표에서만 보이게 한다
        text, n_side = llm.drop_one_sided(text, conflicts)
        if n_side:
            res["debug"] = {**(res.get("debug") or {}), "llm_one_sided_sentences_dropped": n_side}
        if not head:
            text = self._drop_dangling(text0, text)
        if not re.search(r"\[\d{1,2}\]", text):      # 남은 글에 출처가 붙은 문장이 없다 → LLM 글을 쓰지 않는다
            res["mode"] = "extractive (LLM: 덧붙일 내용 없음)" if head else "extractive (LLM 답변 폐기: 추측 문장을 빼면 남는 내용 없음)"
            return
        if head:
            # 덧붙임에는 확정 답에 없는 날짜·시각·금액을 새로 쓰지 않는다: 그런 값이 든 문장은 뺀다(문서마다 다른 값을 하나만 옮겨 적는 일을 막는다). 절차·조건·주의사항은 남는다.
            try:
                disputed = {re.sub(r"\D", "", str(sc.get("value") or ""))[-4:] for c in self.db.conflicts(ev.get("event_id"))
                            for sc in c.get("sources") or []} - {""}
            except Exception:  # noqa: BLE001
                disputed = set()
            text = self._drop_unconfirmed_values(text, head + "\n" + question, {d for d in disputed if len(d) >= 3})
            text = self._drop_dangling(text0, text, addon=True)
            # 거르면서 뺀 문장을 처리 기록에 남긴다(앞머리 60자, 최대 4개) — 배포본에서 '왜 이 문장만 남았나'를 확인할 수 있게
            _k = lambda x: re.sub(r"\s*\[\d{1,2}\]", "", x).strip()
            _kept = {_k(x) for x in self._sentences(text)}
            _gone = [(i, _k(x)[:60]) for i, x in enumerate(self._sentences(text0)) if _k(x) not in _kept]
            if _gone:
                res["debug"] = {**(res.get("debug") or {}), "llm_addon_dropped": [f"{i + 1}번째: {t}" for i, t in _gone[:4]]}
            if not text:
                res["mode"] = "extractive (LLM: 덧붙일 내용 없음)"
                return
            res["answer"] = head + "\n\n덧붙임\n" + self._bullets(text) + warn
        else:
            res["answer"] = text + warn
            res["direct"] = text.split("\n")[0]
            res["direct_kind"] = "llm"
        res["mode"] = "llm"

    _VALUE = re.compile(r"\d{1,2}\s?월\s?\d{1,2}\s?일|(?<![\d.])\d{1,2}\s?[./]\s?\d{1,2}(?![\d%.])|20\d\d\s?[.\-/년]\s?\d{1,2}|\d{1,2}\s?시(?!간)|\d{1,2}:\d{2}|\d[\d,]*\s?(?:원|만원|천원)")

    _SENT = re.compile(r"(?:(?<=[^\d\s][.!?])|(?<=\]))\s+(?=[^\[\s])")
    # 앞 문장을 가리키는 말: 앞 문장이 없으면 뜻이 통하지 않는다
    _ANAPHOR = re.compile(r"그로 인한|그로 인해|이로 인한|이로 인해|그 경우|이 경우|그렇지 않으면|이에 따라|^(?:그러면|그래서|따라서|이때|그때|그 뒤|그 후|이후에는)[ ,]")
    # 무엇을 하지 않았는지 말하지 않고 시작하는 문장("확인하지 않아 생긴 손해는…"): 앞 문장이 '무엇을'을 말해 줘야 뜻이 통한다
    _NEG_OPENER = re.compile(r"^(?:확인하지 않|지키지 않|따르지 않|그러지 않|그렇게 하지 않|이를 (?:어기|위반|지키지 않))")

    @classmethod
    def _sentences(cls, text):
        out = []
        for line in (text or "").split("\n"):
            body = line[2:] if line.startswith("• ") else line
            out += [x.strip() for x in cls._SENT.split(body.strip()) if x.strip()]
        return out

    @classmethod
    def _drop_dangling(cls, original, filtered, addon=False):
        """거르는 단계가 앞 문장을 뺀 탓에 홀로 남은 '그로 인한…'·'이 경우…' 문장을 뺀다.
        (11/17 배포본: "철거는 몇 시부터 해요?" 덧붙임이 "사무국은 그로 인한 손상이나 손해에 책임지지 않아요." 한 문장만 남았다 — 앞 문장은 새 시각이 들어 있어 걸러졌다.)
        원래 글에서 바로 앞 문장이 남아 있으면 건드리지 않는다.
        addon=True(확정 답 아래 '덧붙임'): 덧붙임의 맨 첫 문장이 "확인하지 않아 생긴…"처럼 무엇을 안 했는지 없이 시작하면 그것도 뺀다 —
        바로 위 확정 답의 "사무국 확인이 필요해요"를 가리키는 말로 읽혀 원문(가구 수거 때 서랍 확인)과 다른 뜻이 된다(11/17 배포본에서 확인)."""
        orig = cls._sentences(original)
        key = lambda x: re.sub(r"\s*\[\d{1,2}\]", "", x).strip()
        kept = {key(x) for x in cls._sentences(filtered)}
        drop = set()
        for i, x in enumerate(orig):
            if key(x) not in kept:
                continue
            neg = bool(cls._NEG_OPENER.search(key(x)))
            if (cls._ANAPHOR.search(key(x)) or neg) and i > 0 and (key(orig[i - 1]) not in kept or key(orig[i - 1]) in drop):      # 맨 첫 문장은 질문·확정 답을 가리킬 수 있어 그대로 둔다
                drop.add(key(x))
            elif neg and addon and i == 0:
                drop.add(key(x))
        if not drop:
            return filtered
        out = []
        for line in (filtered or "").split("\n"):
            bullet = "• " if line.startswith("• ") else ""
            keep = [x for x in cls._SENT.split(line[len(bullet):].strip()) if x.strip() and key(x) not in drop]
            if keep or not line.strip():
                out.append(bullet + " ".join(keep) if keep else line)
        return "\n".join(out).strip()

    @classmethod
    def _drop_unconfirmed_values(cls, text, confirmed, disputed=()):
        """LLM 덧붙임에서 날짜·시각·금액이 든 문장을 거른다. 남기는 것은 값이 없는 문장, 그리고 값이 모두 확정 답(confirmed)에 이미 나온 문장뿐이다.
        disputed(문서마다 다른 값들의 숫자열)에 드는 값은 확정 답에 있더라도 뺀다 — 확정 답의 '출처별 값'은 한 항목의 것인데,
        덧붙임이 같은 숫자를 다른 항목(예: 잔금 마감)의 값으로 단정해 쓰는 일이 있었다(2026-11-12 배포본). 남는 문장이 없으면 빈 글."""
        have = re.sub(r"\D", "", confirmed or "")
        out = []
        for line in (text or "").split("\n"):
            bullet = "• " if line.startswith("• ") else ""
            keep = []
            # 문장 끝에서만 나눈다: '2026. 8. 7.'처럼 숫자 뒤의 점에서는 나누지 않고, 출처 표시([2])는 앞 문장에 붙여 둔다
            for sent in re.split(r"(?:(?<=[^\d\s][.!?])|(?<=\]))\s+(?=[^\[\s])", line[len(bullet):].strip()):
                vals = [re.sub(r"\D", "", m.group(0)) for m in cls._VALUE.finditer(sent)]
                if sent and all(v and v in have and not any(v in d or d in v for d in disputed) for v in vals):
                    keep.append(sent)
            if keep:
                out.append(bullet + " ".join(keep))
        return "\n".join(out).strip()

    @staticmethod
    def _eun(word):
        """조사 은/는: 마지막 한글 글자의 받침 유무로 고른다(괄호·기호는 건너뜀)."""
        for ch in reversed(word or ""):
            if "가" <= ch <= "힣":
                return "은" if (ord(ch) - 0xAC00) % 28 else "는"
        return "은(는)"

    _GROUP_GENERIC = {"금액", "비용", "연락처", "전화", "위치", "층", "마감", "기한", "기간", "일정", "필수", "수량", "인원", "매수", "물품", "전시품", "담당자", "변경",
                      "참가업체", "참가기업", "현장", "해외", "규격", "높이", "m", "공급", "납부", "할인", "준비", "배포", "표기", "첨부", "업로드"}

    _BOOTH_PRICE_Q = re.compile(r"참가비|부스비|참가료|부스료|참가 ?비용|부스.{0,6}(값|가격|비용|얼마)")
    _BOOTH_PRICE_TOPIC = re.compile(r"^부스 (\S+부스) (조기신청|일반신청)(\([^)]*\))?$")

    def _booth_price_table(self, question, event_id, cite):
        """'참가비 얼마예요?'처럼 부스 유형을 말하지 않은 참가비 질문: 검수된 부스 단가(사실값)를 부스 유형별로 모아 보여 준다.
        질문에 다른 주제어(환불·계약금·전기…)가 있으면 하지 않는다. 값이 없으면 None."""
        from . import compose
        if not self._BOOTH_PRICE_Q.search(question):
            return None
        if [w for w in compose._stem(compose.qwords(question), self.index, event_id) if w not in self._FACT_SKIP]:
            return None
        rows = self.db.q("SELECT * FROM facts WHERE event_scope=? AND kind='금액' AND origin='structured' AND fact_id NOT IN (SELECT fact_id FROM conflict_facts)", event_id)
        by, units, src = {}, set(), {}
        for f in rows:
            m = self._BOOTH_PRICE_TOPIC.match(f["topic"] or "")
            if not m or not re.fullmatch(r"\d{4,}", str(f["value_norm"] or "")) or not f["quote"]:
                continue
            by.setdefault(m.group(1), []).append((m.group(2) + (m.group(3) or ""), int(f["value_norm"])))
            units.add((f["unit"] or "").replace("KRW/", "").strip())
            src.setdefault(f["quote"], f)
        if len(by) < 2:
            return None
        nums = [cite({"doc_id": f["doc_id"], "title": f["ref_title"], "loc": f["loc"], "quote": f["quote"], "verified": True}) for f in list(src.values())[:2]]
        unit = f" ({' / '.join(sorted(u for u in units if u))} 기준)" if units - {""} else ""
        opts = [o for c in self.db.conditions(event_id) for o in (c.get("options") or [])]      # 부스 유형은 신청 화면의 순서(조립·알파·프리미엄·독립)로
        rank = lambda b: next((i for i, o in enumerate(opts) if b.startswith(o)), len(opts))
        lines = [f"• {booth} — " + " · ".join(f"{label} {val:,}원" for label, val in sorted(vals, key=lambda x: x[1])) for booth, vals in sorted(by.items(), key=lambda kv: rank(kv[0]))]
        return f"공식 자료에 적힌 부스 참가비예요{unit}. " + "".join(f"[{n}]" for n in nums) + "\n" + "\n".join(lines)

    _FACT_SKIP = {"비용", "가격", "단가", "금액", "요금", "추가", "신청", "사용", "부스", "부대시설", "참가비", "부스비", "참가", "코엑스", "담당", "부서", "어디", "참가료", "부스료", "이메일", "메일", "주소", "전화번호", "연락처"}

    def _fact_direct(self, question, event_id, cite, kind="금액", groups=None):
        """금액·연락처 질문: 사실값 표(facts, 인용문이 원문과 대조된 값)에서 질문 주제와 맞는 값을 찾아 먼저 보여준다. 없으면 None."""
        from . import compose
        skip = self._FACT_SKIP
        words = [w for w in compose._stem(compose.qwords(question), self.index, event_id) if w not in skip]
        if groups is not None:      # 구어 질문: 낱말 전부가 아니라 '사전이 이어 준 주제어 묶음'마다 하나씩 맞으면 된다(흔한 말만 있는 묶음은 주제로 치지 않는다)
            # '참가비·부스비'처럼 금액 질문이면 으레 붙는 말만 있는 묶음도 주제로 치지 않는다(사실값 제목에는 '부스 조립부스 일반신청'처럼 그 말이 없다)
            groups = [[t.lower() for t in g] for g in groups if not all(t in self._GROUP_GENERIC or t in skip for t in g)]
            if not groups:
                return None
        elif not words:
            return None
        rows = self.db.q("SELECT * FROM facts WHERE event_scope IN (?, 'coex') AND kind=? AND fact_id NOT IN (SELECT fact_id FROM conflict_facts)", event_id, kind)
        order = {"structured": 0, "rental_table": 1, "rules": 2, "team_v13": 3}
        scored = []
        for f in rows:
            hay = (f["topic"] or "").replace(" ", "").lower()
            if groups is not None:
                ok = all(any(t.replace(" ", "") in hay for t in g) for g in groups)
            else:
                hit = [w for w in words if any(v in hay for v in compose._variants(w))]
                ok = bool(hit) and len(hit) == len(words)
            if ok and f["quote"]:
                scored.append((0 if (f["event_scope"] == event_id) != bool(getattr(self.index.ctx, "prefer_platform", False)) else 1, order.get(f["origin"], 9), len(hay), f))
        if not scored:
            return None
        scored.sort(key=lambda x: x[:3])
        out, seen = [], set()
        for _, _, _, f in scored:
            norm = str(f["value_norm"] or "")
            unit = (f["unit"] or "").replace("KRW/", "").replace("KRW", "").strip()
            if kind == "연락처":
                val, key = "☎ " + f["value_raw"], (re.sub(r"\D", "", f["value_raw"]), "")
            elif re.fullmatch(r"\d{3,}", norm):                # 정규화된 금액이 있으면 그 값을(표 한 행에 여러 금액이 있어도 헷갈리지 않게)
                # 같은 값이 단위 표기만 달리("1kW"/"kW", "1port"/"port(VAT 별도)"/"포트") 여러 번 나오면 한 줄만 보여 준다
                ukey = re.sub(r"\(.*?\)|\s", "", unit).lower().lstrip("1").replace("포트", "port")
                val, key = f"{int(norm):,}원" + (f" / {unit}" if unit else ""), (norm, ukey)
            else:
                val = re.sub(r"\s*\|\s*", " · ", f["quote"]).strip(" ·")
                key = (re.sub(r"\D", "", val), "")
                if not re.search(r"\d[\d,]{3,}|무료", val):
                    continue
            if key in seen:
                continue
            seen.add(key)
            n = cite({"doc_id": f["doc_id"], "title": f["ref_title"], "loc": f["loc"], "quote": f["quote"], "verified": True})
            out.append(f"• {f['topic']} — {val} [{n}]")
            if len(out) == 3:
                break
        if not out:
            return None
        return ("공식 자료에 적힌 연락처입니다.\n" if kind == "연락처" else "공식 자료에 적힌 금액입니다.\n") + "\n".join(out)

    def profile(self, session, event_id):
        self._event(event_id)
        return {"session": self._text(session, "session", 64), "event_id": event_id, **self.store.profile(session, event_id)}

    def set_profile(self, session, event_id, conditions):
        self._event(event_id, need_rules=True)
        session = self._text(session, "session", 64)
        clean = self._conditions(event_id, conditions)
        self.store.set_profile(session, event_id, clean)
        return {"ok": True, "conditions": clean}

    # 2026-11-21: 데모 업무 상태(제출·검토·승인·문의·이슈·배정·이력)를 서버에 공유 — 3역할이 다른 기기에서도 같은 흐름을 본다.
    _WF_KEYS = ("req", "extraReq", "sub", "inq", "iss", "log", "assign", "sent", "done", "cst", "notes")   # 2026-11-23 notes = 주최사가 쓴 공지(목록)
    _WF_MAX = 256 * 1024
    _WF_LISTS = ("extraReq", "log", "sent", "notes")
    _WF_SPACES = 20      # 2026-11-23: 공간 이름을 마음대로 만들어 저장소를 채우지 못하게 — 새 공간은 20개까지

    def workflow(self, space):
        return self.store.workflow(self._wf_space(space))

    def set_workflow(self, space, data, role=None):
        space = self._wf_space(space)
        if not isinstance(data, dict):
            raise BadRequest("data 는 객체여야 합니다.")
        clean = {k: data[k] for k in self._WF_KEYS if k in data}
        for k, v in clean.items():
            # 2026-11-23: 화면이 기대하는 모양만 받는다(목록 3개 · 나머지는 객체). 모양이 틀린 값이 공유되면 모든 사람 화면이 깨진다.
            if not isinstance(v, list if k in self._WF_LISTS else dict):
                raise BadRequest("형식이 맞지 않는 항목입니다.", {"key": k, "want": "list" if k in self._WF_LISTS else "object"})
        if len(json.dumps(clean, ensure_ascii=False).encode("utf-8")) > self._WF_MAX:
            raise BadRequest("업무 상태가 너무 큽니다.", {"max_bytes": self._WF_MAX})
        role = role if role in ("exhibitor", "organizer", "operator") else None
        return self.store.set_workflow(space, clean, role, max_spaces=self._WF_SPACES)

    @staticmethod
    def _wf_space(space):
        space = (space or "desk-demo").strip()
        if not re.fullmatch(r"[a-z0-9-]{1,40}", space):
            raise BadRequest("space 는 영문 소문자·숫자·하이픈 40자까지입니다.")
        return space

    def todos(self, session, event_id):
        self._event(event_id)
        session = self._text(session, "session", 64)
        return {"session": session, "event_id": event_id, "items": self.store.todos(session, event_id),
                "note": "사용자가 스스로 표시한 완료 상태. EMS 제출·승인 상태가 아니다."}

    def set_todo(self, session, event_id, item_id, done, note=None):
        self._event(event_id, need_rules=True)
        session = self._text(session, "session", 64)
        if not any(i["item_id"] == item_id for i in self.db.items(event_id)):
            raise NotFound("제출 항목이 없습니다.", {"item_id": item_id})
        self.store.set_todo(session, event_id, item_id, bool(done), (note or "")[:300] or None)
        return {"ok": True, "items": self.store.todos(session, event_id)}

    # 내 일정: 사용자가 달력에 직접 넣은 일(세션별). 공식 마감·제출 상태와는 별개다.
    def my_tasks(self, session, event_id):
        self._event(event_id)
        session = self._text(session, "session", 64)
        return {"session": session, "event_id": event_id, "items": self.store.my_tasks(session, event_id)}

    def add_my_task(self, session, event_id, date, title):
        self._event(event_id)
        session = self._text(session, "session", 64)
        title = self._text(title, "title", 80)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date or "")):
            raise BadRequest("date는 YYYY-MM-DD 형식이어야 합니다.", {"date": date})
        new_id = self.store.add_my_task(session, event_id, date, title)
        return {"ok": True, "id": new_id, "items": self.store.my_tasks(session, event_id)}

    def delete_my_task(self, session, event_id, task_id):
        self._event(event_id)
        session = self._text(session, "session", 64)
        if not self.store.delete_my_task(session, event_id, int(task_id)):
            raise NotFound("일정이 없습니다.", {"id": task_id})
        return {"ok": True, "items": self.store.my_tasks(session, event_id)}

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

    def answer_eval(self, run=False, force=False):
        """답 정확도 평가를 이 서버에서 직접 돌린다(배포본 수치용). run=True면 뒤에서 시작하고 상태를 돌려준다 — 끝나면 같은 주소가 결과를 준다.
        질문 기록은 남기지 않는다(record=False). 끝난 지 10분 안이면 다시 돌리지 않는다."""
        from ..eval import answers
        out = answers.run_in_background(self, force=force) if run else answers.status()
        out["search"] = self._search_mode()
        out["knowledge_db_built_at"] = self.health()["knowledge_db"]["built_at"]
        return out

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

    # 협력업체 명단을 찾는 말인지: '업체'를 알려 달라/어디냐/연락처 … 규정을 묻는 말("아무 업체나 해도 되나요?")은 문서 답으로 보낸다.
    # 업체를 '추천'해 달라는 말은 여기서 받지 않는다 — 추천하지 않는다는 기존 안내(보류)가 그대로 나가야 한다.
    _PARTNER_ASK = re.compile(r"(협력|등록|지정)\s*업체.{0,12}(알려|목록|리스트|명단|어디|연락처|전화|찾)|업체.{0,8}(알려|목록|리스트|명단|연락처|전화번호|찾아|어디)|(어느|어떤|무슨)\s*업체(가|들이)?\s*있")
    _PARTNER_NOT = re.compile(r"추천|소개|아무\s*업체|해도\s*되|써도\s*되|가능한가|되나요|돼요\?|안\s*되|뭐예요|무엇|꼭")
    _PARTNER_CATS = [("전시디자인 설치", r"부스\s*(시공|디자인|설치|제작)|전시\s*디자인|장치\s*(업체|공사)|시공\s*업체|디자인"), ("전기시설", r"전기"), ("목공조립판넬", r"목공|조립\s*판넬|판넬"),
                     ("카펫/파이텍스", r"카펫|카페트|파이텍스"), ("급배수/압축공기", r"급배수|압축\s*공기|수도|배수"), ("구조해석", r"구조\s*(해석|계산)"), ("광고시설물", r"광고|현수막|배너"),
                     ("경비", r"경비|보안|경호"), ("가구비품", r"가구|비품|집기|렌탈|대여"), ("운수통관", r"운송|운수|통관|물류|화물\s*운"), ("매표", r"매표"), ("리깅", r"리깅|트러스"),
                     ("등록", r"등록\s*(시스템|대행|운영|데스크)|참관객\s*등록"), ("지게차", r"지게차"), ("철거", r"철거")]

    def _partner_answer(self, question):
        q = question or ""
        if not self._PARTNER_ASK.search(q) or self._PARTNER_NOT.search(q):
            return None
        d = self.partners()
        if not d.get("total"):
            return None
        src = f"「{d.get('title') or '코엑스 전시장 등록업체'}」 명단"
        cats = [c for c, pat in self._PARTNER_CATS if re.search(pat, q)]
        if not cats:
            lines = [f"{src}에는 {len(d['categories'])}개 업종 {d['total']}개사가 있어요. 어떤 업종을 찾으세요?"]
            lines += [f"• {c['category']} — {c['count']}곳" for c in d["categories"]]
            lines.append("전체 명단과 전화·홈페이지는 Library의 ‘협력업체 리스트’에서 볼 수 있어요.")
            return "\n".join(lines)
        out = []
        for cat in cats[:2]:
            items = [x for x in d["items"] if x["category"] == cat]
            show = items[:8]
            out.append(f"{src}의 ‘{cat}’ 업종은 {len(items)}곳이에요." + (f" 명단에 적힌 순서대로 {len(show)}곳만 보여 드려요(추천 순서가 아니에요)." if len(items) > len(show) else ""))
            out += [f"• {x['company']}" + (f" — ☎ {x['phone']}" if x.get("phone") else "") for x in show]
        out.append("전체 명단과 홈페이지는 Library의 ‘협력업체 리스트’에서 업종을 골라 볼 수 있어요. 어느 업체가 맞는지는 제가 고르지 않아요 — 견적·일정은 업체에 직접 확인하세요.")
        return "\n".join(out)

    def schedule(self, event_id):
        """공식 일정(매뉴얼 '전시회 주요일정'에 적힌 날짜·시간). 문서마다 값이 다른 항목은 그 값들을 함께 붙인다 — 하나를 고르지 않는다."""
        p = os.path.join(ROOT, "data", "schedule", f"{event_id}.json")
        if not os.path.exists(p):
            return {"event_id": event_id, "items": [], "note": "이 전시회에는 정리된 공식 일정이 아직 없어요."}
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        conf = {c["conflict_id"]: c for c in self.conflicts(event_id)}
        for it in d["items"]:
            c = conf.get(it.get("conflict_id"))
            it["conflict"] = {"topic": c["topic"], "values": list(dict.fromkeys(x["value"] for x in c["sources"]))} if c else None
        return d

    # ── 제출 전 점검(소싱인마켓 데모 양식): 올린 파일을 읽어 정해 둔 기준으로 확인한다. LLM을 쓰지 않는다.
    def precheck_types(self, event_id):
        from . import precheck as pc
        spec = pc.load(event_id)
        if not spec:
            return {"event_id": event_id, "types": [], "note": "이 전시회에는 점검 기준이 아직 없어요."}
        return {"event_id": event_id, "note": spec["note"], "types": [
            {"id": t["id"], "name": t["name"], "item": t.get("item"), "where": t.get("where"), "fields": t["fields"], "official_form": t.get("official_form"), "ems_no": t.get("ems_no"), "form_note": t.get("form_note"),
             "checks": [{"id": c["id"], "label": c["label"], "basis": c["basis"], "infer": bool(c.get("infer")), "source": c.get("source")} for c in t["checks"]],
             "basis_count": {"doc": sum(1 for c in t["checks"] if c["basis"] == "doc"), "demo": sum(1 for c in t["checks"] if c["basis"] == "demo")}}
            for t in spec["types"]]}

    def precheck(self, event_id, type_id, filename, content_b64=None, text=None):
        from . import precheck as pc
        spec = pc.load(event_id)
        if not spec:
            return {"error": "이 전시회에는 점검 기준이 아직 없어요."}
        try:
            if text is None:
                text = pc.extract_text(filename, pc.decode(content_b64))
            res = pc.run(spec, type_id, filename, text, self.partners().get("items"))
        except Exception as e:      # 읽지 못한 파일은 판정하지 않고 그렇다고 알린다
            out = {"error": str(e) or "파일을 읽지 못했어요.", "filename": filename}
            # 2026-11-21: 다른 종류 서류를 올린 경우(칸을 못 읽음) — 칸이 가장 많이 맞는 서류 종류를 알려 준다
            if text and any(t["id"] == type_id for t in spec["types"]):
                best = max(((len(pc.parse_fields(text, t["fields"])), t) for t in spec["types"] if t["id"] != type_id), key=lambda x: x[0], default=(0, None))
                if best[0] >= 2:
                    out["suggest_type"] = {"id": best[1]["id"], "name": best[1]["name"]}
                    out["error"] = f"이 파일은 고른 서류 종류의 양식이 아니라 「{best[1]['name']}」 양식으로 보여요. 서류 종류를 「{best[1]['name']}」(으)로 바꿔 다시 올려 주세요."
            return out
        res["log_id"] = self.store.log_precheck(event_id, res)      # 결과(걸린 기준)만 남긴다. 파일 내용은 저장하지 않는다
        self._pc_keep(res["log_id"], res)
        return res

    # ── 제출 전 점검 AI 분석(2026-11-19): 규칙 판정은 그대로 두고, LLM이 종합 의견·수정 방법·예시 값·다시 볼 칸·문의 초안을 쓴다(precheck_ai).
    #    점검 결과(읽어 낸 칸 값 포함)는 AI 분석에 쓰려고 서버 메모리에만 잠깐 둔다(최근 200건, DB·파일에 저장하지 않음, 재시작하면 사라짐).
    #    화면은 log_id만 보낸다 — 화면이 보낸 결과를 그대로 믿고 LLM에 넘기지 않게.
    _PC_KEEP = 200

    def _pc_keep(self, log_id, res):
        import collections
        import threading
        if not hasattr(self, "_pc_mem"):
            self._pc_mem, self._pc_ai, self._pc_lock = collections.OrderedDict(), {}, threading.Lock()
        with self._pc_lock:
            self._pc_mem[log_id] = res
            while len(self._pc_mem) > self._PC_KEEP:
                old, _ = self._pc_mem.popitem(last=False)
                self._pc_ai.pop(old, None)

    def mail_draft(self, event_id, kind, instruction, subject, body, sender, cats):
        """메일 초안 AI(2026-11-19): 지금 초안을 요청에 맞게 LLM이 다시 쓴다. 행사 공식 정보(이름·기간·장소)만 서버가 붙인다. 받는 사람 이름·이메일은 받지 않는다."""
        from . import mail_ai as ma
        if kind not in ma.KIND_KO:
            raise BadRequest("kind는 buyer·prospect·partner 중 하나여야 합니다.", {"kind": str(kind)[:20]})
        def txt(v, n, name):
            if not isinstance(v, str):
                raise BadRequest(f"{name}은(는) 글이어야 합니다.", {})
            return v.strip()[:n]
        subject, body = txt(subject or "", 200, "subject"), txt(body or "", 3000, "body")
        if not subject or len(body) < 10:
            raise BadRequest("제목과 본문(지금 초안)이 있어야 해요.", {})
        cats = [str(c).strip()[:20] for c in (cats or []) if isinstance(c, str) and str(c).strip()][:10] if isinstance(cats, list) else []
        ev = None
        try:
            ev = self.event_info(event_id or "sourcing2026")
        except Exception:  # noqa: BLE001 — 행사 정보가 없어도 초안은 쓴다(공식 정보 없이)
            ev = None
        return ma.draft(ev, kind, txt(instruction or "", 300, "instruction"), subject, body, txt(sender or "", 80, "sender") or "보내는 사람", cats)

    def precheck_ai(self, log_id):
        from . import precheck_ai as pa
        if isinstance(log_id, bool) or not isinstance(log_id, (int, str)) or not re.fullmatch(r"\d{1,12}", str(log_id)):
            raise BadRequest("log_id는 숫자여야 합니다.", {"log_id": str(log_id)[:40]})
        log_id = int(log_id)
        lock = getattr(self, "_pc_lock", None)
        res = self._pc_mem.get(log_id) if lock else None
        if not res:
            raise NotFound("이 점검 결과를 찾지 못했어요. 파일을 다시 점검해 주세요(서버가 다시 시작되면 지난 결과는 사라져요).", {"log_id": log_id})
        if log_id in self._pc_ai:
            return self._pc_ai[log_id]
        out = pa.review(res)
        out["log_id"] = log_id
        if out.get("ai"):
            with self._pc_lock:
                self._pc_ai[log_id] = out
        return out

    def precheck_share(self, log_id, company=None, booth=None):
        """참가사가 '주최사에 공유'를 누른 점검 결과만 주최사 화면에 회사 이름과 함께 보인다."""
        if isinstance(log_id, bool) or not isinstance(log_id, (int, str)) or not re.fullmatch(r"\d{1,12}", str(log_id)):
            raise BadRequest("log_id는 숫자여야 합니다.", {"log_id": str(log_id)[:40]})
        clean = lambda v: (str(v).strip()[:60] or None) if isinstance(v, (str, int)) and not isinstance(v, bool) else None      # 글이 아닌 값·너무 긴 값은 받지 않는다
        return {"ok": self.store.share_precheck(int(log_id), clean(company), clean(booth))}

    def precheck_stats(self, event_id):
        """주최사용: 제출 전 점검이 몇 번 있었고 어떤 기준에 자주 걸렸는지(익명 집계) + 참가사가 공유한 결과."""
        L = self.store.precheck_logs(event_id)
        by, top = {}, {}
        for r in L:
            b = by.setdefault(r["type"], {"id": r["type"], "name": r["type_name"], "runs": 0, "pass": 0, "fix": 0, "warn": 0})
            b["runs"] += 1
            b["fix" if r["fails"] else ("warn" if r["warns"] else "pass")] += 1
            for f in r["fails"]:
                t = top.setdefault((r["type"], f["id"]), {"type_name": r["type_name"], "label": f["label"], "basis": f["basis"], "count": 0})
                t["count"] += 1
        return {"event_id": event_id, "total": len(L), "pass": sum(1 for r in L if not r["fails"] and not r["warns"]), "fix": sum(1 for r in L if r["fails"]),
                "by_type": sorted(by.values(), key=lambda x: -x["runs"]), "top_fails": sorted(top.values(), key=lambda x: -x["count"])[:10],
                "shared": [{k: r[k] for k in ("id", "at", "company", "booth", "type_name", "filename", "verdict", "fails", "warns", "n_ok")} for r in L if r["shared"]][:30],
                "note": "서버가 다시 시작되면 이 기록은 지워져요(무료 서버의 임시 저장). 파일 내용은 저장하지 않아요."}

    def partners(self, q=None, category=None):
        """협력업체 리스트(2026년 코엑스 전시장 등록업체 — 사용자가 준 엑셀을 옮긴 data/sources/coex_partners_2026.json).
        업종 목록과, q(회사명·영문명·전화·홈페이지에 든 글자)·category(업종)로 거른 업체를 돌려준다. 값은 엑셀에 적힌 그대로다."""
        if getattr(self, "_partners", None) is None:
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "sources", "coex_partners_2026.json")
            try:
                with open(path, encoding="utf-8") as f:
                    self._partners = json.load(f)
            except (OSError, ValueError):
                self._partners = {"title": "협력업체 리스트", "total": 0, "categories": [], "sheet_differences": []}
        d = self._partners
        q = self._text(q, "q", 60).replace(" ", "").lower() if q else ""
        category = self._text(category, "category", 40) if category else None
        items = []
        for c in d.get("categories", []):
            if category and c["category"] != category:
                continue
            for it in c["items"]:
                if q and q not in (it["company"] + it.get("company_en", "") + it.get("phone", "") + it.get("homepage", "") + it.get("alt", "")).replace(" ", "").lower():
                    continue
                items.append({**it, "category": c["category"]})
        return {"title": d.get("title"), "source_file": d.get("source_file"), "note": d.get("note"), "total": d.get("total", 0),
                "categories": [{"category": c["category"], "count": len(c["items"])} for c in d.get("categories", [])],
                "sheet_differences": d.get("sheet_differences", []), "count": len(items), "items": items}

    def facts(self, event_id=None, q=None, kind=None, origin=None, limit=300):
        """사실값(단가·마감·규격 등) 목록. 규칙 파일 값·팀 정형 속성·표 추출값을 한 표로. 충돌에 묶인 값은 conflict_id를 붙인다."""
        if event_id:
            self._event(event_id)
        scopes = [event_id, "coex"] if event_id else None
        sql = "SELECT f.*, (SELECT group_concat(conflict_id) FROM conflict_facts cf WHERE cf.fact_id=f.fact_id) AS conflict_ids FROM facts f"
        where, args = [], []
        if scopes:
            where.append("f.event_scope IN (?,?)"); args += scopes
        if kind:
            where.append("f.kind=?"); args.append(self._text(kind, "kind", 20))
        if origin:
            where.append("f.origin=?"); args.append(self._text(origin, "origin", 30))
        if q:
            q = self._text(q, "검색어", 100)
            for w in q.split():
                where.append("(f.topic LIKE ? OR f.value_raw LIKE ? OR f.quote LIKE ? OR f.ref_title LIKE ?)"); args += [f"%{w}%"] * 4
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY f.event_scope, f.kind, f.topic, f.fact_id"
        rows = self.db.q(sql, *args)
        kinds = {}
        origins = {}
        for r in rows:
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
            origins[r["origin"]] = origins.get(r["origin"], 0) + 1
        return {"total": len(rows), "kinds": kinds, "origins": origins,
                "rows": [{k: r[k] for k in ("fact_id", "event_scope", "topic", "kind", "value_raw", "value_norm", "unit", "doc_id", "ref_title", "loc", "quote", "validation_status", "origin", "conflict_ids")}
                         for r in rows[:int(limit)]]}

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
        self._overview.clear()

    def upload_pdf(self, filename, data: bytes, title, event_id, event_name, doc_type, source_url=None):
        """관리자 로우데이터 업로드. PDF는 쪽 단위, .md/.txt는 제목(#)·빈 줄 단위로 나눠 바로 색인한다(expo.db 아님 → 미검수 표시)."""
        self._event(event_id)
        title = self._text(title, "문서 제목", 200)
        low = (filename or "").lower()
        if len(data) > MAX_UPLOAD_BYTES:
            raise BadRequest("파일이 너무 큽니다(20MB 이하).", {"bytes": len(data)})
        if low.endswith((".md", ".txt", ".markdown")):
            return self._upload_text(filename, data, title, event_id, event_name, doc_type, source_url)
        if not low.endswith(".pdf") or not data[:5] == b"%PDF-":
            raise BadRequest("PDF 또는 .md/.txt 파일만 업로드할 수 있습니다.", {"filename": filename})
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
        return self._save_upload(filename, title, event_id, event_name, doc_type, pages, skipped, source_url)

    def _upload_text(self, filename, data, title, event_id, event_name, doc_type, source_url):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp949", "replace")
        text = text.replace("\r\n", "\n")
        # '#' 제목 단위로 자르고, 제목이 없으면 빈 줄 두 개 기준. 1,500자를 넘으면 더 쪼갠다.
        parts = re.split(r"\n(?=#{1,3} )", text) if re.search(r"^#{1,3} ", text, re.M) else re.split(r"\n{2,}", text)
        pages, buf = [], ""
        for part in parts:
            if len(buf) + len(part) > 1500 and buf:
                pages.append(buf.strip()); buf = ""
            buf += ("\n\n" if buf else "") + part
        if buf.strip():
            pages.append(buf.strip())
        pages = [{"page": i + 1, "text": t} for i, t in enumerate(pages) if len(t.replace(" ", "")) > 20]
        if not pages:
            raise BadRequest("본문이 비어 있습니다.")
        return self._save_upload(filename, title, event_id, event_name, doc_type, pages, [], source_url)

    def _save_upload(self, filename, title, event_id, event_name, doc_type, pages, skipped, source_url):
        doc_id = re.sub(r"[^a-zA-Z0-9가-힣_-]+", "-", f"{event_id}-{title}")[:50] + "-" + uuid.uuid4().hex[:6]
        doc = {"doc_id": doc_id, "title": title, "event": event_name, "event_id": event_id, "year": 2026,
               "doc_type": doc_type or "업로드 문서", "publisher": "업로드", "source_url": source_url or None,
               "note": f"원본 파일: {filename} · 관리자 업로드 · 미검수(expo.db 아님)", "uploaded_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
               "pages": pages}
        os.makedirs(os.path.join(DATA, "uploaded"), exist_ok=True)
        with open(os.path.join(DATA, "uploaded", doc_id + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        self.index.add_document(doc)
        self._conf_cache.pop(event_id, None)
        return {"ok": True, "doc_id": doc_id, "pages_indexed": len(pages), "pages_skipped": skipped}

    def uploads(self):
        """관리자가 올린 문서 목록(색인 중인 것)."""
        return [{"doc_id": d["doc_id"], "title": d["title"], "event_id": d["event_id"], "doc_type": d.get("doc_type"), "pages": len(d["pages"]),
                 "note": d.get("note"), "uploaded_at": d.get("uploaded_at"), "source_url": d.get("source_url")}
                for d in self.index.docs.values() if d.get("publisher") == "업로드"]

    def remove_upload(self, doc_id):
        """업로드 문서 제거(파일을 지우지 않고 uploaded/_removed/ 로 옮긴다 → 복구 가능)."""
        d = self.index.docs.get(doc_id)
        if not d or d.get("publisher") != "업로드":
            raise NotFound("업로드 문서가 아니거나 없습니다.", {"doc_id": doc_id})
        src = os.path.join(DATA, "uploaded", doc_id + ".json")
        dst_dir = os.path.join(DATA, "uploaded", "_removed")
        os.makedirs(dst_dir, exist_ok=True)
        if os.path.exists(src):
            os.replace(src, os.path.join(dst_dir, doc_id + ".json"))
        self.index.remove_document(doc_id)
        self._conf_cache.clear()
        return {"ok": True, "moved_to": "data/uploaded/_removed/"}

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
        s["llm"] = llm.label()
        s["llm_status"] = llm.status()
        s["search"] = self._search_mode()
        s["embeddings"] = embed.status()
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
