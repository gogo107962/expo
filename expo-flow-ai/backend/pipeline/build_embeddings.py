"""청크 임베딩 만들기 — expo.db의 검색 대상 청크를 multilingual-e5-small로 벡터화해 data/embeddings/*.npz 에 둔다.

    python -m backend.pipeline.build_embeddings            # 모델이 없으면 받고, 벡터가 없는 청크만 새로 만든다
    python -m backend.pipeline.build_embeddings --check    # 받지도 만들지도 않고 현재 상태만 출력
    python -m backend.pipeline.build_embeddings --strict   # 실패하면 종료 코드 1 (기본은 실패해도 0 — 배포 빌드를 멈추지 않으려고)

- 모델: intfloat/multilingual-e5-small (MIT). Hugging Face 공식 저장소의 ONNX 8비트 양자화본 118MB + tokenizer.json 17MB.
  받은 파일은 아래 sha256과 다르면 버린다. data/models/ 는 저장소에 올리지 않는다(.gitignore).
- 벡터 저장소(약 1MB)는 저장소에 올린다: 키 = 임베딩한 글의 sha1 → 글이 바뀐 청크만 다시 만들면 되고, 배포 빌드가 몇 분씩 걸리지 않는다.
  DB를 다시 만든 뒤(build_db) 이 명령을 한 번 돌려 저장소를 갱신하고 커밋한다. 안 돌려도 서버가 빠진 청크를 켜진 뒤에 채운다(느림).
- 실패해도(다운로드 차단, onnxruntime 없음 등) 서비스는 키워드 검색(BM25)으로 그대로 돈다.
"""
import argparse
import datetime as dt
import hashlib
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from backend.core import embed  # noqa: E402

BASE = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/main/onnx/"
FILES = {   # 이름: (sha256, 바이트) — 2026-11-10에 받은 파일 기준
    "model_qint8_avx512_vnni.onnx": ("dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88", 118346824),
    "tokenizer.json": ("0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39", 17082730),
}


