"""LLM 답변 점검: 평가 질문(4세트 74문항)을 LLM 경로로 돌려 '검사 통과/탈락/근거부족/추출형 유지'를 세고, 사람이 읽어 볼 CSV를 만든다.

    python scripts/llm_eval.py                 # 전부(약 60회 호출 — 보류 질문은 LLM을 부르지 않는다)
    python scripts/llm_eval.py --limit 10      # 앞 10문항만
    python scripts/llm_eval.py --event sourcing2026

키: 환경변수 ANTHROPIC_API_KEY 또는 expo-flow-ai/.env (없으면 실행하지 않는다).
결과: data/eval/llm_review_<날짜>.csv (질문·상태·방식·답) — 답이 맞는지는 사람이 근거와 대조해 판정한다(이 스크립트는 형식 검사만 한다).
비용 어림: 입력·출력 토큰 × 모델 단가(기본 Sonnet 5.5 $2 / $10 per MTok — 바뀌었으면 --price-in/--price-out).
"""
import argparse
import csv
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.devserver import get_service, load_dotenv  # noqa: E402
from backend.core import llm  # noqa: E402

SETS = [("data/eval/sourcing2026_questions.json", "sourcing2026", "dev"), ("data/eval/sourcing2026_holdout.json", "sourcing2026", "holdout"),
        ("data/eval/questions.json", "foodweek2026", "dev"), ("data/eval/holdout.json", "foodweek2026", "holdout")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--event")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--price-in", type=float, default=2.0)
    ap.add_argument("--price-out", type=float, default=10.0)
    a = ap.parse_args()
    load_dotenv()
    if not llm.enabled():
        sys.exit("ANTHROPIC_API_KEY 가 없습니다. expo-flow-ai/.env 에 넣거나 환경변수로 설정하세요(.env.example 참고).")
    svc = get_service()
    qs = []
    for path, ev, st in SETS:
        if a.event and ev != a.event:
            continue
        d = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
        if isinstance(d, dict):
            d = d.get("questions") or d.get("items") or list(d.values())[0]
        qs += [(ev, st, q.get("qid"), q.get("question") or q.get("q"), q.get("expect")) for q in d if isinstance(q, dict)]
    if a.limit:
        qs = qs[: a.limit]
    out = os.path.join(ROOT, "data", "eval", f"llm_review_{time.strftime('%Y%m%d_%H%M')}.csv")
    counts = {}
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["event", "set", "qid", "expect", "question", "status", "mode", "direct_kind", "answer", "사람 판정(맞음/틀림/부분)", "메모"])
        for i, (ev, st, qid, q, expect) in enumerate(qs, 1):
            r = svc.ask(q, ev, record=False)
            mode = r["mode"]
            key = "LLM 답 사용" if mode == "llm" else "검사 탈락→추출형" if "폐기" in mode else "LLM: 근거부족/덧붙임 없음" if "LLM:" in mode else "보류(LLM 미호출)" if r["status"] == "확인 필요" else "추출형(LLM 미사용·오류)"
            counts[key] = counts.get(key, 0) + 1
            w.writerow([ev, st, qid, expect, q, r["status"], mode, r.get("direct_kind"), r["answer"], "", ""])
            print(f"[{i}/{len(qs)}] {key} · {q[:40]}", flush=True)
    s = llm.status()
    cost = s["input_tokens_today"] / 1e6 * a.price_in + s["output_tokens_today"] / 1e6 * a.price_out
    print("\n결과:", json.dumps(counts, ensure_ascii=False))
    print(f"호출 {s['calls_today']}회 · 입력 {s['input_tokens_today']:,} · 출력 {s['output_tokens_today']:,} 토큰 · 어림 비용 ${cost:.3f} ({llm.model()})")
    if s.get("last_error"):
        print("마지막 오류:", s["last_error"])
    print("사람 검토용:", out)


if __name__ == "__main__":
    main()
