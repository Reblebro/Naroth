"""Praxis: original native constructive supervision and learned causal copying.
No final reserve import. Experimental weights only.
"""
import argparse,ast,collections,hashlib,itertools,json,math,random,re,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
import native,multiplicity99 as m
import cognition_train97 as prev
import naroth_train98 as old

ROOT=Path(__file__).resolve().parent
PLAN=ROOT/"praxis/plan.json"
ARMS=("generative","copy","contrast")
FAMILIES=("arithmetic","construction","code","retrieval","planning","dialogue")
SOURCES=("praxis100.py","praxis_worker100.py","praxis/plan.json","native.py","settings.py","multiplicity99.py","multiplicity/plan.json","cognition_train97.py","naroth_train98.py","multiplicity_worker99.py","retrieval-train.jsonl")
def require(ok,reason):m.require(ok,reason)
def plan():
    p=m.load(PLAN)
    require(p["format"]=="naroth-praxis-v1" and p["strategies"]==list(ARMS) and p["steps"]==900 and p["threads"]==2 and p["wall_seconds"]==540 and p["ram_mib"]==4096,"plan bounds")
    return p

class CopySeth(native.Seth):
    """Learn a causal token-copy bias, without retrieval or a symbolic solver.
    Zero initial gate preserves every parent logit. Byte IDs stay unchanged.
    """
    def __init__(self,**cfg):
        super().__init__(**cfg);d=cfg["dim"]
        self.copy_query=nn.Linear(d,32,bias=False);self.copy_key=nn.Linear(d,32,bias=False)
        self.copy_gate=nn.Linear(d,1)
        nn.init.zeros_(self.copy_gate.weight);nn.init.zeros_(self.copy_gate.bias)
    def forward(self,x):
        h=self.norm(self.blocks(self.emb(x)+self.pos(torch.arange(x.shape[1],device=x.device))))
        z=self.head(h);t=x.shape[1]
        s=self.copy_query(h)@self.copy_key(h).transpose(1,2)/math.sqrt(32)
        causal=torch.ones(t,t,dtype=torch.bool,device=x.device).tril()
        s=s.masked_fill(~(causal[None] & (x[:,None,:]!=native.PAD)),torch.finfo(s.dtype).min)
        att=s.softmax(-1);probs=torch.zeros_like(z)
        probs.scatter_add_(2,x[:,None,:].expand(-1,t,-1),att)
        return z+4*self.copy_gate(h).tanh()*torch.log1p(native.VOCAB*probs)
    def last_logits(self,x):return self(x)[:,-1]

def expand(parent):
    net=CopySeth(**parent.config)
    missing,unexpected=net.load_state_dict(parent.state_dict(),strict=False)
    require(set(missing)=={"copy_query.weight","copy_key.weight","copy_gate.weight","copy_gate.bias"} and not unexpected,"migration shape")
    parent.eval();net.eval();g=torch.Generator().manual_seed(1000705)
    with torch.no_grad():
        errors=[]
        for t in (1,16,96,192):
            x=torch.randint(0,256,(2,t),generator=g);x[:,0]=native.BOS
            errors.append(float((parent(x)-net(x)).abs().max()))
        require(max(errors)<1e-6,"copy migration changed logits")
        prompt="GET a=2;b=5;?b="
        require(parent.generate_baseline(prompt,12)==net.generate_baseline(prompt,12),"copy migration changed generation")
    return net,max(errors)

def load_model(path,sha=None,architecture=None):
    path=Path(path);require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=plan()["checkpoint_limit"],"checkpoint size")
    if sha:require(m.digest(path)==sha,"checkpoint digest")
    c=torch.load(path,map_location="cpu",weights_only=True)
    require(c["config"]==m.PARENT_CONFIG,"configuration")
    arch=c.get("architecture","byte")
    require(arch in ("byte","copy") and (architecture is None or arch==architecture),"architecture")
    net=(CopySeth if arch=="copy" else native.Seth)(**c["config"]);net.load_state_dict(c["model"],strict=True)
    require(all(torch.isfinite(p).all() for p in net.parameters()),"nonfinite model")
    return net,c

