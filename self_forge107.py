"""Self-Forge: bounded natural-source lifetime discovery and candidate construction.
Trusted deterministic worker. No signing, production activation, arbitrary code generation or pushes.
Source is a verified installed slot or an explicitly supplied read-only source view.
"""
import argparse,ast,contextlib,copy,datetime,fcntl,json,os,re,shutil,tempfile,time
from pathlib import Path
import autogenesis_ledger104 as ledger,genesis_cogs105 as g,genesis_edits105 as edits
import cognition_engine106 as cognition,self_develop96 as d,topics
HERE=Path(__file__).resolve().parent
CAPS=dict(reproduced=20,planned=5,proposed=5,tested=110,awaiting_review=5)
SCOPE={"activity_monitor.py","collaboration_room.py","task_memory.py","waypoints.py","runtime.py","hardware.py","project_logs.py","build_report.py"}
PUBLIC=[dict(module=m,api=a,now=1800,nonce="a"*32) for m,aa in (("activity_monitor",("collect","history")),("collaboration_room",("collect","history")),("runtime",("preflight","serve"))) for a in aa]
def need(ok,msg):g.need(ok,msg)
def read(path):return json.loads(Path(path).read_text())
def objective(raw):
    need(type(raw) is dict and raw["format"]=="naroth-self-forge-objective-v1" and raw["authority"]=="review-only-disposable","objective authority")
    need(set(raw["scope"])<=SCOPE and len(raw["scope"])==len(set(raw["scope"])) and len(raw["scope"])>0,"scope")
    need(raw["budget"]==dict(attempts=8,search_seconds=90,reservation_seconds=145,daily_seconds=1800),"budget policy")
    # Fixed versioned objective semantics, not arbitrary text-derived authority.
    need(raw==read(HERE/"self-forge/objective.json"),"unrecognized objective")
    return raw
def owned_factories(tree):
    result=set()
    for f in tree.body:
        if not isinstance(f,ast.FunctionDef) or any(isinstance(n,(ast.Yield,ast.YieldFrom)) for n in ast.walk(f)):continue
        names={n.targets[0].id for n in f.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=="sqlite3.connect"}
        # Require an unambiguous local returned connection.
        returns=[n for n in ast.walk(f) if isinstance(n,ast.Return)]
        if len(returns)==1 and isinstance(returns[0].value,ast.Name) and returns[0].value.id in names:result.add(f.name)
    return result
def discover(root,scope):
    findings=[]
    for path in sorted(scope):
        src=g.read(root,path).decode();tree=ast.parse(src)
        if not any(isinstance(n,ast.Import) and any(a.name=="sqlite3" and a.asname in (None,"sqlite3") for a in n.names) for n in tree.body):continue
        factories=owned_factories(tree)|{"sqlite3.connect"}
        sites=[]
        for f in tree.body:
            if not isinstance(f,ast.FunctionDef):continue
            # Static ownership inference only. Actual behavior must confirm.
            local={n.id for n in ast.walk(f) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}|{a.arg for a in f.args.args}
            if "sqlite3" in local:continue
            for n in ast.walk(f):
                if not isinstance(n,ast.With) or len(n.items)!=1:continue
                item=n.items[0];call=item.context_expr;var=item.optional_vars
                if not isinstance(call,ast.Call) or not isinstance(var,ast.Name) or ast.unparse(call.func) not in factories:continue
                if isinstance(call.func,ast.Name) and call.func.id in local:continue
                # A later context may rebind the same name. Refuse an intervening read.
                positions=[x.lineno for x in ast.walk(f) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store) and x.id==var.id and x.lineno>n.end_lineno]
                limit=min(positions,default=10**9)
                if any(isinstance(x,ast.Name) and isinstance(x.ctx,ast.Load) and x.id==var.id and n.end_lineno<x.lineno<=limit for x in ast.walk(f)):continue
                if any(isinstance(x,ast.Return) and isinstance(x.value,ast.Name) and x.value.id==var.id for x in ast.walk(n)):continue
                if any(isinstance(x,(ast.Yield,ast.YieldFrom)) for x in ast.walk(n)):continue
                sites.append(dict(function=f.name,line=n.lineno,factory=ast.unparse(call.func),binding=var.id,span=[call.lineno,call.col_offset,var.end_lineno,var.end_col_offset],invariant="owned connection closes after transaction context exits",confidence="static candidate, requires runtime observation"))
        if sites:findings.append(dict(path=path,source_sha256=g.sha(src.encode()),sites=sites))
    return findings
