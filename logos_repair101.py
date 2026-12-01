"""Review-only natural memory budget defect witness; independent host-owned tests."""
import argparse,ast,time,tempfile,random,shutil
from pathlib import Path
import torch,native,logos101 as l,multiplicity99 as m,self_develop96 as d,self_evolve97 as e,selfdev_policy97 as policy

def expected(mem,limit,used):
    cap=int(limit) if limit and limit.isascii() and limit.isdigit() else None
    u=int(used) if used and used.isascii() and used.isdigit() else None
    available=mem.get("MemAvailable")
    if cap is not None and u is not None:available=min(available if available is not None else cap,max(0,cap-u))
    if cap is not None and available is not None:available=min(cap,available)
    return {k:v for k,v in (("limit",cap),("available",available)) if v is not None}
def probe():
    def make(rows):return tuple(("hardware","memory_budget",[mem,cap,used],expected(mem,cap,used)) for mem,cap,used in rows)
    public=make([({"MemAvailable":5000},"1000",None),({"MemAvailable":40},"100",None),({"MemAvailable":50},"100","80"),({},"100",None),({"MemAvailable":9},"max",None)])
    rng=random.Random(1010810);hidden=[]
    for _ in range(12):
        cap=rng.randrange(50,100000);a=rng.randrange(0,cap*3);u=rng.randrange(0,cap*2)
        hidden.extend([({"MemAvailable":a},str(cap),None),({"MemAvailable":a},str(cap),str(u)),({"MemAvailable":a},str(cap),"invalid"),({},str(cap),str(u))])
    return policy.Probe("memory-cap-without-current","hardware.py","memory_budget","Known hard memory cap is ignored when usage reading is unavailable.","Conservative memory availability.",("runtime_profile.py",),8,2,public,make(hidden),"bounded-return-expression")
def run_cap(root,image,pr,hidden=False):
    # Deliberately distinct from the protected historical Forge harness.
    # Only inputs, a read-only source module, and an observation adapter enter
    # the sandbox. The expected values remain with the host.
    rows=pr.hidden if hidden else pr.public
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp);view=tmp/"view";checks=tmp/"checks";view.mkdir();checks.mkdir()
        (view/"hardware.py").write_bytes((root/"hardware.py").read_bytes())
        shutil.copyfile(Path(__file__).with_name("logos_cap_observer101.py"),checks/"probe.py")
        d.atomic(checks/"cases.json",dict(requests=[r[:3] for r in rows]))
        (checks/"cases.json").chmod(0o644)
        result=e.verify_observations(d.sandbox(view,checks,"regression",image),rows)
        result["partition"]="heldout" if hidden else "public"
        result["harness_sha256"]=d.digest((checks/"probe.py").read_bytes())
        result["cases_sha256"]=d.digest(d.canonical(rows).encode())
        return result

def rewrite(source,expr):
    l.require(0<len(expr)<=120,"expression size")
    root=ast.parse(expr,mode="eval");allowed=(ast.Expression,ast.Name,ast.Load,ast.Constant,ast.Call,ast.IfExp,ast.BoolOp,ast.And,ast.Or,ast.Compare,ast.Is,ast.IsNot,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Eq,ast.NotEq,ast.UnaryOp,ast.Not)
    l.require(sum(1 for _ in ast.walk(root))<=48,"AST size")
    for node in ast.walk(root):
        l.require(type(node) in allowed,"expression syntax")
        if isinstance(node,ast.Name):l.require(node.id in ("limit","available","min","max"),"name")
        if isinstance(node,ast.Constant):l.require(node.value is None or type(node.value) in (bool,int) and abs(node.value)<=1000000,"constant")
        if isinstance(node,ast.Call):l.require(isinstance(node.func,ast.Name) and node.func.id in ("min","max") and len(node.args)==2 and not node.keywords,"call")
    fn=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="memory_budget"]
    nodes=[n.value.elts[1] for n in ast.walk(fn[0]) if isinstance(n,ast.Return) and isinstance(n.value,ast.Tuple) and ast.unparse(n.value)=="(limit, available)"]
    l.require(len(nodes)==1,"baseline source drift")
    return e.rewrite(source,nodes[0],"("+expr+")")
