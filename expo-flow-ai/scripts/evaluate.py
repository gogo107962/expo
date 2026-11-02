"""평가: 정답 근거가 검색 상위 3개 안에 드는지, 근거 없는 질문에 '확인 필요'로 답하는지.

실행: python scripts/evaluate.py [questions.json|holdout.json]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.core.service import Service  # noqa: E402


def main():
    s = Service(db_path=":memory:")
    ev = json.load(open(os.path.join(ROOT, "data", "eval", (sys.argv[1] if len(sys.argv) > 1 else "questions.json")), encoding="utf-8"))
    rows, ok_ans, n_ans, ok_abs, n_abs, hit3 = [], 0, 0, 0, 0, 0
    for it in ev["items"]:
        r = s.ask(it["q"], ev["event_id"], record=False)
        cites = [(c["doc_id"], c["page"]) for c in r["citations"]]
        if it["expect"] == "answer":
            n_ans += 1
            gold = {tuple(g) for g in it["gold"]}
            hit = bool(gold & set(cites[:3]))
            answered = r["status"] != "확인 필요"
            hit3 += hit
            ok = hit and answered
            ok_ans += ok
        else:
            n_abs += 1
            ok = r["status"] == "확인 필요"
            ok_abs += ok
        rows.append((("O" if ok else "X"), it["expect"], it["q"], r["status"], cites[:3]))
    for row in rows:
        print(f"{row[0]} [{row[1]:7}] {row[2]}  → {row[3]} {row[4]}")
    print("\n=== 결과 ===")
    print(f"근거 있는 질문 {n_ans}개: 정답 근거 상위 3개 포함 {hit3}/{n_ans} ({hit3 / n_ans:.0%}), 근거 일치하며 답변 {ok_ans}/{n_ans} ({ok_ans / n_ans:.0%})")
    print(f"근거 없는 질문 {n_abs}개: '확인 필요'로 보류 {ok_abs}/{n_abs} ({ok_abs / n_abs:.0%})")
    total = ok_ans + ok_abs
    print(f"전체 {total}/{n_ans + n_abs} ({total / (n_ans + n_abs):.0%})")
    return {"answer_hit3": hit3, "answer_ok": ok_ans, "n_answer": n_ans, "abstain_ok": ok_abs, "n_abstain": n_abs}


if __name__ == "__main__":
    main()
