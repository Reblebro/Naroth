"""Seth v93: learned bounded multi-edit repair search, no external AI.
The network ranks individual operator edits; a beam composes them. Search and
verification use distinct examples. This is a narrow neuro-symbolic specialist.
"""
import argparse,ast,copy,hashlib,json,math,random,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
import native
import native_repair92 as r92
import code_gate69 as gate

OPS=r92.OPS
WIDTH=48
FEATURES=5*2+len(OPS)*2+3

def sites(tree):
    return [n for n in ast.walk(tree) if type(n) is ast.BinOp and type(n.op) in OPS]

def signature(tree):
    return tuple(OPS.index(type(n.op)) for n in sites(tree))

def edit(tree,i,op):
    t=copy.deepcopy(tree);sites(t)[i].op=OPS[op]();return t

def render(t):return ast.unparse(t)+"\n"

def behavior(t,cases):
    f=t.body[0];args=[a.arg for a in f.args.args];expr=f.body[0].value
    hits=invalid=0;errors=[];signed=[]
    for xy,y in cases:
        try:
            z=gate.evaluate(expr,dict(zip(args,xy)),[gate.MAX_FUEL])
            if type(z)!=int:raise ValueError("noninteger")
            e=z-y;hits+=e==0;v=math.log1p(abs(e))/16
            errors.append(v);signed.append(math.copysign(v,e))
        except (ValueError,TypeError,ArithmeticError,KeyError,IndexError):
            invalid+=1;errors.append(1.);signed.append(0.)
    n=len(cases)
    return [hits/n,sum(errors)/n,max(errors),invalid/n,sum(signed)/n]

def actions(t,cases,previous=None):
    sig=signature(t);before=behavior(t,cases) if previous is None else previous
    result=[]
    for i,old in enumerate(sig):
        for op in range(len(OPS)):
            if op==old:continue
            nxt=edit(t,i,op);after=behavior(nxt,cases)
            x=before+after+[float(k==old) for k in range(len(OPS))]+[float(k==op) for k in range(len(OPS))]
            x += [i/max(1,len(sig)-1),len(sig)/8,after[0]-before[0]]
            result.append((i,op,nxt,after,x))
    return result

class Brain(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(FEATURES,WIDTH),nn.LayerNorm(WIDTH),nn.SiLU(),nn.Linear(WIDTH,WIDTH),nn.SiLU(),nn.Linear(WIDTH,1))
    def forward(self,x):return self.net(x).squeeze(-1)

def fixture(rng,split,depth,shape):
    name,a,b={"train":("f","a","b"),"dev":("adjust","left","right"),"test":("compute","first","second")}[split]
    # Three training shapes and two genuinely held-out shapes. Target operators
    # avoid division by zero; proposed substitutions may still be invalid.
    layouts=[
        f"(({a} {{0}} {b}) {{1}} 3) {{2}} {a}",
        f"({a} {{0}} 2) {{1}} ({b} {{2}} 5)",
        f"({a} {{0}} ({b} {{1}} 3)) {{2}} 7",
        f"(({a} {{0}} 3) {{1}} ({b} {{2}} 2)) {{3}} 5",
        f"{b} {{0}} (({a} {{1}} 5) {{2}} ({b} {{3}} 2))",
    ]
    k=4 if shape>=3 else 3
    target_ops=[rng.choice(("+","-","*")) for _ in range(k)]
    source=f"def {name}({a}, {b}):\n    return "+layouts[shape].format(*target_ops)+"\n"
    target,_,_=r92.parse(source);broken=copy.deepcopy(target)
    for i in rng.sample(range(k),depth):
        old=signature(broken)[i];broken=edit(broken,i,rng.choice([j for j in range(len(OPS)) if j!=old]))
    lo,hi={"train":(1,12),"dev":(13,24),"test":(25,45)}[split]
    rows=[];seen=set()
    while len(rows)<32:
        xy=tuple(rng.choice((-1,1))*rng.randint(lo,hi) for _ in range(2))
        if xy in seen:continue
        seen.add(xy)
        y=gate.evaluate(target.body[0].body[0].value,{a:xy[0],b:xy[1]},[gate.MAX_FUEL])
        rows.append((xy,y))
    return broken,target,rows[:8],rows[8:16],rows[16:]

def fixtures(split,seed,n,depth,shapes):
    rng=random.Random(seed);out=[]
    for _ in range(n):
        out.append(fixture(rng,split,depth,rng.choice(shapes)))
    return out

def training_data(rows):
    xs=[];labels=[];masks=[]
    for broken,target,search,_,_ in rows:
        state=broken;desired=signature(target)
        while signature(state)!=desired:
            act=actions(state,search)
            positive=[i for i,(site,op,*_) in enumerate(act) if desired[site]==op]
            # At least one edit on a shortest path; multiple oracle edits may
            # be valid. No final test examples are supplied to training.
            if not positive:raise ValueError("no oracle edit")
            xs.append([a[-1] for a in act]+[[0.]*FEATURES]*(32-len(act)))
            labels.append([float(i in positive) for i in range(32)])
            masks.append([i<len(act) for i in range(32)])
            # Prefer the oracle action giving better observable behavior.
            state=act[max(positive,key=lambda i:(act[i][3][0],-act[i][3][1]))][2]
    return torch.tensor(xs),torch.tensor(labels),torch.tensor(masks,dtype=torch.bool)

