"""검색·보류 관련 회귀 테스트 (DB 필요 없는 것 위주). 실행: python tests/test_search.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core.text import tokenize, word_tokens  # noqa: E402


def test_stopwords_and_endings():
    assert tokenize("출입증은 언제 어디서 받나요?") == ["출입증", "출입", "입증"]
    t = tokenize("독립부스는 전기를 최소 얼마나 신청해야 하나요?")
    assert "신청" in t and "해야" not in t and "얼마나" not in t and "하나요" not in t
    assert "시" not in tokenize("철거는 몇 시부터 할 수 있나요?")  # 한 글자 토큰 제거
    assert "홀" in tokenize("C홀 화물출입구")  # 뜻 있는 한 글자는 유지


def test_synonym_expansion_kept_for_stopwords():
    t = tokenize("조립부스 높이는 얼마인가요?", expand=True)
    assert "금액" in t or "원" in t  # '얼마' 자체는 빠져도 동의어 확장은 유지


def test_word_tokens_no_bigrams():
    assert word_tokens("소비자 트렌드") == ["소비자", "트렌드"]
    assert "비자" not in word_tokens("소비자")


def test_conflicts_for_question():
    try:
        from backend.core.db import KnowledgeDB
        db = KnowledgeDB()
    except FileNotFoundError:
        print("skip test_conflicts_for_question (expo.db 없음)"); return
    ids = {c["conflict_id"] for c in db.conflicts_for_question("sourcing2026", "독립부스는 부대시설 사용 신청서가 필수인가요?")}
    assert "sourcing2026:facility_level" in ids
    ids = {c["conflict_id"] for c in db.conflicts_for_question("sourcing2026", "철거는 몇 시부터 할 수 있나요?")}
    assert "sourcing2026:teardown_time" in ids
    ids = {c["conflict_id"] for c in db.conflicts_for_question("sourcing2026", "출입증은 언제 어디서 받나요?")}
    assert not ids


# ---------- 임베딩·하이브리드 검색 (2026-11-11) ----------
def test_unigram_tokenizer_small_vocab():
    """순수 파이썬 Unigram 토크나이저: 점수 합이 가장 큰 나누기, 없는 글자는 <unk> 하나로, <s>…</s> 틀."""
    import tempfile
    from backend.core.unigram import UnigramTokenizer
    rows = [("<s>", 0), ("<pad>", 0), ("</s>", 0), ("<unk>", 0), ("▁", -3.0), ("▁전시", -2.0), ("▁전", -4.0), ("시", -4.0), ("장", -3.0), ("▁부스", -2.5), ("는", -1.5), ("▁a", -2.0), ("b", -2.2)]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "vocab.tsv")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for piece, score in rows:
                f.write(f"{piece}\t{score!r}\n")
        t = UnigramTokenizer(path)
    assert t.encode("전시장") == [0, 5, 8, 2]                 # '▁전시'+'장'(-5.0) 이 '▁전'+'시'+'장'(-11.0)보다 낫다
    assert t.encode("부스는  ab") == [0, 9, 10, 11, 12, 2]     # 공백 여러 개는 하나로
    assert t.encode("전시장 ※※") == [0, 5, 8, 4, 3, 2]        # 어휘에 없는 글자 둘 → <unk> 하나
    assert t.encode("<s> 전시장")[:2] == [0, 4]                # 본문의 '<s>' 글자열은 특수 토큰으로 읽지 않는다
    assert len(t.encode("전시장 " * 400, 32)) == 32 and t.encode("전시장 " * 400, 32)[-1] == 2


def _fake_embeddings(vectors, query_vecs):
    """모델 없이 하이브리드 경로를 시험: 청크 벡터와 질문 벡터를 손으로 정해 넣는다. 되돌리는 함수를 돌려준다."""
    import numpy as np
    from backend.core import embed
    saved = (embed.store, embed.query_vector, embed.available)
    def full(v):                                # 3차원으로 적은 벡터를 모델 차원(384)으로 늘리고 길이 1로
        a = np.zeros(embed.DIM, dtype=np.float32)
        a[:len(v)] = v
        return a / np.linalg.norm(a)
    table = {k: full(v) for k, v in vectors.items()}
    embed.store = lambda: table
    embed.query_vector = lambda text: (full(query_vecs[text]) if text in query_vecs else None)
    embed.available = lambda: True

    def restore():
        embed.store, embed.query_vector, embed.available = saved
    return restore


def _toy_index():
    from backend.core.index import Index
    idx = Index()
    docs = [("d-badge", "출입증 안내", "출입증은 행사 전날 발급대에서 받습니다. 출입증 신청은 온라인으로 합니다."),
            ("d-power", "전기 안내", "전기 신청은 부대시설 신청서로 합니다. 전기 요금은 킬로와트 단위로 계산합니다."),
            ("d-night", "작업 시간 안내", "야간작업은 사무국에 사전 승인을 받아야 합니다."),
            ("d-other", "주차 안내", "화물차량은 지정 구역에 주차합니다.")]
    for doc_id, title, text in docs:
        idx.add_document({"doc_id": doc_id, "title": title, "event_id": "ev", "pages": [{"page": 1, "text": text}]}, rebuild=False)
    idx.rebuild()
    return idx


def test_hybrid_search_fusion_and_fallback():
    try:
        import numpy  # noqa: F401
    except ImportError:
        print("skip test_hybrid_search_fusion_and_fallback (numpy 없음)"); return
    from backend.core import embed
    from backend.core.index import passage_text
    idx = _toy_index()
    key = {c["doc_id"]: embed.key(passage_text(c)) for c in idx.chunks}
    vec = {key["d-badge"]: [1, 0, 0], key["d-power"]: [0, 1, 0], key["d-night"]: [0, 0, 1], key["d-other"]: [0.6, 0.6, 0.5]}
    q_para = "밤늦게까지 일하고 싶으면 어떻게 해요?"          # 문서 낱말과 겹치지 않는 질문: 뜻은 d-night
    q_lex = "출입증은 어디서 받나요?"
    restore = _fake_embeddings(vec, {q_para: [0, 0.1, 0.99], q_lex: [0, 0, 1]})   # q_lex는 의미 순위가 일부러 틀리게(d-night)
    try:
        assert not [h for h in idx.search(q_para, event_id="ev", hybrid=False) if h["doc_id"] == "d-night"]     # 키워드로는 못 찾는다
        hy = idx.search(q_para, event_id="ev", hybrid=True)
        assert hy[0]["doc_id"] == "d-night" and hy[0]["retrieval"] == "hybrid" and hy[0]["score"] == 0 and hy[0]["sem"] > 0.9
        hy = idx.search(q_lex, event_id="ev", k=1, hybrid=True)
        assert [h["doc_id"] for h in hy] == ["d-badge"]            # 의미 순위가 틀려도 키워드 1위는 결과에 남는다(BM25_KEEP)
        plain = idx.search("모르는 질문 문장", event_id="ev", hybrid=True)     # 질문 벡터를 못 만들면 키워드 검색으로
        assert all(h["retrieval"] == "bm25" and "sem" not in h for h in plain)
        assert idx.search(q_lex, event_id="ev")[0]["retrieval"] == "bm25"     # 기본값: EMBEDDINGS=on 이 아니면 자동으로 켜지지 않는다
    finally:
        restore()


def test_hybrid_does_not_change_abstain_decision():
    """임베딩 유사도만으로는 보류가 풀리지 않는다(사전에 없는 말로 바꿔 물은 질문·무관한 질문은 임베딩이 켜져도 보류).
    보류한 질문에는 뜻이 가까운 문서를 '참고로 볼 만한 문서'로만 붙인다. (사전으로 이어지는 구어 질문은 test_relaxed_tier_related_content)"""
    try:
        import numpy  # noqa: F401
    except ImportError:
        print("skip test_hybrid_does_not_change_abstain_decision (numpy 없음)"); return
    from backend.core import embed, qa
    from backend.core.index import passage_text
    idx = _toy_index()
    key = {c["doc_id"]: embed.key(passage_text(c)) for c in idx.chunks}
    vec = {key["d-badge"]: [1, 0, 0], key["d-power"]: [0, 1, 0], key["d-night"]: [0, 0, 1], key["d-other"]: [0.6, 0.6, 0.5]}
    q_para, q_off, q_lex = "밤늦게까지 일하고 싶으면 어떻게 해요?", "오늘 날씨 어때요?", "출입증은 어디서 받나요?"
    restore = _fake_embeddings(vec, {q_para: [0, 0.1, 0.99], q_off: [0.5, 0.5, 0.5], q_lex: [1, 0, 0]})
    try:
        for q in (q_para, q_off, q_lex):
            a, b = qa.answer(idx, q, "ev", hybrid=False), qa.answer(idx, q, "ev", hybrid=True)
            assert a["status"] == b["status"], q
        r = qa.answer(idx, q_para, "ev", hybrid=True)
        assert r["status"] == "확인 필요" and [c["doc_id"] for c in r["near"]] == ["d-night"]     # 보류하되, 뜻이 가까운 문서는 알려준다
        assert qa.answer(idx, q_para, "ev", hybrid=False)["near"] == []                          # 임베딩이 없으면 붙이지 않는다
        assert qa.answer(idx, q_off, "ev", hybrid=True)["status"] == "확인 필요"
    finally:
        restore()


def test_real_model_tokens_and_similarity():
    """모델 파일이 있을 때만: 토큰 id가 기준 구현(HuggingFace tokenizers, 2026-11-10 대조)과 같고, 뜻이 가까운 글이 더 높게 나온다."""
    from backend.core import embed
    if not embed.available():
        print("skip test_real_model_tokens_and_similarity (모델 파일 또는 onnxruntime 없음)"); return
    e = embed.Embedder()
    assert e.tok.encode("query: 아무 업체나 급배수 공사를 해도 되나요?") == [0, 41, 1294, 12, 64385, 97771, 3497, 67448, 15170, 2280, 9045, 61775, 124412, 24141, 88901, 32, 2]
    q = e.encode(["전시장에서 물 쓰는 공사는 누가 하나요?"], kind="query")[0]
    p = e.encode(["급배수 공사는 지정 협력업체가 시공한다.", "주차 요금은 시간당 계산한다."])
    assert abs(float((q * q).sum()) - 1.0) < 1e-4 and float(p[0] @ q) > float(p[1] @ q)
    long = e.encode(["부스 시공 안내 " * 400])          # 512토큰을 넘는 글도 창을 나눠 한 벡터로
    assert long.shape == (1, embed.DIM) and abs(float((long[0] ** 2).sum()) - 1.0) < 1e-4


def test_embed_load_guards():
    """모델을 올리기 전 안전장치: 메모리 여유가 모자라거나 지난번에 올리다 죽은 표시가 있으면 올리지 않고 키워드 검색으로 남는다."""
    import tempfile
    from backend.core import embed
    saved = (embed.available, embed._free_mb, embed.Embedder, os.environ.get("EMBED_MODEL_DIR"))

    def boom():
        raise AssertionError("모델을 올리면 안 되는 상황")
    try:
        with tempfile.TemporaryDirectory() as d:
            os.environ["EMBED_MODEL_DIR"] = d
            embed.available, embed.Embedder = (lambda: True), boom
            embed.reset(); embed._free_mb = lambda: 120
            assert embed.get() is None and "메모리 여유 120MB" in embed.status()["error"]
            embed.reset(); embed._free_mb = lambda: None
            open(embed._marker(), "w").close()
            assert embed.get() is None and "멈춘 기록" in embed.status()["error"]
    finally:
        embed.available, embed._free_mb, embed.Embedder = saved[:3]
        if saved[3] is None:
            os.environ.pop("EMBED_MODEL_DIR", None)
        else:
            os.environ["EMBED_MODEL_DIR"] = saved[3]
        embed.reset()


# ---------- 구어 사전·질문 정규화·느슨한 판정 (2026-11-11) ----------
def test_glossary_predicates_and_groups():
    from backend.core import glossary as g
    for w in "맡겨도 깔아 깎아 피워도 올리는 끌어오는 바뀌었는데 쓰러졌을 들여온 챙겨 돌려받나요 지으려는데 뜯는 무거운 몰라요 꽂아서 틀어도".split():
        assert g.is_predicate(w), w
    for w in "날씨 주식 드론 비자 도시락 점심 알바생 강아지 택시 유니폼 월급 주가 명찰 랜선 가스통 초대권 거래처 외주 대표님".split():
        assert not g.is_predicate(w), w
    assert g.groups("목에 거는 명찰은 언제 받아요?") == [["출입증"]]
    assert ["철거", "철수"] in g.groups("마지막 날 부스 뜯는 건 몇 시부터 가능해요?")      # '철수'도 문서 낱말(철수 택배·철수일)이라 같은 묶음에 넣었다(2026-11-12 문서 대조)
    assert ["정전"] in g.groups("갑자기 전시장 불이 다 꺼지면 어떻게 해요?")
    assert g.groups("출입증은 언제 어디서 받나요?") == []            # 문서 낱말 그대로인 질문은 건드리지 않는다
    from backend.core.text import SYNONYMS
    assert "가스통" not in SYNONYMS and "랜선" not in SYNONYMS         # 사전은 예전 동의어 표에 섞지 않는다(엄격한 판정은 예전 그대로)


def test_glossary_terms_exist_in_documents():
    """사전의 문서 용어(terms)는 실제 문서에 나오는 낱말이어야 한다 — 없는 낱말로 이어 주면 검색이 헛돈다."""
    try:
        from backend.core.db import KnowledgeDB
        from backend.core.index import Index
        db = KnowledgeDB()
    except FileNotFoundError:
        print("skip test_glossary_terms_exist_in_documents (expo.db 없음)"); return
    from backend.core import glossary as g
    idx = Index(); idx.add_db_chunks(db.chunks_for_index()); idx.rebuild()
    bad = [(t, e["terms"]) for e in g.ENTRIES for t in e["terms"] if not idx._df.get((tokenize(t) or [t])[0], 0)]
    assert not bad, bad


def test_relaxed_tier_related_content():
    """구어체 질문: 엄격 판정에서는 보류, 임베딩이 켜져 있으면 사전으로 이어 '관련 문서 내용'으로 보여준다(직접 답이라고 하지 않는다).
    임베딩이 꺼져 있거나, 임베딩이 그 청크를 멀다고 하면 보류 그대로."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        print("skip test_relaxed_tier_related_content (numpy 없음)"); return
    from backend.core import embed, qa
    from backend.core.index import passage_text
    idx = _toy_index()
    key = {c["doc_id"]: embed.key(passage_text(c)) for c in idx.chunks}
    vec = {key["d-badge"]: [1, 0, 0], key["d-power"]: [0, 1, 0], key["d-night"]: [0, 0, 1], key["d-other"]: [0.6, 0.6, 0.5]}
    q = "이름표는 어디서 받아요?"                    # '이름표'는 문서에 없다 → 사전: 출입증
    off = "드론은 어디서 받아요?"                    # 사전에도 문서에도 없는 명사
    restore = _fake_embeddings(vec, {q: [1, 0, 0], off: [1, 0, 0]})
    saved_min, qa.MIN_SCORE = qa.MIN_SCORE, 3.0     # 문서 4개짜리 색인이라 검색 점수가 작다
    try:
        assert qa.answer(idx, q, "ev", hybrid=False)["status"] == "확인 필요"        # 임베딩 없이는 예전 그대로 보류
        r = qa.answer(idx, q, "ev", hybrid=True)
        assert r["status"] == "근거 있음" and r["tier"] == "relaxed" and r["direct"] is None
        assert r["citations"][0]["doc_id"] == "d-badge" and "확정 답은 아니에요" in r["answer"] and "‘출입증’" in r["answer"]
        r = qa.answer(idx, off, "ev", hybrid=True)
        assert r["status"] == "확인 필요" and ("드론", None) in r["debug"]["missing"]
        strict = qa.answer(idx, "출입증은 어디서 받나요?", "ev", hybrid=True)
        assert strict["tier"] == "strict" and strict["direct"]                        # 문서 낱말 그대로인 질문은 예전처럼 직접 답
        # 임베딩이 그 청크를 가리키지 않으면(의미 순위가 멀면) 보류
        saved_rank, qa.SEM_CONFIRM_FRAC = qa.SEM_CONFIRM_FRAC, 0.0
        try:
            r = qa.answer(idx, q, "ev", hybrid=True)
            assert r["status"] == "확인 필요" and "임베딩" in (r["debug"].get("held_because") or "")
        finally:
            qa.SEM_CONFIRM_FRAC = saved_rank
    finally:
        qa.MIN_SCORE = saved_min
        restore()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok  ", name)
