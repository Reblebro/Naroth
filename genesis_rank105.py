"""Original native categorical candidate ranker. Learns generalization on
synthetic arithmetic repair candidates, never actual repository answers."""
import argparse,itertools,operator,random,time,hashlib,json
from pathlib import Path
import torch
from torch import nn
import native
OPS=(operator.add,operator.sub,operator.mul,operator.floordiv,operator.mod)
WIDTH=8
class Ranker(nn.Module):
    def __init__(self):
        super().__init__();self.net=nn.Sequential(nn.Linear(WIDTH,32),nn.SiLU(),nn.Linear(32,32),nn.SiLU(),nn.Linear(32,1))
    def forward(self,x):return self.net(x).squeeze(-1)
def features(before,after,edit_cost,graph_relevance):
    n=len(before)
    return [sum(before)/n,sum(after)/n,sum(a and not b for b,a in zip(before,after))/n,sum(b and not a for b,a in zip(before,after))/n,min(1.,edit_cost/128),graph_relevance,float(all(after)),min(1.,n/12)]
def example(rng,dev=False):
    target=tuple(rng.randrange(5) for _ in range(2));fault=tuple(rng.randrange(5) for _ in range(2))
    if target==fault:fault=((target[0]+1)%5,target[1])
    def run(sig,x,y,z):
        try:return OPS[sig[1]](OPS[sig[0]](x,y),z)
        except ZeroDivisionError:return None
    r=range(15,31) if dev else range(-7,8)
    rows=[tuple(rng.choice(r) for _ in range(3)) for _ in range(12)]
    independent=[tuple(rng.choice(range(-40,-10)) for _ in range(3)) for _ in range(16)]
    def matches(sig,rows):
        return [run(sig,*v) is not None and run(sig,*v)==run(target,*v) for v in rows]
    before=matches(fault,rows);xs=[];ys=[]
    for sig in itertools.product(range(5),repeat=2):
        after=matches(sig,rows);xs.append(features(before,after,8*sum(a!=b for a,b in zip(sig,fault)),1.))
        ys.append(float(all(matches(sig,independent))))
    return xs,ys
def train(out):
    torch.set_num_threads(2);torch.manual_seed(105017);rng=random.Random(105018)
    start=time.monotonic();tr=[example(rng) for _ in range(512)];dev=[example(random.Random(105200+i),True) for i in range(128)]
    X=torch.tensor([x for xs,ys in tr for x in xs]);Y=torch.tensor([y for xs,ys in tr for y in ys]);net=Ranker();opt=torch.optim.AdamW(net.parameters(),lr=.003)
    with torch.no_grad():base=score(net,dev)
    for i in range(256):
        ids=torch.randint(len(X),(128,));opt.zero_grad(set_to_none=True)
        z=net(X[ids]);loss=nn.functional.binary_cross_entropy_with_logits(z,Y[ids],pos_weight=torch.tensor(8.))
        loss.backward();opt.step()
    report=score(net,dev);out.mkdir(parents=True,exist_ok=False)
    native.save(dict(format="genesis-rank105-v1",model=net.state_dict(),features=WIDTH,seed=105017,steps=256),out/"rank.pt")
    sha=hashlib.sha256((out/"rank.pt").read_bytes()).hexdigest()
    result=dict(format="genesis-rank105-v1",parameters=sum(p.numel() for p in net.parameters()),synthetic_train=512,synthetic_dev=128,steps=256,base=base,trained=report,sha256=sha,seconds=time.monotonic()-start,scope="arithmetic synthetic candidate generalization; not repository repair or general intelligence")
    (out/"training.json").write_text(json.dumps(result,sort_keys=True));print("GENESIS_RANK",json.dumps(result),flush=True)
@torch.no_grad()
def score(net,rows):
    correct=0;det=0
    for xs,ys in rows:
        i=int(net(torch.tensor(xs)).argmax());j=max(range(len(xs)),key=lambda k:(xs[k][1],-xs[k][4],-k))
        correct+=int(ys[i]);det+=int(ys[j])
    return dict(neural=correct,deterministic=det,total=len(rows))
def load(path):
    torch.set_num_threads(2)
    obj=torch.load(path,map_location="cpu",weights_only=True)
    if obj["format"]!="genesis-rank105-v1" or obj["features"]!=WIDTH:raise ValueError("rank model schema")
    net=Ranker();net.load_state_dict(obj["model"]);net.eval();return net
def scores(net,xs):
    with torch.no_grad():return net(torch.tensor(xs)).tolist()
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);train(a.parse_args().out)
