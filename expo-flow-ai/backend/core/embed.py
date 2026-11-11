"""임베딩(문장 벡터) — multilingual-e5-small(intfloat, MIT)을 ONNX로 돌려 질문·청크를 384차원 벡터로 바꾼다.

- 모델 파일: data/models/multilingual-e5-small/ 의 model_qint8_avx512_vnni.onnx(8비트 양자화, 118MB) + vocab.tsv(tokenizer.json에서 뽑은 어휘)
  → `python -m backend.pipeline.build_embeddings`가 Hugging Face 공식 저장소에서 받아 sha256을 확인한다(저장소에는 올리지 않는다).
- 의존성: numpy, onnxruntime (requirements.txt). 토크나이저는 순수 파이썬(backend/core/unigram.py) — `tokenizers`는 메모리를 280MB 써서 쓰지 않는다.
- 하나라도 없으면 available()이 False → 검색은 키워드(BM25)만으로 돈다. EMBEDDINGS=off 로 끌 수도 있다.
- e5 규칙: 질문은 "query: ", 문서는 "passage: "를 앞에 붙이고, 마지막 층 평균(mean pooling) 뒤 길이 1로 맞춘다 → 내적 = 코사인 유사도.
"""
import hashlib
import json
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL_NAME = "intfloat/multilingual-e5-small"
MODEL_FILE = "model_qint8_avx512_vnni.onnx"
DIM = 384
MAX_TOKENS = 512

_lock = threading.RLock()      # get() 안에서 store()를 다시 부르므로 재진입 가능해야 한다
_state = {"embedder": None, "error": None, "probe_cos": None}


def model_dir():
    return os.environ.get("EMBED_MODEL_DIR") or os.path.join(ROOT, "data", "models", "multilingual-e5-small")


def vectors_path():
    return os.environ.get("EMBED_VECTORS") or os.path.join(ROOT, "data", "embeddings", "multilingual-e5-small-qint8.npz")


