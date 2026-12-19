"""Multiplicity worker contract, independent development curriculum, native validators.
This module has no final benchmark path or evaluation answers.
"""
import argparse,ast,hashlib,json,operator,os,random,re,resource,time
from pathlib import Path
import torch
import native
import cognition_train97 as previous
import naroth_train98 as old

ROOT=Path(__file__).resolve().parent
PLAN=ROOT/"multiplicity/plan.json"
SOURCES=("native.py","settings.py","cognition_train97.py","naroth_train98.py","multiplicity99.py","multiplicity_worker99.py","multiplicity/plan.json","retrieval-train.jsonl")
ARMS=("control","depth","compose")
PARENT_CONFIG=dict(context=192,dim=96,heads=4,layers=2)
def require(condition,message):
    if not condition:raise ValueError(message)
def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
def hash_bytes(raw):return hashlib.sha256(raw).hexdigest()
def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(65536),b""):h.update(chunk)
    return h.hexdigest()
def objhash(value):return hash_bytes(canonical(value).encode())
def load(path,cap=2*1024*1024):
    path=Path(path);require(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap,"invalid file")
    return json.loads(path.read_text())
def save(path,data):
    path=Path(path);tmp=path.with_name(path.name+".tmp")
    tmp.write_text(canonical(data)+"\n");os.replace(tmp,path)
def plan():
    p=load(PLAN)
    require(p["format"]=="naroth-multiplicity-plan-v1" and p["id"]=="multiplicity-99" and p["strategies"]==list(ARMS),"plan format")
    require(p["steps"]==400 and p["threads"]==2 and p["wall_seconds"]==480 and p["ram_mib"]==4096 and p["checkpoint_limit"]==8388608,"unexpected budget")
    return p
def model(path,expected=None,depth=None):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=plan()["checkpoint_limit"],"checkpoint bounds")
    if expected is not None:require(digest(path)==expected,"checkpoint hash mismatch")
    c=torch.load(path,map_location="cpu",weights_only=True)
    cfg=c["config"];want=dict(PARENT_CONFIG)
    if depth is not None:want["layers"]=depth
    require(cfg==want,"model configuration")
    m=native.Seth(**cfg);m.load_state_dict(c["model"],strict=True)
    require(all(torch.isfinite(x).all() for x in m.parameters()),"nonfinite checkpoint")
    return m,c
def grow(m):
    cfg=dict(m.config);cfg["layers"]+=2
    out=native.Seth(**cfg)
    with torch.no_grad():
        target=out.state_dict()
        for key,value in m.state_dict().items():target[key].copy_(value)
        for block in out.blocks[len(m.blocks):]:
            block.out.weight.zero_();block.ff[-1].weight.zero_();block.ff[-1].bias.zero_()
    m.eval();out.eval()
    generator=torch.Generator().manual_seed(990605)
    with torch.no_grad():
        errors=[]
        for length in (1,17,96,192):
            x=torch.randint(0,native.VOCAB,(2,length),generator=generator)
            errors.append(float((m(x)-out(x)).abs().max()))
    require(max(errors)<1e-6,"growth identity failed")
    return out,max(errors)
def count(m):return sum(x.numel() for x in m.parameters())

