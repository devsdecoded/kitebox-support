import re, yaml, sys, json
from kitebox.corpus import load_corpus
D={d.id:d for d in load_corpus()}
STOP=set("a an the of to in on for and or is are be it its this that with as at by from if you your can will not no yes do does can cannot they their them he she his her we our i my me so but than then there when what which who how any all also only into out up per".split())
def toks(s):
    s=re.sub(r"[*_`#>|]"," ",s.lower())
    return [re.sub(r"(ing|ed|es|s)$","",w) for w in re.findall(r"[a-z0-9$€%.]+[a-z0-9%]|[a-z0-9]",s) if w not in STOP]
def units(doc):
    out=[]
    for line in D[doc].text.split("\n"):
        l=line.strip()
        if not l or l.startswith("---") : continue
        l=re.sub(r"^(#+|[-*]|\d+\.)\s+","",l)
        plain=re.sub(r"[*`]","",l)
        if plain.startswith("|") : 
            cells=[c.strip() for c in plain.strip("|").split("|")]
            if set("".join(cells))<=set("-: "): continue
            out.append(" | ".join(cells)); continue
        parts=re.split(r"(?<=[.!?])\s+(?=[A-Z$€0-9\"(])",plain)
        out.extend(p for p in parts if len(p.split())>=1)
    return out
def best(doc_ids,text,n=2):
    tt=set(toks(text)); res=[]
    for d in doc_ids:
        for u in units(d):
            ut=set(toks(u))
            if not ut: continue
            sc=len(tt&ut)/ (len(ut)**0.5)
            res.append((sc,d,u))
    res.sort(key=lambda x:-x[0]); return res[:n]
def load():
    p=yaml.safe_load(open('evals/situations/policies.yaml',encoding='utf8'))
    t=yaml.safe_load(open('evals/situations/traps.yaml',encoding='utf8'))['situations']
    w={x['id']:x['q'] for x in yaml.safe_load(open('evals/customer_wording.yaml',encoding='utf8'))['situations']}
    return p+t,w
if __name__=="__main__":
    S,W=load(); a,b=int(sys.argv[1]),int(sys.argv[2])
    for s in S[a:b]:
        print(f"=== {s['id']} {','.join(s['tags'])} {s.get('region')} docs={s['docs']}")
        print("Q:",W[s['id']]); print("A:",s['answer'].strip())
        if s.get('trap'): print("TRAP:",s['trap'])
        seen=set()
        for i,f in enumerate(s['facts']):
            print(f" F{i}: {f}")
            k=0
            for sc,d,u in best(s['docs'],f,6):
                if len(u.split())<5 or u in seen: continue
                seen.add(u); k+=1
                print(f"    [{sc:.1f}] {d}: {u[:200]}")
                if k==2: break
