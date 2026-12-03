"""v86: learned variable binding plus verified native arithmetic composition.

Structured memory tasks only. Values are copied from neural-selected records,
not memorized as tokens. Exact lookup and arithmetic independently verify the
result; failed verification abstains rather than substitutes a correct answer.
"""
import argparse, collections, hashlib, json, random, re, string
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from neural76 import Brain, table, Compose
from context80 import datasets as context80_datasets

MAX_RECORDS=24
MAX_KEY=12
MAX_VALUE=10**12
KEY=re.compile(r"[a-z]{1,12}",re.ASCII)

def valid_key(k):
    return isinstance(k,str) and KEY.fullmatch(k) is not None

def validate(records,queries):
    if not 1<=len(records)<=MAX_RECORDS or not 1<=len(queries)<=16:
        raise ValueError("record or query count outside bounds")
    if any(not valid_key(k) or type(v)!=int or abs(v)>MAX_VALUE for k,v in records):
        raise ValueError("invalid record")
    if any(not valid_key(q) for q in queries):
        raise ValueError("invalid query")

def reference(records,q):
    return next((i for i in range(len(records)-1,-1,-1) if records[i][0]==q),MAX_RECORDS)

def encode_batch(examples):
    # Character-wise comparison is shared across names; no vocabulary of known
    # keys or numeric values is learned. Recency is independent of value.
    keys=torch.zeros(len(examples),MAX_RECORDS,MAX_KEY,dtype=torch.long)
    query=torch.zeros(len(examples),MAX_KEY,dtype=torch.long)
    mask=torch.zeros(len(examples),MAX_RECORDS,dtype=torch.bool)
    labels=[]
    for i,(records,q) in enumerate(examples):
        validate(records,[q])
        for j,(k,_) in enumerate(records):
            keys[i,j,:len(k)]=torch.tensor([ord(c)-96 for c in k])
            mask[i,j]=True
        query[i,:len(q)]=torch.tensor([ord(c)-96 for c in q])
        labels.append(reference(records,q))
    return keys,query,mask,torch.tensor(labels)

class Pointer(nn.Module):
    """Neural record scoring; learned match, mismatch and recency weights."""
    def __init__(self):
        super().__init__()
        self.match=nn.Parameter(torch.tensor(0.))
        self.mismatch=nn.Parameter(torch.tensor(0.))
        self.recency=nn.Parameter(torch.tensor(0.))
        self.absent=nn.Parameter(torch.tensor(0.))
    def forward(self,keys,query,mask):
        q=query[:,None,:]
        live=(keys!=0)|(q!=0)
        equal=((keys==q)&live).sum(-1).float()
        different=((keys!=q)&live).sum(-1).float()
        # Normalize by length so unseen names do not alter score scale.
        length=live.sum(-1).clamp_min(1)
        pos=torch.arange(MAX_RECORDS,device=keys.device).float()/MAX_RECORDS
        scores=self.match*(equal/length)+self.mismatch*different+self.recency*pos
        scores=scores.masked_fill(~mask,-torch.inf)
        return torch.cat([scores,self.absent.expand(keys.shape[0],1)],dim=1)

def name(rng,lo,hi):
    return "".join(rng.choices(string.ascii_lowercase,k=rng.randint(lo,hi)))

def sample(rng,mode="train"):
    transfer=mode in ("transfer","long","branch")
    lo,hi=(9,12) if transfer else (4,8)
    n=rng.randint(12,MAX_RECORDS) if mode in ("long","branch") else rng.randint(3,8)
    distinct=set()
    while len(distinct)<min(5,n):
        distinct.add(name(rng,lo,hi))
    names=sorted(distinct)
    # Near-collisions force the model to distinguish one-character changes.
    base=names[0]
    sibling=base[:-1]+("z" if base[-1]!="z" else "y")
    if sibling not in names:names.append(sibling)
    values=(-999999,999999) if transfer else (-99,99)
    records=[(rng.choice(names),rng.randint(*values)) for _ in range(n)]
    q=rng.choice(records)[0]
    if rng.random()<.22:
        q=name(rng,lo,hi)
        while any(q==k for k,_ in records):q=name(rng,lo,hi)
    return records,q