# 8비트 양자화 모델은 CPU 명령어 종류(VNNI 유무)에 따라 값이 조금 달라진다(실측: 로컬↔Render 코사인 0.9943).
# 문서 벡터(저장본)와 질문 벡터(서버가 그때그때 만듦)를 같은 CPU로 맞추고 싶으면 EMBED_REBUILD_BELOW=0.9995 로 빌드한다
# → 확인용 문장의 코사인이 그 값보다 낮으면 문서 벡터를 전부 다시 만든다. 기본은 0.97(사실상 다시 만들지 않음):
#   Render 무료 빌드에서 899청크를 다시 만드는 데 20분 넘게 걸려, 배포할 때마다 하기에는 무료 빌드 시간(월 한도)을 너무 쓴다.
REBUILD_BELOW = float(os.environ.get("EMBED_REBUILD_BELOW", str(embed.PROBE_MIN)))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ensure_model(download=True):
    """모델·토크나이저 파일을 확인하고 없으면 받는다. vocab.tsv도 만든다. → (성공 여부, 설명)"""
    d = embed.model_dir()
    os.makedirs(d, exist_ok=True)
    tsv = os.path.join(d, "vocab.tsv")
    for name, (sha, size) in FILES.items():
        path = os.path.join(d, name)
        if name == "tokenizer.json" and os.path.exists(tsv) and not os.path.exists(path):
            continue                                   # vocab.tsv가 이미 있으면 큰 JSON은 필요 없다
        if os.path.exists(path) and os.path.getsize(path) == size:
            continue
        if not download:
            return False, f"{name} 없음"
        tmp = path + ".part"
        t = time.time()
        try:
            req = urllib.request.Request(BASE + name, headers={"User-Agent": "expo-flow-ai-build"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as g:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    g.write(b)
        except Exception as e:  # noqa: BLE001
            if os.path.exists(tmp):
                os.remove(tmp)
            return False, f"{name} 다운로드 실패: {type(e).__name__} {str(e)[:100]}"
        got = _sha256(tmp)
        if got != sha:
            os.remove(tmp)
            return False, f"{name} sha256 불일치(받은 값 {got[:16]}…) — 파일을 쓰지 않음"
        os.replace(tmp, path)
        print(f"  받음: {name} ({size / 1e6:.0f}MB, {time.time() - t:.0f}초, sha256 확인)")
    if not os.path.exists(tsv):
        from backend.core.unigram import export_vocab
        n = export_vocab(os.path.join(d, "tokenizer.json"), tsv)
        print(f"  vocab.tsv 생성: 조각 {n:,}개")
    return True, "모델 파일 준비됨"


def chunks_to_embed():
    """서버와 같은 방법으로 색인을 만들어, 검색 대상 청크의 (키, 임베딩할 글) 목록을 돌려준다."""
    from backend.core.db import KnowledgeDB
    from backend.core.index import Index, passage_text
    idx = Index()
    idx.add_db_chunks(KnowledgeDB().chunks_for_index())
    idx.rebuild()
    out = {}
    for c in idx.chunks:
        if c.get("searchable", True):
            t = passage_text(c)
            out[embed.key(t)] = t
    return out


def main(check=False, download=True):
    want = chunks_to_embed()
    have = dict(embed.store())
    todo = [k for k in want if k not in have]
    stale = [k for k in have if k not in want]
    print(f"검색 대상 청크 {len(want):,}개 · 저장된 벡터 {len(have):,}개 · 새로 만들 것 {len(todo):,}개 · 낡은 것 {len(stale):,}개")
    if check:
        print("모델 파일:", "있음" if embed.files_present() else "없음", "·", embed.vectors_path())
        return not todo
    ok, msg = ensure_model(download)
    print(" ", msg)
    if not ok:
        return False
    os.environ.setdefault("EMBED_THREADS", str(os.cpu_count() or 1))
    if not embed.available():
        print("  임베딩을 쓸 수 없음(EMBEDDINGS=off 이거나 numpy·onnxruntime 미설치) → 키워드 검색만 사용")
        return False
    import numpy as np
    e = embed.Embedder()
    probes = e.encode(embed.PROBES)
    old = (embed._store["meta"] or {}).get("probes")
    if old and have:
        cos = float(min((probes * np.array(old, dtype=np.float32)).sum(1)))
        if cos < REBUILD_BELOW:        # 이 PC가 만드는 벡터가 저장된 것과 다르다 → 섞지 않고 전부 다시 만든다
            print(f"  저장된 벡터와 이 PC의 벡터가 다름(코사인 {cos:.4f}) → 전부 다시 만듦(질문 벡터와 문서 벡터를 같은 CPU로 맞춤)")
            have, todo = {}, list(want)
    t = time.time()
    for s in range(0, len(todo), 32):
        part = todo[s:s + 32]
        for k, v in zip(part, e.encode([want[k] for k in part])):
            have[k] = v
        print(f"\r  임베딩 {min(s + 32, len(todo)):,}/{len(todo):,} ({time.time() - t:.0f}초)", end="", flush=True)
    if todo:
        print()
    keep = {k: have[k] for k in want}
    if todo or stale or not old:
        embed.save_store(keep, {"model": embed.MODEL_NAME, "file": embed.MODEL_FILE, "file_sha256": FILES[embed.MODEL_FILE][0], "dim": embed.DIM,
                                "n": len(keep), "built_at": dt.datetime.now().isoformat(timespec="seconds"),
                                "probes": [[round(float(x), 5) for x in v] for v in probes]})
        print(f"  저장: {embed.vectors_path()} ({os.path.getsize(embed.vectors_path()) / 1e6:.2f}MB, 벡터 {len(keep):,}개)")
    else:
        print("  바뀐 것 없음")
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    try:
        ok = main(check=a.check, download=not a.no_download)
    except Exception as e:  # noqa: BLE001 — 배포 빌드를 멈추지 않는다(키워드 검색으로 계속)
        print(f"임베딩 준비 실패: {type(e).__name__}: {str(e)[:200]} → 키워드 검색만 사용")
        ok = False
    sys.exit(1 if (a.strict and not ok) else 0)
