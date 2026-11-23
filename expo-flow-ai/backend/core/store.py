"""사무국 질문함 + 승인 FAQ 저장소 (SQLite).

근거를 못 찾은 질문 → 질문함(open) → 사무국 답변·승인 → 승인 FAQ 문서로 색인되어 다음 답변에 쓰임.
"""
import sqlite3
import threading
from datetime import datetime



class _LockedConn:
    """sqlite3 연결을 한 스레드씩만 쓰게 하는 얇은 감싸개(execute·commit만 직렬화, 나머지는 그대로 위임)."""

    def __init__(self, con):
        self._con = con
        self._lock = threading.Lock()

    def execute(self, *a, **k):
        with self._lock:
            cur = self._con.execute(*a, **k)
            return _Rows(cur.fetchall(), cur.lastrowid, cur.rowcount)

    def commit(self):
        with self._lock:
            self._con.commit()

    def __getattr__(self, name):
        return getattr(self._con, name)

    def __setattr__(self, name, value):   # row_factory 같은 설정은 실제 연결에 건다
        if name in ("_con", "_lock"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._con, name, value)


class _Rows:
    """execute 결과를 잠금 밖에서 읽도록 미리 당겨 둔 것(fetchone/fetchall/lastrowid/rowcount)."""

    def __init__(self, rows, lastrowid, rowcount):
        self._rows, self.lastrowid, self.rowcount = rows, lastrowid, rowcount

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def __iter__(self):
        return iter(self._rows)

