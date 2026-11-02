"""문서 → 청크 → BM25 검색 인덱스.

- 문서는 쪽(page) 단위로 들어오고, 쪽 안에서 약 350자 청크로 나눈다(앞뒤 1문장 겹침).
- 모든 청크는 문서 ID, 행사 ID, 쪽 번호를 들고 있어 답변에 출처를 붙일 수 있다.
- 행사 필터: 선택한 행사 문서 + 플랫폼 공통 문서(event_id='coex')만 검색한다.
"""
import json
import math
import os
from collections import Counter, defaultdict

from .text import normalize, split_sentences, tokenize

CHUNK_CHARS = 350
PLATFORM_EVENT = "coex"  # 코엑스 전시장 공통 규정: 모든 코엑스 행사에 적용


def chunk_document(doc: dict) -> list:
    chunks = []
    for page in doc["pages"]:
        sents = split_sentences(page["text"])
        buf, size, n = [], 0, 0
        for i, s in enumerate(sents):
            buf.append(s)
            size += len(s)
            if size >= CHUNK_CHARS or i == len(sents) - 1:
                n += 1
                chunks.append({
                    "id": f"{doc['doc_id']}#p{page['page']}-{n}",
                    "doc_id": doc["doc_id"],
                    "title": doc["title"],
                    "short": doc.get("short", doc["title"]),
                    "event_id": doc["event_id"],
                    "doc_type": doc.get("doc_type", ""),
                    "page": page["page"],
                    "text": " ".join(buf),
                    "approved_by": doc.get("approved_by"),
                })
                buf = buf[-1:] if i < len(sents) - 1 else []
                size = sum(len(x) for x in buf)
    return chunks


class Index:
    def __init__(self):
        self.docs = {}
        self.chunks = []
        self._tf = []
        self._df = Counter()
        self._len = []
        self._avg = 1.0

    # ---------- 문서 관리 ----------
    def load_dir(self, path: str):
        for name in sorted(os.listdir(path)):
            if name.endswith(".json"):
                with open(os.path.join(path, name), encoding="utf-8") as f:
                    self.add_document(json.load(f), rebuild=False)
        self.rebuild()

    def add_document(self, doc: dict, rebuild: bool = True):
        for p in doc["pages"]:
            p["text"] = normalize(p["text"])
        self.docs[doc["doc_id"]] = doc
        if rebuild:
            self.rebuild()

    def remove_document(self, doc_id: str):
        self.docs.pop(doc_id, None)
        self.rebuild()

    def rebuild(self):
        self.chunks = []
        for doc in self.docs.values():
            self.chunks.extend(chunk_document(doc))
        self._tf, self._len, self._df = [], [], Counter()
        for c in self.chunks:
            toks = tokenize(c["title"] + " " + c["text"])
            tf = Counter(toks)
            self._tf.append(tf)
            self._len.append(len(toks))
            self._df.update(tf.keys())
        self._avg = (sum(self._len) / len(self._len)) if self._len else 1.0

    def events(self) -> list:
        seen = {}
        for d in self.docs.values():
            seen.setdefault(d["event_id"], d.get("event", d["event_id"]))
        return [{"event_id": k, "event": v} for k, v in seen.items()]

    # ---------- 검색 ----------
    def search(self, query: str, event_id: str = None, k: int = 5, include_platform: bool = True) -> list:
        q = tokenize(query, expand=True)
        if not q or not self.chunks:
            return []
        qtf = Counter(q)
        N = len(self.chunks)
        k1, b = 1.2, 0.75
        scored = []
        for i, c in enumerate(self.chunks):
            if event_id:
                allowed = {event_id} | ({PLATFORM_EVENT} if include_platform else set())
                if c["event_id"] not in allowed:
                    continue
            tf = self._tf[i]
            s = 0.0
            for t, qn in qtf.items():
                f = tf.get(t)
                if not f:
                    continue
                idf = math.log(1 + (N - self._df[t] + 0.5) / (self._df[t] + 0.5))
                s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * self._len[i] / self._avg)) * min(qn, 2)
            # 선택 행사 문서를 공통 문서보다 살짝 우선
            if event_id and c["event_id"] == event_id:
                s *= 1.08
            # 사무국이 직접 쓴 공지·승인 FAQ는 매뉴얼보다 최신 안내이므로 우선
            if c.get("doc_type") in ("공지", "FAQ") and c["doc_id"].startswith(("notice-", "faq-")):
                s *= 1.25
            if s > 0:
                scored.append((s, i))
        scored.sort(reverse=True)
        out = []
        for s, i in scored[:k]:
            item = dict(self.chunks[i])
            item["score"] = round(s, 3)
            out.append(item)
        return out

    def page_text(self, doc_id: str, page: int) -> str:
        doc = self.docs.get(doc_id)
        if not doc:
            return ""
        for p in doc["pages"]:
            if p["page"] == page:
                return p["text"]
        return ""

    def stats(self) -> dict:
        per = defaultdict(int)
        for c in self.chunks:
            per[c["doc_id"]] += 1
        return {"documents": len(self.docs), "chunks": len(self.chunks), "chunks_per_doc": dict(per)}
