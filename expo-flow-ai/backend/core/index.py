"""문서 → 청크 → BM25 검색 인덱스.

- 문서는 쪽(page) 단위로 들어오고, 쪽 안에서 약 350자 청크로 나눈다(앞뒤 1문장 겹침).
- 모든 청크는 문서 ID, 행사 ID, 쪽 번호를 들고 있어 답변에 출처를 붙일 수 있다.
- 행사 필터: 선택한 행사 문서 + 플랫폼 공통 문서(event_id='coex')만 검색한다.
"""
import json
import math
import os
from collections import Counter, defaultdict

from .text import word_tokens, normalize, split_sentences, tokenize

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


def _strip_header(content: str) -> str:
    """청크 첫 줄의 [문서·절 경로] 머리글은 제목·절 경로로 따로 색인하므로 본문에서는 뺀다."""
    first, _, rest = content.partition("\n")
    return rest if first.startswith("[") and first.endswith("]") and rest.strip() else content


class Index:
    def __init__(self):
        self.docs = {}          # 쪽 단위 문서(업로드·공지·승인 FAQ): chunk_document로 자른다
        self.db_chunks = []     # expo.db에서 온 청크: 그대로 쓴다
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

    def add_db_chunks(self, rows: list):
        """expo.db 청크(db.chunks_for_index 결과)를 색인 단위로 바꿔 넣는다. rebuild()는 따로 부른다."""
        for r in rows:
            self.db_chunks.append({
                "id": r["chunk_id"], "doc_id": r["doc_id"], "title": r["title"], "short": r["title"],
                "event_id": r["event_scope"], "doc_type": r["doc_type"] or "", "page": r["page_from"], "page_to": r["page_to"],
                "loc": r["loc"], "heading_path": r["heading_path"], "text": normalize(_strip_header(r["content"])),
                "raw": _strip_header(r["content"]),      # 줄바꿈이 살아 있는 본문 — 답 문장 고르기(compose)가 줄·소제목·표 단위로 읽는다
                "content_type": r["content_type"], "human_transcribed": bool(r["human_transcribed"]),
                "review_status": r["review_status"], "searchable": bool(r["searchable"]), "source_url": r["source_url"],
                "approved_by": None,
            })

    def remove_document(self, doc_id: str):
        self.docs.pop(doc_id, None)
        self.rebuild()

    def rebuild(self):
        self.chunks = list(self.db_chunks)
        for doc in self.docs.values():
            for c in chunk_document(doc):
                c.setdefault("searchable", True)
                c.setdefault("content_type", "사무국 답변" if doc["doc_id"].startswith(("notice-", "faq-")) else "본문")
                self.chunks.append(c)
        self._tf, self._len, self._df = [], [], Counter()
        # 어절 단위 문서빈도(bigram 제외): 행사별 + 전체. '비자'가 '소비자'의 조각으로 잡히는 일을 막고,
        # 선택한 행사 자료에는 없고 다른 행사 자료에만 있는 단어(교란 질문)를 가려내는 데 쓴다.
        self._wdf, self._wdf_event = Counter(), {}
        for c in self.chunks:
            toks = tokenize(c["title"] + " " + (c.get("heading_path") or "") + " " + c["text"])
            tf = Counter(toks)
            self._tf.append(tf)
            self._len.append(len(toks))
            self._df.update(tf.keys())
            if c.get("searchable", True):
                words = set(word_tokens(c["title"] + " " + (c.get("heading_path") or "") + " " + c["text"]))
                self._wdf.update(words)
                self._wdf_event.setdefault(c["event_id"], Counter()).update(words)
        self._avg = (sum(self._len) / len(self._len)) if self._len else 1.0

    def word_df(self, word: str, event_id: str = None, include_platform: bool = True) -> int:
        """어절 단위 문서빈도. event_id를 주면 그 행사 + 플랫폼 공통 문서만 센다."""
        if not event_id:
            return self._wdf.get(word, 0)
        n = self._wdf_event.get(event_id, Counter()).get(word, 0)
        if include_platform and event_id != PLATFORM_EVENT:
            n += self._wdf_event.get(PLATFORM_EVENT, Counter()).get(word, 0)
        return n

    def events(self) -> list:
        seen = {}
        for d in self.docs.values():
            seen.setdefault(d["event_id"], d.get("event", d["event_id"]))
        return [{"event_id": k, "event": v} for k, v in seen.items()]

    # ---------- 검색 ----------
    def search(self, query: str, event_id: str = None, k: int = 5, include_platform: bool = True,
               include_archive: bool = False, content_types: set = None) -> list:
        base = tokenize(query)
        q = tokenize(query, expand=True)
        if not q or not self.chunks:
            return []
        qtf = Counter(q)
        # 동의어로 늘린 토큰('언제'→'마감·기한' 등)은 원래 질문 단어의 절반 가중치
        base_set = set(base)
        qw = {t: (1.0 if t in base_set else 0.5) for t in qtf}
        N = len(self.chunks)
        k1, b = 1.2, 0.75
        scored = []
        for i, c in enumerate(self.chunks):
            if not include_archive and not c.get("searchable", True):
                continue
            if content_types and c.get("content_type") not in content_types:
                continue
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
                s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * self._len[i] / self._avg)) * min(qn, 2) * qw[t]
            # 선택 행사 문서를 공통 문서보다 살짝 우선
            if event_id and c["event_id"] == event_id:
                s *= 1.08
            # 사무국이 직접 쓴 공지·승인 FAQ는 매뉴얼보다 최신 안내이므로 우선
            if c["doc_id"].startswith(("notice-", "approved-faq-")):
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
            parts = [c["text"] for c in self.db_chunks if c["doc_id"] == doc_id and c["page"] is not None
                     and c["page"] <= page <= (c.get("page_to") or c["page"])]
            return "\n\n".join(parts)
        for p in doc["pages"]:
            if p["page"] == page:
                return p["text"]
        return ""

    def stats(self) -> dict:
        per = defaultdict(int)
        for c in self.chunks:
            per[c["doc_id"]] += 1
        return {"documents": len(self.docs) + len({c["doc_id"] for c in self.db_chunks}), "chunks": len(self.chunks),
                "chunks_searchable": sum(1 for c in self.chunks if c.get("searchable", True)), "chunks_per_doc": dict(per)}