def data(split):
    """Distinct authored numeric/name bands, exact and option-order canonical dedup."""
    require(split in ("train","dev"),"split")
    p=plan();rng=random.Random(p["training_seed"] if split=="train" else p["development_seed"])
    groups=range(6);target=800 if split=="train" else 40
    choice=[];free=[];seen=set()
    for g in groups:
        added=0;attempt=0
        while added<target:
            attempt+=1;require(attempt<100000,f"dataset exhaustion: {split}, group={g}, added={added}")
            f=added%4;a=rng.randrange(2,41) if split=="train" else rng.randrange(101,181);b=rng.randrange(2,10);c=rng.randrange(1,8)
            n=("tr" if split=="train" else "dv")+str(g)+str(attempt)
            if g==0:
                if f==0:q=f"Start {a}, add {b}, subtract {c}. Final?";v=a+b-c;w=[a+b+c,a-b-c,a+b-c+1]
                elif f==1:q=f"{a} groups of {b}, remove {c} objects. Total?";v=a*b-c;w=[a*b+c,a+b-c,a*b]
                elif f==2:q=f"Divide {a*b} into {b} equal shares. Each?";v=a;w=[b,a*b,a+1]
                else:q=f"Double {a}, add {c}. Total?";v=2*a+c;w=[a+c,2*a-c,2*a]
            elif g==1:
                if f==0:q=f"All {n} items are green. Item Q is {n}. Color?";v="green";w=["red","blue","unknown"]
                elif f==1:q=f"{n} before K; K before R. Earliest?";v=n;w=["K","R","unknown"]
                elif f==2:q=f"ID {n}: P implies Q; P true. Q?";v="true";w=["false","both","unknown"]
                else:q=f"ID {n}: P false, Q false. P or Q?";v="false";w=["true","both","unknown"]
            elif g==2:
                if f==0:q=f"{n} lost a cup but retained a key. Kept?";v="key";w=["cup","both","none"]
                elif f==1:q=f"{n} chose milk instead of water. Drink?";v="milk";w=["water","tea","none"]
                elif f==2:q=f"{n} went to the shop before noon. When?";v="before noon";w=["after noon","at noon","never"]
                else:q=f"{n}: print only animal. Yellow cat, blue chair.";v="cat";w=["yellow","chair","blue"]
            elif g==3:
                if f==0:q=f"Map {n}={a}, R={b}, S={c}. Read {n}.";v=a;w=[b,c,a+1]
                elif f==1:q=f"File {n}: ready. File K: failed. K status?";v="failed";w=["ready","pending","absent"]
                elif f==2:q=f"Label {n}: copper. Label J: wood. J material?";v="wood";w=["copper","iron","none"]
                else:q=f"Box {n} holds {a}; box B holds {b}. B count?";v=b;w=[a,c,b+1]
            elif g==4:
                if f==0:q=f"Python: x={a}; x*=2; x+={c}. x?";v=2*a+c;w=[2*a,a+c,2*a-c]
                elif f==1:q=f"Python: [{a},{b},{c}][1]?";v=b;w=[a,c,b+1]
                elif f==2:q=f"Python: {a} // {b}?";v=a//b;w=[a%b,a+b,a]
                else:q=f"Python: multiply x by {a}, then add {c}. Expression?";v=f"x*{a}+{c}";w=[f"x+{a}+{c}",f"x*{a}-{c}",f"(x+{c})*{a}"]
            else:
                if f==0:q=f"Need {a} units, have {b}. Buy minimum?";v=max(0,a-b);w=[a,a+b,b]
                elif f==1:q=f"ID {n}: Charge before boot. First?";v="charge";w=["boot","erase","wait"]
                elif f==2:q=f"ID {n}: test failed; release requires pass. Release?";v="no";w=["yes","always","unknown"]
                else:q=f"Budget {a}, cost {a+b}. Within budget?";v="no";w=["yes","equal","unknown"]
            v=str(v);opts=list(dict.fromkeys(str(x) for x in w if str(x)!=v))
            while len(opts)<3:
                x=str(rng.randrange(300,999))
                if x!=v and x not in opts:opts.append(x)
            opts.append(v);key=" ".join(q.split())
            if key in seen:continue
            seen.add(key);rng.shuffle(opts)
            prompt=q+"\n"+" ".join("ABCD"[i]+")"+x for i,x in enumerate(opts))+"\nAnswer:"
            choice.append((prompt,opts.index(v),g));added+=1
    # Free curriculum is distinct from the choice data and final reserve.
    for g in groups:
        for i in range(160 if split=="train" else 8):
            a=(11 if split=="train" else 201)+i
            b=2+i%5;tag=("ta" if split=="train" else "da")+str(i)
            row=dict(id=f"{split}-free-{g}-{i}",family=("arithmetic","construction","code","retrieval","planning","dialogue")[g])
            if g==0:row.update(prompt=f"Give the result of {a}+{b} then +1. Result:",kind="literal",answer=str(a+b+1),target=str(a+b+1))
            elif g==1:row.update(prompt=f"ID {tag}. Make {b*2} by writing {b} twos with + only. Expr:",kind="construct",digit=2,count=b,target=b*2,answer="+".join(["2"]*b))
            elif g==2:row.update(prompt=f"Python expression: add {a} to x, then triple. Expr:",kind="code",inputs=[-9,0,3,11],expected=[3*(x+a) for x in [-9,0,3,11]],answer=f"(x+{a})*3")
            elif g==3:row.update(prompt=f"Map {tag}:red; xx:blue. Output value for {tag}:",kind="literal",answer="red")
            elif g==4:row.update(prompt=f"Do Y after X, X after {tag}. Order comma separated:",kind="literal",answer=f"{tag},X,Y")
            else:row.update(prompt=f"Question {tag}: are we ready? Evidence absent. Reply only pending:",kind="literal",answer="pending")
            free.append(row)
    return choice,free

def split_key(row):
    prompt=row[0];q,o,_=prompt.rsplit("\n",2);parts=re.split(r"(?:^| )([ABCD])\)",o)
    return canonical([q,sorted(x.strip() for x in parts[2::2])])
def datasets():
    tr,tf=data("train");dv,df=data("dev")
    t={split_key(x) for x in tr};v={split_key(x) for x in dv}
    require(len(t)==len(tr) and len(v)==len(dv) and not t&v,"duplicate development split")
    tq={x[0].split("\n",1)[0] for x in tr};vq={x[0].split("\n",1)[0] for x in dv}
    require(len(tq)==len(tr) and len(vq)==len(dv) and not tq&vq,"duplicate question split")
    require(not {x["prompt"] for x in tf}&{x["prompt"] for x in df},"free split overlap")
    return tr,tf,dv,df
def dataset_hashes():
    tr,tf,dv,df=datasets()
    return {"train_choice":objhash(tr),"train_free":objhash(tf),"dev_choice":objhash(dv),"dev_free":objhash(df)}

