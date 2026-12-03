"""Seth native program repair v95. No pretrained weights or external AI.

Learn to rank edits in small, bounded, integer Python programs. An independent
AST-lowering verifier checks proposed changes; generated source is never executed.
Five million action-example presentations, not five million distinct programs.
"""
import argparse,ast,copy,hashlib,json,math,random,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
import native
import code_gate69 as gate

ARITH=(ast.Add,ast.Sub,ast.Mult,ast.Mod,ast.FloorDiv)
COMPARE=(ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Eq,ast.NotEq)
OPS=("+","-","*","%","//")
CMPS=("<","<=",">",">=","==","!=")
N=8
BATCH=256
PRESENTATIONS=5_000_000
FEATURES=2*5+6*N+3+8
GROUPS=("arithmetic","conditional","locals","helper","unseen_composition")
MAX_SITES=24
LIMIT=1_000_000

def bounded(x):
    if type(x) is not int or abs(x)>LIMIT:raise ValueError("integer bound")
    return x

class Program:
    """A fixed topology plus editable operator and variable-reference sites."""
    def __init__(self,source):
        if not isinstance(source,str) or len(source)>4096:raise ValueError("source size")
        self.tree=ast.parse(source)
        if sum(1 for _ in ast.walk(self.tree))>180 or not 1<=len(self.tree.body)<=2:raise ValueError("program size")
        self.sites=[];self.initial=[];self.funcs={};self.names=[]
        for idx,f in enumerate(self.tree.body):
            if type(f) is not ast.FunctionDef or f.name in self.funcs or f.decorator_list or f.returns or f.type_comment or getattr(f,"type_params",[]):raise ValueError("function structure")
            a=f.args
            if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or len(a.args)!=2 or any(x.annotation for x in a.args):raise ValueError("signature")
            args=tuple(x.arg for x in a.args)
            if len(set(args))!=2:raise ValueError("duplicate argument")
            env=list(args);body=[]
            if not 1<=len(f.body)<=4 or type(f.body[-1]) is not ast.Return:raise ValueError("return required")
            for stmt in f.body[:-1]:
                if type(stmt) is not ast.Assign or len(stmt.targets)!=1 or type(stmt.targets[0]) is not ast.Name or stmt.targets[0].id in env or stmt.type_comment:raise ValueError("local assignment")
                name=stmt.targets[0].id
                body.append((name,self.compile(stmt.value,tuple(env),idx,0)))
                env.append(name)
            body.append((None,self.compile(f.body[-1].value,tuple(env),idx,0)))
            self.funcs[f.name]=(args,body);self.names.append(f.name)
        self.entry=self.names[-1]
        if not 1<=len(self.sites)<=MAX_SITES:raise ValueError("site bound")
        self.initial=tuple(self.initial)

    def site(self,node,kind,choices,initial,fn,depth):
        i=len(self.sites);self.sites.append((kind,tuple(choices),fn,depth));self.initial.append(initial)
        node._seth_site=i
        return i

    def compile(self,n,env,fn,depth):
        if depth>12:raise ValueError("expression depth")
        c=lambda x:self.compile(x,env,fn,depth+1)
        if type(n) is ast.Constant:return ("const",bounded(n.value))
        if type(n) is ast.Name and n.id in env:
            i=self.site(n,2,env,env.index(n.id),fn,depth)
            return ("var",i)
        if type(n) is ast.BinOp and type(n.op) in ARITH:
            i=self.site(n,0,range(len(ARITH)),ARITH.index(type(n.op)),fn,depth)
            return ("bin",i,c(n.left),c(n.right))
        if type(n) is ast.Compare and len(n.ops)==1 and len(n.comparators)==1 and type(n.ops[0]) in COMPARE:
            i=self.site(n,1,range(len(COMPARE)),COMPARE.index(type(n.ops[0])),fn,depth)
            return ("cmp",i,c(n.left),c(n.comparators[0]))
        if type(n) is ast.IfExp:return ("if",c(n.test),c(n.body),c(n.orelse))
        if type(n) is ast.Call and type(n.func) is ast.Name and n.func.id in self.funcs and len(n.args)==2 and not n.keywords:
            return ("call",n.func.id,c(n.args[0]),c(n.args[1]))
        raise ValueError("unsupported expression")

    def run(self,sig,values):
        fuel=[256]
        def call(name,values):
            args,body=self.funcs[name];env=dict(zip(args,values))
            for key,expr in body:
                value=ev(expr,env)
                if key is None:return bounded(value)
                env[key]=bounded(value)
            raise ValueError("missing return")
        def ev(n,env):
            fuel[0]-=1
            if fuel[0]<0:raise ValueError("fuel")
            t=n[0]
            if t=="const":return n[1]
            if t=="var":return env[self.sites[n[1]][1][sig[n[1]]]]
            if t=="if":return ev(n[2] if ev(n[1],env) else n[3],env)
            if t=="call":return call(n[1],(ev(n[2],env),ev(n[3],env)))
            x,y=ev(n[2],env),ev(n[3],env);op=sig[n[1]]
            if type(x) is not int or type(y) is not int:raise ValueError("integer operands")
            if t=="cmp":return (x<y,x<=y,x>y,x>=y,x==y,x!=y)[op]
            if t=="bin":
                if op==0:z=x+y
                elif op==1:z=x-y
                elif op==2:z=x*y
                elif op==3:z=x%y
                else:z=x//y
                return bounded(z)
            raise ValueError("unknown expression")
        return call(self.entry,values)

    def source(self,sig):
        tree=copy.deepcopy(self.tree)
        for node in ast.walk(tree):
            i=getattr(node,"_seth_site",None)
            if i is None:continue
            kind,choices,_,_=self.sites[i];v=sig[i]
            if kind==0:node.op=ARITH[v]()
            elif kind==1:node.ops=[COMPARE[v]()]
            else:node.id=choices[v]
        return ast.unparse(tree)+"\n"

