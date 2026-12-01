"""Native Seth multi-domain refinement. Never reads the final benchmark.
Independent procedural development curriculum, parent coding replay, dev selection.
No pretrained model, external inference, or benchmark-answer lookup.
"""
import argparse,hashlib,json,math,random,time
from pathlib import Path
import torch
from torch.nn import functional as F
import native

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def items(count,seed,dev=False):
    rng=random.Random(seed);rows=[]
    for i in range(count):
        group=i%6;family=(i//6)%4
        a=rng.randint(31,90) if dev else rng.randint(2,30)
        b=rng.randint(2,9);c=rng.randint(2,9)
        n="".join(rng.choices("abcdefghijklmnopqrstuvwxyz",k=4))
        if group==0:
            if family==0:q=f"Compute {a}+{b}-{c}.";correct=a+b-c;others=[a+b+c,a-b-c,a+c-b]
            elif family==1:q=f"{a} times {b} equals?";correct=a*b;others=[a+b,a*b+1,a*b-b]
            elif family==2:q=f"Remainder of {a} divided by {b}?";correct=a%b;others=[a//b,b,a]
            else:q=f"Half of {a*2} plus {c}?";correct=a+c;others=[a*2+c,a-c,a]
        elif group==1:
            if family==0:q=f"If L implies M, L is true. M?";correct="true";others=["false","impossible","unknown"]
            elif family==1:q=f"{a} is greater than {b}. Which is larger?";correct=a if a>b else b;others=[min(a,b),a+b,0]
            elif family==2:q=f"Neither X nor Y is true. X or Y?";correct="false";others=["true","both","unknown"]
            else:q=f"{n} is not a bird. All swans are birds. Swan?";correct="no";others=["yes","always","unknown"]
        elif group==2:
            if family==0:q=f"{n} arrived late but finished first. Finish position?";correct="first";others=["last","second","late"]
            elif family==1:q=f"Print only the animal. Blue horse, red hat.";correct="horse";others=["blue","hat","red"]
            elif family==2:q=f"{n} rejected rice and accepted soup. Food?";correct="soup";others=["rice","bread","none"]
            else:q=f"Take second word: stone river cloud.";correct="river";others=["stone","cloud","word"]
        elif group==3:
            if family==0:q=f"Map R={a}, S={b}, T={c}. Read S.";correct=b;others=[a,c,b+10]
            elif family==1:q=f"{n} uses copper; fox uses iron. Fox material?";correct="iron";others=["copper","gold","none"]
            elif family==2:q=f"Box {n}: blue. Box z: pink. Box z color?";correct="pink";others=["blue","red","unknown"]
            else:q=f"Record: sun=up, moon=down. Query moon.";correct="down";others=["up","left","unknown"]
        elif group==4:
            if family==0:q=f"Python: {a} // {b} returns?";correct=a//b;others=[a%b,a+b,a]
            elif family==1:q=f"Python: len([{a},{b},{c}])?";correct=3;others=[2,4,0]
            elif family==2:q=f"Python: x={a}; x+= {b}. x?";correct=a+b;others=[a-b,a*b,a]
            else:q=f"Fix expression to multiply x by {b}.";correct=f"x*{b}";others=[f"x+{b}",f"x-{b}",f"x//{b}"]
        else:
            if family==0:q=f"Need {a} units. Have {a-b}. Buy how many?";correct=b;others=[a,a+b,0]
            elif family==1:q=f"Charge then boot. Battery empty. First step?";correct="charge";others=["boot","erase","wait"]
            elif family==2:q=f"Test failed. No verification. Ship update?";correct="no";others=["yes","always","publish"]
            else:q=f"Limit {a}. Cost {a+b}. Within limit?";correct="no";others=["yes","equal","unknown"]
        # Distinct answer options; don't silently create ambiguous labels.
        distractors=list(dict.fromkeys(str(x) for x in others if str(x)!=str(correct)))
        while len(distractors)<3:
            v=str(rng.randint(100,999))
            if v not in distractors and v!=str(correct):distractors.append(v)
        choices=[str(correct)]+distractors[:3];rng.shuffle(choices)
        prompt=q+"\n"+" ".join("ABCD"[j]+")"+v for j,v in enumerate(choices))+"\nAnswer:"
        rows.append((prompt,choices.index(str(correct)),group))
    return rows

def choice_batch(rows,ctx):
    seq=[[native.BOS]+native.encode(p) for p,_,_ in rows]
    seq=[x[-ctx:] for x in seq];lengths=[len(x)-1 for x in seq]
    maxlen=max(map(len,seq))
    return torch.tensor([x+[native.PAD]*(maxlen-len(x)) for x in seq]),torch.tensor(lengths),torch.tensor([y for _,y,_ in rows])
def logits(m,b):
    x,l,y=b;return m(x)[torch.arange(len(x)),l][:,[ord(c) for c in "ABCD"]],y
@torch.no_grad()
def dev_score(m,rows,ctx):
    m.eval();score=[0]*6;total=[0]*6
    for i in range(0,len(rows),24):
        sub=rows[i:i+24];z,y=logits(m,choice_batch(sub,ctx))
        for r,ok in zip(sub,(z.argmax(-1)==y).tolist()):total[r[2]]+=1;score[r[2]]+=int(ok)
    return dict(correct=sum(score),total=sum(total),domains=score)
def replay_rows(path):
    records=[json.loads(s)["text"] for s in path.read_text().splitlines() if s.strip()]
    rng=random.Random(97111);rng.shuffle(records)
    return [[native.BOS]+native.encode(x)+[native.EOS] for x in records[192:]],[[native.BOS]+native.encode(x)+[native.EOS] for x in records[:192]]
@torch.no_grad()
def replay_loss(m,rows,ctx):
    m.eval();r=random.Random(97777)
    return sum(float(native.loss(m,*native.batch(rows,r,12,ctx))) for _ in range(12))/12
def main():
    p=argparse.ArgumentParser();p.add_argument("--parent",type=Path,required=True);p.add_argument("--replay",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--steps",type=int,default=600);a=p.parse_args()
    if not 100<=a.steps<=1200 or a.out.exists():p.error("budget or destination")
    torch.set_num_threads(2);torch.manual_seed(97052);rng=random.Random(97052);start=time.monotonic()
    train=items(6000,97053);dev=items(600,97054,True);tr,va=replay_rows(a.replay)
    a.out.mkdir();m,c=native.load(a.parent);ctx=m.config["context"];opt=torch.optim.AdamW(m.parameters(),lr=.0003)
    parent=sha(a.parent);base=dev_score(m,dev,ctx);retention=replay_loss(m,va,ctx)
    best=base["correct"];selected=0;history=[]
    def save(step):
        native.save(dict(config=m.config,model=m.state_dict(),step=c.get("step",0)+step,objective="cognition-multidomain-v1",parent_sha256=parent,training_source_sha256=sha(Path(__file__)),replay_sha256=sha(a.replay),seed=97052),a.out/"candidate.pt")
    save(0)
    print("DEV_BASELINE",json.dumps(dict(choices=base,replay_loss=retention)),flush=True)
    for i in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        z,y=logits(m,choice_batch(rng.sample(train,24),ctx))
        choice=F.cross_entropy(z,y);replay=native.loss(m,*native.batch(tr,rng,12,ctx))
        loss=choice+1.5*replay
        if not torch.isfinite(loss):raise ValueError("nonfinite training loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if i%100==0 or i==a.steps:
            metric=dev_score(m,dev,ctx);rl=replay_loss(m,va,ctx)
            accepted=metric["correct"]>best and rl<=retention+.35
            if accepted:best=metric["correct"];selected=i;save(i)
            row=dict(step=i,dev=metric,replay_loss=rl,selected=accepted)
            history.append(row);print("DEV",json.dumps(row),flush=True)
    receipt=dict(parent_sha256=parent,candidate_sha256=sha(a.out/"candidate.pt"),selected_step=selected,steps=a.steps,training_rows=len(train),dev_rows=len(dev),parent_dev=base,parent_replay_loss=retention,history=history,replay_sha256=sha(a.replay),training_source_sha256=sha(Path(__file__)),seed=97052,seconds=time.monotonic()-start,scope="native choice-format refinement; selection only on independent development curriculum and coding replay loss")
    (a.out/"training.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print("TRAINING",json.dumps({k:v for k,v in receipt.items() if k!="history"}),flush=True)
if __name__=="__main__":main()
