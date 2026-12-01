"""Logos experimental learned composition. No reserve access, no solver at inference."""
import argparse,collections,hashlib,json,math,random,re,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
import native,praxis100 as p,multiplicity99 as m,cognition_train97 as prev,naroth_train98 as old

ROOT=Path(__file__).resolve().parent
ARMS=("control","binding","state")
FAMILIES=p.FAMILIES
require=m.require
def plan():
    cfg=m.load(ROOT/"logos/plan.json")
    require(cfg["id"]=="logos-101" and cfg["arms"]==list(ARMS) and cfg["steps"]==900 and cfg["interval"]==300 and cfg["threads"]==2 and cfg["wall_seconds"]==540 and cfg["ram_mib"]==4096,"plan")
    return cfg
class Logos(p.CopySeth):
    def __init__(self,arm,**cfg):
        super().__init__(**cfg);require(arm in ARMS,"architecture");self.arm=arm;d=cfg["dim"];r=24
        self.role=nn.Embedding(8,r)
        self.rel_q=nn.Linear(d,r,bias=False);self.rel_k=nn.Linear(d,r,bias=False);self.rel_v=nn.Linear(d,r,bias=False)
        self.rel_out=nn.Linear(r,d,bias=False);nn.init.zeros_(self.rel_out.weight)
        types=torch.zeros(native.VOCAB,dtype=torch.long)
        for i in range(256):
            c=chr(i)
            types[i]=1 if 48<=i<=57 else 2 if 65<=i<=90 or 97<=i<=122 else 3 if c in "=:" else 4 if c in "+-*/<>!" else 5 if c in ",;()[]" else 6 if c.isspace() else 0
        types[256:]=7;self.register_buffer("roles",types,persistent=False)
    def forward(self,x):
        h=self.norm(self.blocks(self.emb(x)+self.pos(torch.arange(x.shape[1],device=x.device))))
        r=self.role(self.roles[x]);q=self.rel_q(h)+r;k=self.rel_k(h)+r;v=self.rel_v(h)
        if self.arm=="control":u=(q*k).sigmoid()*v
        elif self.arm=="binding":
            # The attention weights are learned; only lexical token roles are supplied.
            u=F.scaled_dot_product_attention(q[:,None],k[:,None],v[:,None],is_causal=True)[:,0]
        else:
            g=k.sigmoid();u=q.tanh()*(g*v).cumsum(1)/(g.cumsum(1)+1e-6)
        h=h+self.rel_out(u);z=self.head(h);t=x.shape[1]
        scores=self.copy_query(h)@self.copy_key(h).transpose(1,2)/math.sqrt(32)
        causal=torch.ones(t,t,dtype=torch.bool,device=x.device).tril()
        scores=scores.masked_fill(~(causal[None] & (x[:,None,:]!=native.PAD)),torch.finfo(scores.dtype).min)
        probs=torch.zeros_like(z);probs.scatter_add_(2,x[:,None,:].expand(-1,t,-1),scores.softmax(-1))
        return z+4*self.copy_gate(h).tanh()*torch.log1p(native.VOCAB*probs)
    def last_logits(self,x):return self(x)[:,-1]
def expand(parent,arm):
    net=Logos(arm,**parent.config);missing,unexpected=net.load_state_dict(parent.state_dict(),strict=False)
    require(set(missing)=={"role.weight","rel_q.weight","rel_k.weight","rel_v.weight","rel_out.weight"} and not unexpected,"migration keys")
    net.eval();parent.eval();g=torch.Generator().manual_seed(1010805)
    with torch.no_grad():
        errors=[]
        for n in (1,17,96,192):
            x=torch.randint(0,256,(2,n),generator=g);x[:,0]=native.BOS
            errors.append(float((parent(x)-net(x)).abs().max()))
        require(max(errors)<1e-6,"migration logits")
        require(parent.generate_baseline("a=2;b=5;read b:",12)==net.generate_baseline("a=2;b=5;read b:",12),"migration generation")
    return net,max(errors)
def load(path,sha=None):
    path=Path(path);require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=8*1024*1024,"checkpoint size")
    if sha:require(m.digest(path)==sha,"checkpoint digest")
    c=torch.load(path,map_location="cpu",weights_only=True)
    if c.get("architecture")!="logos":return p.load_model(path,sha)
    require(c["config"]==m.PARENT_CONFIG and c["arm"] in ARMS,"model config")
    net=Logos(c["arm"],**c["config"]);net.load_state_dict(c["model"],strict=True)
    require(all(torch.isfinite(x).all() for x in net.parameters()),"finite");return net,c

def topo(nodes,edges):
    require(1<=len(nodes)<=12 and len(set(nodes))==len(nodes) and all(re.fullmatch("[A-Z]",n) for n in nodes),"plan nodes")
    require(len(edges)<=64 and all(a in nodes and b in nodes for a,b in edges),"plan edges")
    remaining=set(nodes);out=[]
    while remaining:
        ready=sorted(n for n in remaining if all(b!=n or a not in remaining for a,b in edges))
        if not ready:return None
        out.append(ready[0]);remaining.remove(ready[0])
    return out
