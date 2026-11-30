"""문서 → 청크 → BM25 검색 인덱스.

- 문서는 쪽(page) 단위로 들어오고, 쪽 안에서 약 350자 청크로 나눈다(앞뒤 1문장 겹침).
- 모든 청크는 문서 ID, 행사 ID, 쪽 번호를 들고 있어 답변에 출처를 붙일 수 있다.
- 행사 필터: 선택한 행사 문서 + 플랫폼 공통 문서(event_id='coex')만 검색한다.
"""
import json
import math
import os
import re
import functools
import threading
from collections import Counter, defaultdict

from . import embed, glossary
from .text import word_tokens, normalize, split_sentences, tokenize

CHUNK_CHARS = 350
PLATFORM_EVENT = "coex"  # 코엑스 전시장 공통 규정: 모든 코엑스 행사에 적용

# 하이브리드 검색(키워드 BM25 + 의미 임베딩): 두 순위를 RRF(1/(K+순위))로 합친다. 임베딩을 못 쓰면 BM25만.
# 아래 값은 2026-11-11에 평가 6세트(기존 4 + 말 바꾼 질문 2, 답 요구 질문 115개)로 비교해 고른 것 — 표는 docs/EMBEDDING.md
RRF_K = int(os.environ.get("HYBRID_RRF_K", "60"))

def _low_priority():
    """data/config/search_scope.json의 low_priority — 검색에는 넣되 순위에서 조금 미루는 참고 문서 ID."""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "config", "search_scope.json"), encoding="utf-8") as f:
            return frozenset(json.load(f).get("low_priority") or [])
    except (OSError, ValueError):
        return frozenset()


LOW_PRIORITY = _low_priority()
LOW_PRIORITY_W = float(os.environ.get("LOW_PRIORITY_W", "0.8"))
PLATFORM_FIRST_W = float(os.environ.get("PLATFORM_FIRST_W", "1.3"))      # 운영사 화면: 코엑스 공통 문서의 키워드 점수에 곱하는 값
LOW_PRIORITY_SEM = float(os.environ.get("LOW_PRIORITY_SEM", "0.02"))
SEM_WEIGHT = float(os.environ.get("HYBRID_SEM_WEIGHT", "0.7"))     # 의미 순위의 무게(키워드 = 1.0). 1.0 이상이면 기존 질문의 1위 정답이 줄었다
SEM_POOL = int(os.environ.get("HYBRID_SEM_POOL", "50"))            # 의미 순위는 위에서 이만큼만 본다
SEM_EVENT_BOOST = float(os.environ.get("HYBRID_SEM_EVENT_BOOST", "0.05"))   # 의미 순위를 매길 때 선택한 행사 문서의 코사인에 더하는 값(공통 규정보다 행사 문서 우선)
BM25_KEEP = int(os.environ.get("HYBRID_BM25_KEEP", "1"))           # 키워드 1위는 합친 결과(k개) 안에 반드시 남긴다


def passage_text(c: dict) -> str:
    """임베딩에 넣는 글: 문서 제목 · 절 경로 + 본문(줄바꿈 살린 것). 빌드(build_embeddings)와 서버가 같은 글을 써야 키가 맞는다."""
    head = c["title"] + (" · " + c["heading_path"] if c.get("heading_path") else "")
    return head + "\n" + (c.get("raw") or c["text"])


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
    if first.startswith("[") and first.endswith("]") and rest.strip():
        return rest
    # 머리글과 본문이 한 줄에 붙은 청크(웹 페이지를 한 줄로 편 것 18개): "[소싱인마켓 · 1. 일반 준비사항 안내 · 라. 독립부스…] ■ 라. 독립부스 …"
    # 머리글에는 항상 ' · '가 있다 — '[단위 : 원]', '[공지 2026-04-02]' 같은 본문 괄호는 건드리지 않는다.
    m = _INLINE_HEADER.match(content)
    return content[m.end():] if m and content[m.end():].strip() else content


_INLINE_HEADER = re.compile(r"\[[^\[\]\n]{2,60} · [^\[\]\n]*\]\s+")


_HALL_SEQ = r"[A-D](?:\s*[·,/&~]\s*[A-D])*"
_HALL_RE = re.compile(r"(?:hall|홀)[\s\-]*(" + _HALL_SEQ + r")(?![A-Za-z0-9])|(?<![A-Za-z])(" + _HALL_SEQ + r")\s*홀", re.I)