def construct_row(f,prompt,answer,kind="literal",**extra):
    return dict(family=f,prompt=prompt,answer=answer,kind=kind,**extra)
def code_row(prompt,a,b,op):
    inputs=[-7,-2,0,3,11]
    if op=="add":answer=f"x+{b}";expected=[x+b for x in inputs]
    elif op=="mul":answer=f"x*{a}";expected=[x*a for x in inputs]
    elif op=="muladd":answer=f"x*{a}+{b}";expected=[x*a+b for x in inputs]
    else:answer=f"x*{a}-{b}";expected=[x*a-b for x in inputs]
    return construct_row("code",prompt,answer,"code",inputs=inputs,expected=expected)

def guard_eval(expr,environment):
    require(len(expr)<=160,"guard size");root=ast.parse(expr,mode="eval")
    require(sum(1 for _ in ast.walk(root))<=48,"guard nodes")
    def run(n):
        if type(n) is ast.Name and n.id in environment:return environment[n.id]
        if type(n) is ast.Constant and type(n.value) in (int,str,bool) and len(str(n.value))<=64:return n.value
        if type(n) is ast.Call and type(n.func) is ast.Name and n.func.id=="len" and len(n.args)==1 and not n.keywords:
            return len(run(n.args[0]))
        if type(n) is ast.Subscript and type(n.slice) is ast.Constant and type(n.slice.value) is int and 0<=n.slice.value<=16:
            return run(n.value)[n.slice.value]
        if type(n) is ast.BoolOp and type(n.op) is ast.And:return all(run(x) for x in n.values)
        if type(n) is ast.BoolOp and type(n.op) is ast.Or:return any(run(x) for x in n.values)
        if type(n) is ast.Compare and len(n.ops)==len(n.comparators)==1:
            a,b=run(n.left),run(n.comparators[0]);op=type(n.ops[0])
            if op is ast.Eq:return a==b
            if op is ast.In:return a in b
            if op is ast.GtE:return a>=b
        raise ValueError("guard syntax")
    return run(root.body)
def grade(row,answer):
    if row["kind"]!="guard":return m.grade(row,answer)
    try:
        values=[guard_eval(answer.strip(),env) for env in row["inputs"]]
        good=all(type(x) is bool for x in values) and values==row["expected"]
        return dict(correct=good,syntax=True,constraint=all(type(x) is bool for x in values),outcome=good)
    except (ValueError,SyntaxError,IndexError,TypeError,ZeroDivisionError):
        return dict(correct=False,syntax=False,constraint=False,outcome=False)
def guard_row(prompt,n,marker):
    fields=["v"]*n;fields[-1]=marker
    return construct_row("code",prompt,f"len(fields)=={n} and fields[{n-1}]=='{marker}'","guard",
      inputs=[{"fields":x} for x in (fields,fields[:-1]+["wrong"],fields+["extra"],fields[:-1],["other"]*n)],expected=[True,False,False,False,False])