def key(text):
    """벡터 저장 키 = 임베딩한 글의 sha1. 청크 글이 한 글자라도 바뀌면 키가 달라져 낡은 벡터가 쓰이지 않는다."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def files_present():
    d = model_dir()
    return os.path.exists(os.path.join(d, MODEL_FILE)) and (os.path.exists(os.path.join(d, "vocab.tsv")) or os.path.exists(os.path.join(d, "tokenizer.json")))


def available():
    """임베딩을 쓸 수 있는가(끄지 않았고, 모델 파일과 라이브러리가 있다)."""
    if os.environ.get("EMBEDDINGS", "").lower() in ("off", "0", "false", "no"):
        return False
    if not files_present():
        return False
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def default_on():
    """질문에 임베딩을 자동으로 쓸지. 2026-11-10 기준 기본은 꺼짐(EMBEDDINGS=on 일 때만) — 단순 결합(RRF)이 기존 평가에서 BM25보다 낮게 나와 조정 중."""
    return os.environ.get("EMBEDDINGS", "").lower() in ("on", "1", "true", "yes")


class Embedder:
    def __init__(self):
        import numpy as np
        import onnxruntime as ort

        from .unigram import UnigramTokenizer, export_vocab
        self.np = np
        d = model_dir()
        tsv = os.path.join(d, "vocab.tsv")
        if not os.path.exists(tsv):
            export_vocab(os.path.join(d, "tokenizer.json"), tsv)
        self.tok = UnigramTokenizer(tsv)
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(os.environ.get("EMBED_THREADS", "1"))      # 무료 서버는 0.1 CPU — 스레드를 늘려도 빨라지지 않고 메모리만 든다
        so.inter_op_num_threads = 1
        so.enable_cpu_mem_arena = False                                            # 메모리를 미리 잡아 두지 않는다(512MB 서버)
        self.sess = ort.InferenceSession(os.path.join(d, MODEL_FILE), so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}

    def _windows(self, text, kind):
        """토큰 id 창 목록. 512토큰을 넘는 글(청크의 약 9%)은 앞머리("passage:")를 붙인 창 여러 개로 나누고(128토큰 겹침) 나중에 평균한다."""
        ids = self.tok.encode(f"{kind}: {text}", 100000)
        if len(ids) <= MAX_TOKENS:
            return [ids]
        head = self.tok.encode(f"{kind}:", 16)[1:-1]
        body = ids[1 + len(head):-1]
        size = MAX_TOKENS - 2 - len(head)
        step = size - 128
        out = []
        for s in range(0, len(body), step):
            out.append([0] + head + body[s:s + size] + [2])
            if s + size >= len(body):
                break
        return out

    def encode(self, texts, kind="passage", batch=8):
        """texts → (n, 384) float32, 길이 1로 정규화. kind = 'query' | 'passage'"""
        np = self.np
        enc, owner = [], []
        for n, t in enumerate(texts):
            for w in self._windows(t, kind):
                enc.append(w)
                owner.append(n)
        vecs = np.zeros((len(enc), DIM), dtype=np.float32)
        order = sorted(range(len(enc)), key=lambda i: len(enc[i]))                # 길이가 비슷한 것끼리 묶어 패딩을 줄인다
        for s in range(0, len(order), batch):
            idx = order[s:s + batch]
            L = max(len(enc[i]) for i in idx)
            ids = np.full((len(idx), L), 1, dtype=np.int64)                        # <pad> = 1
            am = np.zeros((len(idx), L), dtype=np.int64)
            for r, i in enumerate(idx):
                ids[r, :len(enc[i])] = enc[i]
                am[r, :len(enc[i])] = 1
            feed = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run(None, feed)[0]
            m = am[..., None].astype(np.float32)
            v = (h * m).sum(1) / m.sum(1)
            v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-12
            vecs[idx] = v
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, n in enumerate(owner):
            out[n] += vecs[i]
        out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-12
        return out


# ---------- 벡터 저장소(해시 → 벡터) ----------
_store = {"loaded": False, "vecs": {}, "meta": {}}
_qcache = {}
PROBES = ["전시장 안에서 물을 쓰는 공사는 누가 하나요", "This sentence only checks that vectors match.", "숫자와 기호 확인용 문장 1234 / ABC-567"]   # 내용은 의미 없음(벡터 일치 확인용)
PROBE_MIN = 0.97     # 저장된 벡터(만든 PC)와 지금 이 서버가 만든 벡터의 코사인이 이보다 낮으면 CPU 차이로 값이 어긋난 것 → 임베딩을 끈다


def store():
    """저장된 청크 벡터를 한 번 읽는다 → {키: 벡터(float32)}. 파일이 없거나 numpy가 없으면 빈 dict."""
    if not _store["loaded"]:
        with _lock:
            if not _store["loaded"]:
                try:
                    import numpy as np
                    z = np.load(vectors_path(), allow_pickle=False)
                    vecs = z["vecs"].astype(np.float32)
                    _store["vecs"] = {k: vecs[i] for i, k in enumerate(z["keys"].tolist())}
                    _store["meta"] = json.loads(str(z["meta"]))
                except Exception:  # noqa: BLE001 — 파일 없음·손상: 벡터 없이(키워드 검색만) 돈다
                    _store["vecs"], _store["meta"] = {}, {}
                _store["loaded"] = True
    return _store["vecs"]


def save_store(vecs, meta):
    import numpy as np
    keys = sorted(vecs)
    os.makedirs(os.path.dirname(vectors_path()), exist_ok=True)
    np.savez_compressed(vectors_path(), keys=np.array(keys), vecs=np.stack([vecs[k] for k in keys]).astype(np.float16) if keys else np.zeros((0, DIM), np.float16),
                        meta=np.array(json.dumps(meta, ensure_ascii=False)))
    _store.update(loaded=False)


def query_vector(text):
    """질문 벡터(캐시). 임베딩을 못 쓰면 None."""
    v = _qcache.get(text)
    if v is not None:
        return v
    e = get()
    if e is None:
        return None
    v = e.encode([text], kind="query")[0]
    if len(_qcache) > 300:
        _qcache.clear()
    _qcache[text] = v
    return v


def _self_check(e):
    """저장소를 만들 때 넣어 둔 확인 문장 3개를 지금 다시 임베딩해 비교한다(양자화 모델은 CPU 종류에 따라 값이 조금 달라질 수 있다)."""
    store()
    want = (_store["meta"] or {}).get("probes")
    if not want:
        return None
    import numpy as np
    got = e.encode(PROBES)
    cos = float(min((got * np.array(want, dtype=np.float32)).sum(1)))
    return round(cos, 4)


NEED_MB = int(os.environ.get("EMBED_NEED_MB", "300"))     # 모델을 올리는 순간 더 필요한 메모리(실측 최대 약 +295MB)에 여유를 둔 값


def _free_mb():
    """컨테이너 메모리 한도까지 남은 MB(cgroup). 알 수 없으면 None."""
    for lim, cur in (("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
                     ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "/sys/fs/cgroup/memory/memory.usage_in_bytes")):
        try:
            with open(lim) as f:
                a = f.read().strip()
            with open(cur) as f:
                b = f.read().strip()
            if a.isdigit() and int(a) < (1 << 50):
                return (int(a) - int(b)) // (1 << 20)
        except OSError:
            continue
    return None


def _marker():
    return os.path.join(model_dir(), ".loading")


def get():
    """Embedder를 한 번만 만든다. 못 만들면 None(이유는 status()에) — 그때는 키워드 검색으로 계속 돈다.
    서버를 죽이지 않기 위한 안전장치 둘: (1) 메모리 한도까지 여유가 모자라면 올리지 않는다. (2) 지난번에 모델을 올리다 프로세스가 죽었으면(표시 파일이 남아 있음) 다시 시도하지 않는다."""
    if _state["embedder"] is not None or _state["error"]:
        return _state["embedder"]
    with _lock:
        if _state["embedder"] is None and not _state["error"]:
            if not available():
                _state["error"] = "꺼져 있거나 모델 파일·라이브러리가 없음"
                return None
            free = _free_mb()
            if free is not None and free < NEED_MB:
                _state["error"] = f"메모리 여유 {free}MB < 필요한 {NEED_MB}MB — 임베딩 끔"
                return None
            if os.path.exists(_marker()):
                _state["error"] = "지난번에 모델을 올리다 서버가 멈춘 기록이 있어 임베딩을 끔(다시 켜려면 재배포하거나 data/models/…/.loading 삭제)"
                return None
            try:
                with open(_marker(), "w") as f:
                    f.write("loading")
                e = Embedder()
                cos = _self_check(e)
                os.remove(_marker())
                _state["probe_cos"] = cos
                if cos is not None and cos < PROBE_MIN:
                    _state["error"] = f"저장된 벡터와 이 서버가 만든 벡터가 다름(코사인 {cos}) — 임베딩 끔"
                    return None
                _state["embedder"] = e
            except Exception as e:  # noqa: BLE001 — 파일 손상 등: 키워드 검색으로 계속 돈다
                _state["error"] = f"{type(e).__name__}: {str(e)[:120]}"
                try:
                    os.remove(_marker())
                except OSError:
                    pass
    return _state["embedder"]


def note_error(e):
    """검색 중 임베딩 쪽에서 난 오류를 남긴다(검색은 키워드로 계속). status()의 last_search_error로 보인다."""
    _state["last_search_error"] = f"{type(e).__name__}: {str(e)[:120]}"


def reset():
    """테스트용: 상태·캐시를 처음으로."""
    _state.update(embedder=None, error=None, probe_cos=None, last_search_error=None)
    _store.update(loaded=False, vecs={}, meta={})
    _qcache.clear()


def status():
    on = default_on() and available()
    return {"on": on, "can_run": available(), "model": MODEL_NAME if on else None, "loaded": _state["embedder"] is not None, "error": _state["error"],
            "model_files": files_present(), "vectors": len(_store["vecs"]) if _store["loaded"] else None, "probe_cos": _state.get("probe_cos"),
            "free_mb": _free_mb(), "last_search_error": _state.get("last_search_error"),
            "vectors_built_at": (_store["meta"] or {}).get("built_at") if _store["loaded"] else None, "runtime": _ort_version()}


def _ort_version():
    try:
        import onnxruntime
        return "onnxruntime " + onnxruntime.__version__
    except Exception:  # noqa: BLE001
        return None