def lower_verify(source,cases):
    """Separate implementation: inline pure local assignments/helper calls,
    then validate/evaluate the resulting expression with v69's bounded AST gate.
    Also use the program interpreter to reject eager-evaluation edge cases.
    """
    try:
        p=Program(source);known={}
        def sub(node,env):
            if type(node) is ast.Name:return copy.deepcopy(env[node.id])
            if type(node) is ast.Constant:return copy.deepcopy(node)
            if type(node) is ast.BinOp:return ast.BinOp(left=sub(node.left,env),op=copy.deepcopy(node.op),right=sub(node.right,env))
            if type(node) is ast.Compare:return ast.Compare(left=sub(node.left,env),ops=copy.deepcopy(node.ops),comparators=[sub(node.comparators[0],env)])
            if type(node) is ast.IfExp:return ast.IfExp(test=sub(node.test,env),body=sub(node.body,env),orelse=sub(node.orelse,env))
            if type(node) is ast.Call:
                names,expr=known[node.func.id]
                return sub(expr,dict(zip(names,[sub(x,env) for x in node.args])))
            raise ValueError("lowering")
        for f in p.tree.body:
            names=[x.arg for x in f.args.args];env={x:ast.Name(id=x,ctx=ast.Load()) for x in names}
            for stmt in f.body[:-1]:env[stmt.targets[0].id]=sub(stmt.value,env)
            expr=sub(f.body[-1].value,env)
            if sum(1 for _ in ast.walk(expr))>gate.MAX_NODES:raise ValueError("expanded bound")
            gate.validate_expression(expr,set(names));known[f.name]=(names,expr)
        names,expr=known[p.entry]
        for xy,expected in cases:
            value=gate.evaluate(expr,dict(zip(names,xy)),[gate.MAX_FUEL])
            if type(value) is not int or value!=expected or p.run(p.initial,xy)!=expected:return False
        return True
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,SyntaxError,RecursionError):return False

