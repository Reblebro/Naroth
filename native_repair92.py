#!/usr/bin/env python3
"""Original Seth neural repair ranker, trained locally from scratch.

Scope: standalone pure Python functions with a single return expression.
Enumerates single arithmetic-operator substitutions, learns to rank candidates
from example behavior, and independently checks the proposed repair. No external
model, generated-code execution, network, or writes to project files.
"""
import argparse,ast,copy,difflib,hashlib,json,math,random,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
import code_gate69 as gate
import native

OPS=(ast.Add,ast.Sub,ast.Mult,ast.Mod,ast.FloorDiv)
SYMBOLS=("+","-","*","%","//")
FEATURES=5
MAX_CANDIDATES=33

def parse(source):
    if not isinstance(source,str) or len(source)>4096:raise ValueError("source too large")
    t=ast.parse(source)
    if len(t.body)!=1 or type(t.body[0]) is not ast.FunctionDef:raise ValueError("one standalone function required")
    f=t.body[0];a=f.args
    if f.decorator_list or f.returns or f.type_comment or getattr(f,"type_params",[]) or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or any(x.annotation for x in a.args):
        raise ValueError("plain function signature required")
    names=[x.arg for x in a.args]
    if len(names)!=2 or len(f.body)!=1 or type(f.body[0]) is not ast.Return:raise ValueError("two arguments and one return required")
    if sum(1 for _ in ast.walk(t))>gate.MAX_NODES:raise ValueError("source complexity")
    gate.validate_expression(f.body[0].value,set(names))
    return t,f.name,names

def candidates(source):
    t,name,args=parse(source)
    original=ast.unparse(t)+"\n"
    result=[original]
    count=sum(type(n) is ast.BinOp and type(n.op) in OPS for n in ast.walk(t))
    if count>8:raise ValueError("too many operator sites")
    for i in range(count):
        for op in OPS:
            other=copy.deepcopy(t)
            nodes=[n for n in ast.walk(other) if type(n) is ast.BinOp and type(n.op) in OPS]
            if type(nodes[i].op) is op:continue
            nodes[i].op=op()
            result.append(ast.unparse(other)+"\n")
    return list(dict.fromkeys(result))

def check_cases(cases):
    if not isinstance(cases,(list,tuple)) or not 4<=len(cases)<=64:raise ValueError("4 to 64 cases required")
    seen=set();out=[]
    for pair in cases:
        if len(pair)!=2:raise ValueError("expected input and output pair")
        xy,y=pair
        if len(xy)!=2 or any(type(v)!=int or abs(v)>10000 for v in xy) or type(y)!=int or abs(y)>gate.MAX_INT:
            raise ValueError("bounded integer cases required")
        key=tuple(xy)
        if key in seen:raise ValueError("duplicate inputs")
        seen.add(key);out.append((key,y))
    return out

def features(source,cases):
    t,name,args=parse(source);expr=t.body[0].body[0].value
    equal=invalid=0;errs=[];signed=[]
    for values,expected in cases:
        try:
            actual=gate.evaluate(expr,dict(zip(args,values)),[gate.MAX_FUEL])
            if type(actual)!=int:raise ValueError("not integer")
            err=actual-expected;equal+=err==0
            v=math.log1p(abs(err))/16
            errs.append(v);signed.append(math.copysign(v,err))
        except (ValueError,TypeError,ArithmeticError,KeyError,IndexError):
            invalid+=1;errs.append(1.);signed.append(0.)
    n=len(cases)
    return [equal/n,sum(errs)/n,max(errs),invalid/n,sum(signed)/n]

class Brain(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(FEATURES,32),nn.SiLU(),nn.Linear(32,32),nn.SiLU(),nn.Linear(32,1))
    def forward(self,x):return self.net(x).squeeze(-1)

def unique_label(cs,cases):
    matches=[i for i,c in enumerate(cs) if features(c,cases)[0]==1.]
    return matches[0] if len(matches)==1 else None