@torch.inference_mode()
def solve(m,source,search,validation,depth=3,beam=4,heuristic=False):
    search=r92.check_cases(search);validation=r92.check_cases(validation)
    if {x for x,_ in search}&{x for x,_ in validation}:raise ValueError("overlapping cases")
    if not 1<=depth<=3 or not 1<=beam<=12:raise ValueError("invalid search budget")
    t,name,args=r92.parse(source)
    if not 1<=len(sites(t))<=8:raise ValueError("unsupported operator count")
    if gate.verify(render(t),name,args,search+validation):
        return dict(status="already_correct",evaluated=1)
    frontier=[(t,behavior(t,search))];visited={signature(t)};evaluated=1
    for d in range(1,depth+1):
        pool={}
        for state,before in frontier:
            for i,op,nxt,after,x in actions(state,search,before):
                sig=signature(nxt)
                if sig in visited or sig in pool:continue
                pool[sig]=(nxt,after,x)
        if not pool:break
        values=list(pool.values());evaluated+=len(values)
        if heuristic:
            scores=[a[0]-a[1]-.5*a[3] for _,a,_ in values]
        else:
            m.eval();z=m(torch.tensor([x for _,_,x in values]))
            if not torch.isfinite(z).all():raise ValueError("nonfinite model")
            scores=z.tolist()
        order=sorted(range(len(values)),key=lambda i:scores[i],reverse=True)
        # Only the selected beam reaches the independent validator. No
        # exhaustive fallback or inspection of target signatures at inference.
        selected=[values[i] for i in order[:beam]]
        good=[render(nxt) for nxt,after,_ in selected if after[0]==1 and gate.verify(render(nxt),name,args,search+validation)]
        if len(good)>1:return dict(status="ambiguous_in_beam",evaluated=evaluated,depth=d)
        if good:return dict(status="verified_proposal",source=good[0],evaluated=evaluated,depth=d)
        frontier=[(nxt,after) for nxt,after,_ in selected]
        visited.update(signature(nxt) for nxt,_,_ in selected)
    return dict(status="abstained",evaluated=evaluated)

def measure(m,rows,heuristic=False):
    out=dict(correct=0,wrong=0,abstained=0,already_correct=0,total=len(rows),evaluated=0)
    for broken,target,s,v,blind in rows:
        result=solve(m,render(broken),s,v,heuristic=heuristic)
        out["evaluated"]+=result["evaluated"]
        if result["status"]=="verified_proposal":
            _,name,args=r92.parse(render(broken))
            out["correct" if gate.verify(result["source"],name,args,blind) else "wrong"]+=1
        elif result["status"]=="already_correct":out["already_correct"]+=1
        else:out["abstained"]+=1
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument("--steps",type=int,default=400);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if not 50<=a.steps<=3000 or a.out.exists():p.error("invalid training run")
    torch.set_num_threads(2);torch.manual_seed(93);rng=torch.Generator().manual_seed(9301)
    start=time.monotonic();m=Brain()
    train=sum([fixtures("train",9302+d,128,d,(0,1,2)) for d in (1,2,3)],[])
    dev=sum([fixtures("dev",9312+d,16,d,(0,1,2)) for d in (1,2,3)],[])
    tests={"one":fixtures("test",9321,48,1,(0,1,2)),"two":fixtures("test",9322,48,2,(0,1,2)),
           "three":fixtures("test",9323,48,3,(0,1,2)),"unseen_shape":fixtures("test",9324,48,2,(3,4))}
    x,y,mask=training_data(train);opt=torch.optim.AdamW(m.parameters(),lr=.002)
    a.out.mkdir(parents=True);best=None;bestkey=None;selected=0
    baseline={k:measure(m,v) for k,v in tests.items()}
    heuristic={k:measure(m,v,True) for k,v in tests.items()}
    print("BASELINE",json.dumps({"random":baseline,"heuristic":heuristic}),flush=True)
    for step in range(1,a.steps+1):
        i=torch.randint(len(x),(32,),generator=rng)
        m.train();opt.zero_grad(set_to_none=True)
        z=m(x[i]).masked_fill(~mask[i],-torch.inf)
        # Maximize total probability assigned to shortest-path edits.
        loss=-(torch.logsumexp(z.masked_fill(y[i]==0,-torch.inf),dim=-1)-torch.logsumexp(z,dim=-1)).mean()
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0 or step==a.steps:
            d=measure(m,dev);key=(d["correct"],-d["wrong"],-d["evaluated"])
            if bestkey is None or key>bestkey:
                bestkey=key;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                native.save(dict(architecture="repair93",weights=best),a.out/"candidate.pt")
            print("DEV",step,float(loss.detach()),json.dumps(d),flush=True)
    m.load_state_dict(best)
    result={k:measure(m,v) for k,v in tests.items()}
    # Compare to the non-neural heuristic explicitly; passing a narrow gate
    # does not establish the neural policy is better than the heuristic.
    improvement=sum(v["correct"] for v in result.values())-sum(v["correct"] for v in heuristic.values())
    gate_pass=all(v["wrong"]==0 for v in result.values()) and result["two"]["correct"]>=24 and result["three"]["correct"]>=16 and result["unseen_shape"]["correct"]>=20
    report=dict(architecture="repair93",parameters=sum(p.numel() for p in m.parameters()),steps=a.steps,selected_step=selected,
        baseline=baseline,heuristic=heuristic,results=result,net_correct_over_heuristic=improvement,research_gate=gate_pass,
        checkpoint_sha256=hashlib.sha256((a.out/"candidate.pt").read_bytes()).hexdigest(),seconds=time.monotonic()-start,
        scope="Bounded beam of arithmetic operator replacements; synthetic fixtures; independent blind behavioral checks, not arbitrary software repair.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(report),flush=True)
    return 0 if gate_pass else 1
if __name__=="__main__":raise SystemExit(main())