def generate(net,prompt):
    ids=[native.BOS]+native.encode(prompt);l.require(len(ids)+64<=192,"prompt budget");new=[];stop="budget";net.eval()
    with torch.inference_mode():
        for _ in range(64):
            z=net(torch.tensor([ids]))[0,-1].clone();z[native.PAD]=z[native.BOS]=-float("inf")
            t=int(z.argmax())
            if t in (native.EOS,10):stop="eos" if t==native.EOS else "newline";break
            new.append(t);ids.append(t)
    return native.decode(new).strip(),stop
def main():
    a=argparse.ArgumentParser()
    for k in ("repo","preferred","parent","selection","out"):a.add_argument("--"+k,type=Path,required=True)
    q=a.parse_args();torch.set_num_threads(2);repo=q.repo.resolve();head=d.oid(repo);image=d.image_id();pr=probe()
    _,src=e.source_file(repo,pr.path);baseline=run_cap(repo,image,pr);reg=e.run_probe(repo,image)
    l.require(baseline["status"]=="failed" and reg["status"]=="passed","natural defect not reproduced")
    dec=m.load(q.selection/"selection.json");cfg=l.plan()
    models=[("v98",q.preferred,cfg["preferred"]),("praxis",q.parent,cfg["parent"]),("logos",q.selection/"winner.pt",dec["winner_sha256"])]
    rows=[];prompts=["Python expression: clamp available to limit when both are not None, else available. Expr:","Given available and limit, return min when both known; otherwise available. Python:","Python return expression using available and limit. If neither is None choose smaller, else available:"]
    def assess(name,expr,stop,index):
        r=dict(backend=name,expression=expr,stop=stop,index=index)
        try:
            l.require(stop!="budget","unterminated")
            revised=rewrite(src,expr);patch=e.patch_for(repo,pr,revised);r["patch"]=patch.decode();r["patch_sha256"]=d.digest(patch)
            with tempfile.TemporaryDirectory() as tmp:
                work=Path(tmp)/"candidate";d.make_clone(repo,work);e.apply(work,pr,patch)
                public=run_cap(work,image,pr);r["public"]=public
                if public["status"]=="passed":
                    hidden=run_cap(work,image,pr,True);regression=e.run_probe(work,image);r.update(heldout=hidden,regression=regression)
                    r["status"]="verified_candidate" if hidden["status"]==regression["status"]=="passed" else "rejected"
                else:r["status"]="public_failure"
        except (ValueError,SyntaxError,TypeError,KeyError,OSError,RuntimeError) as exc:r.update(status="invalid_candidate",reason=str(exc)[:200])
        rows.append(r);return r
    for name,path,sha in models:
        net,_=l.load(path,sha)
        for i,prompt in enumerate(prompts):
            # After a failed public attempt, pass only a short public diagnostic,
            # never a hidden fixture or a reference implementation.
            if i and rows[-1]["backend"]==name and rows[-1]["status"]!="verified_candidate":
                prompt=("Previous expression rejected. "+("Syntax/name invalid. " if rows[-1]["status"]=="invalid_candidate" else "Public behavior failed. ")+prompt)
            # Keep the entire instruction inside the model context.
            if len(native.encode(prompt))+65>192:prompt=prompts[i]
            expr,stop=generate(net,prompt);result=assess(name,expr,stop,i)
            result["checkpoint_sha256"]=sha;result["prompt_sha256"]=m.hash_bytes(prompt.encode());result["feedback_round"]=i
    # Comparator authored from public contract only, no hidden-test feedback.
    for i,expr in enumerate(("available","min(available,limit)","min(available,limit) if limit is not None and available is not None else available")):assess("deterministic",expr,"eos",i)
    l.require(d.oid(repo)==head and d.clean(repo),"original changed")
    counts={n:dict(attempted=sum(x["backend"]==n for x in rows),verified=sum(x["backend"]==n and x["status"]=="verified_candidate" for x in rows)) for n in ("v98","praxis","logos","deterministic")}
    m.save(q.out,dict(format="logos-repair-v1",source=head,target=pr.id,baseline=baseline,regression=reg,results=rows,counts=counts,production_authorized=False))
    print("LOGOS_REPAIR",m.canonical(dict(counts=counts,attempts=[{k:v for k,v in x.items() if k in ("backend","status","reason")} for x in rows])),flush=True)
if __name__=="__main__":main()
