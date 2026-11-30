import sys, re, yaml, collections
sys.path.insert(0,'evals/mapped/_work')
from evals.dataset import contains_evidence, Evidence, normalize
from kitebox.corpus import load_corpus
from cand import load
ALLOWED={'unanswerable','stale','community','ambiguous','multi-hop','multi-question','date','arithmetic','identifier','exception','region','troubleshooting','direct'}
docs={d.id:d for d in load_corpus()}
S,W=load()
rows=yaml.safe_load(open('evals/mapped/policies_traps.yaml',encoding='utf8'))
bad=[]
ids=[r['id'] for r in rows]
if len(ids)!=len(set(ids)): bad.append('duplicate ids')
if set(ids)!={s['id'] for s in S}: bad.append('id set mismatch')
by={s['id']:s for s in S}
for r in rows:
    s=by[r['id']]
    if r['cat'] not in ALLOWED: bad.append(f"{r['id']} cat {r['cat']}")
    if r['region']!=s.get('region'): bad.append(f"{r['id']} region")
    if r['tags']!=s['tags'] or r['facts']!=(s['facts'] if r['cat']!='unanswerable' else []): bad.append(f"{r['id']} tags/facts")
    if r['cat'] in('stale','community') and r.get('trap')!=s.get('trap'): bad.append(f"{r['id']} trap")
    if r['cat']=='unanswerable':
        if r['a']!='ABSTAIN' or r['ev'] or r['facts']: bad.append(f"{r['id']} unanswerable shape")
        pats=[re.compile(t,re.I) for t in s.get('absence_terms',[])]
        for d in docs.values():
            if d.status=='current' and any(p.search(d.text) for p in pats):
                bad.append(f"NOTE {r['id']} absence term hits {d.id}")
    elif not r['ev']: bad.append(f"{r['id']} no evidence")
    for d,q in r['ev']:
        doc=docs.get(d)
        if doc is None: bad.append(f"{r['id']} unknown doc {d}"); continue
        if doc.status!='current' or doc.source=='community': bad.append(f"{r['id']} non-current doc {d}")
        if not contains_evidence(doc.text,Evidence(doc=d,quote=q)): bad.append(f"{r['id']} fragment not found in {d}: {q[:50]}")
    if r['cat']!='unanswerable':
        need={d for d in s['docs']}
        if r['cat']=='multi-hop' and not need<= {d for d,_ in r['ev']}: bad.append(f"NOTE {r['id']} multi-hop missing docs {need-{d for d,_ in r['ev']}}")
for b in bad: print('PROBLEM' if not b.startswith('NOTE') else '', b)
print(len(rows),'entries;',sum(1 for b in bad if not b.startswith('NOTE')),'problems;',sum(1 for b in bad if b.startswith('NOTE')),'notes')
print(dict(sorted(collections.Counter(r['cat'] for r in rows).items())))