def pairs(split):
    """Bounded, paired inputs with changed correct outputs, no constant targets.
    Dev uses longer chains, distinct operations and independently worded tasks.
    """
    require(split in ("train","dev"),"split");dev=split=="dev"
    rng=random.Random(plan()["dev_seed" if dev else "train_seed"])
    result=[];seen=set();stats={}
    for f in FAMILIES:
        need=4 if dev else 128;added=0
        for attempt in range(30000):
            if added==need:break
            a=rng.randint(1,9);b=rng.randint(1,9);c=rng.randint(1,5);alt=1+b%9
            style=rng.randrange(6)
            if f=="arithmetic":
                op=rng.choice(("add","sub","mul")) if not dev else "chain"
                def row(v):
                    if dev:
                        p=f"CALC {a}-{v}+{c}=" if style%2==0 else f"Begin at {a}; subtract {v}, add {c}. Answer:"
                        return construct_row(f,p,str(a-v+c))
                    symbol={"add":"+","sub":"-","mul":"*"}[op];ans={"add":a+v,"sub":a-v,"mul":a*v}[op]
                    p=(f"CALC {a}{symbol}{v}=",f"Compute {a}{symbol}{v}:",f"Result of {a}{symbol}{v}:",f"{a}{symbol}{v} equals",f"Math {a} {symbol} {v}:",f"Evaluate {a}{symbol}{v} =")[style]
                    return construct_row(f,p,str(ans))
                r,s=row(b),row(alt)
            elif f=="construction":
                digit=a;cnt=(7 if style%2==0 else 9) if dev else (2+2*(b%3))
                def row(n):
                    templates=(f"MAKE {digit} count {n}; use +:",f"Join {n} copies of {digit} by +:",f"Use {digit} exactly {n} times with plus:",f"Expression: {n} digits {digit}, addition only:",f"SUM {n} of {digit}; show terms:",f"Construct {digit*n} with {n} copies of {digit} and +:")
                    p=f"Use only digit {digit}, exactly {n} occurrences; join with +:" if dev else templates[style]
                    return construct_row(f,p,"+".join([str(digit)]*n),"construct",digit=digit,count=n,target=digit*n)
                r,s=row(cnt),row(cnt+1)
            elif f=="code":
                variant=rng.randrange(6)
                op="muladd" if dev else ("add" if style==0 else "mul" if style==1 else "muladd")
                def row(v):
                    if not dev and style==5:
                        n=2+a%5;marker=rng_marker[v-1]
                        p=(f"Python guard: fields length {n}, last token '{marker}'. Expr:" if variant%2==0 else f"Validate fields: exactly {n} entries, entry {n-1} is '{marker}'. Return condition:")
                        return guard_row(p,n,marker)
                    if not dev and style==4:
                        phrase=phrases[(a-1)*9+v-1]
                        p=(f"Python condition: text s contains '{phrase}':" if variant%2==0 else f"Return membership test for '{phrase}' in variable s:")
                        return construct_row(f,p,repr(phrase)+" in s","guard",inputs=[{"s":phrase},{"s":"prefix "+phrase+" suffix"},{"s":"other"}],expected=[True,True,False])
                    if dev:p=f"Return the Python formula: scale x by {a}, increase by {v}:"
                    elif op=="add":p=(f"CODE add {v}; x:",f"Python expression adding {v} to x:",f"Formula: increase x by {v}:")[variant%3]
                    elif op=="mul":p=(f"CODE mul {v}; x:",f"Python expression multiplying x by {v}:",f"Formula: scale x by {v}:")[variant%3]
                    else:p=(f"CODE mul {a} add {v}; x:",f"Python: multiply x by {a}, add {v}. Expression:",f"Return x scaled by {a} plus {v}:",f"Formula for {a} times x, then add {v}:",f"Compute {a} times x plus {v}; code only:",f"Expression x times {a} then +{v}:")[variant]
                    return code_row(p,v if op=="mul" else a,v,op)
                rng_marker=("red","xy","end","go","abc","tag","ok","off","yes")
                phrases=[x+" "+y for x in ("invalid","missing","bad","unexpected","failed","unreadable","empty","unknown","broken") for y in ("token","record","value","entry","header","key","name","state","field")]
                r,s=row(b),row(alt)
            elif f=="retrieval":
                names=rng.sample(list("abcdefghjklmnpqrstuvwxyz"),3)
                names=[("v" if dev else "")+x for x in names];target=rng.randrange(3);vals=[str(rng.randint(0,9)) for _ in names]
                def row(v):
                    vs=list(vals);vs[target]=str(v);key=names[target]
                    if dev:p="Lookup "+", ".join(k+":"+z for k,z in zip(names,vs))+f"; read {key}:"
                    elif style%2==0:p="GET "+";".join(k+"="+z for k,z in zip(names,vs))+f";?{key}="
                    else:p="Map "+", ".join(k+"="+z for k,z in zip(names,vs))+f". Value of {key}:"
                    return construct_row(f,p,str(v))
                r,s=row(b),row(alt)
            elif f=="planning":
                names=rng.sample(list("ABCDEFGHJKLMNPQRSTUV"),4 if dev else 3)
                def row(order):
                    edges=list(zip(order[1:],order));rng2=random.Random(style);rng2.shuffle(edges)
                    if dev:p="; ".join(k+" needs "+v for k,v in edges)+". Give order, comma separated:"
                    elif style%2==0:p="ORDER "+",".join(k+">"+v for k,v in edges)+"; first to last:"
                    else:p="; ".join(k+" requires "+v for k,v in edges)+". Order with commas:"
                    return construct_row(f,p,",".join(order))
                r,s=row(names),row([names[1],names[0]]+names[2:])
            else:
                key=("v" if dev else "")+rng.choice(list("abcdefghjklmnpqrstuvwxyz"))
                values=["red","blue","green","open","closed","ready","blocked","0","1","2","3","4","5","6","7","8","9","unknown"]
                oldval,newval,altval=rng.sample(values,3)
                def row(v):
                    if dev:p=f"Earlier {key}: {oldval}. Revised record {key}: {v}. What is current:"
                    elif style%2==0:p=f"STATE {key}={oldval}; UPDATE {key}={v}; query {key}:"
                    else:p=f"Record {key} was {oldval}. Now {key} is {v}. Current {key}:"
                    return construct_row(f,p,v)
                r,s=row(newval),row(altval)
            keys={r["prompt"],s["prompt"]}
            if len(keys)!=2 or keys&seen or r["answer"]==s["answer"]:continue
            if not all(grade(x,x["answer"])["correct"] for x in (r,s)):raise ValueError("invalid authored target")
            for j,x in enumerate((r,s)):x["id"]=f"{split}-{f}-{added}-{j}"
            result.append((r,s));seen|=keys;added+=1
        require(added==need,f"finite capacity {split} {f}: {added}/{need}")
        stats[f]=added
    return result

