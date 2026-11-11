"""답 정확도 평가: 답에 '꼭 들어가야 할 말'(must)이 들어 있는가

    python scripts/answer_eval.py                 # 요약
    python scripts/answer_eval.py --verbose       # 틀린 질문 목록
    python scripts/answer_eval.py --check-gold    # must가 정답 문서 본문에 실제로 있는지 점검

검색 평가(backend.eval.run, retrieval_eval.py)는 '정답 문서를 찾았나'만 본다. 이 스크립트는 화면에 나가는 답 글을 본다.
- 첫 덩어리 정답: 답의 맨 위 덩어리(직접 답 — '함께 확인할 내용'·경고문 앞까지)에 must가 전부 있다.
- 답 전체 정답: 답 글 어디에든 must가 전부 있다(뒤쪽 '함께 확인할 내용'에 밀려 있어도 인정).
- 관련 문서(느슨한 판정)로 나간 답은 따로 센다 — '답 확정 아님'으로 표시되는 답이다.
- 보류: 답이 없어야 하는 질문에서 보류했는가.
must는 Claude가 정답 문서에서 확인해 붙인 초안이다(사람 검토 전). 임베딩이 켜져 있어야 실제 서비스와 같은 값이 나온다(EMBEDDINGS=on).
"""
import argparse
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core.service import Service  # noqa: E402

FILES = [("기존 평가", "data/eval/sourcing2026_questions.json"), ("기존 평가", "data/eval/sourcing2026_holdout.json"),
         ("말 바꾼 질문", "data/eval/paraphrase/paraphrase_20261110.json"), ("구어 홀드아웃", "data/eval/paraphrase/holdout_20261111.json")]


def load():
    out = []
    for label, fn in FILES:
        d = json.load(open(os.path.join(ROOT, fn), encoding="utf-8"))
        for s in d.get("sets") or [d]:
            if s["event_id"] != "sourcing2026":
                continue
            for it in s["items"]:
                out.append({"set": label, "event": s["event_id"], "q": it["q"], "expect": "abstain" if it.get("expect") == "abstain" else "answer",
                            "must": it.get("must"), "gold": it.get("gold") or []})
    return out


def has_all(must, text):
    t = re.sub(r"[ \t]+", " ", text or "")
    return all(re.search(p, t, re.I) for p in must)


def head_of(answer):
    """맨 위 덩어리: 직접 답. '함께 확인할 내용'·'문서에서 찾은 관련 내용'·'덧붙임'·경고문 앞까지."""
    return re.split(r"\n\n(?:함께 확인할 내용|문서에서 찾은 관련 내용|덧붙임|⚠)", answer or "")[0]


def run(verbose=False):
    svc = Service(db_path=os.path.join(tempfile.mkdtemp(), "s.db"))
    agg, rows = {}, []
    for it in load():
        a = agg.setdefault(it["set"], dict(n=0, direct=0, head=0, full=0, related=0, related_ok=0, held=0, n_abs=0, abs_held=0))
        r = svc.ask(it["q"], it["event"], record=False)
        ok = r["status"] != "확인 필요"
        if it["expect"] == "abstain":
            a["n_abs"] += 1
            a["abs_held"] += not ok
            if ok:
                rows.append(("뚫림", it, r))
            continue
        if not it["must"]:
            continue
        a["n"] += 1
        if not ok:
            a["held"] += 1
            rows.append(("보류", it, r))
        elif r.get("tier") == "relaxed":
            a["related"] += 1
            good = has_all(it["must"], r["answer"])
            a["related_ok"] += good
            rows.append(("관련○" if good else "관련✗", it, r))
        else:
            a["direct"] += 1
            h, f = has_all(it["must"], head_of(r["answer"])), has_all(it["must"], r["answer"])
            a["head"] += h
            a["full"] += f
            rows.append(("정답" if h else ("뒤쪽" if f else "오답"), it, r))
    print(f"{'세트':12s} {'질문':>4s} | {'직접 답':>6s} {'첫 덩어리 정답':>9s} {'답 전체 정답':>8s} | {'관련 문서':>6s} {'그 안에 정답':>8s} | {'보류':>4s} | {'무답 질문 보류':>9s}")
    tot = dict(n=0, direct=0, head=0, full=0, related=0, related_ok=0, held=0, n_abs=0, abs_held=0)
    for k, a in list(agg.items()) + [("합계", tot)]:
        if k != "합계":
            for x in tot:
                tot[x] += a[x]
        print(f"{k:12s} {a['n']:4d} | {a['direct']:6d} {a['head']:9d} {a['full']:8d} | {a['related']:6d} {a['related_ok']:8d} | {a['held']:4d} | {a['abs_held']:5d}/{a['n_abs']:<3d}")
    if verbose:
        for tag, it, r in rows:
            if tag in ("정답", "관련○"):
                continue
            first = (r.get("answer") or "").split("\n")[0][:90]
            print(f"  [{tag}] ({it['set']}) {it['q']}\n         must {it['must']} → {first}")
    return agg, rows


def check_gold():
    """must의 각 정규식이 정답 문서(gold) 본문 어딘가에 실제로 있는지 — 없는 말을 정답으로 요구하고 있지 않은지 점검."""
    from backend.core.db import KnowledgeDB
    db = KnowledgeDB()
    bad = 0
    for it in load():
        if it["expect"] != "answer" or not it["must"]:
            continue
        docs = sorted({g[0] for g in it["gold"]})
        text = " ".join(r["content"] for d in docs for r in db.q("SELECT content FROM chunks WHERE doc_id=?", d))
        text = re.sub(r"[ \t]+", " ", text)
        miss = [p for p in it["must"] if not re.search(p, text, re.I)]
        if miss:
            bad += 1
            print("  정답 문서에 없는 must:", it["q"], miss, docs)
    print("must 점검:", "모두 정답 문서에 있음" if not bad else f"{bad}개 질문에서 문서에 없는 표현")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--check-gold", action="store_true")
    a = ap.parse_args()
    if a.check_gold:
        sys.exit(1 if check_gold() else 0)
    run(a.verbose)
