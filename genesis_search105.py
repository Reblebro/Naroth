"""Review-only cog planner. Existing Forge networkless sandbox and Autogenesis
ledger; candidate selection uses only ordinary public observations."""
import argparse,contextlib,datetime,fcntl,json,os,random,resource,shutil,subprocess,tempfile,time
from pathlib import Path
import genesis_cogs105 as g,genesis_edits105 as e,genesis_public105 as p
import self_develop96 as d,autogenesis_ledger104 as ledger,topics
ROOT=Path(__file__).resolve().parent
MODES=("deterministic","hybrid","no-graph","one-shot")
MAX_SECONDS=180
def source_view(root,dest,changes=None):
    dest.mkdir()
    for f in sorted(root.glob("*.py")):
        if f.name.startswith(("test_","genesis_","autogenesis_")):continue
        if f.is_file() and not f.is_symlink() and f.stat().st_size<=256*1024:
            shutil.copyfile(f,dest/f.name)
    for name,text in (changes or {}).items():
        g.need((dest/name).is_file(),"view scope");(dest/name).write_text(text)
def observe(root,image,rows,changes=None):
    with tempfile.TemporaryDirectory(prefix="genesis-observe-") as t:
        t=Path(t);source_view(root,t/"view",changes);checks=t/"checks";checks.mkdir()
        shutil.copyfile(ROOT/"genesis_observer105.py",checks/"probe.py")
        (checks/"cases.json").write_text(g.canonical([r[:2] for r in rows]))
        r=d.sandbox(t/"view",checks,"regression",image,timeout=15)
        receipt=r.get("receipt")
        g.need(r["status"]=="passed" and type(receipt) is dict and set(receipt)=={"suite","tests","passed","observed"},"observation infrastructure "+str(r["status"])+" "+r.get("output","")[-700:])
        out=receipt["observed"];g.need(type(out) is list and len(out)==len(rows),"observation count")
        passed=[g.canonical(a)==g.canonical(b[-1]) for a,b in zip(out,rows)]
        return dict(passed=sum(passed),total=len(rows),mask=passed,observed=out,contract_sha256=g.digest(rows),seconds=r["seconds"],image=image)
def reserve(db,task,stage,n):
    # Charge each attempt before work; a killed worker cannot refund the reservation.
    caps=dict(reproduced=40,planned=10,proposed=10,tested=240,awaiting_review=10)
    day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    with ledger.tx(db):
        db.execute("CREATE TABLE IF NOT EXISTS cog_reservations(task TEXT,stage TEXT,attempt INTEGER,day TEXT,seconds INTEGER,PRIMARY KEY(task,stage,attempt))")
        used=db.execute("SELECT coalesce(sum(seconds),0) FROM cog_reservations WHERE day=?",(day,)).fetchone()[0]
        g.need(used+caps[stage]<=1800,"daily reservation exhausted")
        db.execute("INSERT INTO cog_reservations VALUES(?,?,?,?,?)",(task,stage,n,day,caps[stage]))
    return used+caps[stage]
def feature(before,after,o,entry,graph_on):
    n=len(before);cost=abs(len(o["replacement"])-len(o["preimage"]))+8
    return [sum(before)/n,sum(after)/n,sum(a and not b for b,a in zip(before,after))/n,sum(b and not a for b,a in zip(before,after))/n,min(1.,cost/128),float(graph_on and o["path"]==entry[0]),float(all(after)),min(1.,n/12)]
def select(root,image,c,ops,before,mode,model,seed):
    start=time.monotonic();results=[];graph_on=mode!="no-graph"
    def priority(o):
        # Generic ranking: relevant module, known peer invariant, small edit.
        return (o["path"]!=c["entry"][0] if graph_on else False, o["kind"]!="peer-arity",abs(len(o["replacement"])-len(o["preimage"])),o["line"],o["id"])
    order=sorted(ops,key=priority) if graph_on else sorted(ops,key=lambda x:x["id"])
    # One-shot is deliberately equal-input, no diagnostic search.
    limit=1 if mode=="one-shot" else c["budget"]
    for op in order[:limit]:
        if time.monotonic()-start>=MAX_SECONDS:break
        r=dict(operation=op["id"],kind=op["kind"],path=op["path"])
        try:
            changes=e.apply(root,c,[op],ops)
            after=observe(root,image,c["public"],changes)
            r.update(status="tested",observation=after,features=feature(before["mask"],after["mask"],op,c["entry"],graph_on),changed_sha256={p:g.sha(s.encode()) for p,s in changes.items()})
        except (ValueError,SyntaxError,RuntimeError,TypeError,OSError) as ex:r.update(status="invalid",reason=str(ex)[:600])
        results.append(r)
    passing=[r for r in results if r["status"]=="tested" and r["observation"]["passed"]==r["observation"]["total"]]
    selected=None
    if passing:
        if mode=="hybrid":
            import genesis_rank105 as rank
            scores=rank.scores(model,[r["features"] for r in passing])
            for r,v in zip(passing,scores):r["native_score"]=v
            selected=max(passing,key=lambda x:(x["native_score"],x["operation"]))["operation"]
        else:selected=min(passing,key=lambda r:(r["features"][4],r["operation"]))["operation"]
    return dict(selected=selected,attempts=len(results),results=results,elapsed=time.monotonic()-start,status="public_candidate" if selected else "unsatisfied",attribution="learned ranking over mechanically generated candidates" if mode=="hybrid" else "deterministic typed search")