class Store:
    def __init__(self, path: str):
        self.db = _LockedConn(sqlite3.connect(path, check_same_thread=False))   # 요청 스레드 여러 개가 같이 쓴다 → 실행 직렬화
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS questions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, question TEXT, asked_at TEXT,
            status TEXT DEFAULT 'open', answer TEXT, answered_by TEXT, answered_at TEXT, count INTEGER DEFAULT 1)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS notices(
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, title TEXT, body TEXT, author TEXT, created_at TEXT)""")
        # 질문-답변 기록: 정확도·시간 절감 측정의 원자료. 개인정보는 넣지 않는다(질문 본문만).
        self.db.execute("""CREATE TABLE IF NOT EXISTS ask_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, event_id TEXT, question TEXT, status TEXT, mode TEXT,
            answer TEXT, citations TEXT, conflicts TEXT, elapsed_ms INTEGER, session TEXT, feedback TEXT, note TEXT)""")
        self.db.commit()

    # ----- 할 일(제출 항목) 완료 상태: 사용자(세션)별. EMS 제출 상태가 아니라 사용자가 스스로 표시한 것 -----
    def set_todo(self, session, event_id, item_id, done, note=None):
        self.db.execute("""CREATE TABLE IF NOT EXISTS todo(
            session TEXT, event_id TEXT, item_id TEXT, done INTEGER, note TEXT, updated_at TEXT, PRIMARY KEY(session, event_id, item_id))""")
        self.db.execute("INSERT INTO todo(session, event_id, item_id, done, note, updated_at) VALUES(?,?,?,?,?,?) "
                        "ON CONFLICT(session, event_id, item_id) DO UPDATE SET done=excluded.done, note=COALESCE(excluded.note, todo.note), updated_at=excluded.updated_at",
                        (session, event_id, item_id, 1 if done else 0, note, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()

    def todos(self, session, event_id):
        self.db.execute("""CREATE TABLE IF NOT EXISTS todo(
            session TEXT, event_id TEXT, item_id TEXT, done INTEGER, note TEXT, updated_at TEXT, PRIMARY KEY(session, event_id, item_id))""")
        return {r["item_id"]: {"done": bool(r["done"]), "note": r["note"], "updated_at": r["updated_at"]}
                for r in self.db.execute("SELECT * FROM todo WHERE session=? AND event_id=?", (session, event_id))}

    # ----- 내 일정(사용자가 달력에 직접 넣은 일): 세션별. 공식 일정·제출 항목과 섞지 않고 따로 둔다 -----
    def _my_tasks_table(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS my_tasks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, event_id TEXT, date TEXT, title TEXT, created_at TEXT)""")

    def add_my_task(self, session, event_id, date, title):
        self._my_tasks_table()
        cur = self.db.execute("INSERT INTO my_tasks(session, event_id, date, title, created_at) VALUES(?,?,?,?,?)",
                              (session, event_id, date, title, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()
        return cur.lastrowid

    def my_tasks(self, session, event_id):
        self._my_tasks_table()
        return [dict(r) for r in self.db.execute(
            "SELECT id, date, title, created_at FROM my_tasks WHERE session=? AND event_id=? ORDER BY date, id", (session, event_id))]

    def delete_my_task(self, session, event_id, task_id):
        self._my_tasks_table()
        cur = self.db.execute("DELETE FROM my_tasks WHERE id=? AND session=? AND event_id=?", (task_id, session, event_id))
        self.db.commit()
        return cur.rowcount > 0

    # ----- 참가 조건(프로필): 세션별. 판정 입력값을 서버에 남겨 다음 접속·다른 기기에서 복원 -----
    def set_profile(self, session, event_id, conditions):
        import json
        self.db.execute("CREATE TABLE IF NOT EXISTS profile(session TEXT, event_id TEXT, conditions TEXT, updated_at TEXT, PRIMARY KEY(session, event_id))")
        self.db.execute("INSERT INTO profile(session, event_id, conditions, updated_at) VALUES(?,?,?,?) ON CONFLICT(session, event_id) DO UPDATE SET conditions=excluded.conditions, updated_at=excluded.updated_at",
                        (session, event_id, json.dumps(conditions, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")))
        self.db.commit()

    def profile(self, session, event_id):
        import json
        self.db.execute("CREATE TABLE IF NOT EXISTS profile(session TEXT, event_id TEXT, conditions TEXT, updated_at TEXT, PRIMARY KEY(session, event_id))")
        r = self.db.execute("SELECT conditions, updated_at FROM profile WHERE session=? AND event_id=?", (session, event_id)).fetchone()
        return {"conditions": json.loads(r["conditions"]) if r else {}, "updated_at": r["updated_at"] if r else None}

    # ----- 제출 전 점검 기록: 파일 내용은 남기지 않고, 어떤 서류에서 어떤 기준에 걸렸는지만 남긴다 -----
    _PC_DDL = ("CREATE TABLE IF NOT EXISTS precheck_log(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, event_id TEXT, type TEXT, type_name TEXT, filename TEXT, "
               "verdict TEXT, fails TEXT, warns TEXT, n_ok INTEGER, shared INTEGER DEFAULT 0, company TEXT, booth TEXT)")

    def log_precheck(self, event_id, res):
        import json
        from datetime import timedelta, timezone
        pick = lambda st: json.dumps([{"id": r["id"], "label": r["label"], "basis": r["basis"]} for r in res["results"] if r["status"] == st], ensure_ascii=False)
        self.db.execute(self._PC_DDL)
        cur = self.db.execute("INSERT INTO precheck_log(at, event_id, type, type_name, filename, verdict, fails, warns, n_ok) VALUES(?,?,?,?,?,?,?,?,?)",
                              (datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"), event_id, res["type"]["id"], res["type"]["name"], res.get("filename"),
                               res["verdict"], pick("fail"), pick("warn"), res["summary"]["ok"]))
        self.db.commit()
        return cur.lastrowid

    def share_precheck(self, log_id, company, booth):
        self.db.execute(self._PC_DDL)
        cur = self.db.execute("UPDATE precheck_log SET shared=1, company=?, booth=? WHERE id=?", ((company or "")[:60], (booth or "")[:30], log_id))
        self.db.commit()
        return cur.rowcount > 0

    def precheck_logs(self, event_id, limit=500):
        import json
        self.db.execute(self._PC_DDL)
        rows = self.db.execute("SELECT * FROM precheck_log WHERE event_id=? ORDER BY id DESC LIMIT ?", (event_id, limit)).fetchall()
        return [{**dict(r), "fails": json.loads(r["fails"] or "[]"), "warns": json.loads(r["warns"] or "[]"), "shared": bool(r["shared"])} for r in rows]

    # ----- 질문-답변 기록 -----
    def log_ask(self, event_id, question, res, elapsed_ms, session=None):
        import json
        cur = self.db.execute("INSERT INTO ask_log(at, event_id, question, status, mode, answer, citations, conflicts, elapsed_ms, session) VALUES(?,?,?,?,?,?,?,?,?,?)",
                              (datetime.now().isoformat(timespec="seconds"), event_id, question, res.get("status"), res.get("mode"),
                               res.get("answer"), json.dumps([{"doc_id": c.get("doc_id"), "page": c.get("page"), "chunk_id": c.get("chunk_id")} for c in res.get("citations", [])], ensure_ascii=False),
                               json.dumps([c.get("conflict_id") or c.get("topic") for c in res.get("conflicts", [])], ensure_ascii=False), int(elapsed_ms), session))
        self.db.commit()
        return cur.lastrowid

    def feedback(self, log_id, feedback, note=None):
        """사용자 평가: 'ok'(맞음) / 'wrong'(틀림) / 'partial'. 정확도 집계에 쓴다."""
        cur = self.db.execute("UPDATE ask_log SET feedback=?, note=? WHERE id=?", (feedback, note, log_id))
        self.db.commit()
        return cur.rowcount

    def ask_log(self, event_id=None, limit=200):
        import json
        q = "SELECT * FROM ask_log" + (" WHERE event_id=?" if event_id else "") + " ORDER BY id DESC LIMIT ?"
        rows = [dict(r) for r in self.db.execute(q, ((event_id, limit) if event_id else (limit,)))]
        for r in rows:
            r["citations"] = json.loads(r["citations"] or "[]"); r["conflicts"] = json.loads(r["conflicts"] or "[]")
        return rows

    def ask_stats(self, event_id=None):
        w = " WHERE event_id=?" if event_id else ""
        a = (event_id,) if event_id else ()
        tot = self.db.execute(f"SELECT COUNT(*) n, AVG(elapsed_ms) ms FROM ask_log{w}", a).fetchone()
        by_status = {r["status"]: r["n"] for r in self.db.execute(f"SELECT status, COUNT(*) n FROM ask_log{w} GROUP BY status", a)}
        fb = {r["feedback"]: r["n"] for r in self.db.execute(f"SELECT feedback, COUNT(*) n FROM ask_log{w + (' AND' if w else ' WHERE')} feedback IS NOT NULL GROUP BY feedback", a)}
        return {"count": tot["n"], "avg_elapsed_ms": round(tot["ms"] or 0), "by_status": by_status, "feedback": fb}

    # ----- 공지사항: 주최사가 쓰면 바로 색인되어 AI 답변 근거가 된다 -----
    def add_notice(self, event_id, title, body, author="사무국"):
        cur = self.db.execute("INSERT INTO notices(event_id, title, body, author, created_at) VALUES(?,?,?,?,?)",
                              (event_id, title, body, author, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()
        return cur.lastrowid

    def list_notices(self, event_id=None):
        q = "SELECT * FROM notices" + (" WHERE event_id=?" if event_id else "") + " ORDER BY id DESC"
        return [dict(r) for r in self.db.execute(q, (event_id,) if event_id else ())]

    def notice_docs(self):
        by_event = {}
        for r in self.db.execute("SELECT * FROM notices ORDER BY id"):
            by_event.setdefault(r["event_id"], []).append(r)
        return [{"doc_id": f"notice-{ev}", "title": "사무국 공지사항", "short": "사무국 공지", "event": ev, "event_id": ev,
                 "year": 2026, "doc_type": "공지",
                 "pages": [{"page": r["id"], "text": f"[공지 {r['created_at'][:10]}] {r['title']} — {r['body']}"} for r in rows]}
                for ev, rows in by_event.items()]

    def add_question(self, event_id, question):
        row = self.db.execute("SELECT id FROM questions WHERE event_id=? AND question=? AND status='open'",
                              (event_id, question)).fetchone()
        if row:
            self.db.execute("UPDATE questions SET count=count+1 WHERE id=?", (row["id"],))
            self.db.commit()
            return row["id"]
        cur = self.db.execute("INSERT INTO questions(event_id, question, asked_at) VALUES(?,?,?)",
                              (event_id, question, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()
        return cur.lastrowid

    def list_questions(self, status=None):
        q = "SELECT * FROM questions" + (" WHERE status=?" if status else "") + " ORDER BY id DESC"
        return [dict(r) for r in self.db.execute(q, (status,) if status else ())]

    def approve(self, qid, answer, answered_by="사무국"):
        self.db.execute("UPDATE questions SET status='approved', answer=?, answered_by=?, answered_at=? WHERE id=?",
                        (answer, answered_by, datetime.now().isoformat(timespec="seconds"), qid))
        self.db.commit()

    def approved_faq_docs(self):
        """승인된 답변을 행사별 'FAQ 문서'로 만들어 색인에 넣는다(한 질문 = 한 쪽)."""
        by_event = {}
        for r in self.db.execute("SELECT * FROM questions WHERE status='approved' ORDER BY id"):
            by_event.setdefault(r["event_id"], []).append(r)
        docs = []
        for ev, rows in by_event.items():
            docs.append({
                "doc_id": f"approved-faq-{ev}", "title": "사무국 승인 FAQ", "event": ev, "event_id": ev, "year": 2026,
                "doc_type": "승인 FAQ", "approved_by": "사무국", "short": "사무국 승인 FAQ",
                "pages": [{"page": r["id"], "text": f"[사무국 답변] {r['question'].rstrip('?？ ')} — {r['answer']}"} for r in rows],
            })
        return docs

    # ---- 2026-11-21 데모 업무 상태 공유: 참가사 제출 → 주최사 검토 → 운영사 승인 상태를 서버에 둔다 ----
    #      (전에는 브라우저 저장소에만 있어 다른 기기·다른 사람에게 보이지 않았다.) 한 '공간'(space)마다 JSON 한 덩어리와 판 번호.
    _WF_DDL = "CREATE TABLE IF NOT EXISTS workflow(space TEXT PRIMARY KEY, data TEXT, version INTEGER, updated_at TEXT, updated_by TEXT)"

    def workflow(self, space):
        import json
        self.db.execute(self._WF_DDL)
        r = self.db.execute("SELECT data, version, updated_at, updated_by FROM workflow WHERE space=?", (space,)).fetchone()
        if not r:
            return {"space": space, "version": 0, "data": None, "updated_at": None, "updated_by": None}
        return {"space": space, "version": r["version"], "data": json.loads(r["data"]), "updated_at": r["updated_at"], "updated_by": r["updated_by"]}

    def set_workflow(self, space, data, by=None, max_spaces=None):
        import json
        self.db.execute(self._WF_DDL)
        now = datetime.now().isoformat(timespec="seconds")
        with self.db._lock:      # 판 번호 읽기·쓰기를 한 번에(두 사람이 동시에 올려도 번호가 겹치지 않게)
            con = self.db._con
            r = con.execute("SELECT version FROM workflow WHERE space=?", (space,)).fetchone()
            if not r and max_spaces and con.execute("SELECT COUNT(*) FROM workflow").fetchone()[0] >= max_spaces:
                from .errors import BadRequest
                raise BadRequest("새 공간을 더 만들 수 없습니다.", {"max_spaces": max_spaces})
            ver = (r[0] if r else 0) + 1
            con.execute("INSERT OR REPLACE INTO workflow(space, data, version, updated_at, updated_by) VALUES(?,?,?,?,?)",
                        (space, json.dumps(data, ensure_ascii=False), ver, now, by))
            con.commit()
        return {"space": space, "version": ver, "updated_at": now}