def observe(p,sig,cases):
    errors=[];matches=[];invalid=[]
    for xy,y in cases:
        try:
            z=p.run(sig,xy);e=z-y
            errors.append(math.copysign(math.log1p(abs(e))/16,e));matches.append(float(e==0));invalid.append(0.)
        except (ValueError,ArithmeticError,KeyError,IndexError,TypeError):
            errors.append(1.);matches.append(0.);invalid.append(1.)
    n=len(cases);summary=[sum(matches)/n,sum(map(abs,errors))/n,max(map(abs,errors)),sum(invalid)/n,sum(errors)/n]
    return summary,errors,matches,invalid

def action_features(p,old,i,new,before,after):
    kind,choices,fn,depth=p.sites[i]
    v=before[0]+after[0]+before[1]+after[1]+before[2]+after[2]+before[3]+after[3]
    v += [float(kind==k) for k in range(3)]+[old[i]/5,new/5,fn,depth/12,i/max(1,len(old)-1),len(old)/MAX_SITES,len(choices)/6,after[0][0]-before[0][0]]
    assert len(v)==FEATURES
    return v

def neighbors(p,sig,cases,before,cache):
    for i,(_,choices,_,_) in enumerate(p.sites):
        for new in range(len(choices)):
            if new==sig[i]:continue
            nxt=sig[:i]+(new,)+sig[i+1:]
            if nxt not in cache:cache[nxt]=observe(p,nxt,cases)
            after=cache[nxt]
            yield nxt,i,new,after,action_features(p,sig,i,new,before,after)

class Brain(nn.Module):
    def __init__(self,width=256):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(FEATURES,width),nn.LayerNorm(width),nn.SiLU(),nn.Linear(width,width),nn.SiLU(),nn.Linear(width,64),nn.SiLU(),nn.Linear(64,1))
    def forward(self,x):return self.net(x).squeeze(-1)

def templates(group,rng,split):
    f,a,b,h,t,u={"train":("main","a","b","helper","t","u"),"dev":("calc","left","right","part","tmp","val"),"test":("score","first","second","component","intermediate","offset")}[split]
    o=lambda:rng.choice(("+","-","*"))
    cmp=lambda:rng.choice(CMPS)
    k=rng.randint(2,7);j=rng.randint(2,7)
    if group=="arithmetic":
        expr=rng.choice([f"({a} {o()} {b}) {o()} {k}",f"({a} {o()} {k}) {o()} ({b} {o()} {j})",f"{a} {o()} ({b} {o()} {k})"])
        return f"def {f}({a}, {b}):\n    return {expr}\n"
    if group=="conditional":
        return f"def {f}({a}, {b}):\n    return ({a} {o()} {k}) if {a} {cmp()} {b} else ({b} {o()} {j})\n"
    if group=="locals":
        return f"def {f}({a}, {b}):\n    {t} = {a} {o()} {k}\n    {u} = {b} {o()} {j}\n    return {t} {o()} {u}\n"
    if group=="helper":
        return f"def {h}({a}, {b}):\n    return {a} {o()} {b}\n\ndef {f}({a}, {b}):\n    return {h}({a}, {k}) {o()} ({b} {o()} {j})\n"
    if group=="unseen_composition":
        return f"def {h}({a}, {b}):\n    return ({a} {o()} {k}) if {a} {cmp()} {b} else ({b} {o()} {j})\n\ndef {f}({a}, {b}):\n    {t} = {h}({a}, {b})\n    return {t} {o()} ({a} {o()} {b})\n"
    raise ValueError("group")

def fixture(rng,split,group,depth):
    lo,hi={"train":(0,14),"dev":(15,26),"test":(27,60)}[split]
    for attempt in range(150):
        p=Program(templates(group,rng,split));target=p.initial;bad=list(target)
        eligible=[i for i,s in enumerate(p.sites) if len(s[1])>1]
        if len(eligible)<depth:continue
        # Stratify edit sites across operator, comparison, and variable faults.
        for i in rng.sample(eligible,depth):
            bad[i]=rng.choice([j for j in range(len(p.sites[i][1])) if j!=target[i]])
        bad=tuple(bad);rows=[];seen=set()
        try:
            while len(rows)<32:
                # Include positive/negative inputs and equality boundary cases.
                a=rng.randint(lo,hi)*rng.choice((-1,1));b=rng.randint(lo,hi)*rng.choice((-1,1))
                if len(rows)%5==0:b=a
                xy=(a,b)
                if xy in seen:continue
                seen.add(xy);rows.append((xy,p.run(target,xy)))
        except (ValueError,ArithmeticError):continue
        if observe(p,bad,rows[:8])[0][0]==1:continue
        if not lower_verify(p.source(target),rows):continue
        return p,bad,target,rows[:8],rows[8:16],rows[16:]
    raise ValueError("could not generate fixture")