def synth(rng,split,nested):
    # Entirely synthetic, disjoint integer ranges and identifier pools.
    names={"train":("f","a","b"),"dev":("compute","left","right"),"test":("measure","first","second")}
    name,a,b=names[split]
    op=rng.randrange(len(OPS));bad=rng.choice([i for i in range(len(OPS)) if i!=op])
    outer=rng.choice(("+","-"))
    def source(symbol):
        expr=f"{a} {symbol} {b}"
        if nested:expr=f"({expr}) {outer} {a}"
        return f"def {name}({a}, {b}):\n    return {expr}\n"
    target=source(SYMBOLS[op]);broken=source(SYMBOLS[bad])
    t,_,args=parse(target);expr=t.body[0].body[0].value
    lo,hi={"train":(2,12),"dev":(13,20),"test":(21,80)}[split]
    rows=[];seen=set()
    while len(rows)<16:
        xy=tuple(rng.choice((-1,1))*rng.randint(lo,hi) for _ in range(2))
        if xy in seen:continue
        seen.add(xy)
        val=gate.evaluate(expr,dict(zip(args,xy)),[gate.MAX_FUEL])
        rows.append((xy,val))
    return broken,rows[:8],rows[8:]

def examples(split,seed,n,nested):
    rng=random.Random(seed);out=[]
    for _ in range(n*20):
        src,search,validation=synth(rng,split,nested)
        cs=candidates(src);label=unique_label(cs,search)
        if label is not None and label!=0 and gate.verify(cs[label],*parse(src)[1:],validation):
            out.append((src,search,validation))
            if len(out)==n:return out
    raise ValueError("insufficient identifiable examples")

def dataset(rows):
    xs=[];ys=[]
    for src,search,validation in rows:
        cs=candidates(src);label=unique_label(cs,search)
        fs=[features(c,search) for c in cs]
        xs.append(fs+[[0.]*FEATURES]*(MAX_CANDIDATES-len(fs)))
        ys.append((label,len(fs)))
    return torch.tensor(xs,dtype=torch.float32),torch.tensor([y[0] for y in ys]),torch.arange(MAX_CANDIDATES)[None,:]<torch.tensor([y[1] for y in ys])[:,None]

@torch.inference_mode()
def propose(m,source,search,validation):
    search=check_cases(search);validation=check_cases(validation)
    if {x for x,_ in search}&{x for x,_ in validation}:raise ValueError("search and validation inputs overlap")
    cs=candidates(source);_,name,args=parse(source)
    if gate.verify(cs[0],name,args,search+validation):return dict(status="already_correct",neural=False)
    label=unique_label(cs,search)
    if label is None or label==0:return dict(status="ambiguous_or_unsupported",neural=False)
    m.eval();scores=m(torch.tensor([features(c,search) for c in cs],dtype=torch.float32))
    if not torch.isfinite(scores).all():raise ValueError("nonfinite scores")
    index=int(scores.argmax())
    # Neural selection must agree with independent checks. No symbolic fallback.
    if index!=label or not gate.verify(cs[index],name,args,search+validation):
        return dict(status="abstained",neural=True)
    return dict(status="verified_proposal",neural=True,source=cs[index],candidate_count=len(cs),search_cases=len(search),validation_cases=len(validation))

def measure(m,rows):
    count=0;wrong=0
    for src,s,v in rows:
        r=propose(m,src,s,v)
        if r["status"]=="verified_proposal":count+=1
        elif r["status"] not in ("abstained","ambiguous_or_unsupported"):wrong+=1
    return dict(correct=count,total=len(rows),wrong=wrong)