def datasets():
    tr,dv=pairs("train"),pairs("dev")
    a={r["prompt"] for pair in tr for r in pair};b={r["prompt"] for pair in dv for r in pair}
    require(len(a)==2*len(tr) and len(b)==2*len(dv) and not a&b,"cross split duplicate")
    return tr,dv
def dataset_stats(pairs_):
    rows=[r for pair in pairs_ for r in pair];counts=collections.Counter(r["answer"] for r in rows)
    groups={}
    for f in FAMILIES:
        c=collections.Counter(r["answer"] for r in rows if r["family"]==f);n=sum(c.values())
        groups[f]=dict(rows=n,distinct=len(c),entropy_bits=-sum(v/n*math.log2(v/n) for v in c.values()),majority=max(c.values())/n)
    return dict(rows=len(rows),pairs=len(pairs_),families=groups,distinct_answers=len(counts),sha256=m.objhash(pairs_))

def packed(pairs_,ctx):
    rows=[r for pair in pairs_ for r in pair];xs=[];ys=[];positions=[];targets=[]
    for r in rows:
        prefix=[native.BOS]+native.encode(r["prompt"]);tail=native.encode(r["answer"])+[native.EOS]
        require(native.decode(tail[:-1])==r["answer"] and len(prefix)+len(tail)-1<=ctx,"tokenization/truncation")
        ids=prefix+tail;xs.append(ids[:-1]);ys.append([-100]*(len(prefix)-1)+tail);positions.append(len(prefix)-1);targets.append(tail)
    n=max(map(len,xs));x=torch.tensor([r+[native.PAD]*(n-len(r)) for r in xs]);y=torch.tensor([r+[-100]*(n-len(r)) for r in ys])
    contrasts=[]
    for i in range(0,len(rows),2):
        j=next(k for k,(a,b) in enumerate(zip(targets[i],targets[i+1])) if a!=b)
        contrasts.extend(((i,positions[i]+j,targets[i][j],targets[i+1][j]),(i+1,positions[i+1]+j,targets[i+1][j],targets[i][j])))
    return x,y,contrasts
def target_loss(net,batch,contrast=False):
    x,y,c=batch;z=net(x)
    losses=F.cross_entropy(z.transpose(1,2),y,ignore_index=-100,reduction="none")
    base=(losses.sum(1)/(y!=-100).sum(1)).mean()
    if contrast:
        i,j,a,b=torch.tensor(c).T
        margin=F.softplus(1.-(z[i,j,a]-z[i,j,b])).mean()
        return base+.30*margin,base
    return base,base

