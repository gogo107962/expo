"""서버 없이 도는 정적 데모용 데이터(frontend/legacy/demo-data.js)를 만든다.

- 추천 질문·평가 질문은 서버 엔진의 실제 답을 미리 계산해 넣는다.
- 그 밖의 자유 질문은 브라우저의 간이 검색으로 처리한다(서버보다 단순).
실행: python scripts/build_demo.py
"""
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core.service import Service  # noqa: E402

# 화면(frontend/app.js의 SUGG)에 나오는 역할별 추천 질문
SUGG = ["푸드위크 행사 기간과 장소는?", "출입증은 몇 장까지 신청할 수 있나요?", "냉장고를 쓰려면 어떤 전기를 신청하나요?",
        "소싱인마켓 부스 참가비는 얼마인가요?", "독립부스는 전기 신청이 필수인가요?", "경품 협찬 신청 마감은 언제인가요?",
        "급배수 Y자 라인을 직접 시공해도 되나요?", "전시장에 위험물을 반입하려면 코엑스 승인이 필요한가요?", "참가업체 설명회는 언제 열리나요?",
        "국내 상담회 회원가입 기한은 언제인가요?", "해외 참가업체 비자 초청장은 어떻게 받나요?"]


def bigrams(s):
    import re
    out = []
    for w in re.findall(r"[가-힣]+|[a-z]+|\d+", s.lower()):
        out.append(w)
        out.extend(w[i:i + 2] for i in range(len(w) - 1))
    return out


def main():
    s = Service(db_path=":memory:")
    ev = "foodweek2026"
    qs = list(SUGG)
    for f in ("questions.json", "holdout.json"):
        qs += [it["q"] for it in json.load(open(os.path.join(ROOT, "data", "eval", f), encoding="utf-8"))["items"]]
    answers = {}
    for q in dict.fromkeys(qs):
        r = s.ask(q, ev, record=False)
        r.pop("debug", None)
        r.pop("candidates", None)
        answers[q] = r
    chunks = [{"doc_id": c["doc_id"], "title": c["title"], "event_id": c["event_id"], "page": c["page"], "text": c["text"],
               "toks": bigrams(c["title"] + " " + c["text"])} for c in s.index.chunks]
    df = Counter()
    for c in chunks:
        df.update(set(c["toks"]))
    pages = {d["doc_id"]: {"title": d["title"], "pages": {p["page"]: p["text"] for p in d["pages"]}} for d in s.index.docs.values()}
    stats = s.stats()
    stats["llm"] = "off (정적 데모)"
    demo = {"events": s.events(), "documents": s.documents(), "stats": stats,
            "conflicts": {ev: s.conflicts(ev)}, "rules": s.rules, "answers": answers, "chunks": chunks,
            "df": dict(df), "avg": sum(len(c["toks"]) for c in chunks) / len(chunks), "pages": pages}
    out = os.path.join(ROOT, "frontend", "legacy", "demo-data.js")
    with open(out, "w", encoding="utf-8") as f:
        f.write("window.DEMO=" + json.dumps(demo, ensure_ascii=False) + ";")
    print("wrote", out, os.path.getsize(out) // 1024, "KB", len(answers), "answers")


if __name__ == "__main__":
    main()
