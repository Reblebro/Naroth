"""Two native byte-generation arms with a learned prefix-expression edit language.
No final reserve imports. Decoder translates only tokens the model produced.
Synthetic curriculum does not contain the three real repair contracts.
"""
import argparse,ast,hashlib,json,operator,random,re,shutil,time
from pathlib import Path
import torch
from torch.nn import functional as F
import native,praxis100 as p,multiplicity99 as m,multiplicity_worker99 as mw,cognition_train97 as prev,naroth_train98 as old
ROOT=Path(__file__).resolve().parent
ARMS=("direct","structured")
def plan():
    x=m.load(ROOT/"autogenesis/structured-plan.json");m.require(x["steps"]==360 and x["arms"]==list(ARMS),"plan");return x
BIN={"add":ast.Add,"sub":ast.Sub,"mul":ast.Mult,"div":ast.FloorDiv,"mod":ast.Mod}
CMP={"lt":ast.Lt,"le":ast.LtE,"gt":ast.Gt,"ge":ast.GtE,"eq":ast.Eq,"ne":ast.NotEq,"contains":ast.In}
CALL={"min":"min","max":"max","size":"len","toint":"int"}
def convert(raw,names):
    m.require(raw.startswith("E:") and len(raw)<=160,"typed output")
    tree=ast.parse(raw[2:].strip(),mode="eval")
    m.require(sum(1 for _ in ast.walk(tree))<=64,"typed nodes")
    def translate(n):
        if type(n) is ast.Name and n.id in names:return ast.Name(id=n.id,ctx=ast.Load())
        if type(n) is ast.Constant and type(n.value) in (int,str,bool) and len(str(n.value))<=32:return ast.Constant(value=n.value)
        m.require(type(n) is ast.Call and type(n.func) is ast.Name and not n.keywords,"typed operation")
        op=n.func.id;args=[translate(x) for x in n.args];k=len(args)
        if op in BIN and k==2:return ast.BinOp(left=args[0],op=BIN[op](),right=args[1])
        if op in CMP and k==2:return ast.Compare(left=args[0],ops=[CMP[op]()],comparators=[args[1]])
        if op in ("both","either") and k==2:return ast.BoolOp(op=ast.And() if op=="both" else ast.Or(),values=args)
        if op=="choose" and k==3:return ast.IfExp(test=args[0],body=args[1],orelse=args[2])
        if op=="negate" and k==1:return ast.UnaryOp(op=ast.Not(),operand=args[0])
        if op in CALL and k==(2 if op in ("min","max") else 1):return ast.Call(func=ast.Name(id=CALL[op],ctx=ast.Load()),args=args,keywords=[])
        if op=="count" and k==2:return ast.Call(func=ast.Attribute(value=args[0],attr="count",ctx=ast.Load()),args=args[1:],keywords=[])
        if op=="ceil" and k==1:return ast.Call(func=ast.Attribute(value=ast.Name(id="math",ctx=ast.Load()),attr="ceil",ctx=ast.Load()),args=args,keywords=[])
        if op=="fullmatch" and k==2:return ast.Call(func=ast.Attribute(value=ast.Name(id="re",ctx=ast.Load()),attr="fullmatch",ctx=ast.Load()),args=args,keywords=[])
        raise ValueError("unknown operation/arity")
    return ast.unparse(ast.fix_missing_locations(translate(tree.body)))
