"""v90 grounded language: learn to read new facts and generate answers.
A native encoder-decoder learns a distribution over vocabulary tokens and
source-token copies. No answer lookup, external weights, or execution at inference.
"""
import argparse,collections,hashlib,json,random,re,string,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from language87 import Tokenizer,Brain,pad,PAD,BOS,EOS,BASE,LIMIT

FIELDS=("color","code","location")
KINDS=("single","distractor","update","missing")
NAMES={
 "train":("dara","fenn","gavi","haro","juno","kavi","lira","mori","nela","pavo","runa","tavi"),
 "dev":("bren","cira","dovi","eska","faro","glen","hera","iven"),
 "test":("kesa","lomi","mave","nori","orla","ravi","sela","veto"),
}
WORDS={
 "train":(("red","blue","green","gold","silver","white","black","purple"),("cabin","forest","tower","river","garden","bridge","harbor","cave")),
 "dev":(("amber","pink","gray","teal"),("valley","island","village","market")),
 "test":(("orange","indigo","violet","brown"),("desert","mountain","station","meadow")),
}
FACTS={
 "train":("{n}'s {f} is {v}.","The {f} of {n} is {v}."),
 "dev":("{n} has {f} {v}.",),
 "test":("For {n}, the {f} is {v}.",),
}
ASK={
 "train":("What is {n}'s {f}?","Tell me the {f} of {n}.","Which {f} does {n} have?"),
 "dev":("Can you tell me {n}'s {f}?",),
 "test":("What {f} is recorded for {n}?","Do you know the {f} of {n}?"),
}
UPDATE={
 "train":("Change {n}'s {f} to {v}.","Update the {f} of {n} to {v}."),
 "dev":("Now {n}'s {f} is {v}.",),
 "test":("The current {f} of {n} is now {v}.",),
}
UNKNOWN="I do not know."

def value(rng,split,field):
    a,b=WORDS[split]
    if field=="color":return rng.choice(a)
    if field=="location":return rng.choice(b)
    lo,hi={"train":(0,99),"dev":(100,199),"test":(200,999)}[split]
    return str(rng.randint(lo,hi))

def example(rng,split,kind,novel_wording=True):
    n,other=rng.sample(NAMES[split],2)
    f=rng.choice(FIELDS);g=rng.choice([x for x in FIELDS if x!=f])
    v=value(rng,split,f)
    wording=split if novel_wording else "train"
    fact=lambda n,f,v:rng.choice(FACTS[wording]).format(n=n,f=f,v=v)
    info=[]
    if kind!="missing":info.append(fact(n,f,v))
    if kind in ("distractor","update","missing"):
        info.extend([fact(other,f,value(rng,split,f)),fact(n,g,value(rng,split,g))])
        rng.shuffle(info)
    if kind=="update":
        new=value(rng,split,f)
        while new==v:new=value(rng,split,f)
        info.append(rng.choice(UPDATE[wording]).format(n=n,f=f,v=new));v=new
    q=rng.choice(ASK[wording]).format(n=n,f=f)
    target=UNKNOWN if kind=="missing" else "The "+f+" is "+v+"."
    return (" ".join(info)+" "+q,target,kind)

def suite(split,seed,n,novel_wording=True):
    rng=random.Random(seed);rows=[];seen=set()
    for kind in KINDS:
        count=0
        while count<n:
            r=example(rng,split,kind,novel_wording)
            if r[0] not in seen:rows.append(r);seen.add(r[0]);count+=1
    return rows

def tokenizer(rows):
    # Train only within word/number/punctuation boundaries. This gives copied
    # source values the same tokenization when they appear in a new answer.
    chunks=[s for p,a,_ in rows for text in (p,a) for s in re.findall(r"[A-Za-z]+|[0-9]+|[^A-Za-z0-9]",text)]
    return Tokenizer.train(chunks,n=160)

class CopyBrain(Brain):
    def __init__(self,vocab,dim=96):
        super().__init__(vocab,dim)
        self.copy_q=nn.Linear(dim,dim,bias=False)
        self.copy_k=nn.Linear(dim,dim,bias=False)
        self.mix=nn.Linear(dim,1)
    def distribution(self,y,h,mask,source):
        causal=torch.ones(y.shape[1],y.shape[1],dtype=torch.bool,device=y.device).triu(1)
        d=self.norm(self.dec(self.embed(y),h,tgt_mask=causal,memory_key_padding_mask=mask))
        vocab=self.head(d).softmax(-1)
        # Special control tokens are not eligible for copying.
        forbidden=mask|(source==BOS)|(source==EOS)
        score=(self.copy_q(d)@self.copy_k(h).transpose(1,2))/(self.dim**.5)
        score=score.masked_fill(forbidden[:,None,:],-torch.inf)
        weights=score.softmax(-1)
        copied=torch.zeros_like(vocab).scatter_add(2,source[:,None,:].expand(-1,y.shape[1],-1),weights)
        gate=self.mix(d).sigmoid()
        return gate*vocab+(1-gate)*copied
    def forward(self,x,y):
        h,mask=self.encode(x)
        return self.distribution(y,h,mask,x)

def loss(m,x,y):
    prob=m(x,y[:,:-1]);labels=y[:,1:]
    logprob=prob.clamp_min(1e-9).log()
    return F.nll_loss(logprob.transpose(1,2),labels,ignore_index=PAD)