def grade(row,text,stop="eos"):
    if row["kind"]=="plan":
        s=text.strip();nodes=row["nodes"];edges=row["edges"];possible=topo(nodes,edges)
        if possible is None:good=s=="impossible";r=dict(correct=good,syntax=good,constraint=good,outcome=good)
        else:
            parts=s.split(",");syntax=all(re.fullmatch("[A-Z]",z) for z in parts);constraint=syntax and len(parts)==len(nodes) and set(parts)==set(nodes)
            outcome=constraint and all(parts.index(a)<parts.index(b) for a,b in edges);r=dict(correct=outcome,syntax=syntax,constraint=constraint,outcome=outcome)
    else:r=p.grade(row,text)
    r["correct"]=bool(r["correct"] and stop!="budget");return r
def row(f,prompt,answer,kind="literal",**kw):return dict(family=f,prompt=prompt,answer=answer,kind=kind,**kw)
def pairs(split):
    cfg=plan();dev=split=="dev";require(split in ("train","dev"),"split");rng=random.Random(cfg["dev_seed" if dev else "train_seed"])
    out=[];seen=set();names="wxyz" if dev else "abcdefghijklmnopqrstuv"
    for f in FAMILIES:
        need=4 if dev else 256;count=0
        for attempt in range(60000):
            if count==need:break
            a,b,c=[rng.randint(1,9) for _ in range(3)];alt=1+b%9;n=rng.sample(list(names),3);style=rng.randrange(6)
            if f=="arithmetic":
                def make(v):
                    op="*" if dev or style%3==0 else "+" if style%3==1 else "-"
                    val=(a+v)*c if op=="*" else a+v+c if op=="+" else a+v-c
                    expr=f"({n[0]}+{n[1]}){op}{n[2]}"
                    prompt=f"Given {n[0]}:{a}, {n[1]}:{v}, {n[2]}:{c}. Evaluate {expr}:" if dev else (f"SET {n[0]}={a};{n[1]}={v};{n[2]}={c}; EVAL {expr}:" if style%2 else f"{n[2]}={c};{n[0]}={a};{n[1]}={v}; compute {expr}:")
                    return row(f,prompt,str(val))
                x,y=make(b),make(alt)
            elif f=="construction":
                digit=a;cnt=11+style%2 if dev else 2+b%8
                variant=rng.randrange(12)
                def make(k):
                    templates=(f"SUM repeat {digit} count {k}:",f"Use {k} copies of {digit}, joined with +:",f"Addition expression: {k} copies of digit {digit}:",f"Write {digit} {k} times with plus signs:",f"Build sum from {k} instances of {digit}:",f"REPEAT {digit} {k} times using +:",f"Join {k} digits {digit} by addition:",f"Add {digit} to itself; {k} terms total:",f"Expression with {k} occurrences of {digit}, plus only:",f"Construct {digit*k} using {k} copies of {digit} and +:",f"Operands: {digit}; multiplicity: {k}; operation: +:",f"Represent sum of {k} terms equal to {digit}:")
                    prompt=f"Exact {k} instances of digit {digit}; add them, expression only:" if dev else templates[variant]
                    return row(f,prompt,"+".join([str(digit)]*k),"construct",digit=digit,count=k,target=digit*k)
                x,y=make(cnt),make(cnt+1)
            elif f=="code":
                def make(v):
                    if style==0 and not dev:
                        mark=n[0]+str(v);return p.guard_row(f"Python condition: exactly {a+1} fields, last is '{mark}':",a+1,mark)
                    if style==1 and not dev:
                        phrase="missing "+n[0]+str(v);return row(f,f"Python membership: s contains '{phrase}':",repr(phrase)+" in s","guard",inputs=[{"s":phrase},{"s":"test "+phrase},{"s":"absent"}],expected=[True,True,False])
                    inputs=[-11,-2,0,4,13];ans=f"(x+{v})*{a}" if style%2 or dev else f"x*{a}+{v}"
                    expected=[(z+v)*a if style%2 or dev else z*a+v for z in inputs]
                    prompt=f"Function expression: take x plus {v}, then scale by {a}:" if dev else (f"CODE add {v}; then mul {a}; x:" if style%2 else f"CODE mul {a}; then add {v}; x:")
                    return row(f,prompt,ans,"code",inputs=inputs,expected=expected)
                x,y=make(b),make(alt)
            elif f=="retrieval":
                def make(v):
                    prompt=f"Latest binding for {n[1]} from {n[1]}:{a}, {n[0]}:{c}, {n[1]}:{v}:" if dev else (f"SET {n[1]}={a};{n[0]}={c};{n[1]}={v}; READ {n[1]}:" if style%2 else f"Bindings {n[1]}={a}, {n[0]}={c}, {n[1]}={v}; query {n[1]}:")
                    return row(f,prompt,str(v))
                x,y=make(b),make(alt)
            elif f=="planning":
                nodes=rng.sample(list("WXYZ" if dev else "ABCDEFGHIJKLMNPQRSTUV"),4 if dev or style%2 else 3)
                edges=list(zip(nodes,nodes[1:]))
                def make(es):
                    order=topo(nodes,es);shuffled=list(es);random.Random(style).shuffle(shuffled)
                    text=", ".join(a+" before "+b for a,b in shuffled) if dev else ",".join(a+"<"+b for a,b in shuffled)
                    prompt=f"Tasks {','.join(nodes)}. {text}. Comma order or impossible:" if dev else f"ORDER {','.join(nodes)}; {text}; comma sequence or impossible:"
                    return row(f,prompt,",".join(order) if order else "impossible","plan",nodes=nodes,edges=es)
                # Change exactly one edge, either reversing it or creating a cycle.
                changed=list(edges);changed[0]=(edges[0][1],edges[0][0]) if style%3 else (nodes[-1],nodes[0])
                if style%3==0:changed=edges[:-1]+[(nodes[1],nodes[0])] # create a cycle by changing one edge
                x,y=make(edges),make(changed)
                if x["answer"]==y["answer"]:continue
            else:
                vals=["red","blue","green","open","closed","ready","blocked","1","2","3","4","5","6","7","8","9","unknown"]
                a0,b0,c0=rng.sample(vals,3)
                def make(v):
                    prompt=f"Old record {n[1]}:{a0}; correction {n[1]}:{v}; report {n[1]}:" if dev else (f"STATE {n[1]}={a0}; UPDATE {n[1]}={v}; ASK {n[1]}:" if style%2 else f"{n[0]}={c0}; {n[1]} was {a0}, now {v}; read {n[1]}:")
                    return row(f,prompt,v)
                x,y=make(b0),make(c0)
            keys={x["prompt"],y["prompt"]}
            if len(keys)!=2 or keys&seen or x["answer"]==y["answer"]:continue
            require(all(grade(z,z["answer"])["correct"] for z in (x,y)),"authored target")
            for i,z in enumerate((x,y)):z["id"]=f"{split}-{f}-{count}-{i}"
            require(all(len(native.encode(z["prompt"]))+41<=192 for z in (x,y)),"context")
            out.append((x,y));seen|=keys;count+=1
        require(count==need,f"finite capacity {split}/{f}/{count}")
    return out