def safe(expr,env):
    m.require(len(expr)<=180,"expression bound");tree=ast.parse(expr,mode="eval");m.require(sum(1 for _ in ast.walk(tree))<=64,"AST bound")
    arithmetic={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
    compare={ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.In:lambda a,b:a in b}
    def walk(n):
        if type(n) is ast.Name and n.id in env:return env[n.id]
        if type(n) is ast.Constant and type(n.value) in (int,str,bool) and len(str(n.value))<=32:return n.value
        if type(n) is ast.BinOp and type(n.op) in arithmetic:
            a,b=walk(n.left),walk(n.right);m.require(type(a) is int and type(b) is int,"int operands");v=arithmetic[type(n.op)](a,b);m.require(abs(v)<=100000,"numeric bound");return v
        if type(n) is ast.Compare and len(n.ops)==len(n.comparators)==1 and type(n.ops[0]) in compare:return compare[type(n.ops[0])](walk(n.left),walk(n.comparators[0]))
        if type(n) is ast.BoolOp and type(n.op) is ast.And:return all(walk(x) for x in n.values)
        if type(n) is ast.BoolOp and type(n.op) is ast.Or:return any(walk(x) for x in n.values)
        if type(n) is ast.IfExp:return walk(n.body if walk(n.test) else n.orelse)
        if type(n) is ast.UnaryOp and type(n.op) is ast.Not:return not walk(n.operand)
        if type(n) is ast.Call and not n.keywords:
            a=[walk(x) for x in n.args]
            if type(n.func) is ast.Name:
                if n.func.id in ("min","max") and len(a)==2:return (min if n.func.id=="min" else max)(*a)
                if n.func.id=="len" and len(a)==1:return len(a[0])
            if type(n.func) is ast.Attribute and n.func.attr=="count" and len(a)==1:
                x=walk(n.func.value);m.require(type(x) is str and type(a[0]) is str,"count inputs");return x.count(a[0])
        raise ValueError("unsupported expression")
    return walk(tree.body)
def dataset(split):
    cfg=plan();dev=split=="dev";rng=random.Random(cfg["dev_seed" if dev else "train_seed"]);out=[];seen=set()
    symbols="vwyz" if dev else "abcdefghjkmnpqrstu";need=8 if dev else 192
    for f in range(6):
        added=0
        for _ in range(50000):
            if added==need:break
            x,y=rng.sample(list(symbols),2);a=rng.randint(11,19) if dev else rng.randint(1,9);b=a+rng.randint(1,8);c=rng.randint(2,6);mark=rng.choice("KLMN" if dev else "ABCD")+str(c)
            env=[{x:i,y:j} for i,j in ((-4,3),(0,0),(a-1,a),(a,b),(b,b+1),(b+1,-2),(17,9),(31,4))]
            if f==0:
                prompt=f"Sum {x} and {y}; multiply result by {c}.";expr=f"({x}+{y})*{c}";dsl=f"mul(add({x},{y}),{c})";values=[(z[x]+z[y])*c for z in env];sem=[f,x,y,c]
            elif f==1:
                prompt=f"Clamp {x} to inclusive interval {a}..{b}.";expr=f"min(max({x},{a}),{b})";dsl=f"min(max({x},{a}),{b})";values=[min(b,max(a,z[x])) for z in env];sem=[f,x,a,b]
            elif f==2:
                prompt=f"True exactly when {a} <= {x} and {x} < {b}.";expr=f"{x}>={a} and {x}<{b}";dsl=f"both(ge({x},{a}),lt({x},{b}))";values=[a<=z[x]<b for z in env];sem=[f,x,a,b]
            elif f==3:
                prompt=f"If {x} exceeds {y}, return {x}+{c}; otherwise {y}-{c}.";expr=f"{x}+{c} if {x}>{y} else {y}-{c}";dsl=f"choose(gt({x},{y}),add({x},{c}),sub({y},{c}))";values=[z[x]+c if z[x]>z[y] else z[y]-c for z in env];sem=[f,x,y,c]
            elif f==4:
                prompt=f"True if text {x} contains '{mark}' and length at least {a}.";expr=f"'{mark}' in {x} and len({x})>={a}";dsl=f"both(contains('{mark}',{x}),ge(size({x}),{a}))";env=[{x:z} for z in ("",mark,"u"*a,mark+"u"*a,"u"*a+mark,"other","u"*(a-1)+mark)];values=[mark in z[x] and len(z[x])>=a for z in env];sem=[f,x,a,mark]
            else:
                prompt=f"True if {x} equals {a} or {y} equals {b}.";expr=f"{x}=={a} or {y}=={b}";dsl=f"either(eq({x},{a}),eq({y},{b}))";values=[z[x]==a or z[y]==b for z in env];sem=[f,x,y,a,b]
            key=m.canonical(sem)
            if key in seen:continue
            seen.add(key);row=dict(id=f"{split}-{f}-{added}",family=f,semantic=sem,description=prompt,direct=expr,structured="E:"+dsl,inputs=env,expected=values)
            m.require([safe(expr,z) for z in env]==values and [safe(convert(row["structured"],set("".join(symbols))),z) for z in env]==values,"curriculum reference")
            out.append(row);added+=1
        m.require(added==need,"finite dataset capacity")
    return out
def prompt(row,arm):
    return row["description"]+(" Edit DSL:" if arm=="structured" else " Python expression:")
def batch(rows,arm):
    xs=[];ys=[]
    for r in rows:
        pre=[native.BOS]+native.encode(prompt(r,arm));tail=native.encode(r[arm])+[native.EOS]
        ids=pre+tail;m.require(len(ids)<=192,"training context");xs.append(ids[:-1]);ys.append([-100]*(len(pre)-1)+tail)
    n=max(map(len,xs));return torch.tensor([x+[native.PAD]*(n-len(x)) for x in xs]),torch.tensor([y+[-100]*(n-len(y)) for y in ys])
@torch.inference_mode()
def dev_outputs(net,rows,arm):
    net.eval();out=[]
    for start in range(0,len(rows),8):
        sub=rows[start:start+8];ids=[[native.BOS]+native.encode(prompt(r,arm)) for r in sub];results=[[] for r in sub];ended=[False]*len(sub)
        m.require(all(len(v)+64<=192 for v in ids),"dev context")
        for _ in range(64):
            n=max(map(len,ids));x=torch.tensor([v+[native.PAD]*(n-len(v)) for v in ids])
            z=net(x)[torch.arange(len(ids)),torch.tensor([len(v)-1 for v in ids])].clone();z[:,native.PAD]=z[:,native.BOS]=-float("inf")
            for i,t in enumerate(z.argmax(-1).tolist()):
                if ended[i]:continue
                if t in (native.EOS,10):ended[i]=True
                else:ids[i].append(t);results[i].append(t)
            if all(ended):break
        for row,tokens,stop in zip(sub,results,ended):
            raw=native.decode(tokens);ok=False;syntax=False
            try:
                m.require(stop,"unterminated")
                expr=convert(raw,set(row["inputs"][0])) if arm=="structured" else raw
                actual=[safe(expr,z) for z in row["inputs"]];syntax=True;ok=all(type(a) is type(b) and a==b for a,b in zip(actual,row["expected"]))
            except (ValueError,TypeError,SyntaxError,ZeroDivisionError,IndexError):pass
            out.append(dict(id=row["id"],family=row["family"],raw=raw,correct=ok,syntax=syntax))
    return out
def metrics(net,dev,cd,rv):
    parts={a:dev_outputs(net,dev,a) for a in ARMS}
    return dict(correct=sum(x["correct"] for v in parts.values() for x in v),formats={k:sum(x["correct"] for x in v) for k,v in parts.items()},syntax={k:sum(x["syntax"] for x in v) for k,v in parts.items()},choice=old.dev(net,cd,192)["correct_both"],replay=prev.replay_loss(net,rv,192),details=parts)
def eligible(a,b):return a["correct"]>=b["correct"]+2 and a["choice"]>=b["choice"]-8 and a["replay"]<=b["replay"]+.25
def compact(x):return {k:v for k,v in x.items() if k!="details"}
def inputs():
    tr,dv=dataset("train"),dataset("dev");a={m.canonical(r["semantic"]) for r in tr};b={m.canonical(r["semantic"]) for r in dv};m.require(len(a)==len(tr)==1152 and len(b)==len(dv)==48 and not a&b,"split identity")
    ct,_,cd,_=m.datasets();rp,rv=prev.replay_rows(ROOT/"retrieval-train.jsonl");return tr,dv,ct,cd,rp,rv
def run(q):
    cfg=plan();torch.set_num_threads(2);torch.manual_seed(cfg["seed"]);rng=random.Random(cfg["seed"]);net,ck=p.load_model(q.parent,cfg["parent_sha256"]);tr,dv,ct,cd,rp,rv=inputs();start=time.monotonic();base=metrics(net,dv,cd,rv);best=base;selected=0;history=[];tokens=0;target_tokens=0
    q.out.mkdir();shutil.copyfile(q.parent,q.out/"candidate.pt");opt=torch.optim.AdamW(net.parameters(),lr=.00035)
    for step in range(1,361):
        m.require(time.monotonic()-start<480 and m.memory_mib()<4096,"budget");net.train();opt.zero_grad(set_to_none=True)
        x,y=batch(rng.sample(tr,12),q.arm);z=net(x);loss=F.cross_entropy(z.flatten(0,1),y.flatten(),ignore_index=-100)
        tokens+=int((x!=native.PAD).sum());target_tokens+=int((y!=-100).sum())
        c,t,_=mw.pair_batch(net,rng.sample(ct,8),rng);loss+=.7*c;tokens+=t
        x,y=native.batch(rp,rng,8,192);loss+=native.loss(net,x,y);tokens+=int((x!=native.PAD).sum())
        m.require(torch.isfinite(loss).item(),"loss");loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step()
        if step%180==0:
            score=metrics(net,dv,cd,rv);take=eligible(score,base) and (not selected or (score["correct"],score["choice"])>(best["correct"],best["choice"]))
            if take:
                selected=step;best=score
                native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,architecture="copy",parent_sha256=cfg["parent_sha256"],arm=q.arm,run=q.run,source=q.commit),q.out/"candidate.pt")
            history.append(dict(step=step,score=compact(score),selected=take))
            native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,architecture="copy",optimizer=opt.state_dict(),rng=rng.getstate(),torch_rng=torch.get_rng_state(),arm=q.arm,run=q.run,source=q.commit),q.out/"last.pt")
            print("EDIT_STEP",m.canonical(dict(arm=q.arm,step=step,score=compact(score),selected=take)),flush=True)
    receipt=dict(format="autogenesis-edit-worker-v1",source=q.commit,run=q.run,arm=q.arm,parent=cfg["parent_sha256"],candidate=m.digest(q.out/"candidate.pt"),last=m.digest(q.out/"last.pt"),selected=selected,base=base,metric=best,history=history,train=m.objhash(tr),dev=m.objhash(dv),steps=360,params=m.count(net),tokens=tokens,target_tokens=target_tokens,seconds=time.monotonic()-start,memory_mib=m.memory_mib())
    m.save(q.out/"receipt.json",receipt);print("EDIT_WORKER",m.canonical({k:v for k,v in receipt.items() if k not in ("base","metric","history")}|{"metric":compact(best)}),flush=True)
