"""v85: original Seth decoder learns conditional English generation in isolation.
No classifier or authored-response selection is used at inference.
"""
import argparse, collections, hashlib, json, random, re, time
from pathlib import Path
import torch
from torch.nn import functional as F
import native
from dialogue82 import UNKNOWN
from dialogue84 import groups
from native_conversation68 import FAMILIES

CONTEXT=256
ABSTAIN="I'm not sure how to answer that."

def answer(label):
    return ABSTAIN if label==UNKNOWN else FAMILIES[label][1]

def prompt_text(p):
    return "User: "+p.strip()+"\nSeth:"

def row(p,a,context=CONTEXT):
    q=[native.BOS]+native.encode(prompt_text(p))
    r=native.encode(" "+a)+[native.EOS]
    if len(q)+len(r)-1>context:
        raise ValueError("training row exceeds context")
    return q+r,len(q)-1

def pack(rows):
    n=max(len(r)-1 for r,_ in rows)
    x=torch.tensor([r[:-1]+[native.PAD]*(n-len(r)+1) for r,_ in rows])
    y=torch.tensor([[-100]*s+r[s+1:]+[-100]*(n-len(r)+1) for r,s in rows])
    return x,y

def per_row_loss(m,rows):
    x,y=pack(rows)
    loss=F.cross_entropy(m(x).transpose(1,2),y,ignore_index=-100,reduction="none")
    return loss.sum(1)/(y!=-100).sum(1)

def extend(base,context=CONTEXT):
    if context<base.config["context"]:
        raise ValueError("cannot shrink context")
    m=native.Seth(**dict(base.config,context=context))
    state=m.state_dict()
    for k,v in base.state_dict().items():
        if k=="pos.weight":
            state[k][:len(v)].copy_(v)
        else:
            state[k].copy_(v)
    m.load_state_dict(state,strict=True)
    return m

@torch.inference_mode()
def generate_batch(m,prompts,limit=120,batch_size=12):
    """Right padding is invisible to causal attention at each active position."""
    m.eval();out=[]
    context=m.config["context"]
    for start in range(0,len(prompts),batch_size):
        qs=[[native.BOS]+native.encode(prompt_text(p)) for p in prompts[start:start+batch_size]]
        if any(len(q)>=context for q in qs):
            raise ValueError("prompt exceeds context")
        b=len(qs);buffer=torch.full((b,context),native.PAD,dtype=torch.long)
        lens=torch.tensor([len(q) for q in qs])
        for i,q in enumerate(qs):buffer[i,:len(q)]=torch.tensor(q)
        active=torch.ones(b,dtype=torch.bool);produced=[[] for _ in qs]
        for _ in range(limit):
            active &= lens<context
            if not bool(active.any()):break
            logits=m(buffer[:,:int(lens.max())])[torch.arange(b),lens-1].clone()
            logits[:,native.PAD]=logits[:,native.BOS]=-float("inf")
            ids=logits.argmax(-1)
            for i in range(b):
                if not active[i]:continue
                k=int(ids[i])
                if k==native.EOS:active[i]=False;continue
                buffer[i,lens[i]]=k;lens[i]+=1;produced[i].append(k)
        out.extend(native.decode(r).strip() for r in produced)
    return out

def canonical(s):
    return re.sub(r"\s+"," ",s.strip()).lower()

def evaluate(m,examples):
    outputs=generate_batch(m,[p for p,_ in examples])
    details=[];correct=wrong=unknown_correct=abstained=0
    for (p,label),actual in zip(examples,outputs):
        refused=canonical(actual)==canonical(ABSTAIN)
        exact=canonical(actual)==canonical(answer(label))
        correct+=int(label!=UNKNOWN and exact)
        unknown_correct+=int(label==UNKNOWN and refused)
        abstained+=int(refused)
        wrong+=int(not exact and not refused)
        details.append(dict(prompt=p,label=label,answer=actual,expected=answer(label),exact=exact,abstained=refused))
    return dict(total=len(examples),supported=sum(i!=UNKNOWN for _,i in examples),
                unknown=sum(i==UNKNOWN for _,i in examples),correct_answers=correct,
                wrong_answers=wrong,unknown_rejected=unknown_correct,abstained=abstained,details=details)