def train_pointer(steps,seed):
    torch.manual_seed(seed);rng=random.Random(seed)
    m=Pointer()
    opt=torch.optim.AdamW(m.parameters(),lr=.08,weight_decay=0.)
    # Development sampled independently; final suites have other seeds and
    # additional lengths/counts/number ranges.
    dev_rng=random.Random(seed+10000)
    dev=encode_batch([sample(dev_rng) for _ in range(512)])
    best=None;bestkey=None;selected=0
    for step in range(1,steps+1):
        k,q,mask,y=encode_batch([sample(rng) for _ in range(96)])
        opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(k,q,mask),y)
        if not torch.isfinite(loss):raise ValueError("nonfinite pointer loss")
        loss.backward();opt.step()
        if step%100==0 or step==steps:
            with torch.no_grad():
                k,q,mask,y=dev;z=m(k,q,mask)
                correct=int((z.argmax(-1)==y).sum())
                key=(correct,-float(F.cross_entropy(z,y)))
            if bestkey is None or key>bestkey:
                bestkey=key;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
            print("STEP",step,"dev",correct,"/",len(y),flush=True)
    m.load_state_dict(best)
    return m,selected

@torch.inference_mode()
def predict(m,records,queries):
    validate(records,queries)
    k,q,mask,_=encode_batch([(records,x) for x in queries])
    return m(k,q,mask).argmax(-1).tolist()

def read(m,records,queries):
    indices=predict(m,records,queries)
    if indices!=[reference(records,q) for q in queries]:
        raise ValueError("neural binding failed verification")
    return [None if i==MAX_RECORDS else records[i][1] for i in indices]

def operation(c,v,op,n):
    if type(v)!=int or type(n)!=int or op not in (0,1,2):
        raise ValueError("invalid arithmetic operands")
    expected=v+n if op==0 else v-n if op==1 else v*n
    if abs(expected)>10**100:raise ValueError("intermediate bound")
    got=c.add(v,n) if op==0 else c.add(v,-n) if op==1 else c.mul(v,n)
    if got!=expected:raise ValueError("neural arithmetic mismatch")
    return got

def solve(m,t,records,first,steps):
    """Each step refers to remembered operands; branch chooses by live value."""
    if len(steps)>12:raise ValueError("too many steps")
    queries=[first]
    for s in steps:
        if len(s)==2 and s[0] in (0,1,2):queries.append(s[1])
        elif len(s)==4 and s[0]=="if":queries.extend(s[1:])
        else:raise ValueError("unsupported step")
    # Resolve each key separately; this also permits a bounded multi-step trace.
    validate(records,[first])
    if any(not valid_key(q) for q in queries):raise ValueError("invalid key")
    vals={}
    unique=list(dict.fromkeys(queries))
    for start in range(0,len(unique),16):
        chunk=unique[start:start+16]
        vals.update(zip(chunk,read(m,records,chunk)))
    if any(v is None for v in vals.values()):raise ValueError("unknown operand")
    c=Compose(t);v=vals[first];trace=[]
    for s in steps:
        if s[0]=="if":
            _,threshold,addend,subtrahend=s
            op,n=(0,vals[addend]) if v>vals[threshold] else (1,vals[subtrahend])
        else:op,n=s[0],vals[s[1]]
        v=operation(c,v,op,n);trace.append(v)
    return trace,c.calls

def parse_context(p):
    """Exact existing v80 grammar, never executes free-form text."""
    if not isinstance(p,str) or len(p)>4096 or not p.isascii():raise ValueError("invalid context")
    lines=p.splitlines()
    if len(lines)<4 or lines[-1]!="Seth:":raise ValueError("invalid dialogue prefix")
    records=[]
    facts=lines[:-2]
    if len(facts)%2:raise ValueError("unpaired facts")
    for i in range(0,len(facts),2):
        x=re.fullmatch(r"User: Remember ([a-z]{1,12}) = (-?[0-9]{1,12})\.",facts[i])
        y=re.fullmatch(r"User: Change ([a-z]{1,12}) to (-?[0-9]{1,12})\.",facts[i])
        if x and facts[i+1]=="Seth: Noted.":records.append((x[1],int(x[2])))
        elif y and facts[i+1]=="Seth: Updated.":
            if not any(k==y[1] for k,_ in records):raise ValueError("update without known key")
            records.append((y[1],int(y[2])))
        else:raise ValueError("unsupported context statement")
    x=re.fullmatch(r"User: What is ([a-z]{1,12})(?: now)?\?",lines[-2])
    y=re.fullmatch(r"User: What is ([a-z]{1,12}) plus ([a-z]{1,12})\?",lines[-2])
    if x:return records,x[1],[]
    if y:return records,y[1],[(0,y[2])]
    raise ValueError("unsupported query")

