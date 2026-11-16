import os
"""전체 회귀 측정: 두 행사 × (기존 평가·말 바꾼 질문·구어 홀드아웃). 결과를 json으로 저장하고, 이전 저장본과 문항별로 비교한다."""
import sys, os, json, re, tempfile
sys.path.insert(0, '/home/claude/expo/expo-flow-ai')
os.environ.setdefault('EMBEDDINGS', 'on')
from backend.core.service import Service
from backend.eval.answers import has_all, head_of
ROOT = '/home/claude/expo/expo-flow-ai'
FILES = [("기존", "data/eval/sourcing2026_questions.json"), ("기존", "data/eval/sourcing2026_holdout.json"), ("기존", "data/eval/questions.json"), ("기존", "data/eval/holdout.json"),
         ("말바꿈", "data/eval/paraphrase/paraphrase_20261110.json"), ("구어", "data/eval/paraphrase/holdout_20261111.json")]
svc = Service(db_path=os.path.join(tempfile.mkdtemp(), 's.db'))
out = {}
for label, fn in FILES:
    d = json.load(open(os.path.join(ROOT, fn), encoding='utf-8'))
    for s in d.get('sets') or [d]:
        ev = s['event_id']
        for it in s['items']:
            r = svc.ask(it['q'], ev, record=False)
            ok = r['status'] != '확인 필요'
            cites = [(c['doc_id'], c.get('page')) for c in r.get('citations', [])]
            gold = {tuple(g) for g in it.get('gold') or []}
            if it.get('expect') == 'abstain':
                tag = '뚫림' if ok else '보류OK'
            elif not ok:
                tag = '보류'
            elif it.get('must'):
                if r.get('tier') == 'relaxed':
                    tag = '관련○' if has_all(it['must'], r['answer']) else '관련✗'
                else:
                    tag = '정답' if has_all(it['must'], head_of(r['answer'])) else ('뒤쪽' if has_all(it['must'], r['answer']) else '오답')
            else:
                tag = ('근거○' if (gold & set(cites[:5])) else '근거✗') if gold else '답함'
            out[f"{ev}|{label}|{it['q']}"] = {'tag': tag, 'tier': r.get('tier'), 'kind': r.get('direct_kind'), 'a': r['answer'][:400]}
name = sys.argv[1]
S = os.environ.get('REG_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '_reg')      # 결과 저장 폴더(.gitignore). 다른 곳에 두려면 REG_DIR
os.makedirs(S, exist_ok=True)
json.dump(out, open(f'{S}/{name}.json', 'w'), ensure_ascii=False, indent=0)
from collections import Counter
c = Counter((k.split('|')[0], v['tag']) for k, v in out.items())
for ev in ('sourcing2026', 'foodweek2026'):
    print(ev, {t: n for (e, t), n in sorted(c.items()) if e == ev})
if len(sys.argv) > 2:
    base = json.load(open(f'{S}/{sys.argv[2]}.json'))
    for k, v in out.items():
        b = base.get(k)
        if b and b['tag'] != v['tag']:
            print(f"  {b['tag']} → {v['tag']} | {k}")
        elif b and b['a'] != v['a'] and '-v' in sys.argv:
            print(f"  (글 바뀜 {v['tag']}) | {k}")
