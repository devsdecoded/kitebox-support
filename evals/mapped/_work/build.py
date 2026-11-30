import re, sys, glob, yaml
sys.path.insert(0,'evals/mapped/_work')
from cand import D, units, load
from evals.dataset import normalize
S,W=load(); BY={s['id']:s for s in S}
PRI=[('unanswerable','unanswerable'),('stale-trap','stale'),('community-trap','community'),('region-ambiguous','ambiguous'),('multi-hop','multi-hop'),('multi-question','multi-question'),('date','date'),('numeric','arithmetic'),('identifier','identifier'),('exception','exception'),('region','region'),('troubleshooting','troubleshooting')]
def cat(tags):
    for t,c in PRI:
        if t in tags: return c
    return 'direct'
def resolve(doc,snip):
    if doc not in D: raise SystemExit(f"unknown doc {doc}")
    if snip.startswith('"') and snip.endswith('"'):
        q=snip[1:-1]
        if normalize(q) not in normalize(D[doc].text): raise SystemExit(f"literal not found {doc}: {q}")
        return q
    us=[u for u in units(doc) if normalize(snip) in normalize(u)]
    if len(us)!=1:
        ex=[u for u in us if normalize(u)==normalize(snip)]
        if len(ex)==1: return ex[0]
        raise SystemExit(f"{len(us)} matches in {doc} for '{snip}': {[u[:60] for u in us]}")
    return us[0]
specs={}
for f in sorted(glob.glob('evals/mapped/_work/spec*.txt')):
    cur=None
    for line in open(f,encoding='utf8'):
        line=line.rstrip('\n')
        if not line.strip() or line.startswith('#'): continue
        if line.startswith('sit-'):
            cur=line.split()[0]; specs.setdefault(cur,{'ev':[],'ov':{}}); continue
        l=line.strip()
        m=re.match(r'(Q|A|CAT|NOTE|REGION):\s*(.*)',l)
        if m: specs[cur]['ov'][m.group(1)]=m.group(2); continue
        d,_,sn=l.partition(': ')
        specs[cur]['ev'].append((d.strip(),sn.strip()))
out=[];notes=[]
for s in S:
    sid=s['id']
    if sid not in specs and 'unanswerable' in s['tags']:
        specs[sid]={'ev':[],'ov':{}}
    if sid not in specs:
        continue
    sp=specs[sid]; ov=sp['ov']
    c=ov.get('CAT',cat(s['tags']))
    ev=[] 
    for d,sn in sp['ev']:
        fr=resolve(d,sn)
        if [d,fr] not in ev: ev.append([d,fr])
    e={'id':sid,'cat':c,'region':s.get('region'),'q':ov.get('Q',W[sid]),'a':ov.get('A',' '.join(s['answer'].split())),
       'facts':s['facts'],'ev':ev,'tags':s['tags']}
    if s.get('trap'): e['trap']=s['trap']
    if c=='unanswerable': e['a']='ABSTAIN'; e['facts']=[]; e['ev']=[]
    if 'Q' in ov or 'A' in ov or 'NOTE' in ov: notes.append(f"# {sid}: {ov.get('NOTE','changed '+','.join(k for k in ov if k in 'QA'))}")
    out.append(e)
hdr="# Step 3 evidence mapping: policies + traps situations (golden format). Changed ids:\n"+"\n".join(notes)+"\n\n"
with open('evals/mapped/policies_traps.yaml','w',encoding='utf8') as fh:
    fh.write(hdr); yaml.safe_dump(out,fh,allow_unicode=True,sort_keys=False,width=1000,default_flow_style=None)
print(len(out),'written; missing',[s['id'] for s in S if s['id'] not in specs][:5], sum(1 for s in S if s['id'] not in specs))