def operations(root,finding):
    path=finding["path"];src=g.read(root,path).decode();tree=ast.parse(src);ops=[]
    need(g.sha(src.encode())==finding["source_sha256"],"source drift")
    for w in ast.walk(tree):
        if not isinstance(w,ast.With) or len(w.items)!=1:continue
        item=w.items[0];call=item.context_expr;var=item.optional_vars
        if not isinstance(call,ast.Call) or not isinstance(var,ast.Name):continue
        span=[call.lineno,call.col_offset,var.end_lineno,var.end_col_offset]
        if not any(s["span"]==span for s in finding["sites"]):continue
        node=copy.copy(call);node.end_lineno=var.end_lineno;node.end_col_offset=var.end_col_offset
        old=ast.get_source_segment(src,call)
        # Keep the original connection transaction context nested inside closing.
        replacement="contextlib.closing("+old+") as "+var.id+", "+var.id
        ops.append(edits.operation(path,src,node,replacement,"owned-sqlite"))
    need(len(ops)==len(finding["sites"]),"site identity")
    if not any(isinstance(n,ast.Import) and any(a.name=="contextlib" and a.asname is None for a in n.names) for n in tree.body):
        first=next(n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) and not (isinstance(n,ast.ImportFrom) and n.module=="__future__"))
        ops.append(edits.operation(path,src,first,"import contextlib\n"+ast.get_source_segment(src,first),"owned-sqlite"))
    return ops
def view(root,folder):
    folder.mkdir()
    for path in ("activity_monitor.py","collaboration_room.py","runtime.py"):
        (folder/path).write_bytes(g.read(root,path))
def observe(root,image,cases=PUBLIC,changes=None):
    with tempfile.TemporaryDirectory(prefix="self-forge-probe-") as t:
        t=Path(t);view(root,t/"view");checks=t/"checks";checks.mkdir()
        for name,src in (changes or {}).items():
            need((t/"view"/name).is_file(),"probe scope");(t/"view"/name).write_text(src)
        shutil.copyfile(HERE/"self_forge_probe107.py",checks/"probe.py");(checks/"cases.json").write_text(g.canonical(cases))
        result=d.sandbox(t/"view",checks,"regression",image,timeout=30)
        r=result.get("receipt");need(result["status"]=="passed" and type(r) is dict and set(r)=={"suite","tests","passed","observations"},"observation failed: "+str(result.get("output",""))[-700:])
        need(len(r["observations"])==len(cases),"observation count")
        return dict(cases=cases,observations=r["observations"],image=image,seconds=result["seconds"],exit_code=result["exit_code"],harness_sha256=g.sha((HERE/"self_forge_probe107.py").read_bytes()))
def without_lifetime(row):return {k:v for k,v in row.items() if k!="unclosed"}
def assess(before,after,path):
    need(before["cases"]==after["cases"],"case identity");target=path[:-3];improved=0
    for c,a,b in zip(before["cases"],before["observations"],after["observations"]):
        if without_lifetime(a)!=without_lifetime(b):return False
        if c["module"]==target:
            if b["unclosed"]!=0:return False
            improved+=a["unclosed"]
        elif a["unclosed"]!=b["unclosed"]:return False
    return improved>0
def reserve(db,ident,stage,n):
    day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    with ledger.tx(db):
        db.execute("CREATE TABLE IF NOT EXISTS self_forge_reservations(task TEXT,stage TEXT,attempt INTEGER,day TEXT,seconds INTEGER,PRIMARY KEY(task,stage,attempt))")
        used=db.execute("SELECT coalesce(sum(seconds),0) FROM self_forge_reservations WHERE day=?",(day,)).fetchone()[0]
        need(used+CAPS[stage]<=1800,"daily reservation ceiling")
        db.execute("INSERT INTO self_forge_reservations VALUES(?,?,?,?,?)",(ident,stage,n,day,CAPS[stage]))
    return used+CAPS[stage]
def manifest(root):
    m=read(root/"manifest.json");need(m["repository"]=="Reblebro/Naroth" and re.fullmatch("[0-9a-f]{40}",m["commit"]),"source manifest")
    for name,v in m["files"].items():
        p=root/name;need(p.resolve().is_relative_to(root.resolve()) and not p.is_symlink() and p.is_file(),"slot file scope")
        need(p.stat().st_size==v["size"] and g.sha(p.read_bytes())==v["sha256"],"slot content drift")
    return m