def context_answer(m,t,p):
    records,q,steps=parse_context(p)
    if steps:
        trace,_=solve(m,t,records,q,steps);v=trace[-1]
    else:v=read(m,records,[q])[0]
    if v is None:raise ValueError("unknown key")
    return str(v)+"."

def evaluate(m,t,seed=8603,n=128):
    rng=random.Random(seed);groups={}
    for mode in ("normal","transfer","long","branch"):
        correct=wrong=abstained=0;calls=0
        for _ in range(n):
            records,q=sample(rng,mode)
            if mode in ("normal","transfer"):
                i=reference(records,q)
                expected=None if i==MAX_RECORDS else records[i][1]
                try:got=read(m,records,[q])[0]
                except ValueError:abstained+=1;continue
            else:
                pool=sorted({k for k,_ in records})
                q=rng.choice(pool);v=records[reference(records,q)][1]
                steps=[];expected=[]
                for j in range(rng.randint(6,12)):
                    if mode=="branch" and j%2==0:
                        a,b,d=(rng.choice(pool) for _ in range(3))
                        steps.append(("if",a,b,d))
                        v=v+records[reference(records,b)][1] if v>records[reference(records,a)][1] else v-records[reference(records,d)][1]
                    else:
                        a=rng.choice(pool);op=rng.randrange(3);steps.append((op,a))
                        x=records[reference(records,a)][1];v=v+x if op==0 else v-x if op==1 else v*x
                    expected.append(v)
                try:got,c=solve(m,t,records,q,steps);calls+=c
                except ValueError:abstained+=1;continue
            correct+=int(got==expected);wrong+=int(got!=expected)
        groups[mode]=dict(correct=correct,wrong=wrong,abstained=abstained,total=n,neural_arithmetic_calls=calls)
    return groups

def old_context(m,t):
    _,test,transfer=context80_datasets()
    scores={}
    for tag,rows in (("v80_test",test),("v80_transfer",transfer)):
        groups=collections.defaultdict(lambda:dict(correct=0,wrong=0,abstained=0,total=0))
        for kind,p,a in rows:
            g=groups[kind];g["total"]+=1
            try:got=context_answer(m,t,p)
            except ValueError:g["abstained"]+=1;continue
            g["correct"]+=int(got==a.strip());g["wrong"]+=int(got!=a.strip())
        scores[tag]=dict(groups)
    return scores

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--digits",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=1200)
    a=p.parse_args()
    if not 100<=a.steps<=5000 or a.out.exists():p.error("invalid training budget")
    torch.set_num_threads(2)
    d=Brain();d.load_state_dict(torch.load(a.digits,map_location="cpu",weights_only=True),strict=True)
    d.eval();t,correct,total=table(d)
    if correct!=total or total!=1400:raise ValueError("digit specialist failed verification")
    m,selected=train_pointer(a.steps,86)
    a.out.mkdir(parents=True)
    torch.save(m.state_dict(),a.out/"pointer.pt")
    restored=Pointer();restored.load_state_dict(torch.load(a.out/"pointer.pt",weights_only=True),strict=True)
    restored.eval()
    results=evaluate(restored,t);old=old_context(restored,t)
    all_groups=list(results.values())+[g for suite in old.values() for g in suite.values()]
    gate=all(g["correct"]==g["total"] and g["wrong"]==0 for g in all_groups)
    report=dict(selected_step=selected,steps=a.steps,parameters=sum(p.numel() for p in m.parameters()),
                results=results,old_context=old,research_gate=gate,digit_sha256=hashlib.sha256(a.digits.read_bytes()).hexdigest(),
                scope="Structured neural variable binding and verified neural digit composition, not free-form dialogue or unbounded memory.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(report),flush=True)
    if not gate:raise SystemExit("research gate failed; active brain unchanged")

if __name__=="__main__":main()
