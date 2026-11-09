"""평가 실행: expo.db의 eval_questions를 돌려 Recall@5·보류 성공률·환각 검사 결과를 기록한다.

    python -m backend.eval.run --event foodweek2026 --set dev [--baseline]

- Recall@5: 정답 근거(문서, 쪽)가 상위 5개 검색 청크의 (문서, 쪽 범위) 안에 하나라도 들면 성공.
- 보류 성공률: expect=abstain 질문에서 status가 '근거 있음'이 아니면 성공.
- 충돌 안내율: expect=conflict 질문에서 서비스와 같은 기준(질문 주제 일치 또는 인용 문장 안의 충돌 값)으로 해당 충돌이 붙으면 성공. 정답 쪽이 null이면 문서 일치만 본다.
- 결과는 eval_runs/eval_results에 쓴다(DB는 그 두 표만 쓰기 허용 — 빌드가 지우지 않도록 별도 연결).
- --baseline: 기존 방식(data/raw 쪽 단위 색인, DB 없음)으로 같은 질문을 돌려 비교한다.
"""
import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from backend.core import qa  # noqa: E402
from backend.core.db import KnowledgeDB, DEFAULT_PATH  # noqa: E402
from backend.core.index import Index  # noqa: E402


def hit(gold_refs, cites, equiv=None):
    """정답 문서가 다른 문서로 대체(superseded_by)됐으면 그 문서도 정답으로 본다."""
    equiv = equiv or {}
    for doc, page in gold_refs or []:
        ok_docs = {doc, equiv.get(doc, doc)} | {k for k, v in equiv.items() if v == doc}
        for c in cites:
            if c["doc_id"] not in ok_docs:
                continue
            p0, p1 = c.get("page"), c.get("page_to") or c.get("page")
            if page is None or p0 is None or (p0 <= page <= p1):
                return True
    return False


def run(event, set_name, baseline=False, write=True):
    db = KnowledgeDB()
    qs = db.eval_questions(event, set_name)
    idx = Index()
    if baseline:
        idx.load_dir(os.path.join(ROOT, "data", "raw"))
        label = "baseline(raw json)"
    else:
        idx.add_db_chunks(db.chunks_for_index()); idx.rebuild()
        label = "expo.db"
    equiv = {r["doc_id"]: r["superseded_by"] for r in db.q("SELECT doc_id, superseded_by FROM documents WHERE superseded_by IS NOT NULL")}
    rows, rec, abst, abst_ok, halluc, cf_n, cf_ok = [], 0, 0, 0, 0, 0, 0
    by_type = {}
    for q in qs:
        hits = idx.search(q["question"], event_id=event, k=5)
        res = qa.answer(idx, q["question"], event, [], [], k=5)
        cites = [{"doc_id": h["doc_id"], "page": h.get("page"), "page_to": h.get("page_to")} for h in hits]
        ok = hit(q["gold_refs"], cites, equiv) if q["expect"] in ("answer", "conflict") else None
        conflict_hit = None
        if q["expect"] in ("answer", "conflict"):
            rec += 1 if ok else 0
        else:
            abst += 1
            abst_ok += 1 if res["status"] != "근거 있음" else 0
        if q["expect"] == "conflict":
            cf_n += 1
            want = (q.get("conditions") or {}).get("conflict_id") if isinstance(q.get("conditions"), dict) else None
            # 서비스 계층(service.ask)과 같은 기준: 질문 주제 일치 + 실제 인용 문장 안의 충돌 값
            used_text = " ".join(e.get("sentence", "") for e in res.get("evidence", [])) + " " + (res.get("answer") or "")
            used_docs = {e.get("doc_id") for e in res.get("evidence", []) if e.get("doc_id")}
            found = (db.conflicts_for_question(event, q["question"])
                     + (db.conflicts_for_chunks([{"doc_id": d, "content": used_text} for d in used_docs]) if used_docs else [])) if not baseline else []
            conflict_hit = any((c["conflict_id"] == want) if want else True for c in found) if found else False
            cf_ok += 1 if conflict_hit else 0
        if res["mode"].startswith("extractive (LLM 답변 폐기"):
            halluc += 1
        t = q.get("qtype") or "정상"
        bt = by_type.setdefault(t, {"n": 0, "ok": 0})
        bt["n"] += 1
        bt["ok"] += 1 if ((ok if q["expect"] == "answer" else (ok and conflict_hit) if q["expect"] == "conflict" else res["status"] != "근거 있음")) else 0
        rows.append({"qid": q["qid"], "q": q["question"], "expect": q["expect"], "type": t, "recall": ok, "conflict": conflict_hit,
                     "status": res["status"], "mode": res["mode"],
                     "top": [(c["doc_id"], c["page"]) for c in cites[:3]], "gold": q["gold_refs"]})
    n_ans = sum(1 for q in qs if q["expect"] in ("answer", "conflict"))
    summary = {"label": label, "event": event, "set": set_name, "n": len(qs), "recall_at_5": round(rec / n_ans, 3) if n_ans else None,
               "recall_hits": f"{rec}/{n_ans}", "abstain_ok": f"{abst_ok}/{abst}", "conflict_flagged": f"{cf_ok}/{cf_n}",
               "llm_discarded": halluc, "by_type": {k: f"{v['ok']}/{v['n']}" for k, v in by_type.items()},
               "chunks_indexed": len(idx.chunks)}
    if write and not baseline:
        con = sqlite3.connect(DEFAULT_PATH)
        run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        con.execute("INSERT INTO eval_runs VALUES (?,?,?)", (run_id, dt.datetime.now().isoformat(timespec="seconds"), json.dumps(summary, ensure_ascii=False)))
        con.executemany("INSERT INTO eval_results VALUES (?,?,?,?,?,?)",
                        [(run_id, r["qid"], json.dumps(r["top"], ensure_ascii=False), None, r["status"], json.dumps({"recall": r["recall"], "mode": r["mode"]}, ensure_ascii=False)) for r in rows])
        con.commit(); con.close()
        summary["run_id"] = run_id
    return summary, rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="foodweek2026")
    ap.add_argument("--set", default="dev")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    s, rows = run(a.event, a.set, a.baseline)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    if a.verbose:
        for r in rows:
            if r["recall"] is False or (r["expect"] == "abstain" and r["status"] == "근거 있음") or r["conflict"] is False:
                print("MISS", r["qid"], f"[{r['type']}]", r["q"], "| gold", r["gold"], "| top", r["top"], "|", r["status"],
                      "| 충돌안내", r["conflict"])
