"""색인을 다시 만드는 동안(공지 쓰기·답 승인·문서 올리기) 들어온 검색이 오류를 내는지 본다.
쓰기 스레드 1개가 문서를 넣었다 빼기를 되풀이하고, 읽기 스레드 여러 개가 그동안 계속 검색한다. 오류가 하나라도 나면 종료 코드 1.
실행: python scripts/dev/race_index.py  (LLM·네트워크를 쓰지 않는다)"""
import os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
os.environ.setdefault("EMBEDDINGS", "off")
from backend.core.service import Service

svc = Service(db_path=os.path.join(tempfile.mkdtemp(), "s.db"))
ix = svc.index
doc = {"doc_id": "race-test-doc", "title": "경합 시험 문서", "event": "소싱인마켓 2026", "event_id": "sourcing2026", "year": 2026,
       "doc_type": "공지", "pages": [{"page": i + 1, "text": "전기 신청 마감과 출입증 수령 안내 " * 40} for i in range(30)]}
stop, errors, done = threading.Event(), [], [0]

def reader():
    qs = ["전기는 얼마예요?", "출입증은 언제 받아요?", "철거는 몇 시부터?", "랜선 하나 깔면 얼마예요?"]
    i = 0
    while not stop.is_set():
        try:
            ix.search(qs[i % len(qs)], event_id="sourcing2026")
            ix.stats(); ix.vocabulary("sourcing2026")
            done[0] += 1
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e)[:120])
        i += 1

ths = [threading.Thread(target=reader, daemon=True) for _ in range(4)]
[t.start() for t in ths]
t0 = time.time(); rounds = int(os.environ.get("ROUNDS", "8"))
for _ in range(rounds):
    ix.add_document(dict(doc, pages=[dict(p) for p in doc["pages"]]))
    ix.remove_document("race-test-doc")
stop.set(); [t.join(5) for t in ths]
print(f"색인 다시 만들기 {rounds * 2}번, 그동안 검색 {done[0]}번, 오류 {len(errors)}건 ({time.time() - t0:.1f}초)")
for e in sorted(set(errors))[:5]:
    print("  ", e)
sys.exit(1 if errors else 0)