def select(q):
    torch.set_num_threads(2);cfg=plan();parent,_=p.load_model(q.parent,cfg["parent_sha256"]);tr,dv,_,cd,_,rv=inputs();base=metrics(parent,dv,cd,rv);rows={};paths={}
    for arm in ARMS:
        try:
            folder=q.arms/("edit-"+arm);r=m.load(folder/"receipt.json")
            m.require(r["format"]=="autogenesis-edit-worker-v1" and r["run"]==q.run and r["source"]==q.commit and r["arm"]==arm and r["parent"]==cfg["parent_sha256"] and r["steps"]==360 and r["train"]==m.objhash(tr) and r["dev"]==m.objhash(dv),"receipt identity")
            f=folder/"candidate.pt";net,ck=p.load_model(f,r["candidate"]);metric=metrics(net,dv,cd,rv)
            m.require(metric["details"]==r["metric"]["details"] and metric["choice"]==r["metric"]["choice"] and abs(metric["replay"]-r["metric"]["replay"])<1e-4,"independent verification")
            m.require((r["selected"] in (180,360) and ck["run"]==q.run and ck["source"]==q.commit and ck["arm"]==arm) or (r["selected"]==0 and r["candidate"]==cfg["parent_sha256"]),"checkpoint provenance")
            rows[arm]=dict(status="verified",selected=r["selected"],metric=compact(metric),sha=r["candidate"],eligible=bool(r["selected"] and eligible(metric,base)),tokens=r["tokens"],target_tokens=r["target_tokens"],seconds=r["seconds"],params=r["params"]);paths[arm]=f
        except (ValueError,OSError,RuntimeError,KeyError,TypeError) as e:rows[arm]=dict(status="unavailable",reason=str(e)[:250])
    valid=[a for a in ARMS if rows[a].get("eligible")] if all(rows[a]["status"]=="verified" for a in ARMS) else []
    winner=min(valid,key=lambda a:(-rows[a]["metric"]["correct"],-rows[a]["metric"]["choice"],a)) if valid else "parent"
    q.out.mkdir();shutil.copyfile(q.parent if winner=="parent" else paths[winner],q.out/"winner.pt")
    result=dict(format="autogenesis-edit-selection-v1",source=q.commit,run=q.run,winner=winner,sha=m.digest(q.out/"winner.pt"),base=compact(base),arms=rows,production_authorized=False)
    m.save(q.out/"selection.json",result);print("EDIT_SELECTION",m.canonical(result),flush=True)
def main():
    a=argparse.ArgumentParser();a.add_argument("action",choices=["train","select"]);a.add_argument("--parent",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--arms",type=Path);a.add_argument("--arm",choices=ARMS);a.add_argument("--commit",required=True);a.add_argument("--run",required=True);q=a.parse_args();(run if q.action=="train" else select)(q)
if __name__=="__main__":main()