def _hall_letters(text):
    """글에서 전시홀 글자(A~D)를 뽑는다. 'Hall C (3층)' → {'C'}, 'A·B홀' → {'A','B'}, 'c홀' → {'C'}, 'B1홀'·'전관' → 없음"""
    out = set()
    for m in _HALL_RE.finditer(text or ""):
        out.update(ch.upper() for ch in re.findall(r"[A-Da-d]", m.group(1) or m.group(2)))
    return out


def _doc_hall(doc_id, halls_json):
    """코엑스 공통 문서 중 한 전시홀만 다루는 문서(홀 소개·도면)의 홀 글자. 여러 홀을 다루거나 알 수 없으면 None."""
    m = re.search(r"hall-([a-d])(?:-|$)", doc_id or "")
    if m:
        return m.group(1).upper()
    if re.search(r"the-platz", doc_id or ""):
        return "P"                       # 더플라츠(2층) 문서 — 질문이 Hall A~D를 물을 때 다른 홀 문서로 본다
    try:
        halls = json.loads(halls_json) if halls_json else []
    except ValueError:
        halls = []
    if len(halls) == 1 and re.fullmatch(r"\s*Hall ([A-D])\s*", str(halls[0])):
        return str(halls[0]).strip()[-1]
    return None


def _reads(fn):
    """색인을 읽는 메서드: 읽는 동안 색인이 바뀌어 끼워지지 않게 한다."""
    @functools.wraps(fn)
    def w(self, *a, **k):
        with self._lock:
            return fn(self, *a, **k)
    return w


