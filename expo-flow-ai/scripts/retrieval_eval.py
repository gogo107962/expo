"""검색 비교 평가: 키워드(BM25)만 vs 하이브리드(BM25 + 임베딩)

    python scripts/retrieval_eval.py              # 기존 평가 4세트 + 말 바꾼 질문 세트
    python scripts/retrieval_eval.py --verbose    # 질문별 결과

재는 것
- Recall@1/3/5, MRR@5: 정답 근거(문서·쪽)가 검색 상위 몇 번째에 나오는가(답을 요구하는 질문만).
- 답함: qa.answer가 '근거 있음/사무국 확인 필요'로 답한 비율(답을 요구하는 질문). 보류: 답이 없어야 하는 질문에서 보류한 비율.
숫자는 Claude가 쓴 질문 초안 기준이다(사람 검토 전) — 발표 수치로 쓰려면 질문·정답을 사람이 확인해야 한다.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core import qa  # noqa: E402
from backend.core.db import KnowledgeDB  # noqa: E402
from backend.core.index import Index  # noqa: E402
from backend.eval.run import hit  # noqa: E402


def load_sets(db):
    sets = []
    for ev in ("sourcing2026", "foodweek2026"):
        for name in ("dev", "holdout"):
            qs = db.eval_questions(ev, name)
            sets.append((f"{ev} {name}", ev, [{"q": q["question"], "expect": "abstain" if q["expect"] == "abstain" else "answer", "gold": q["gold_refs"]} for q in qs]))
    pdir = os.path.join(ROOT, "data", "eval", "paraphrase")
    for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        for s in json.load(open(os.path.join(pdir, fn), encoding="utf-8"))["sets"]:
            sets.append((f"{s['event_id'][:8]} {'홀드아웃' if 'holdout' in fn else '말바꿈'}", s["event_id"], s["items"]))
    return sets


def evaluate(idx, event, items, hybrid, equiv):
    r1 = r3 = r5 = 0
    mrr = 0.0
    n_ans = answered = n_abs = held = 0
    rows = []
    for it in items:
        hits = idx.search(it["q"], event_id=event, k=5, hybrid=hybrid)
        res = qa.answer(idx, it["q"], event, [], [], k=5, hybrid=hybrid)
        grounded = res["status"] != "확인 필요"
        rank = None
        if it["expect"] == "answer":
            n_ans += 1
            for n, h in enumerate(hits, 1):
                if hit(it["gold"], [{"doc_id": h["doc_id"], "page": h.get("page"), "page_to": h.get("page_to")}], equiv):
                    rank = n
                    break
            r1 += rank == 1
            r3 += bool(rank and rank <= 3)
            r5 += bool(rank)
            mrr += 1.0 / rank if rank else 0.0
            answered += grounded
        else:
            n_abs += 1
            held += not grounded
        rows.append({"q": it["q"], "expect": it["expect"], "rank": rank, "grounded": grounded, "gate": (res.get("debug") or {}).get("gate"),
                     "top": [(h["doc_id"], h.get("page"), h["score"], h.get("sem")) for h in hits[:2]]})
    return {"n_answer": n_ans, "R@1": r1, "R@3": r3, "R@5": r5, "MRR": round(mrr / n_ans, 3) if n_ans else None,
            "answered": answered, "n_abstain": n_abs, "held": held}, rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    db = KnowledgeDB()
    idx = Index()
    idx.add_db_chunks(db.chunks_for_index())
    idx.rebuild()
    equiv = {r["doc_id"]: r["superseded_by"] for r in db.q("SELECT doc_id, superseded_by FROM documents WHERE superseded_by IS NOT NULL")}
    from backend.core import embed
    can = embed.available() and bool(embed.store())
    if not can:
        print("임베딩을 쓸 수 없어 BM25만 잽니다(모델 파일·벡터 저장소·onnxruntime 확인).")
    print(f"{'세트':26s} {'방식':8s} {'R@1':>6s} {'R@3':>6s} {'R@5':>6s} {'MRR':>6s} {'답함':>7s} {'보류':>7s}")
    for name, ev, items in load_sets(db):
        res = {}
        for mode, hy in (("BM25", False), ("하이브리드", True)):
            if hy and not can:
                continue
            s, rows = evaluate(idx, ev, items, hy, equiv)
            res[mode] = rows
            n = s["n_answer"]
            print(f"{name:26s} {mode:8s} {s['R@1']:>3d}/{n:<2d} {s['R@3']:>3d}/{n:<2d} {s['R@5']:>3d}/{n:<2d} {s['MRR'] or 0:>6.3f} {s['answered']:>3d}/{n:<3d} {s['held']:>3d}/{s['n_abstain']:<3d}")
        if a.verbose and len(res) == 2:
            for b, h in zip(res["BM25"], res["하이브리드"]):
                if b["rank"] != h["rank"] or b["grounded"] != h["grounded"]:
                    print(f"    [{b['expect']}] {b['q']}\n       BM25 순위 {b['rank']} 답함 {b['grounded']} | 하이브리드 순위 {h['rank']} 답함 {h['grounded']} ({h['gate']}) top {h['top'][:1]}")
