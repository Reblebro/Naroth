"""Naroth native refinement: option-order invariance with language replay.
Uses the pre-existing development curriculum only. Never imports reserve data.
"""
import argparse,hashlib,json,random,time
from pathlib import Path
import torch
from torch.nn import functional as F
import native
import cognition_train97 as prev

def permute(row,rng):
    p,y,g=row
    question,options,tail=p.rsplit("\n",2)
    if tail!="Answer:":raise ValueError("unexpected curriculum")
    import re
    parts=re.split(r"(?:^| )([ABCD])\)",options)
    if parts[0] or parts[1::2]!=list("ABCD"):raise ValueError("choice syntax")
    values=[v.strip() for v in parts[2::2]]
    order=list(range(4));rng.shuffle(order)
    q=question+"\n"+" ".join("ABCD"[i]+")"+values[j] for i,j in enumerate(order))+"\nAnswer:"
    return (q,order.index(y),g),[order.index(j) for j in range(4)]

def paired_loss(model,rows,rng,ctx):
    pairs=[permute(row,rng) for row in rows]
    changed=[v[0] for v in pairs]
    z,y=prev.logits(model,prev.choice_batch(rows+changed,ctx))
    a,b=z.chunk(2)
    aligned=b.gather(1,torch.tensor([v[1] for v in pairs]))
    # Supervise both labelings and penalize disagreement in the underlying
    # option probabilities. No labels or examples from the reserve benchmark.
    pa=a.log_softmax(-1);pb=aligned.log_softmax(-1)
    consistency=.5*(F.kl_div(pa,pb.exp().detach(),reduction="batchmean")+F.kl_div(pb,pa.exp().detach(),reduction="batchmean"))
    return F.cross_entropy(z,y)+.5*consistency

@torch.no_grad()
def dev(model,rows,ctx):
    model.eval();rng=random.Random(98112);counts=[0]*6;stable=0
    for i in range(0,len(rows),24):
        sub=rows[i:i+24];pairs=[permute(r,rng) for r in sub]
        z,y=prev.logits(model,prev.choice_batch(sub+[v[0] for v in pairs],ctx));a,b=z.chunk(2)
        aligned=b.gather(1,torch.tensor([v[1] for v in pairs]))
        correct=(a.argmax(-1)==y[:len(sub)]) & (aligned.argmax(-1)==y[:len(sub)])
        stable+=int((a.argmax(-1)==aligned.argmax(-1)).sum())
        for r,c in zip(sub,correct.tolist()):counts[r[2]]+=int(c)
    return dict(correct_both=sum(counts),total=len(rows),domains=counts,consistent=stable)

def main():
    p=argparse.ArgumentParser();p.add_argument("--parent",type=Path,required=True);p.add_argument("--replay",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--steps",type=int,default=1000);a=p.parse_args()
    if not 100<=a.steps<=2000 or a.out.exists():p.error("budget or output")
    torch.set_num_threads(2);torch.manual_seed(98113);rng=random.Random(98114)
    started=time.monotonic();m,c=native.load(a.parent);ctx=m.config["context"]
    tr=prev.items(12000,98115);dv=prev.items(600,98116,True);replay,rv=prev.replay_rows(a.replay)
    opt=torch.optim.AdamW(m.parameters(),lr=.00025)
    base=dev(m,dv,ctx);ret=prev.replay_loss(m,rv,ctx);parent=prev.sha(a.parent)
    a.out.mkdir();best=base["correct_both"];selected=0;hist=[]
    def save(step):
        native.save(dict(config=m.config,model=m.state_dict(),step=c["step"]+step,objective="naroth-permutation-consistency-v1",parent_sha256=parent,trainer_sha256=prev.sha(Path(__file__)),curriculum_sha256=prev.sha(Path(prev.__file__)),replay_sha256=prev.sha(a.replay),seed=98113),a.out/"candidate.pt")
    save(0)
    print("DEV98_BASE",json.dumps(dict(dev=base,replay_loss=ret)),flush=True)
    for i in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        loss=paired_loss(m,rng.sample(tr,16),rng,ctx)+1.5*native.loss(m,*native.batch(replay,rng,12,ctx))
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if i%200==0 or i==a.steps:
            score=dev(m,dv,ctx);rl=prev.replay_loss(m,rv,ctx)
            accept=score["correct_both"]>best and rl<=ret+.20
            if accept:best=score["correct_both"];selected=i;save(i)
            row=dict(step=i,dev=score,replay_loss=rl,selected=accept)
            hist.append(row);print("DEV98",json.dumps(row),flush=True)
    receipt=dict(parent_sha256=parent,candidate_sha256=prev.sha(a.out/"candidate.pt"),selected_step=selected,steps=a.steps,train_rows=len(tr),dev_rows=len(dv),parent_dev=base,parent_replay_loss=ret,history=hist,training_source_sha256=prev.sha(Path(__file__)),curriculum_sha256=prev.sha(Path(prev.__file__)),replay_sha256=prev.sha(a.replay),seconds=time.monotonic()-started)
    (a.out/"training.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print("NAROTH_TRAIN",json.dumps({k:v for k,v in receipt.items() if k!="history"}),flush=True)
if __name__=="__main__":main()
