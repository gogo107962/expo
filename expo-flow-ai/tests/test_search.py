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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok  ", name)
