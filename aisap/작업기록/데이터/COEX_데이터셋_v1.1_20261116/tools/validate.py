import json, os, re, sys
OUT=sys.argv[1]; D=os.path.join(OUT,'documents')
REQ=["chunk_id","document_id","operator","category","document_type","facility","section","content","source_url","collected_at"]
res={}; ids=set(); bad=[]
for fn in sorted(os.listdir(D)):
    if not fn.endswith('.jsonl'): continue
    did=fn[:-6]; n=0
    for i,l in enumerate(open(os.path.join(D,fn),encoding='utf-8')):
        try: r=json.loads(l)
        except Exception as e: bad.append(f"{fn}:{i+1} invalid JSON"); continue
        n+=1
        miss=[k for k in REQ if k not in r or r[k] in (None,"")]
        if miss: bad.append(f"{fn}:{i+1} missing {miss}")
        if r['chunk_id'] in ids: bad.append(f"dup {r['chunk_id']}")
        ids.add(r['chunk_id'])
        if not r['content'].startswith('코엑스'): bad.append(f"{r['chunk_id']} content lacks context prefix")
    json.load(open(os.path.join(D,did+'.json'),encoding='utf-8'))
    # numeric coverage raw -> cleaned md
    raw=open(os.path.join(OUT,'raw',did+'.raw.md'),encoding='utf-8').read()
    raw_body=raw.split('---',2)[2]
    raw_body=re.sub(r'https?://\S+','',raw_body)
    md=open(os.path.join(D,did+'.md'),encoding='utf-8').read()
    nums=set(re.findall(r'\d[\d,\.]*\d|\d',raw_body))
    missing=sorted(x for x in nums if x not in md)
    # text-line coverage: Korean phrases of raw lines (len>=6) present in md
    lines=[re.sub(r'^[\-•\s|#*]+','',x).strip() for x in raw_body.splitlines()]
    lines=[x for x in lines if len(x)>=8 and not x.startswith(('[','!','(','=','⟨','---')) and '⟨링크' not in x and '|' not in x]
    lmiss=[x for x in lines if x not in md]
    res[did]={"chunks":n,"raw_numbers":len(nums),"numbers_missing_in_md":missing,"raw_text_lines":len(lines),"text_lines_missing_in_md":lmiss}
json.load(open(os.path.join(OUT,'master_manifest.json'),encoding='utf-8'))
all_n=sum(1 for l in open(os.path.join(OUT,'all_chunks.jsonl'),encoding='utf-8') if json.loads(l))
print(json.dumps({"errors":bad,"all_chunks":all_n,"unique_ids":len(ids),"docs":res},ensure_ascii=False,indent=1))