@torch.inference_mode()
def conditional_test(m,examples):
    """Does the decoder prefer the right answer for the actual question?"""
    m.eval()
    examples=[(p,i) for p,i in examples if i!=UNKNOWN]
    deltas=[]
    for start in range(0,len(examples),12):
        batch=examples[start:start+12]
        positive=[row(p,answer(i)) for p,i in batch]
        negative=[row(p,answer((i+7)%UNKNOWN)) for p,i in batch]
        deltas.extend((per_row_loss(m,negative)-per_row_loss(m,positive)).tolist())
    return dict(count=len(deltas),preferred=sum(x>0 for x in deltas),
                mean_margin=sum(deltas)/max(1,len(deltas)))

def compact(r):
    return {k:v for k,v in r.items() if k!="details"}

def rank(r):
    # Penalize unsupported/incorrect generations, without rewarding total silence.
    return (r["correct_answers"]-2*r["wrong_answers"],r["correct_answers"],r["unknown_rejected"])

def passes(results,conditional):
    required={"old":8,"history":8,"fresh":8,"blind":20}
    return all(results[k]["correct_answers"]>=n
               and results[k]["wrong_answers"]==0
               and results[k]["unknown_rejected"]==results[k]["unknown"]
               for k,n in required.items()) and conditional["preferred"]>=24

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,default=Path("seed/best.pt"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=3000)
    p.add_argument("--seed",type=int,default=85)
    a=p.parse_args()
    if not 100<=a.steps<=6000 or a.out.exists():p.error("invalid training run")
    torch.set_num_threads(4);torch.manual_seed(a.seed);rng=random.Random(a.seed)
    started=time.monotonic()
    train,dev,old,history,fresh,blind=groups()
    base,ck=native.load(a.base);m=extend(base)
    del base
    labels=collections.defaultdict(list)
    for p,i in train:labels[i].append(p)
    if set(labels)!=set(range(UNKNOWN+1)):raise ValueError("missing training labels")
    opt=torch.optim.AdamW(m.parameters(),lr=.00035)
    best=None;bestkey=None;selected=0
    a.out.mkdir(parents=True)
    def consider(step):
        nonlocal best,bestkey,selected
        dev_result=evaluate(m,dev);key=rank(dev_result)
        if bestkey is None or key>bestkey:
            bestkey=key;selected=step
            best={k:v.detach().clone() for k,v in m.state_dict().items()}
            native.save(dict(config=m.config,model=best,step=ck["step"]+selected,
                             validation_loss=None,lineage=dict(base_sha256=hashlib.sha256(a.base.read_bytes()).hexdigest()),
                             purpose="isolated native dialogue research"),a.out/"candidate.pt")
        print("DEV",step,json.dumps(compact(dev_result)),flush=True)
    for step in range(1,a.steps+1):
        m.train()
        ids=[UNKNOWN]*3+[rng.randrange(UNKNOWN) for _ in range(9)]
        rng.shuffle(ids)
        prompts=[rng.choice(labels[i]) for i in ids]
        positive=[row(p,answer(i)) for p,i in zip(prompts,ids)]
        # Same answer with an incompatible question, drawn only from train.
        # The decoder must prefer the actual question, not merely fluent text.
        other=[rng.choice([j for j in range(UNKNOWN+1) if j!=i]) for i in ids]
        negative=[row(rng.choice(labels[j]),answer(i)) for i,j in zip(ids,other)]
        opt.zero_grad(set_to_none=True)
        values=per_row_loss(m,positive+negative)
        pos,neg=values.chunk(2)
        loss=pos.mean()+.25*F.relu(.25+pos-neg).mean()
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0:print("STEP",step,round(float(loss.detach()),5),flush=True)
        if step%500==0 or step==a.steps:consider(step)
    m.load_state_dict(best)
    results={k:evaluate(m,v) for k,v in dict(dev=dev,old=old,history=history,fresh=fresh,blind=blind).items()}
    conditional=conditional_test(m,blind)
    restored,_=native.load(a.out/"candidate.pt")
    if generate_batch(restored,[p for p,_ in dev[:4]])!=generate_batch(m,[p for p,_ in dev[:4]]):
        raise ValueError("checkpoint replay mismatch")
    report=dict(seed=a.seed,steps=a.steps,selected_step=selected,parameters=sum(p.numel() for p in m.parameters()),
                context=m.config["context"],training_count=len(train),results=results,conditional=conditional,
                research_gate=passes(results,conditional),seconds=time.monotonic()-started,
                base_sha256=hashlib.sha256(a.base.read_bytes()).hexdigest(),
                scope="Original decoder, autoregressive English generation; authored training responses and narrow held-out wording, not general conversation. Code checkpoint unchanged.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(dict(report,results={k:compact(v) for k,v in results.items()})),flush=True)

if __name__=="__main__":main()
