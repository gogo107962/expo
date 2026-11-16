"""expo.db(지식 DB) 읽기 전용 접근.

서버는 이 모듈을 통해서만 지식 DB를 읽는다. 쓰기는 build_db.py만 한다.
사용자 데이터(질문함·공지·승인 FAQ)는 store.py(expoflow.db)에 따로 있다.
"""
import json
import os
import sqlite3
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_PATH = os.path.join(ROOT, "data", "db", "expo.db")


def _j(v):
    if v is None:
        return None
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return v


class KnowledgeDB:
    def __init__(self, path=None):
        self.path = path or DEFAULT_PATH
        if not os.path.exists(self.path):
            raise FileNotFoundError(f"{self.path} 가 없습니다. 먼저 `python -m backend.pipeline.build_db` 를 실행하세요.")
        self.con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        self._lock = threading.Lock()   # 연결 하나를 여러 요청 스레드가 같이 쓴다(ThreadingHTTPServer·uvicorn) → 실행은 직렬화
        self.con.row_factory = sqlite3.Row

    def q(self, sql, *args):
        with self._lock:
            return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def one(self, sql, *args):
        with self._lock:
            r = self.con.execute(sql, args).fetchone()
        return dict(r) if r else None

    # ---------- 문서·청크 ----------
    def events(self):
        return self.q("SELECT * FROM events ORDER BY has_rules DESC, name")

    def event(self, event_id):
        return self.one("SELECT * FROM events WHERE event_id=?", event_id)

    def documents(self, event_scope=None):
        rows = self.q("SELECT * FROM documents" + (" WHERE event_scope=?" if event_scope else "") + " ORDER BY event_scope, doc_id",
                      *([event_scope] if event_scope else []))
        for r in rows:
            for k in ("audience", "stage", "topics", "halls"):
                r[k] = _j(r[k])
            cnt = self.one("SELECT COUNT(*) n, COALESCE(SUM(searchable), 0) s FROM chunks WHERE doc_id=?", r["doc_id"])
            r["chunks"], r["chunks_searchable"] = cnt["n"], cnt["s"]
        return rows

    def chunks_for_index(self):
        """검색 색인용: 모든 청크 + 문서 메타 (searchable 여부 포함, OCR 제외)."""
        return self.q("""SELECT c.chunk_id, c.doc_id, c.heading_path, c.page_from, c.page_to, c.loc, c.content, c.content_type,
                                c.human_transcribed, c.review_status, c.searchable,
                                d.event_scope, d.title, d.doc_type, d.source_url, d.validation_status, d.halls
                         FROM chunks c JOIN documents d USING(doc_id)
                         WHERE c.content_type <> 'OCR' ORDER BY c.doc_id, c.seq""")

    def chunk(self, chunk_id):
        r = self.one("""SELECT c.*, d.title, d.source_url, d.event_scope, d.validation_status doc_validation
                        FROM chunks c JOIN documents d USING(doc_id) WHERE chunk_id=?""", chunk_id)
        if r and r.get("display"):
            # Library·근거 보기 화면에는 줄을 정리한 글을 보여 준다. 검색·답변이 쓰는 글은 content_search로 남긴다
            r["content_search"] = r["content"]
            r["content"] = r["display"]
        return r

    def page_text(self, doc_id, page):
        rows = self.q("SELECT COALESCE(display, content) content FROM chunks WHERE doc_id=? AND page_from<=? AND COALESCE(page_to,page_from)>=? ORDER BY seq", doc_id, page, page)
        return "\n\n".join(r["content"] for r in rows)

    # ---------- 규칙·판정 ----------
    def conditions(self, event_id):
        rows = self.q("SELECT * FROM conditions WHERE event_id=?", event_id)
        for r in rows:
            r["options"] = _j(r["options"])
        return rows

    def items(self, event_id):
        rows = self.q("SELECT * FROM requirement_items WHERE event_id=? ORDER BY item_id", event_id)
        for r in rows:
            r["evidence"] = self.q("SELECT doc_id, ref_title, loc, quote, quote_verified FROM evidence WHERE event_id=? AND item_id=?", event_id, r["item_id"])
            r["deadline"] = self.fact(r["deadline_fact_id"]) if r["deadline_fact_id"] else None
            r["deadline_conflict"] = self.conflict(r["deadline_conflict_id"]) if r["deadline_conflict_id"] else None
            r["level_conflict"] = self.conflict(r["level_conflict_id"]) if r.get("level_conflict_id") else None
            bb = _j(r.get("deadline_by_booth")) if r.get("deadline_by_booth") else None
            r["deadline_by_booth"] = {b: self.fact(fid) for b, fid in bb.items()} if isinstance(bb, dict) else None
        return rows

    def fact(self, fact_id):
        return self.one("SELECT * FROM facts WHERE fact_id=?", fact_id)

    def facts_by_prefix(self, prefix):
        return self.q("SELECT * FROM facts WHERE fact_id LIKE ? ORDER BY fact_id", prefix + "%")

    def price(self, event_id, key):
        f = self.fact(f"{event_id}:price:{key}")
        return int(f["value_norm"]) if f and f["value_norm"] else None

    # ---------- 충돌 ----------
    def conflict(self, conflict_id, include_team=False):
        """출처별 값 표. 팀 수집본(origin=team_v13)은 같은 원문을 다시 적은 것이라 사용자 표에는 넣지 않고(include_team=False),
        교차검증 수(team_confirms)만 센다."""
        c = self.one("SELECT * FROM conflicts WHERE conflict_id=?", conflict_id)
        if c:
            rows = self.q("""SELECT f.value_raw value, f.value_norm, f.doc_id, f.ref_title title, f.loc, f.quote, f.origin
                             FROM conflict_facts cf JOIN facts f USING(fact_id) WHERE cf.conflict_id=? ORDER BY f.fact_id""", conflict_id)
            team = [r for r in rows if r["origin"] == "team_v13"]
            c["sources"] = rows if include_team else [r for r in rows if r["origin"] != "team_v13"]
            c["values"] = sorted({s["value"] for s in c["sources"]})
            c["team_confirms"] = len(team)
        return c

    def conflicts(self, event_scope, include_platform=True):
        scopes = [event_scope] + (["coex"] if include_platform and event_scope != "coex" else [])
        ids = self.q(f"SELECT conflict_id FROM conflicts WHERE event_scope IN ({','.join('?' * len(scopes))}) ORDER BY conflict_id", *scopes)
        return [self.conflict(r["conflict_id"]) for r in ids]

    def conflicts_for_chunks(self, chunk_rows):
        """검색된 청크의 문서가 충돌 출처 문서와 겹치고, 청크 본문에 충돌 값이 들어 있으면 그 충돌을 돌려준다."""
        docs = {c["doc_id"] for c in chunk_rows}
        if not docs:
            return []
        rows = self.q(f"""SELECT DISTINCT cf.conflict_id FROM conflict_facts cf JOIN facts f USING(fact_id)
                          WHERE f.doc_id IN ({','.join('?' * len(docs))})""", *docs)
        out = []
        for r in rows:
            c = self.conflict(r["conflict_id"])
            text = " ".join(x["content"] for x in chunk_rows)
            if any((s["quote"] or "")[:20] and (s["quote"] or "")[:20].replace(" ", "") in text.replace(" ", "") for s in c["sources"]):
                out.append(c)
        return out

    _CONFLICT_GENERIC = {"마감", "기한", "일반", "시간", "여부", "기간", "신청", "신청서", "제출", "수정", "필수", "등록", "표기", "명칭", "제공", "사용", "납부"}

    def conflicts_for_question(self, event_scope, question):
        """질문에 충돌 주제어가 들어 있으면 그 충돌을 돌려준다 (검색 청크와 무관하게).
        주제어 2개면 첫 어절(핵심어)이 있어야 하고, 3개 이상이면 60% 이상 겹쳐야 한다."""
        from .text import word_tokens
        qw = set(word_tokens(question))
        out = []
        for c in self.conflicts(event_scope):
            tw = word_tokens(c["topic"].replace("(", " ").replace(")", " "))
            if not tw:
                continue
            m = [w for w in tw if w in qw or any(x.startswith(w) or w.startswith(x) for x in qw if len(x) >= 2 and len(w) >= 2)]
            need = 1 if len(tw) <= 2 else -(-len(tw) * 3 // 5)
            # 주제를 가르는 말(출입증·잔금·철거…)이 하나는 맞아야 한다: '신청·마감' 같은 흔한 말만 겹쳐서는 붙이지 않는다
            # — "하이 소싱피칭 신청은 언제까지예요?"에 '출입증 신청 마감' 차이가 답 머리로 나갔다(2026-11-16).
            core = [w for w in tw if w not in self._CONFLICT_GENERIC and len(w) >= 2]
            if core and not any(w in m for w in core):
                continue
            if len(m) >= need and (len(tw) != 2 or tw[0] in m):
                out.append(c)
        return out

    # ---------- 서식·참고 ----------
    def forms(self, event_scope=None, include_duplicates=False):
        """서식 목록. 같은 서식이 두 경로로 수집된 중복(duplicate_of)은 기본으로 뺀다."""
        where = [] if include_duplicates else ["duplicate_of IS NULL"]
        if event_scope:
            where.append("event_scope IN (?, 'coex')")
        rows = self.q("SELECT * FROM forms" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY event_scope, form_id",
                      *([event_scope] if event_scope else []))
        for r in rows:
            r["fields"] = _j(r["fields"])
        return rows

    def build_info(self):
        return {r["key"]: r["value"] for r in self.q("SELECT key, value FROM build_info")} | {"built_at": (self.one("SELECT MAX(built_at) b FROM build_info") or {}).get("b")}

    def eval_questions(self, event_id=None, set_name=None):
        sql, args = "SELECT * FROM eval_questions WHERE 1=1", []
        if event_id:
            sql += " AND event_id=?"; args.append(event_id)
        if set_name:
            sql += " AND set_name=?"; args.append(set_name)
        rows = self.q(sql + " ORDER BY qid", *args)
        for r in rows:
            r["gold_refs"] = _j(r["gold_refs"])
            r["conditions"] = _j(r["conditions"])
        return rows
