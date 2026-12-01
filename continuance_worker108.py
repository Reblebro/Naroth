"""Continuance public worker. Installed signed source only. No approval authority.
Candidate execution uses the existing networkless Forge sandbox.
"""
import argparse,ast,datetime,fcntl,json,os,shutil,tempfile,time
from pathlib import Path
import autogenesis_ledger104 as l,genesis_cogs105 as g,genesis_edits105 as e,self_develop96 as d,topics
ROOT=Path(__file__).resolve().parent
KIND="integer-ceiling"
def need(ok,msg):g.need(ok,msg)
def read(p):return json.loads(Path(p).read_text())
def manifest():
    m=read(ROOT/"manifest.json")
    for n,x in m["files"].items():
        p=ROOT/n;need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(ROOT) and p.stat().st_size==x["size"] and g.sha(p.read_bytes())==x["sha256"],"installed source drift")
    return m
def observe(root,image,rows,changes=None):
    with tempfile.TemporaryDirectory(prefix="continuance-probe-") as t:
        t=Path(t);work=t/"work";work.mkdir();checks=t/"checks";checks.mkdir()
        (work/"hardware.py").write_bytes(g.read(root,"hardware.py"))
        for n,s in (changes or {}).items():
            need(n=="hardware.py","scope");(work/n).write_text(s)
        shutil.copyfile(ROOT/"continuance_probe108.py",checks/"probe.py")
        (checks/"cases.json").write_text(g.canonical([{k:v for k,v in r.items() if k!="expected"} for r in rows]))
        r=d.sandbox(work,checks,"regression",image,timeout=15);x=r.get("receipt")
        need(r["status"]=="passed" and type(x) is dict and set(x)=={"suite","tests","passed","observed"},"observer infrastructure")
        need(len(x["observed"])==len(rows),"observation size")
        mask=[g.canonical(a)==g.canonical(b["expected"]) for a,b in zip(x["observed"],rows)]
        return dict(mask=mask,passed=sum(mask),total=len(rows),observed=x["observed"],source=g.sha((work/"hardware.py").read_bytes()),inputs=g.digest(rows),image=image,seconds=r["seconds"])
def operations(root):
    src=g.read(root,"hardware.py").decode();out=[]
    for f in ast.parse(src).body:
        if not isinstance(f,ast.FunctionDef):continue
        for n in ast.walk(f):
            if not isinstance(n,ast.Call) or ast.unparse(n.func)!="math.ceil" or len(n.args)!=1:continue
            a=n.args[0]
            if not isinstance(a,ast.BinOp) or not isinstance(a.op,ast.Div):continue
            if not all(isinstance(x,ast.Call) and ast.unparse(x.func)=="int" and len(x.args)==1 and isinstance(x.args[0],ast.Name) for x in (a.left,a.right)):continue
            x,y=ast.unparse(a.left),ast.unparse(a.right)
            for replacement in (f"{x} // {y}",f"({x} + {y} - 1) // {y}",f"-(-{x} // {y})"):
                out.append(e.operation("hardware.py",src,n,replacement,KIND))
    return out
def execute(q):
    m=manifest()
    if any(p in m["files"] for p in ("continuance/discovery.json","continuance/public-diagnostic110.json","continuance/public-discovery110.json")):
        need("continuance_discovery110.py" in m["files"],"discovery module not manifest-bound")
        import continuance_discovery110 as discovery
        return discovery.execute_installed(q,m,manifest)
    spec0=read(ROOT/"continuance/protocol.json")
    rows=spec0["public"];need(spec0["scope"]==["hardware.py"],"scope")
    c=g.contract(spec0["goal"],{"hardware.py":g.sha(g.read(ROOT,"hardware.py"))},["hardware.py","limit_cpu"],["exact integer CPU quota bound","unchanged valid fallback and memory semantics"],rows,m["commit"],8)
    policy=g.digest([spec0,g.sha(Path(__file__).read_bytes()),g.sha((ROOT/"continuance_probe108.py").read_bytes())])
    spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=m["commit"],target="integer-resource-boundary",source_sha256=g.digest(c),policy_sha256=policy,model_sha256=["0"*64],sandbox=q.image,budget_seconds=90,priority=1)
    start=time.monotonic()
    with (q.state/"development.lock").open("a") as lock,(q.state/"work.lock").open("a") as lease:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lease,fcntl.LOCK_SH|fcntl.LOCK_NB)
        with l.connect(q.state/"tasks.sqlite") as db:
            ident=l.submit(db,spec)
            while True:
                _,phase,ev,chain=l.task(db,ident)
                if phase in l.TERMINAL:break
                if (q.state/"pause").exists():return
                attempt=l.begin(db,ident)
                if attempt is None:break
                stage,n=attempt
                if stage=="reproduced":
                    b=observe(ROOT,q.image,rows);result=dict(contract=c,baseline=b,observed_at=int(time.time()),confidence="reproduced" if b["passed"]<b["total"] else "no failure in scoped cases")
                elif stage=="planned":
                    graph=g.graph(ROOT,["hardware.py"]);result=dict(graph=g.digest(graph),slice=g.relevant(graph,c["entry"]),hypotheses=["floating point rounding at integer boundary","rounding direction error","no actionable discrepancy"],evidence=g.digest(ev["reproduced"]))
                elif stage=="proposed":
                    ops=operations(ROOT) if ev["reproduced"]["baseline"]["passed"]<len(rows) else [];result=dict(operations=ops,attribution="deterministic typed alternatives")
                elif stage=="tested":
                    b=ev["reproduced"]["baseline"];ops=ev["proposed"]["operations"];attempts=[];selected=None
                    for op in ops:
                        if time.monotonic()-start>75:break
                        changes=e.apply(ROOT,c,[op],ops,kinds=(KIND,))
                        a=observe(ROOT,q.image,rows,changes)
                        attempts.append(dict(operation=op["id"],observation=a,status="public-pass" if a["passed"]==a["total"] else "rejected"))
                        if a["passed"]==a["total"]:
                            selected=dict(operation=op,changes=changes,sha256=g.sha(changes["hardware.py"].encode()));break
                    result=dict(selected=selected,attempts=attempts,status="public_candidate" if selected else "abstained")
                else:
                    dbpath=q.state/"waypoints.sqlite";topic="Continuance public development";topics.create(dbpath,topic)
                    body=g.canonical(dict(task=ident,base=m["commit"],evidence=g.digest(ev["reproduced"]),alternatives=g.digest(ev["proposed"]),outcome=g.digest(ev["tested"])))
                    result=dict(waypoint=topics.note(dbpath,topic,"test","Experiment "+ident,body),body_sha256=g.sha(body.encode()))
                l.finish(db,ident,stage,n,result)
            _,phase,ev,chain=l.task(db,ident)
    need(manifest()==m,"installed source changed")
    d.atomic(q.out,dict(format="continuance-plan-v1",source=m["commit"],tree=m["tree"],slot=ROOT.name,manifest_sha256=g.sha((ROOT/"manifest.json").read_bytes()),worker_sha256=g.sha(Path(__file__).read_bytes()),pid=os.getpid(),task=ident,phase=phase,chain=chain,events=ev,elapsed=round(time.monotonic()-start,6),production_authorized=False))
def main():
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--image",required=True);execute(a.parse_args())
if __name__=="__main__":main()
