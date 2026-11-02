"""문서 간·문서 내 마감일 충돌 감지.

행사 규칙 파일의 'topics'(예: 경품 협찬, 회원가입)마다 문서에 적힌 날짜를 모은다.
같은 항목에 서로 다른 날짜가 있으면 충돌로 보고, 어느 쪽이 맞는지 고르지 않고
출처별로 나란히 보여준 뒤 '사무국 확인 필요'로 표시한다.
"""
from collections import defaultdict

from .text import extract_dates, fmt_md, split_sentences


def _value(d):
    kind, a, b, _ = d
    return f"{fmt_md(a)}~{fmt_md(b)}" if kind == "range" else fmt_md(a)


def detect(index, event_id: str, topics: list) -> list:
    found = defaultdict(list)  # topic -> [(value, doc_id, title, page, sentence)]
    for doc in index.docs.values():
        if doc["event_id"] != event_id:
            continue
        for page in doc["pages"]:
            sents = split_sentences(page["text"])
            page_topic = None
            for t in topics:
                if any(a in page["text"][:120] for a in t["aliases"]):
                    page_topic = t
                    break
            for s in sents:
                dates = extract_dates(s)
                if not dates:
                    continue
                hits = [t for t in topics if any(a in s for a in t["aliases"])]
                if len(hits) > 1:
                    # 한 문장에 여러 항목: 각 항목 바로 뒤의 첫 날짜를 짝짓는다
                    for t in hits:
                        pos = min(s.find(a) for a in t["aliases"] if a in s)
                        after = [d for d in dates if d[3][0] > pos]
                        if after:
                            found[t["id"]].append((_value(after[0]), doc["doc_id"], doc["title"], page["page"], s))
                    continue
                target = hits[0] if hits else None
                if target is None and page_topic and any(w in s for w in ("마감", "기한", "까지", "기간")):
                    target = page_topic
                if target is None:
                    continue
                if not any(w in s for w in ("마감", "기한", "까지", "기간")):
                    continue
                found[target["id"]].append((_value(dates[0]), doc["doc_id"], doc["title"], page["page"], s))

    results = []
    names = {t["id"]: t["name"] for t in topics}
    for tid, rows in found.items():
        values = sorted({r[0] for r in rows})
        if len(values) > 1:
            results.append({
                "topic": names[tid],
                "values": values,
                "status": "사무국 확인 필요",
                "sources": [{"value": r[0], "doc_id": r[1], "title": r[2], "page": r[3], "quote": r[4][:180]} for r in rows],
            })
    return results


def conflicts_in_text(conflicts: list, text: str) -> list:
    return [c for c in conflicts if c["topic"] in text or any(c["topic"].split()[0] in text for _ in [0])]