def record(db,task,c,events):
    title="Genesis "+task
    body=g.canonical(dict(task=task,contract=g.digest(c),graph=events["planned"]["graph_sha256"],outcome=events["tested"]["status"],candidate=events["tested"]["selected"],test=g.digest(events["tested"]),hypotheses=g.digest(events["proposed"]),authority="review-only"))
    name="Genesis reasoning experiments";topics.create(db,name);kid=topics.note(db,name,"test",title,body)
    return dict(waypoint=kid,body_sha256=g.sha(body.encode()),review_only=True)
def run(q):
    q.state.mkdir(parents=True,exist_ok=True);g.need(not q.state.resolve().is_relative_to(q.repo.resolve()),"private state outside source")
    root=q.repo.resolve();g.need(d.clean(root),"dirty baseline");head=d.oid(root)
    model=None;model_sha="0"*64
    if q.mode=="hybrid":
        import genesis_rank105 as rank
        model_sha=g.sha(q.model.read_bytes());model=rank.load(q.model)
    policy=g.digest(dict(mode=q.mode,sources={n:g.sha((ROOT/n).read_bytes()) for n in ("genesis_cogs105.py","genesis_edits105.py","genesis_public105.py","genesis_observer105.py","genesis_search105.py","genesis_rank105.py")}))
    reports=[];started=time.monotonic()
    with (q.state/"development.lock").open("a") as lock,(q.state/"work.lock").open("a") as lease:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lease,fcntl.LOCK_SH|fcntl.LOCK_NB)
        with ledger.connect(q.state/"tasks.sqlite") as db:
            for key in p.CASES:
                c=p.contract(root,head,key);spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=head,target=key,source_sha256=g.digest(c),policy_sha256=policy,model_sha256=[model_sha],sandbox=q.image,budget_seconds=600,priority=1)
                ident=ledger.submit(db,spec)
                while True:
                    _,phase,events,chain=ledger.task(db,ident)
                    if phase in ledger.TERMINAL:break
                    if (q.state/"pause").exists():return
                    attempt=ledger.begin(db,ident)
                    if attempt is None:break
                    stage,n=attempt;charged=reserve(db,ident,stage,n)
                    if stage=="reproduced":
                        r=observe(root,q.image,c["public"]);g.need(r["passed"]<r["total"],"natural defect not reproduced")
                        result=dict(contract=c,public=r)
                    elif stage=="planned":
                        graph=g.graph(root,c["scope"]);view=g.relevant(graph,c["entry"])
                        result=dict(graph_sha256=g.digest(graph),nodes=len(graph["nodes"]),edges=len(graph["edges"]),slice=view,reparsed=graph["reparsed"],uncertainty=graph["scope"])
                    elif stage=="proposed":
                        graph=g.graph(root,c["scope"]);ops,peer=e.propose(root,c,graph,q.mode!="no-graph")
                        result=dict(operations=ops,peer_patterns=peer,hypotheses=[dict(id=o["id"],prediction="public discrepancy removed",disconfirmation="public observation still fails",status="untested") for o in ops])
                    elif stage=="tested":result=select(root,q.image,c,events["proposed"]["operations"],events["reproduced"]["public"],q.mode,model,105)
                    else:result=record(q.state/"waypoints.sqlite",ident,c,events)
                    ledger.finish(db,ident,stage,n,result)
                    print("GENESIS_STAGE",g.canonical(dict(target=key,stage=stage,attempt=n,receipt=g.digest(result),reserved_seconds=charged)),flush=True)
                    if q.hold==stage:
                        while True:time.sleep(1)
                _,phase,events,chain=ledger.task(db,ident)
                reports.append(dict(key=key,id=ident,phase=phase,events=events,chain=chain))
            reserved=db.execute("SELECT sum(seconds) FROM cog_reservations").fetchone()[0]
    g.need(d.clean(root) and d.oid(root)==head,"baseline modified")
    result=dict(format="genesis-public-plan-v1",source=head,mode=q.mode,policy=policy,rank_sha256=model_sha,tasks=reports,seconds=time.monotonic()-started,reserved_seconds=reserved,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,production_authorized=False)
    d.atomic(q.out,result)
    print("GENESIS_PLAN",g.canonical(dict(mode=q.mode,tasks=[dict(key=r["key"],phase=r["phase"],selected=r["events"].get("tested",{}).get("selected"),attempts=r["events"].get("tested",{}).get("attempts"),public=r["events"].get("reproduced",{}).get("public",{}).get("passed")) for r in reports],seconds=result["seconds"])),flush=True)
def main():
    a=argparse.ArgumentParser()
    for k in ("repo","state","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--mode",choices=MODES,required=True);a.add_argument("--model",type=Path);a.add_argument("--image",required=True);a.add_argument("--hold",choices=ledger.STAGES);run(a.parse_args())
if __name__=="__main__":main()
