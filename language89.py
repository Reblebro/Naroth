"""Native language continuation: supervised encoder and useful generation.
Independent intent supervision reduces collapse into unknown. The decoder still
generates tokens rather than selecting authored responses at inference.
"""
import argparse,collections,json,random,itertools,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from dialogue84 import groups
from dialogue82 import UNKNOWN
from dialogue85 import answer,canonical,ABSTAIN
from language87 import Tokenizer,Brain,pad,generate,PAD

class Brain89(Brain):
    def __init__(self,vocab,dim=96):
        super().__init__(vocab,dim)
        self.intent=nn.Sequential(nn.LayerNorm(dim),nn.Linear(dim,UNKNOWN+1))
        self.latent=nn.Embedding(UNKNOWN+1,dim)
    def raw(self,x):
        h,mask=super().encode(x)
        pooled=h.masked_fill(mask[:,:,None],0).sum(1)/(~mask).sum(1)[:,None]
        return h,mask,self.intent(pooled)
    def condition(self,h,mask,z):
        token=z.softmax(-1)@self.latent.weight
        return torch.cat([h,token[:,None]],1),torch.cat([mask,torch.zeros(len(mask),1,dtype=torch.bool,device=mask.device)],1)
    def encode(self,x):
        return self.condition(*self.raw(x))
def gen_loss(m,y,h,mask):
    logits=m.decode(y[:,:-1],h,mask)
    labels=y[:,1:]
    l=F.cross_entropy(logits.transpose(1,2),labels,ignore_index=PAD,reduction="none")
    return l.sum(1)/(labels!=PAD).sum(1)

@torch.inference_mode()
def inspect(m,tok,examples):
    m.eval();rows=[]
    for start in range(0,len(examples),16):
        batch=examples[start:start+16]
        x=pad([tok.encode(p) for p,i in batch])
        _,_,z=m.raw(x);v,ids=z.softmax(-1).topk(2,dim=-1)
        output=generate(m,tok,[p for p,i in batch])
        for (p,i),a,q,j in zip(batch,output,v,ids):
            rows.append(dict(prompt=p,expected=i,generated=a,pred=int(j[0]),confidence=float(q[0]),margin=float(q[0]-q[1]),
                             exact=canonical(a)==canonical(answer(i)),refusal=canonical(a)==canonical(ABSTAIN)))
    return rows
def metrics(rows,threshold=None):
    correct=wrong=unknown=abstained=0
    for r in rows:
        reject=r["refusal"] or (threshold is not None and (r["pred"]==UNKNOWN or r["confidence"]<threshold[0] or r["margin"]<threshold[1]))
        if reject:
            abstained+=1;unknown+=int(r["expected"]==UNKNOWN)
        elif r["exact"] and r["expected"]!=UNKNOWN:correct+=1
        else:wrong+=1
    return dict(total=len(rows),supported=sum(r["expected"]!=UNKNOWN for r in rows),correct=correct,wrong=wrong,
                unknown_rejected=unknown,abstained=abstained,intent_correct=sum(r["pred"]==r["expected"] for r in rows))
def choose(rows):
    # Zero-wrong thresholds selected on development only; raw learning metrics
    # remain visible and a candidate with zero coverage cannot be approved.
    choices=[]
    for c in itertools.product((.3,.4,.5,.6,.7,.8,.9,.95,1.01),(.0,.1,.2,.3,.4)):
        s=metrics(rows,c)
        if s["wrong"]==0:choices.append((s["correct"],-sum(c),c))
    return max(choices)[2]
def selection(rows):
    raw=metrics(rows);c=choose(rows);filtered=metrics(rows,c)
    # Prefer learning actual supported answers before minimizing mistakes.
    # Never reward a model for merely refusing more supported requests.
    return (filtered["correct"],raw["correct"],raw["intent_correct"],-raw["wrong"]),c
def main():
    p=argparse.ArgumentParser();p.add_argument("--steps",type=int,default=3000);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if not 100<=a.steps<=6000 or a.out.exists():p.error("invalid run")
    torch.set_num_threads(4);torch.manual_seed(89);rng=random.Random(8901);started=time.monotonic()
    train,dev,old,history,fresh,blind=groups()
    tok=Tokenizer.train([p for p,i in train]+[answer(i) for i in range(UNKNOWN+1)])
    m=Brain89(len(tok.bytes));opt=torch.optim.AdamW(m.parameters(),lr=.0006)
    by=collections.defaultdict(list)
    for p,i in train:by[i].append(tok.encode(p))
    targets={i:tok.encode(answer(i)) for i in range(UNKNOWN+1)}
    a.out.mkdir(parents=True);best=None;bestkey=None;selected=0
    for step in range(1,a.steps+1):
        m.train()
        # Balanced supported intents, with a smaller explicit unknown fraction.
        ids=[UNKNOWN]*4+[rng.randrange(UNKNOWN) for _ in range(28)]
        rng.shuffle(ids);x=pad([rng.choice(by[i]) for i in ids]);y=pad([targets[i] for i in ids])
        z=pad([targets[rng.choice([j for j in range(UNKNOWN+1) if j!=i])] for i in ids])
        opt.zero_grad(set_to_none=True)
        h,mask,logits=m.raw(x);h,mask=m.condition(h,mask,logits)
        classify=F.cross_entropy(logits,torch.tensor(ids),label_smoothing=.03)
        pos=gen_loss(m,y,h,mask);neg=gen_loss(m,z,h,mask)
        loss=pos.mean()+.25*F.relu(.4+pos-neg).mean()+.65*classify
        if not torch.isfinite(loss):raise ValueError("nonfinite training loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0:print("STEP",step,float(loss.detach()),flush=True)
        if step%250==0 or step==a.steps:
            rows=inspect(m,tok,dev);key,c=selection(rows)
            if bestkey is None or key>bestkey:
                bestkey=key;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                torch.save(dict(weights=best,merges=tok.merges,dim=m.dim,thresholds=c,architecture="language89"),a.out/"candidate.pt")
            print("DEV",step,json.dumps(dict(raw=metrics(rows),selective=metrics(rows,c),thresholds=c)),flush=True)
    m.load_state_dict(best);c=choose(inspect(m,tok,dev))
    results={}
    for k,v in dict(dev=dev,old=old,history=history,fresh=fresh,blind=blind).items():
        rows=inspect(m,tok,v);results[k]=dict(raw=metrics(rows),selective=metrics(rows,c),details=rows)
    required={"old":8,"history":8,"fresh":8,"blind":20}
    gate=all(results[k]["selective"]["correct"]>=n and results[k]["selective"]["wrong"]==0 and results[k]["selective"]["unknown_rejected"]==results[k]["selective"]["total"]-results[k]["selective"]["supported"] for k,n in required.items())
    report=dict(selected_step=selected,steps=a.steps,parameters=sum(p.numel() for p in m.parameters()),thresholds=c,results=results,research_gate=gate,seconds=time.monotonic()-started,
                scope="Native auxiliary-supervised encoder and autoregressive decoder; repeated diagnostic suites, no open-domain competence or automatic deployment.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(dict(report,results={k:{x:y for x,y in v.items() if x!="details"} for k,v in results.items()})),flush=True)
    if not gate:raise SystemExit("language research gate failed")
if __name__=="__main__":main()