@torch.inference_mode()
def generate(net,rows,budget=40,batch=8):
    net.eval();results=[]
    for start in range(0,len(rows),batch):
        sub=rows[start:start+batch];ids=[[native.BOS]+native.encode(r["prompt"]) for r in sub]
        require(all(len(x)+budget<=net.config["context"] for x in ids),"generation would truncate")
        answers=[[] for _ in sub];stops=["budget"]*len(sub)
        for _ in range(budget):
            length=max(map(len,ids));x=torch.tensor([v+[native.PAD]*(length-len(v)) for v in ids])
            z=net(x)[torch.arange(len(ids)),torch.tensor([len(v)-1 for v in ids])].clone()
            require(torch.isfinite(z).all(),"nonfinite output")
            z[:,native.PAD]=z[:,native.BOS]=-float("inf")
            for i,t in enumerate(z.argmax(-1).tolist()):
                if stops[i]!="budget":continue
                if t in (native.EOS,10):stops[i]="eos" if t==native.EOS else "newline"
                else:ids[i].append(t);answers[i].append(t)
            if all(s!="budget" for s in stops):break
        for row,tokens,stop in zip(sub,answers,stops):
            ans=native.decode(tokens);score=grade(row,ans)
            results.append(dict(id=row["id"],family=row["family"],answer=ans,stop=stop,**score))
    return results
def summarize(results):
    groups={f:sum(r["correct"] for r in results if r["family"]==f) for f in FAMILIES}
    return dict(correct=sum(groups.values()),total=len(results),groups=groups,represented=sum(n>0 for n in groups.values()),
      syntax=sum(r["syntax"] for r in results),constraint=sum(r["constraint"] for r in results),outcome=sum(r["outcome"] for r in results),
      eos=sum(r["stop"]=="eos" for r in results),budget_stop=sum(r["stop"]=="budget" for r in results),details=results)
def development(net,dv,choices,rv):
    rows=[r for pair in dv for r in pair];times=[];scores=[]
    for _ in range(3):
        start=time.monotonic();out=generate(net,rows);times.append(time.monotonic()-start);scores.append(out)
    require(scores[0]==scores[1]==scores[2],"nondeterministic generation")
    result=summarize(scores[0]);result["paired"]=sum(a["correct"] and b["correct"] for a,b in zip(scores[0][::2],scores[0][1::2]))
    result["changed"]=sum(a["answer"]!=b["answer"] for a,b in zip(scores[0][::2],scores[0][1::2]))
    result["median_seconds"]=sorted(times)[1]
    result["choice"]=old.dev(net,choices,net.config["context"])["correct_both"]
    result["replay_loss"]=prev.replay_loss(net,rv,net.config["context"])
    return result
def eligible(x,b):
    return (x["correct"]>=b["correct"]+2 and all(x["groups"][g]>=b["groups"][g] for g in ("code","dialogue"))
      and x["choice"]>=b["choice"]-12 and x["replay_loss"]<=b["replay_loss"]+.30 and x["median_seconds"]<=3*b["median_seconds"]+1)
def rank(x,parameters,arm):
    return (-x["correct"],-x["represented"],-x["paired"],-x["choice"],parameters,arm)
def stable(x):return {k:v for k,v in x.items() if k not in ("median_seconds","replay_loss")}
def manifest(arm,commit,run):
    p=plan();require(arm in ARMS and re.fullmatch("[a-f0-9]{40}",commit) and re.fullmatch("[0-9]+",run),"manifest id")
    tr,dv=datasets()
    return dict(format="naroth-praxis-worker-v1",id=p["id"]+"-"+arm,arm=arm,commit=commit,run=run,parent_sha256=p["parent_sha256"],
      seed=p["seed"],steps=p["steps"],threads=p["threads"],wall_seconds=p["wall_seconds"],ram_mib=p["ram_mib"],
      sources={x:m.digest(ROOT/x) for x in SOURCES},train_sha256=m.objhash(tr),dev_sha256=m.objhash(dv),outputs=["candidate.pt","resume.pt","receipt.json"])
def check_manifest(path,arm,commit,run):
    got=m.load(path);require(got==manifest(arm,commit,run),"invalid worker manifest");return got