def train(steps,threads,out):
    if out.exists():raise ValueError("output exists; choose a new directory")
    torch.set_num_threads(threads);torch.manual_seed(92);rng=torch.Generator().manual_seed(9201)
    start=time.monotonic()
    train=examples("train",9202,192,False)+examples("train",9203,192,True)
    dev=examples("dev",9204,32,False)+examples("dev",9205,32,True)
    test=examples("test",9206,64,False);nested=examples("test",9207,64,True)
    x,y,mask=dataset(train);m=Brain();opt=torch.optim.AdamW(m.parameters(),lr=.003)
    base={"single":measure(m,test),"nested":measure(m,nested)}
    print("BASELINE",json.dumps(base),flush=True)
    out.mkdir(parents=True);best=None;key=None;selected=0
    for step in range(1,steps+1):
        idx=torch.randint(len(x),(32,),generator=rng)
        m.train();opt.zero_grad(set_to_none=True)
        z=m(x[idx]).masked_fill(~mask[idx],-torch.inf)
        l=F.cross_entropy(z,y[idx])
        if not torch.isfinite(l):raise ValueError("nonfinite loss")
        l.backward();opt.step()
        if step%25==0 or step==steps:
            d=measure(m,dev);k=(d["correct"],-d["wrong"],-float(l.detach()))
            if key is None or k>key:
                key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                native.save(dict(architecture="repair92",weights=best),out/"repair.pt")
            print("TRAIN",json.dumps({"step":step,"steps":steps,"progress":round(100*step/steps),"loss":round(float(l.detach()),5),"dev":d}),flush=True)
    m.load_state_dict(best)
    result={"single":measure(m,test),"nested":measure(m,nested)}
    passed=all(g["correct"]>=60 and g["wrong"]==0 for g in result.values())
    report=dict(architecture="repair92",parameters=sum(p.numel() for p in m.parameters()),steps=steps,selected_step=selected,baseline=base,results=result,research_gate=passed,seconds=time.monotonic()-start,
                checkpoint_sha256=hashlib.sha256((out/"repair.pt").read_bytes()).hexdigest(),scope="Synthetic identifiable arithmetic operator repairs, deterministic candidate enumeration and independent finite-case checks")
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(report),flush=True)
    return passed

def load_approved(directory):
    raw=(directory/"repair.pt").read_bytes()
    if len(raw)>1024*1024:raise ValueError("checkpoint too large")
    report=json.loads((directory/"report.json").read_text())
    if report.get("research_gate") is not True or report.get("architecture")!="repair92" or report.get("checkpoint_sha256")!=hashlib.sha256(raw).hexdigest():raise ValueError("unapproved checkpoint")
    import io
    c=torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)
    if c["architecture"]!="repair92":raise ValueError("wrong architecture")
    m=Brain();m.load_state_dict(c["weights"],strict=True);return m

def save_proposal(m,src,search,validation,out,label):
    r=propose(m,src,search,validation)
    out.mkdir(parents=True,exist_ok=False)
    if r["status"]=="verified_proposal":
        candidate=r.pop("source")
        (out/"candidate.py").write_text(candidate)
        patch="".join(difflib.unified_diff(src.splitlines(True),candidate.splitlines(True),fromfile="a/"+label,tofile="b/"+label))
        (out/"changes.patch").write_text(patch)
    (out/"proposal.json").write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps(r,indent=2),flush=True)
    return r["status"]=="verified_proposal"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    t=sub.add_parser("train");t.add_argument("--out",type=Path,required=True);t.add_argument("--steps",type=int,default=250);t.add_argument("--threads",type=int,default=2)
    d=sub.add_parser("demo");d.add_argument("--model",type=Path,required=True);d.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("repair");r.add_argument("--model",type=Path,required=True);r.add_argument("--source",type=Path,required=True);r.add_argument("--cases",type=Path,required=True);r.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.cmd=="train":
        if not 25<=a.steps<=3000 or not 1<=a.threads<=8:p.error("invalid training budget")
        return 0 if train(a.steps,a.threads,a.out) else 1
    torch.set_num_threads(2);m=load_approved(a.model)
    if a.cmd=="demo":
        src="def score(x, y):\n    return (x - y) * x\n"
        search=[((x,y),(x+y)*x) for x,y in ((3,2),(4,7),(-5,8),(8,-4))]
        validation=[((x,y),(x+y)*x) for x,y in ((31,19),(-27,12),(9,-32),(-24,-6))]
        return 0 if save_proposal(m,src,search,validation,a.out,"demo.py") else 1
    with a.source.open("rb") as f:src=f.read(4097).decode()
    with a.cases.open("rb") as f:raw=f.read(65537)
    if len(raw)>65536:p.error("cases too large")
    d=json.loads(raw)
    return 0 if save_proposal(m,src,d["search"],d["validation"],a.out,a.source.name) else 1
if __name__=="__main__":raise SystemExit(main())