@torch.inference_mode()
def generate(m,tok,prompts,limit=32):
    m.eval();out=[]
    for start in range(0,len(prompts),16):
        x=pad([tok.encode(p) for p in prompts[start:start+16]])
        h,mask=m.encode(x)
        y=torch.full((len(x),1),BOS,dtype=torch.long)
        live=torch.ones(len(x),dtype=torch.bool);rows=[[] for _ in range(len(x))]
        for _ in range(limit):
            prob=m.distribution(y,h,mask,x)[:,-1].clone();prob[:,PAD]=prob[:,BOS]=0
            z=prob.argmax(-1);z=torch.where(live,z,torch.full_like(z,EOS))
            for i,k in enumerate(z.tolist()):
                if live[i] and k!=EOS:rows[i].append(k)
            live &= z!=EOS
            y=torch.cat([y,z[:,None]],1)
            if not bool(live.any()):break
        out.extend(tok.decode(r).strip() for r in rows)
    return out

def evaluate(m,tok,rows):
    details=[];groups={k:dict(correct=0,total=0,wrong=0,abstained=0) for k in KINDS}
    for (p,a,k),got in zip(rows,generate(m,tok,[p for p,a,k in rows])):
        g=groups[k];g["total"]+=1
        if got==a:g["correct"]+=1
        elif got==UNKNOWN:g["abstained"]+=1
        else:g["wrong"]+=1
        details.append(dict(prompt=p,expected=a,answer=got,kind=k,exact=got==a))
    return dict(groups=groups,correct=sum(g["correct"] for g in groups.values()),total=len(rows),details=details)

def rank(report):
    g=report["groups"]
    # Never let correct refusals alone outrank a model learning supported facts.
    supported=sum(g[k]["correct"] for k in KINDS if k!="missing")
    return (supported,g["missing"]["correct"],-sum(x["wrong"] for x in g.values()))

def compact(r):return {k:v for k,v in r.items() if k!="details"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--steps",type=int,default=1800);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if not 100<=a.steps<=5000 or a.out.exists():p.error("invalid training run")
    torch.set_num_threads(4);torch.manual_seed(90);rng=random.Random(9001);started=time.monotonic()
    training=suite("train",9002,256)
    dev=suite("dev",9003,24,False)
    dev_wording=suite("dev",9004,24,True)
    test=suite("test",9005,48,False)
    test_wording=suite("test",9006,48,True)
    # No test facts, names, or wording are used by tokenizer fitting or gradient updates.
    tok=tokenizer(training);m=CopyBrain(len(tok.bytes));opt=torch.optim.AdamW(m.parameters(),lr=.0007)
    a.out.mkdir(parents=True);best=None;bestkey=None;selected=0
    before={k:compact(evaluate(m,tok,v)) for k,v in dict(dev=dev,dev_wording=dev_wording).items()}
    for step in range(1,a.steps+1):
        m.train()
        weights=(5,3,1,1) if step<a.steps*.2 else (2,3,3,2)
        rows=[example(rng,"train",rng.choices(KINDS,weights,k=1)[0]) for _ in range(16)]
        x=pad([tok.encode(p) for p,a,k in rows]);y=pad([tok.encode(a) for p,a,k in rows])
        opt.zero_grad(set_to_none=True);l=loss(m,x,y)
        if not torch.isfinite(l):raise ValueError("nonfinite loss")
        l.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0:print("STEP",step,float(l.detach()),flush=True)
        if step%200==0 or step==a.steps:
            d=evaluate(m,tok,dev+dev_wording);key=rank(d)
            if bestkey is None or key>bestkey:
                bestkey=key;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                torch.save(dict(weights=best,merges=tok.merges,dim=m.dim,architecture="grounded90"),a.out/"candidate.pt")
            print("DEV",step,json.dumps(compact(d)),flush=True)
    m.load_state_dict(best)
    results={k:evaluate(m,tok,v) for k,v in dict(dev=dev,dev_wording=dev_wording,transfer=test,transfer_wording=test_wording).items()}
    ck=torch.load(a.out/"candidate.pt",map_location="cpu",weights_only=True);t2=Tokenizer(ck["merges"])
    m2=CopyBrain(len(t2.bytes),ck["dim"]);m2.load_state_dict(ck["weights"],strict=True)
    if generate(m2,t2,[p for p,a,k in dev[:8]])!=generate(m,tok,[p for p,a,k in dev[:8]]):raise ValueError("checkpoint replay mismatch")
    # A research floor, not permission to deploy as general dialogue.
    gate=all(all(g["correct"]>=36 and g["wrong"]==0 for g in results[k]["groups"].values()) for k in ("transfer","transfer_wording"))
    report=dict(steps=a.steps,selected_step=selected,parameters=sum(p.numel() for p in m.parameters()),tokens=len(tok.bytes),before=before,results=results,
                research_gate=gate,seconds=time.monotonic()-started,scope="Synthetic grounded fact reading and generation; disjoint entity/value pools and novel phrasing; not broad conversation.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(dict(report,results={k:compact(v) for k,v in results.items()})),flush=True)
    if not gate:raise SystemExit("grounded language research gate failed")
if __name__=="__main__":main()