def datasets():
    tr,dv=pairs("train"),pairs("dev")
    norm=lambda s:re.sub(r"\s+","",s).lower()
    a={norm(r["prompt"]) for v in tr for r in v};b={norm(r["prompt"]) for v in dv for r in v}
    require(len(a)==2*len(tr) and len(b)==2*len(dv) and not a&b,"normalized duplicate")
    return tr,dv
def generate(net,rows):
    raw=p.generate(net,rows)
    return [dict(x,**grade(r,x["answer"],x["stop"])) for r,x in zip(rows,raw)]
def development(net,dv,cd,rv):
    rows=[r for pair in dv for r in pair];times=[];outs=[]
    for _ in range(3):
        start=time.monotonic();outs.append(generate(net,rows));times.append(time.monotonic()-start)
    require(outs[0]==outs[1]==outs[2],"generation nondeterminism")
    result=p.summarize(outs[0]);result["paired"]=sum(a["correct"] and b["correct"] for a,b in zip(outs[0][::2],outs[0][1::2]))
    result["changed"]=sum(a["answer"]!=b["answer"] for a,b in zip(outs[0][::2],outs[0][1::2]))
    result["median_seconds"]=sorted(times)[1];result["choice"]=old.dev(net,cd,192)["correct_both"];result["replay_loss"]=prev.replay_loss(net,rv,192)
    return result
def eligible(x,b):
    return x["correct"]>=b["correct"]+2 and x["choice"]>=b["choice"]-8 and all(x["groups"][g]>=b["groups"][g] for g in ("code","dialogue")) and x["replay_loss"]<=b["replay_loss"]+.20 and x["median_seconds"]<=3*b["median_seconds"]+1
def rank(x,arm):return (-x["correct"],-x["represented"],-x["paired"],-x["choice"],arm)
def stable(x):return p.stable(x)
def manifest(arm,commit,run):
    require(arm in ARMS and re.fullmatch("[a-f0-9]{40}",commit) and run.isdigit(),"identity")
    cfg=plan();tr,dv=datasets()
    files=("logos101.py","logos_worker101.py","logos/plan.json","native.py","praxis100.py","praxis/plan.json","multiplicity99.py","multiplicity/plan.json","multiplicity_worker99.py","cognition_train97.py","naroth_train98.py","settings.py","retrieval-train.jsonl")
    return dict(format="logos-worker-v1",arm=arm,commit=commit,run=run,parent=cfg["parent"],steps=cfg["steps"],seed=cfg["seed"],train=m.objhash(tr),dev=m.objhash(dv),files={x:m.digest(ROOT/x) for x in files})