def execute(q):
    root=HERE;obj=objective(read(q.objective));m=manifest(root);base=m["commit"]
    need(q.state.resolve()!=root and not q.state.resolve().is_relative_to(root),"separate state")
    need(q.state.is_dir() and not q.state.is_symlink(),"state directory")
    policy=g.digest(dict(objective=obj,source=g.sha(Path(__file__).read_bytes()),probe=g.sha((HERE/"self_forge_probe107.py").read_bytes())))
    hashes={p:g.sha(g.read(root,p)) for p in obj["scope"]}
    spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=base,target="self-forge-reliability",source_sha256=g.digest(hashes),policy_sha256=policy,model_sha256=["0"*64],sandbox=q.image,budget_seconds=145,priority=1)
    with (q.state/"development.lock").open("a") as lock,(q.state/"work.lock").open("a") as lease:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lease,fcntl.LOCK_SH|fcntl.LOCK_NB)
        with ledger.connect(q.state/"tasks.sqlite") as db:
            ident=ledger.submit(db,spec)
            while True:
                _,phase,ev,chain=ledger.task(db,ident)
                if phase in ledger.TERMINAL:break
                if (q.state/"pause").exists():print("SELF_FORGE_PAUSED",ident,flush=True);return
                step=ledger.begin(db,ident)
                if step is None:break
                stage,n=step;charged=reserve(db,ident,stage,n)
                if stage=="reproduced":
                    found=discover(root,obj["scope"]);before=observe(root,q.image)
                    ranked=[]
                    for f in found:
                        count=sum(r["unclosed"] for c,r in zip(before["cases"],before["observations"]) if c["module"]+".py"==f["path"] and r["error"] is None)
                        ranked.append(dict(f,open_connections=count))
                    ranked.sort(key=lambda f:(-f["open_connections"],f["path"]))
                    result=dict(objective=policy,baseline=before,findings=ranked,source=hashes)
                elif stage=="planned":
                    ranked=ev["reproduced"]["findings"];eligible=[f for f in ranked if f["open_connections"]>0 and len(f["sites"])<=3]
                    slices=[]
                    for f in eligible:
                        path=f["path"];graph=g.graph(root,[path])
                        slices.append(dict(path=path,graph=g.digest(graph),lexical=cognition.lexical(g.read(root,path).decode(),path),nodes=len(graph["nodes"]),edges=len(graph["edges"]),hypothesis="transaction manager is not a connection owner",alternative="closing without transaction context may lose commits"))
                    result=dict(eligible=eligible,slices=slices)
                elif stage=="proposed":
                    plans=[]
                    for f in ev["planned"]["eligible"]:
                        path=f["path"];contract=g.contract(obj["goal"],{path:hashes[path]},[path,f["sites"][0]["function"]],obj["invariants"],[{"case":"public lifetime observation"}],base,8)
                        ops=operations(root,f);plans.append(dict(path=path,contract=contract,operations=ops,id=g.digest(ops)))
                    result=dict(plans=plans,attribution="self-generated deterministic AST transformation; not neural or externally supplied patch")
                elif stage=="tested":
                    before=ev["reproduced"]["baseline"];attempts=[];selected=None;start=time.monotonic()
                    for plan in ev["proposed"]["plans"][:8]:
                        if time.monotonic()-start>=90:break
                        try:
                            changes=edits.apply(root,plan["contract"],plan["operations"],plan["operations"],kinds=edits.KINDS+("owned-sqlite",))
                            after=observe(root,q.image,changes=changes);ok=assess(before,after,plan["path"])
                            attempts.append(dict(id=plan["id"],status="public-pass" if ok else "rejected",after=after))
                            if ok:selected=dict(plan=plan,changes=changes,hashes={p:g.sha(s.encode()) for p,s in changes.items()});break
                        except (ValueError,SyntaxError,OSError,RuntimeError,TypeError) as ex:attempts.append(dict(id=plan["id"],status="invalid",error=str(ex)[:400]))
                    result=dict(selected=selected,attempts=attempts,status="public_candidate" if selected else "abstained")
                else:
                    topic="Self-Forge natural source receipts";wp=q.state/"waypoints.sqlite";topics.create(wp,topic)
                    body=g.canonical(dict(task=ident,base=base,findings=g.digest(ev["reproduced"]),hypotheses=g.digest(ev["proposed"]),outcome=g.digest(ev["tested"]),status=ev["tested"]["status"],review_only=True))
                    result=dict(waypoint=topics.note(wp,topic,"test","Experiment "+ident,body),body_sha256=g.sha(body.encode()))
                ledger.finish(db,ident,stage,n,result)
                print("SELF_FORGE_STAGE",g.canonical(dict(task=ident,stage=stage,attempt=n,chain=ledger.task(db,ident)[3],reserved_seconds=charged)),flush=True)
                if q.hold==stage:
                    while True:time.sleep(1)
            _,phase,ev,chain=ledger.task(db,ident)
    need(manifest(root)==m,"installed source unchanged")
    report=dict(format="self-forge-frozen-plan-v1",source=base,tree=m["tree"],slot=root.name,manifest_sha256=g.sha((root/"manifest.json").read_bytes()),worker_sha256=g.sha(Path(__file__).read_bytes()),pid=os.getpid(),task=ident,phase=phase,chain=chain,events=ev,production_authorized=False)
    d.atomic(q.out,report)
    print("SELF_FORGE_PLAN",g.canonical(dict(base=base,slot=root.name,pid=os.getpid(),findings=ev.get("reproduced",{}).get("findings"),selected=ev.get("tested",{}).get("selected",{}).get("plan",{}).get("path") if ev.get("tested",{}).get("selected") else None,attempts=len(ev.get("tested",{}).get("attempts",[])))),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("state","objective","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);p.add_argument("--hold",choices=ledger.STAGES);execute(p.parse_args())
if __name__=="__main__":main()
