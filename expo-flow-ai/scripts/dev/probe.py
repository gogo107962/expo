import sys, os, json, tempfile
sys.path.insert(0, '/home/claude/expo/expo-flow-ai'); os.environ.setdefault('EMBEDDINGS', 'on')
from backend.core.service import Service
svc = Service(db_path=os.path.join(tempfile.mkdtemp(), 's.db'))
qs = [l.strip() for l in open(sys.argv[1], encoding='utf-8') if l.strip()]
out = {}
for q in qs:
    r = svc.ask(q, 'sourcing2026', record=False)
    tag = '보류' if r['status'] == '확인 필요' else ('관련' if r.get('tier') == 'relaxed' else ('안내' if r['status'] == '안내' else '직접'))
    out[q] = r['answer']
    print(f"\n### [{tag}/{r.get('direct_kind')}] {q}\n" + r['answer'][:int(os.environ.get('N', '420'))])
json.dump(out, open(sys.argv[1] + '.out.json', 'w'), ensure_ascii=False, indent=0)
