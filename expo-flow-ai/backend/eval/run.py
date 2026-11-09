"""평가 실행: expo.db의 eval_questions를 돌려 Recall@5·보류 성공률·환각 검사 결과를 기록한다.

    python -m backend.eval.run --event foodweek2026 --set dev [--baseline]

- Recall@5: 정답 근거(문서, 쪽)가 상위 5개 검색 청크의 (문서, 쪽 범위) 안에 하나라도 들면 성공.
- 보류 성공률: expect=abstain 질문에서 status가 '근거 있음'이 아니면 성공.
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
            if p0 is None or (p0 <= page <= p1):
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
    rows, rec, abst, abst_ok, halluc = [], 0, 0, 0, 0
    for q in qs:
        hits = idx.search(q["question"], event_id=event, k=5)
        res = qa.answer(idx, q["question"], event, [], [], k=5)
        cites = [{"doc_id": h["doc_id"], "page": h.get("page"), "page_to": h.get("page_to")} for h in hits]
        ok = hit(q["gold_refs"], cites, equiv) if q["expect"] == "answer" else None
        if q["expect"] == "answer":
            rec += 1 if ok else 0
        else:
            abst += 1
            abst_ok += 1 if res["status"] != "근거 있음" else 0
        if res["mode"].startswith("extractive (LLM 답변 폐기"):
            halluc += 1
        rows.append({"qid": q["qid"], "q": q["question"], "expect": q["expect"], "recall": ok, "status": res["status"], "mode": res["mode"],
                     "top": [(c["doc_id"], c["page"]) for c in cites[:3]], "gold": q["gold_refs"]})
    n_ans = sum(1 for q in qs if q["expect"] == "answer")
    summary = {"label": label, "event": event, "set": set_name, "n": len(qs), "recall_at_5": round(rec / n_ans, 3) if n_ans else None,
               "recall_hits": f"{rec}/{n_ans}", "abstain_ok": f"{abst_ok}/{abst}", "llm_discarded": halluc,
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
            if r["recall"] is False or (r["expect"] == "abstain" and r["status"] == "근거 있음"):
                print("MISS", r["qid"], r["q"], "| gold", r["gold"], "| top", r["top"], "|", r["status"])
