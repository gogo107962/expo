import sys, os, json, tempfile
sys.path.insert(0, '/home/claude/expo/expo-flow-ai')
os.environ.setdefault('EMBEDDINGS', 'on')
from backend.core.service import Service
svc = Service(db_path=os.path.join(tempfile.mkdtemp(), 's.db'))
ev = os.environ.get('EV', 'sourcing2026')
for q in sys.argv[1:]:
    r = svc.ask(q, ev, record=False)
    print('='*100); print('Q:', q); print('status', r['status'], '| tier', r.get('tier'), '| mode', r.get('mode'), '| kind', r.get('direct_kind'))
    print('debug', json.dumps(r.get('debug'), ensure_ascii=False)[:900])
    print(r['answer'][:int(os.environ.get('N', '700'))])
    for c in (r.get('citations') or [])[:4]:
        print('  cite', c.get('n'), c.get('title'), '|', (c.get('section') or '')[:50])
