"""v87: prevent recency from overwhelming key identity in v86 memory binding.

This is a structurally constrained neural scorer, not unrestricted learned memory.
A bounded identity penalty and monotonic position term encode the known semantics
of keyed records. The independent verifier is unchanged.
"""
import argparse,json,random,hashlib
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from context86 import MAX_RECORDS,encode_batch,sample,evaluate,old_context,reference,predict,read
from neural76 import Brain,table

class Pointer(nn.Module):
    def __init__(self):
        super().__init__()
        self.raw_gap=nn.Parameter(torch.tensor(0.))
        self.raw_recency=nn.Parameter(torch.tensor(0.))
        self.raw_absent=nn.Parameter(torch.tensor(0.))
        self.raw_scale=nn.Parameter(torch.tensor(0.))
    def forward(self,keys,query,mask):
        different=(keys!=query[:,None,:]).sum(-1).float()
        gap=1+F.softplus(self.raw_gap)
        recency=gap*(.05+.35*torch.sigmoid(self.raw_recency))
        absent=-gap*(.15+.25*torch.sigmoid(self.raw_absent))
        scale=1+F.softplus(self.raw_scale)
        pos=torch.arange(MAX_RECORDS,device=keys.device).float()/(MAX_RECORDS-1)
        scores=(-gap*different+recency*pos)*scale
        scores=scores.masked_fill(~mask,-torch.inf)
        return torch.cat([scores,(absent*scale).expand(keys.shape[0],1)],1)

def hard_case(rng):
    records,q=sample(rng,"long")
    # Make old and recent near-identical keys compete. Keep absent-key cases.
    if rng.random()<.65:
        q=rng.choice(records)[0]
        near=q[:-1]+("z" if q[-1]!="z" else "y")
        records[-1]=(near,rng.randint(-99,99))
        if rng.random()<.5:records[0]=(q,rng.randint(-99,99))
    return records,q

def train(steps):
    rng=random.Random(8701);m=Pointer();opt=torch.optim.AdamW(m.parameters(),lr=.06)
    d=random.Random(8702);dev=encode_batch([hard_case(d) for _ in range(256)])
    best=None;bestloss=float("inf")
    for step in range(1,steps+1):
        k,q,mask,y=encode_batch([hard_case(rng) for _ in range(64)])
        opt.zero_grad(set_to_none=True)
        loss=F.cross_entropy(m(k,q,mask),y)
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();opt.step()
        if step%50==0 or step==steps:
            with torch.no_grad():
                k,q,mask,y=dev;z=m(k,q,mask);v=float(F.cross_entropy(z,y))
                if v<bestloss:
                    bestloss=v;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                print("STEP",step,int((z.argmax(1)==y).sum()),len(y),v,flush=True)
    m.load_state_dict(best);return m

def stress(m,n=256):
    rng=random.Random(8703);correct=0
    for _ in range(n):
        r,q=hard_case(rng);correct+=predict(m,r,[q])[0]==reference(r,q)
    return dict(correct=correct,total=n)

def main():
    p=argparse.ArgumentParser();p.add_argument("--digits",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--steps",type=int,default=400);a=p.parse_args()
    if not 50<=a.steps<=2000 or a.out.exists():p.error("invalid run")
    torch.set_num_threads(2);torch.manual_seed(87)
    d=Brain();d.load_state_dict(torch.load(a.digits,map_location="cpu",weights_only=True),strict=True);d.eval()
    t,c,n=table(d)
    if c!=n or n!=1400:raise ValueError("digit verification failed")
    m=train(a.steps);a.out.mkdir(parents=True)
    torch.save(m.state_dict(),a.out/"pointer.pt")
    restored=Pointer();restored.load_state_dict(torch.load(a.out/"pointer.pt",weights_only=True),strict=True)
    results=evaluate(restored,t);old=old_context(restored,t);extra=stress(restored)
    groups=list(results.values())+[g for suite in old.values() for g in suite.values()]
    gate=all(g["correct"]==g["total"] and g["wrong"]==0 for g in groups) and extra["correct"]==extra["total"]
    report=dict(results=results,old_context=old,stress=extra,research_gate=gate,parameters=sum(p.numel() for p in m.parameters()),
                digit_sha256=hashlib.sha256(a.digits.read_bytes()).hexdigest(),
                scope="Structured identity/recency inductive bias, neural digit composition, independent verification. No general language inference or deployment.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(report),flush=True)
    if not gate:raise SystemExit("research gate failed")
if __name__=="__main__":main()