def eval_expr(s,x=0):
    require(len(s)<=96,"expression length");root=ast.parse(s,mode="eval")
    require(sum(1 for _ in ast.walk(root))<=48,"expression nodes")
    def run(n):
        if type(n) is ast.Name and n.id=="x":return x
        if type(n) is ast.Constant and type(n.value) is int and abs(n.value)<=100000:return n.value
        if type(n) is ast.BinOp and type(n.op) in (ast.Add,ast.Sub,ast.Mult,ast.FloorDiv,ast.Mod):
            a,b=run(n.left),run(n.right)
            v={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}[type(n.op)](a,b)
            require(abs(v)<=1000000,"expression range");return v
        raise ValueError("expression syntax")
    return run(root.body)
def grade(row,answer):
    s=answer.strip();kind=row["kind"];syntax=True;constraint=True;outcome=False
    try:
        if kind=="literal":outcome=s==row["answer"]
        elif kind=="construct":
            # Numeric result and construction fidelity are different checks.
            try:outcome=eval_expr(s)==row["target"]
            except (ValueError,SyntaxError,ZeroDivisionError):syntax=False
            digit=str(row["digit"]);constraint=bool(re.fullmatch(digit+r"(?:\s*\+\s*"+digit+r"){"+str(row["count"]-1)+"}",s))
        elif kind=="code":
            outcome=all(eval_expr(s,x)==v for x,v in zip(row["inputs"],row["expected"]))
            constraint="x" in s
        else:raise ValueError("unknown contract")
    except (ValueError,SyntaxError,ZeroDivisionError,TypeError):syntax=False;outcome=False
    return dict(correct=syntax and constraint and outcome,syntax=syntax,constraint=constraint,outcome=outcome)

@torch.inference_mode()
def free_score(m,rows):
    m.eval();details=[]
    for r in rows:
        # Stop on EOS/newline; no forced answer grammar or repair fallback.
        ids=[native.BOS]+native.encode(r["prompt"]);output=[];reason="budget"
        for _ in range(40):
            z=m.last_logits(torch.tensor([ids[-m.config["context"]:]]))[0].clone()
            require(torch.isfinite(z).all(),"nonfinite logits")
            z[native.PAD]=z[native.BOS]=-float("inf");token=int(z.argmax())
            if token in (native.EOS,10):reason="eos" if token==native.EOS else "newline";break
            ids.append(token);output.append(token)
        got=native.decode(output);details.append(dict(id=r["id"],family=r["family"],answer=got,stop=reason,**grade(r,got)))
    groups={g:sum(x["correct"] for x in details if x["family"]==g) for g in sorted({x["family"] for x in details})}
    return dict(correct=sum(x["correct"] for x in details),total=len(details),groups=groups,syntax=sum(x["syntax"] for x in details),constraint=sum(x["constraint"] for x in details),outcome=sum(x["outcome"] for x in details),details=details)
def dev_metrics(m,dv,df,rv):
    return dict(choice=old.dev(m,dv,m.config["context"]),free=free_score(m,df),replay_loss=previous.replay_loss(m,rv,m.config["context"]))
def composite(x):return x["choice"]["correct_both"]/240+x["free"]["correct"]/48
def eligible(x,base):
    return (x["choice"]["total"]==240 and x["free"]["total"]==48 and x["replay_loss"]<=base["replay_loss"]+.20
       and all(x["free"]["groups"][g]>=base["free"]["groups"][g] for g in ("code","dialogue"))
       and composite(x)>=composite(base)+.025)
def manifest(arm,commit,run,now):
    require(arm in ARMS and re.fullmatch(r"[a-f0-9]{40}",commit) and re.fullmatch(r"[0-9]{1,30}",run),"identity")
    p=plan()
    return dict(format="naroth-experiment-v1",id=p["id"]+"-"+arm,role="training",strategy=arm,commit=commit,run=run,
      parent_sha256=p["parent_sha256"],seed=p["seed"],steps=p["steps"],threads=p["threads"],wall_seconds=p["wall_seconds"],
      ram_mib=p["ram_mib"],checkpoint_limit=p["checkpoint_limit"],expires=int(now)+3600,
      sources={name:digest(ROOT/name) for name in SOURCES},datasets=dataset_hashes(),outputs=["candidate.pt","resume.pt","receipt.json"])
def check_manifest(m,arm,commit,run,now):
    require(type(m) is dict and type(m.get("expires")) is int and now<=m["expires"]<=now+3600,"expired/invalid claim")
    expected=manifest(arm,commit,run,m["expires"]-3600)
    require(m==expected,"manifest identity/schema/hash mismatch")
    return m
def memory_mib(reader=None):
    usage=resource.getrusage(resource.RUSAGE_SELF) if reader is None else reader()
    return usage.ru_maxrss/1024
def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);a.add_argument("--commit",required=True);a.add_argument("--run",required=True);r=a.parse_args()
    r.out.mkdir()
    for arm in ARMS:save(r.out/(arm+".json"),manifest(arm,r.commit,r.run,time.time()))
    print("PLANNER",canonical(dict(arms=ARMS,run=r.run,commit=r.commit,datasets=dataset_hashes())),flush=True)
if __name__=="__main__":main()