class Index:
    def __init__(self):
        self.docs = {}          # 쪽 단위 문서(업로드·공지·승인 FAQ): chunk_document로 자른다
        self.db_chunks = []     # expo.db에서 온 청크: 그대로 쓴다
        self.chunks = []
        self._tf = []
        self.ctx = threading.local()      # 요청별 설정: ctx.prefer_platform=True 면 코엑스 공통 문서를 행사 문서보다 앞세운다(운영사 화면)
        self._df = Counter()
        self._len = []
        self._avg = 1.0
        self._mat = None        # 청크 벡터 행렬(검색 때 처음 만든다)
        self._has = None        # 벡터가 있는 청크 표시
        self._filling = False
        self._lock = threading.RLock()    # 검색이 읽는 동안에는 색인을 바꿔 끼우지 않는다(바꿔 끼우는 순간만 잡는다)
        self._wlock = threading.Lock()    # 색인을 다시 만드는 작업끼리 겹치지 않게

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
                "hall": _doc_hall(r["doc_id"], r.get("halls")) if r["event_scope"] == PLATFORM_EVENT else None,
            })

    def set_event_halls(self, events):
        """행사별 전시홀(events.hall 글자열)을 읽어 둔다. 예) 'Hall C (3층)' → {'C'}, 'A·B홀' → {'A','B'}, '전관'·없음 → 빈 집합(우선순위 없음)"""
        self.event_halls = {e["event_id"]: _hall_letters(e.get("hall")) for e in events}

    def _hall_weights(self, query, event_id):
        """전시홀별 문서의 점수 가중치 {홀 글자: 배수}. 질문이 홀을 직접 말하면 그 홀을 올린다. 행사가 한두 홀에서만 열리면 다른 홀 문서를 내린다
        (같은 홀 문서는 올리지 않는다 — 올리면 행사 매뉴얼보다 도면 설명이 앞서서 답을 못 고르는 경우가 생겼다)."""
        asked = _hall_letters(query) | ({"P"} if re.search(r"플라츠|platz", query or "", re.I) else set())
        if asked:
            return {h: 1.3 for h in asked}
        mine = getattr(self, "event_halls", {}).get(event_id) or set()
        if not mine or len(mine) > 2:
            return {}
        return {h: (1.0 if h in mine else 0.35) for h in "ABCD"}

    def remove_document(self, doc_id: str):
        self.docs.pop(doc_id, None)
        self.rebuild()

    def rebuild(self):
        """색인을 새로 만든다. 따로 만들어 두었다가 한 번에 바꿔 끼운다 — 만드는 몇 초 동안 들어온 검색은 이전 색인으로 답한다
        (전에는 만드는 도중의 색인을 읽어 IndexError → 500 이 났다. 재현: scripts/dev/race_index.py)."""
        with self._wlock:
            chunks = list(self.db_chunks)
            for doc in list(self.docs.values()):
                for c in chunk_document(doc):
                    c.setdefault("searchable", True)
                    c.setdefault("content_type", "사무국 답변" if doc["doc_id"].startswith(("notice-", "faq-")) else "본문")
                    chunks.append(c)
            tfs, lens, df = [], [], Counter()
            # 어절 단위 문서빈도(bigram 제외): 행사별 + 전체. '비자'가 '소비자'의 조각으로 잡히는 일을 막고,
            # 선택한 행사 자료에는 없고 다른 행사 자료에만 있는 단어(교란 질문)를 가려내는 데 쓴다.
            wdf, wdf_event = Counter(), {}
            for c in chunks:
                toks = tokenize(c["title"] + " " + (c.get("heading_path") or "") + " " + c["text"])
                tf = Counter(toks)
                tfs.append(tf)
                lens.append(len(toks))
                df.update(tf.keys())
                if c.get("searchable", True):
                    words = set(word_tokens(c["title"] + " " + (c.get("heading_path") or "") + " " + c["text"]))
                    wdf.update(words)
                    wdf_event.setdefault(c["event_id"], Counter()).update(words)
            with self._lock:
                self.chunks, self._tf, self._len, self._df = chunks, tfs, lens, df
                self._wdf, self._wdf_event = wdf, wdf_event
                self._avg = (sum(lens) / len(lens)) if lens else 1.0
                self._mat = self._has = None

    # ---------- 임베딩 ----------
    def _vectors(self):
        """(행렬, 있음표시) — 저장된 벡터를 청크 순서대로 놓는다. 저장소에 없는 청크(새 공지·업로드 문서)는 뒤에서 따로 임베딩해 채운다."""
        if self._mat is not None:
            return self._mat, self._has
        import numpy as np
        vecs = embed.store()
        chunks = self.chunks
        mat = np.zeros((len(chunks), embed.DIM), dtype=np.float32)
        has = np.zeros(len(chunks), dtype=bool)
        missing = []
        for i, c in enumerate(chunks):
            if not c.get("searchable", True):
                continue
            k = c.get("_ek") or embed.key(passage_text(c))
            c["_ek"] = k
            v = vecs.get(k)
            if v is None:
                missing.append(i)
            else:
                mat[i] = v
                has[i] = True
        if chunks is self.chunks:
            self._mat, self._has = mat, has
        if missing and not self._filling:
            self._filling = True
            threading.Thread(target=self._fill, args=(chunks, missing), daemon=True).start()
        return mat, has

    def _fill(self, chunks, missing):
        """저장소에 없는 청크를 임베딩해 메모리 저장소에 넣는다(서버가 켜진 동안만 유지). 끝나면 다음 검색에서 행렬을 다시 만든다."""
        try:
            e = embed.get()
            if e is None:
                return
            vecs = embed.store()
            for s in range(0, len(missing), 4):
                part = [chunks[i] for i in missing[s:s + 4]]
                out = e.encode([passage_text(c) for c in part], batch=4)
                for c, v in zip(part, out):
                    vecs[c["_ek"]] = v
            self._mat = self._has = None
        except Exception:  # noqa: BLE001 — 실패해도 그 청크는 키워드 검색으로는 계속 잡힌다
            pass
        finally:
            self._filling = False

    def hybrid_ready(self) -> bool:
        return embed.default_on() and embed.available() and bool(embed.store())

    @_reads
    def word_df(self, word: str, event_id: str = None, include_platform: bool = True) -> int:
        """어절 단위 문서빈도. event_id를 주면 그 행사 + 플랫폼 공통 문서만 센다."""
        if not event_id:
            return self._wdf.get(word, 0)
        n = self._wdf_event.get(event_id, Counter()).get(word, 0)
        if include_platform and event_id != PLATFORM_EVENT:
            n += self._wdf_event.get(PLATFORM_EVENT, Counter()).get(word, 0)
        return n

    @_reads
    def vocabulary(self, event_id: str = None) -> dict:
        """어절 → 문서빈도 (그 행사 + 플랫폼 공통). 오타 고치기(spell.suggest)에 쓴다."""
        if not event_id:
            return dict(self._wdf)
        v = Counter(self._wdf_event.get(event_id, Counter()))
        if event_id != PLATFORM_EVENT:
            v.update(self._wdf_event.get(PLATFORM_EVENT, Counter()))
        return v

    def events(self) -> list:
        seen = {}
        for d in self.docs.values():
            seen.setdefault(d["event_id"], d.get("event", d["event_id"]))
        return [{"event_id": k, "event": v} for k, v in seen.items()]

    # ---------- 검색 ----------
    @_reads
    def search(self, query: str, event_id: str = None, k: int = 5, include_platform: bool = True,
               include_archive: bool = False, content_types: set = None, hybrid: bool = None, expand: bool = False) -> list:
        """상위 k개 청크. 각 항목의 score = BM25 점수(키워드가 하나도 안 걸리면 0), sem = 질문과의 코사인(임베딩을 쓸 때만),
        retrieval = 'hybrid' | 'bm25'. hybrid=None이면 임베딩을 쓸 수 있을 때 자동으로 켠다.
        expand=True면 구어 표현 사전(glossary)의 여러-낱말 표현도 문서 용어로 바꿔 검색어에 보탠다(구어체 질문 구제용 — 기본은 끔)."""
        base = tokenize(query)
        q = tokenize(query, expand=True)
        for term in (glossary.expand(query) if expand else []):   # expand=True: 여러 낱말에 걸친 구어 표현("불이 다 꺼지면")이 가리키는 문서 용어("정전")를 검색어에 보탠다
            t = tokenize(term)
            q.extend(t)
            base = base + t                           # 동의어(절반 무게)와 달리 온전한 무게로
        if not self.chunks:
            return []
        qtf = Counter(q)
        # 동의어로 늘린 토큰('언제'→'마감·기한' 등)은 원래 질문 단어의 절반 가중치
        base_set = set(base)
        qw = {t: (1.0 if t in base_set else 0.5) for t in qtf}
        N = len(self.chunks)
        k1, b = 1.2, 0.75
        scored, eligible = [], []
        hall_w = self._hall_weights(query, event_id)
        allowed = ({event_id} | ({PLATFORM_EVENT} if include_platform else set())) if event_id else None
        first = PLATFORM_EVENT if getattr(self.ctx, "prefer_platform", False) else event_id     # 앞세울 출처: 보통은 선택 행사, 운영사는 코엑스 공통 문서
        for i, c in enumerate(self.chunks):
            if not include_archive and not c.get("searchable", True):
                continue
            if content_types and c.get("content_type") not in content_types:
                continue
            if allowed is not None and c["event_id"] not in allowed:
                continue
            eligible.append(i)
            tf = self._tf[i]
            s = 0.0
            for t, qn in qtf.items():
                f = tf.get(t)
                if not f:
                    continue
                idf = math.log(1 + (N - self._df[t] + 0.5) / (self._df[t] + 0.5))
                s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * self._len[i] / self._avg)) * min(qn, 2) * qw[t]
            # 선택 행사 문서를 공통 문서보다 살짝 우선
            if event_id and c["event_id"] == first:
                s *= 1.08 if first == event_id else PLATFORM_FIRST_W
            s *= hall_w.get(c.get("hall"), 1.0) if c.get("hall") else 1.0      # 전시홀별 문서(도면·홀 소개): 이 행사가 열리는 홀은 올리고 다른 홀은 내린다
            # 사무국이 직접 쓴 공지·승인 FAQ는 매뉴얼보다 최신 안내이므로 우선
            if c["doc_id"].startswith(("notice-", "approved-faq-")):
                s *= 1.25
            if c["doc_id"] in LOW_PRIORITY:
                s *= LOW_PRIORITY_W                          # 참고 문서(명단·홍보물·지난 회차 보고서): 검색에는 들어가되 올해 매뉴얼·FAQ보다 조금 뒤로
            if s > 0:
                scored.append((s, i))
        scored.sort(reverse=True)
        bm25 = dict((i, s) for s, i in scored)
        sims = self._semantic(query, eligible) if (hybrid or (hybrid is None and self.hybrid_ready())) and query.strip() else None   # hybrid=True: 평가용 강제 켜기
        if sims is None:
            order, mode = [i for _, i in scored[:k]], "bm25"
        else:
            # RRF: 키워드 순위와 의미 순위를 1/(K+순위)로 더한다. 점수 크기가 서로 달라도(15점대 vs 0.8대) 순위만 쓰므로 맞출 필요가 없다.
            fused = defaultdict(float)
            for r, (_, i) in enumerate(scored[:200]):
                fused[i] += 1.0 / (RRF_K + r + 1)
            sem_rank = sorted(((i, v + (SEM_EVENT_BOOST * (1 if first == event_id else 2) if event_id and self.chunks[i]["event_id"] == first else 0.0) - (LOW_PRIORITY_SEM if self.chunks[i]["doc_id"] in LOW_PRIORITY else 0.0)
                                + (0.06 * (hall_w.get(self.chunks[i].get("hall"), 1.0) - 1.0) if self.chunks[i].get("hall") else 0.0)) for i, v in sims.items()),
                              key=lambda x: -x[1])[:SEM_POOL]
            for r, (i, _) in enumerate(sem_rank):
                fused[i] += SEM_WEIGHT / (RRF_K + r + 1)
            ranked = [i for i, _ in sorted(fused.items(), key=lambda x: (-x[1], -bm25.get(x[0], 0.0)))]
            order = ranked[:k]
            keep = [i for _, i in scored[:BM25_KEEP] if i not in order]      # 키워드 1위가 밀려났으면 맨 끝 자리와 바꾼다(순서는 합친 순위대로)
            if keep and k > len(keep):
                pos = {i: n for n, i in enumerate(ranked)}
                order = sorted(order[:k - len(keep)] + keep, key=lambda i: pos[i])
            mode = "hybrid"
        out = []
        for i in order:
            item = dict(self.chunks[i])
            item.pop("_ek", None)
            item["score"] = round(bm25.get(i, 0.0), 3)
            if sims is not None:
                item["sem"] = round(float(sims.get(i, 0.0)), 4)
            item["retrieval"] = mode
            out.append(item)
        return out

    @_reads
    def neighbors(self, chunk_id: str):
        """같은 문서에서 바로 앞·뒤 조각의 id(검색 대상인 것만). 조각 id가 '문서#번호' 꼴이 아니면 빈 목록."""
        m = re.match(r"^(.*#)(\d+)$", chunk_id or "")
        if not m:
            return []
        base, n, width = m.group(1), int(m.group(2)), len(m.group(2))
        want = {f"{base}{k:0{width}d}" for k in (n - 1, n + 1) if k >= 0}
        return [c["id"] for c in self.chunks if c["id"] in want and c.get("searchable", True)]

    @_reads
    def semantic_rank(self, query: str, chunk_id: str, event_id: str = None, include_platform: bool = True):
        """이 청크가 질문과 뜻으로 몇 번째로 가까운가 → (순위, 코사인, 견준 청크 수). 임베딩을 못 쓰거나 벡터가 없는 청크면 None.
        키워드로 찾은 청크를 임베딩이 '맞다'고 확인해 주는지 볼 때 쓴다(qa의 느슨한 판정)."""
        allowed = ({event_id} | ({PLATFORM_EVENT} if include_platform else set())) if event_id else None
        eligible = [i for i, c in enumerate(self.chunks) if c.get("searchable", True) and (allowed is None or c["event_id"] in allowed)]
        sims = self._semantic(query, eligible)
        if not sims:
            return None
        me = next((i for i in eligible if self.chunks[i]["id"] == chunk_id), None)
        if me is None or me not in sims:
            return None
        v = sims[me]
        return 1 + sum(1 for x in sims.values() if x > v), round(float(v), 4), len(sims)

    def _semantic(self, query, eligible):
        """질문과 각 청크의 코사인 {청크 번호: 값}. 임베딩을 못 쓰면 None(→ BM25만)."""
        try:
            qv = embed.query_vector(query)
            if qv is None:
                return None
            mat, has = self._vectors()
            import numpy as np
            idx = np.array([i for i in eligible if i < len(has) and has[i]], dtype=np.int64)
            if not len(idx):
                return None
            sims = mat[idx] @ qv
            return dict(zip(idx.tolist(), sims.tolist()))
        except Exception as e:  # noqa: BLE001 — 임베딩 쪽 오류로 검색이 멈추면 안 된다
            embed.note_error(e)
            return None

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

    @_reads
    def stats(self) -> dict:
        per = defaultdict(int)
        for c in self.chunks:
            per[c["doc_id"]] += 1
        return {"documents": len(self.docs) + len({c["doc_id"] for c in self.db_chunks}), "chunks": len(self.chunks),
                "chunks_searchable": sum(1 for c in self.chunks if c.get("searchable", True)), "chunks_per_doc": dict(per)}