def fixtures(split,seed,n,groups,depths):
    rng=random.Random(seed)
    return [fixture(rng,split,groups[i%len(groups)],depths[(i//len(groups))%len(depths)]) for i in range(n)]

def training_data(rows,rng):
    x=[];y=[]
    for p,bad,target,search,_,_ in rows:
        current=bad;cache={}
        while current!=target:
            before=observe(p,current,search)
            options=list(neighbors(p,current,search,before,cache))
            positive=[a for a in options if a[2]==target[a[1]]]
            negative=[a for a in options if a[2]!=target[a[1]]]
            if not positive:raise ValueError("oracle absent")
            for a in positive:x.append(a[-1]);y.append(1.)
            for a in rng.sample(negative,min(len(negative),max(4,4*len(positive)))):x.append(a[-1]);y.append(0.)
            current=max(positive,key=lambda a:(a[3][0][0],-a[3][0][1]))[0]
    return torch.tensor(x,dtype=torch.float32),torch.tensor(y,dtype=torch.float32)

@torch.inference_mode()
def solve(m,p,bad,search,validation,depth=3,beam=4,heuristic=False):
    first=observe(p,bad,search);cache={bad:first};frontier=[bad];visited={bad}
    for d in range(depth):
        pool={}
        for sig in frontier:
            for nxt,i,new,after,x in neighbors(p,sig,search,cache[sig],cache):
                if nxt not in visited and nxt not in pool:pool[nxt]=(after,x)
        if not pool:break
        keys=list(pool);values=list(pool.values())
        if heuristic:scores=[a[0][0]-a[0][1]-.5*a[0][3] for a,_ in values]
        else:
            m.eval();z=m(torch.tensor([x for _,x in values],dtype=torch.float32))
            if not torch.isfinite(z).all():raise ValueError("nonfinite scores")
            scores=z.tolist()
        selected=sorted(range(len(keys)),key=lambda i:scores[i],reverse=True)[:beam]
        passing=[]
        for i in selected:
            if values[i][0][0][0]==1:
                candidate=p.source(keys[i])
                if lower_verify(candidate,search+validation):passing.append(candidate)
        if len(passing)==1:return passing[0],len(cache)
        if len(passing)>1:return None,len(cache)
        frontier=[keys[i] for i in selected];visited.update(frontier)
    return None,len(cache)

def measure(m,rows,heuristic=False):
    stats=dict(correct=0,wrong=0,abstained=0,total=len(rows),evaluated=0)
    for p,bad,target,s,v,h in rows:
        result,n=solve(m,p,bad,s,v,heuristic=heuristic);stats["evaluated"]+=n
        if result is None:stats["abstained"]+=1
        else:stats["correct" if lower_verify(result,h) else "wrong"]+=1
    return stats

def clone(m):return {k:v.detach().cpu().clone() for k,v in m.state_dict().items()}
def metric(r):return (-r["wrong"],r["correct"],-r["evaluated"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--presentations",type=int,default=PRESENTATIONS)
    p.add_argument("--test-per-group",type=int,default=1000);p.add_argument("--shards",type=int,default=25)
    p.add_argument("--fixtures-per-shard",type=int,default=256)
    a=p.parse_args()
    if not 10000<=a.presentations<=PRESENTATIONS or not 1<=a.shards<=50 or not 16<=a.fixtures_per_shard<=1024 or not 10<=a.test_per_group<=1000 or a.out.exists():p.error("budget")
    torch.set_num_threads(2);torch.manual_seed(95);rg=torch.Generator().manual_seed(9501)
    start=time.monotonic();m=Brain();opt=torch.optim.AdamW(m.parameters(),lr=.001)
    a.out.mkdir(parents=True);dev=fixtures("dev",9510,80,GROUPS[:4],(1,2,3))
    done=0;steps=0;best=None;bestkey=None;selected=0;short=None;states=0;generated=0
    milestones=[n for n in (100_000,500_000,1_000_000,2_500_000,a.presentations) if n<=a.presentations]
    milestones=sorted(set(milestones+[min(100_000,a.presentations)]))
    for shard in range(a.shards):
        rows=fixtures("train",9600+shard,a.fixtures_per_shard,GROUPS[:4],(1,2,3))
        x,y=training_data(rows,random.Random(9700+shard));states+=len(x);generated+=len(rows)
        limit=a.presentations*(shard+1)//a.shards
        while done<limit:
            next_mark=min([n for n in milestones if n>done]+[limit])
            n=min(BATCH,limit-done,next_mark-done)
            i=torch.randint(len(x),(n,),generator=rg)
            m.train();opt.zero_grad(set_to_none=True);z=m(x[i])
            loss=F.binary_cross_entropy_with_logits(z,y[i],pos_weight=torch.tensor(4.))
            if not torch.isfinite(loss):raise ValueError("nonfinite loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step();done+=n;steps+=1
            if done in milestones:
                d=measure(m,dev);key=metric(d)
                if short is None:short=clone(m);native.save(dict(architecture="repair95",weights=short,presentations=done),a.out/"early.pt")
                if bestkey is None or key>bestkey:
                    bestkey=key;best=clone(m);selected=done
                    native.save(dict(architecture="repair95",weights=best,presentations=done),a.out/"candidate.pt")
                print("MILESTONE",json.dumps(dict(presentations=done,dev=d,loss=float(loss.detach()))),flush=True)
        native.save(dict(architecture="repair95",weights=clone(m),optimizer=opt.state_dict(),presentations=done,steps=steps,rng=rg.get_state()),a.out/"latest.pt")
        progress=dict(presentations=done,target=a.presentations,steps=steps,shard=shard+1,generated_fixtures=generated,generated_action_rows=states,selected=selected,seconds=time.monotonic()-start)
        (a.out/"progress.json").write_text(json.dumps(progress,indent=2)+"\n")
        print("PROGRESS",json.dumps(progress),flush=True)
    assert done==a.presentations and best is not None
    # Freeze model selection before generating independent test suites.
    results={};early={};heuristic={}
    for k,g in enumerate(GROUPS):
        cases=fixtures("test",9800+k,a.test_per_group,(g,),(1,2,3))
        m.load_state_dict(best);results[g]=measure(m,cases)
        m.load_state_dict(short);early[g]=measure(m,cases)
        heuristic[g]=measure(m,cases,True)
        print("TEST",g,json.dumps(dict(best=results[g],early=early[g],heuristic=heuristic[g])),flush=True)
    score=lambda d:sum(x["correct"] for x in d.values())
    passed=all(x["wrong"]==0 for x in results.values()) and score(results)>=score(early) and score(results)>score(heuristic) and results["unseen_composition"]["correct"]>=a.test_per_group*.5
    report=dict(architecture="repair95",parameters=sum(p.numel() for p in m.parameters()),presentations=done,steps=steps,generated_fixtures=generated,generated_action_rows=states,
        selected_presentations=selected,results=results,early=early,heuristic=heuristic,net_correct_over_early=score(results)-score(early),
        net_correct_over_heuristic=score(results)-score(heuristic),research_gate=passed,
        checkpoint_sha256=hashlib.sha256((a.out/"candidate.pt").read_bytes()).hexdigest(),seconds=time.monotonic()-start,
        scope="Synthetic bounded two-argument integer Python programs. Independent finite checks; no general coding claim. Action presentations include repetitions.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n");print("RESULT",json.dumps(report),flush=True)
    return 0 if passed else 1
if __name__=="__main__":raise SystemExit(main())
