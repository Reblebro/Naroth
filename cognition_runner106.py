"""Bounded public cognition worker; calibration is a separate action.
The final evaluation data and judge are not imported here."""
import argparse,contextlib,datetime,fcntl,json,os,random,resource,shutil,sys,tempfile,time
from pathlib import Path
import cognition_engine106 as e,genesis_cogs105 as g
import autogenesis_ledger104 as ledger,self_develop96 as d,topics
ROOT=Path(__file__).resolve().parent
CAPS=dict(reproduced=20,planned=5,proposed=5,tested=110,awaiting_review=5)
def observe(root,image,rows,changes=None,timeout=15):
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cognition-observe-") as folder:
        t=Path(folder);view=t/"view";view.mkdir();checks=t/"checks";checks.mkdir()
        for p in sorted(root.glob("*.py")):
            e.need(p.is_file() and not p.is_symlink() and p.stat().st_size<8192,"fixture source")
            shutil.copyfile(p,view/p.name)
        for path,text in (changes or {}).items():
            e.need((view/path).is_file() and Path(path).name==path,"write scope")
            (view/path).write_text(text)
        shutil.copyfile(ROOT/"cognition_observer106.py",checks/"probe.py")
        (checks/"cases.json").write_text(g.canonical([{k:v for k,v in r.items() if k!="expected"} for r in rows]))
        rec=d.sandbox(view,checks,"regression",image,timeout=timeout)
        r=rec.get("receipt")
        e.need(rec["status"]=="passed" and type(r) is dict and set(r)=={"suite","tests","passed","observed"},"sandbox observation "+rec["status"]+" "+rec.get("output","")[-500:])
        out=r["observed"];e.need(len(out)==len(rows),"observation length")
        mask=[g.canonical(x)==g.canonical(y["expected"]) for x,y in zip(out,rows)]
        return dict(passed=sum(mask),total=len(mask),observed=out,mask=mask,rows=g.digest(rows),seconds=round(time.monotonic()-start,6),image=image,source={p.name:g.sha(p.read_bytes()) for p in sorted(view.glob("*.py"))})
def search(root,c,t,image,ops,baseline,patterns,seed,seconds=90):
    start=time.monotonic();plans=e.transactions(ops)
    symptoms=e.symptom(t["public"],baseline);ranked=e.order(plans,patterns,symptoms,seed)
    attempts=[];selected=None
    for r in ranked[:c["budget"]]:
        remaining=seconds-(time.monotonic()-start)
        if remaining<=1:break
        p=r["plan"];a=dict(plan=p["id"],matches=r["matches"],matched_members=r["matched_members"])
        try:
            changes=e.apply(root,c,p,ops)
            o=observe(root,image,t["public"],changes,timeout=min(15,max(1,remaining)))
            a.update(status="observed",observation=o)
            if o["passed"]==o["total"]:selected=p
        except (ValueError,SyntaxError,OSError,RuntimeError,TypeError) as ex:a.update(status="invalid",reason=str(ex)[:600])
        attempts.append(a)
        if selected:break
    return dict(status="public_candidate" if selected else "unsatisfied",selected=selected,attempts=attempts,count=len(attempts),catalog_size=len(plans),symptoms=symptoms,retrieval=[dict(id=r["plan"]["id"],waypoints=r["matches"],members=r["matched_members"]) for r in ranked if r["matches"]],retrieved_patterns=sorted({i for r in ranked for i in r["matches"]}),seconds=round(time.monotonic()-start,6),cpu_seconds=round(time.process_time(),6),seed=seed)
def project(state,t):
    root=state/"projects"/t["id"];root.parent.mkdir(exist_ok=True)
    if not root.exists():e.materialize(root,t)
    e.need(root.is_dir() and not root.is_symlink() and set(x.name for x in root.iterdir())==set(t["files"]),"project scope")
    for p,src in t["files"].items():e.need(g.read(root,p)==src.encode(),"fixture changed")
    return root
def reserve(db,ident,stage,n):
    day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    with ledger.tx(db):
        db.execute("CREATE TABLE IF NOT EXISTS cognition_reservations(task TEXT,stage TEXT,attempt INTEGER,day TEXT,seconds INTEGER,PRIMARY KEY(task,stage,attempt))")
        used=db.execute("SELECT coalesce(sum(seconds),0) FROM cognition_reservations WHERE day=?",(day,)).fetchone()[0]
        e.need(used+CAPS[stage]<=1800,"daily reservation ceiling")
        db.execute("INSERT INTO cognition_reservations VALUES(?,?,?,?,?)",(ident,stage,n,day,CAPS[stage]))
    return used+CAPS[stage]
def seed_for(protocol,t):
    return int(g.digest([protocol["seed"],t["id"]])[:12],16)
def calibrate(q,protocol):
    q.state.mkdir(parents=True,exist_ok=False);db=q.state/"waypoints.sqlite";reports=[]
    for full in e.read(ROOT/"cognition/calibration.json"):
        t={k:v for k,v in full.items() if k!="validation"};root=project(q.state,t)
        c=e.contract(root,t,q.source,protocol["max_attempts"]);before=observe(root,q.image,t["public"])
        e.need(before["passed"]<before["total"],"calibration baseline")
        ops=e.enumerate_ops(root,c,t);r=search(root,c,t,q.image,ops,before,[],seed_for(protocol,t),protocol["task_seconds"])
        hidden=full["validation"];e.need(not {g.digest({k:v for k,v in x.items() if k!="expected"}) for x in t["public"]}&{g.digest({k:v for k,v in x.items() if k!="expected"}) for x in hidden},"calibration overlap")
        after=None;ids=[]
        if r["selected"]:
            changes=e.apply(root,c,r["selected"],ops);after=observe(root,q.image,hidden,changes)
            if after["passed"]==after["total"]:
                rejected=[dict(plan=a["plan"],observation=g.digest(a.get("observation",a))) for a in r["attempts"] if a["plan"]!=r["selected"]["id"]]
                ids=e.learn(db,t,before,r["selected"],after,rejected)
        reports.append(dict(id=t["id"],before=before,selection=r,validation=after,waypoints=ids))
    patterns=e.memory(db);e.need(len(patterns)>0,"no verified calibration memory")
    # Deliberately stale and incompatible decoys. No target-specific solutions.
    real=patterns[0]["pattern"];decoys=[dict(waypoint=-1,sha256=g.digest(dict(real,status="stale")),pattern=dict(real,status="stale")),dict(waypoint=-2,sha256=g.digest(dict(real,signature=dict(kind="unrelated"))),pattern=dict(real,signature=dict(kind="unrelated")))]
    q.out.mkdir();shutil.copyfile(db,q.out/"waypoints.sqlite")
    data=dict(format="cognition-calibration-v1",source=q.source,protocol=g.digest(protocol),reports=reports,patterns=patterns,decoys=decoys,production_authorized=False)
    d.atomic(q.out/"calibration.json",data)
    print("COGNITION_CALIBRATION",g.canonical(dict(tasks=len(reports),verified=sum(bool(x["waypoints"]) for x in reports),patterns=len(patterns),attempts=[x["selection"]["count"] for x in reports])),flush=True)
def run(q,protocol):
    q.state.mkdir(parents=True,exist_ok=True);q.out.mkdir(parents=True,exist_ok=True)
    cohort=e.read(ROOT/"cognition/public.json");rng=random.Random(protocol["seed"]);rng.shuffle(cohort)
    if q.only:cohort=[t for t in cohort if t["id"]==q.only];e.need(len(cohort)==1,"unknown task")
    patterns=[];calibration_hash=None
    if q.mode=="memory":
        e.need(q.calibration is not None,"verified memory required")
        data=e.read(q.calibration/"calibration.json")
        e.need(data["format"]=="cognition-calibration-v1" and data["source"]==q.source and data["protocol"]==g.digest(protocol) and data["production_authorized"] is False,"memory provenance")
        patterns=e.memory(q.calibration/"waypoints.sqlite");e.need(patterns==data["patterns"],"memory database drift")
        patterns+=data["decoys"];calibration_hash=g.digest(data)
    policy=g.digest(dict(mode=q.mode,protocol=g.digest(protocol),memory=calibration_hash,engine=g.sha((ROOT/"cognition_engine106.py").read_bytes()),runner=g.sha(Path(__file__).read_bytes())))
    reports=[];start=time.monotonic()
    with (q.state/"development.lock").open("a") as lock,(q.state/"work.lock").open("a") as lease:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lease,fcntl.LOCK_SH|fcntl.LOCK_NB)
        with ledger.connect(q.state/"tasks.sqlite") as db:
            for t in cohort:
                root=project(q.state,t);c=e.contract(root,t,q.source,protocol["max_attempts"])
                spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=q.source,target=t["id"],source_sha256=g.digest(c),policy_sha256=policy,model_sha256=["0"*64],sandbox=q.image,budget_seconds=145,priority=1)
                ident=ledger.submit(db,spec)
                while True:
                    _,phase,events,chain=ledger.task(db,ident)
                    if phase in ledger.TERMINAL:break
                    if (q.state/"pause").exists():print("COGNITION_PAUSED",ident,flush=True);return
                    attempt=ledger.begin(db,ident)
                    if attempt is None:break
                    stage,n=attempt;charged=reserve(db,ident,stage,n)
                    if stage=="reproduced":
                        before=observe(root,q.image,t["public"])
                        e.need(before["passed"]<before["total"],"seeded baseline unexpectedly passes")
                        result=dict(contract=c,baseline=before,symptoms=e.symptom(t["public"],before))
                    elif stage=="planned":
                        graph=g.graph(root,c["scope"]);result=dict(graph=g.digest(graph),slice=g.relevant(graph,c["entry"]),lexical={p:e.lexical(g.read(root,p).decode(),p) for p in c["scope"]},nodes=len(graph["nodes"]),edges=len(graph["edges"]),observed_symptoms=events["reproduced"]["symptoms"])
                    elif stage=="proposed":
                        ops=e.enumerate_ops(root,c,t);result=dict(operations=ops,catalog_size=len(e.transactions(ops)),hypotheses=[dict(operation=m["operation"]["id"],prediction="specified public discrepancy removed",disconfirmation="remaining discrepancy or new failure",signature=m["signature"],action=m["action"]) for m in ops],memory_digest=calibration_hash)
                    elif stage=="tested":
                        result=search(root,c,t,q.image,events["proposed"]["operations"],events["reproduced"]["baseline"],patterns,seed_for(protocol,t),protocol["task_seconds"])
                    else:
                        mem=q.state/"waypoints.sqlite";topic="Cognition public experiment receipts";topics.create(mem,topic)
                        body=g.canonical(dict(task=ident,contract=g.digest(c),graph=events["planned"]["graph"],hypotheses=g.digest(events["proposed"]),outcome=g.digest(events["tested"]),status=events["tested"]["status"],production_authorized=False))
                        kid=topics.note(mem,topic,"test","Experiment "+ident,body);result=dict(waypoint=kid,body_sha256=g.sha(body.encode()),review_only=True)
                    ledger.finish(db,ident,stage,n,result)
                    print("COGNITION_STAGE",g.canonical(dict(task=t["id"],stage=stage,attempt=n,chain=ledger.task(db,ident)[3],reserved=charged)),flush=True)
                    if q.hold==stage:
                        while True:time.sleep(1)
                _,phase,events,chain=ledger.task(db,ident);reports.append(dict(id=t["id"],task=ident,phase=phase,events=events,chain=chain))
            reserved=db.execute("SELECT coalesce(sum(seconds),0) FROM cognition_reservations").fetchone()[0]
    report=dict(format="cognition-public-plan-v1",source=q.source,mode=q.mode,protocol=g.digest(protocol),memory=calibration_hash,tasks=reports,seconds=round(time.monotonic()-start,6),reserved_seconds=reserved,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,production_authorized=False)
    d.atomic(q.out/"plan.json",report)
    print("COGNITION_PLAN",g.canonical(dict(mode=q.mode,tasks=[dict(id=r["id"],count=r["events"].get("tested",{}).get("count"),selected=bool(r["events"].get("tested",{}).get("selected")),retrieved=r["events"].get("tested",{}).get("retrieved_patterns",[])) for r in reports],seconds=report["seconds"],reserved=reserved)),flush=True)
def main():
    a=argparse.ArgumentParser();a.add_argument("action",choices=["calibrate","run"]);a.add_argument("--source",required=True);a.add_argument("--image",required=True);a.add_argument("--state",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--mode",choices=["cold","memory"],default="cold");a.add_argument("--calibration",type=Path);a.add_argument("--only");a.add_argument("--hold",choices=ledger.STAGES);q=a.parse_args()
    protocol=e.read(ROOT/"cognition/protocol.json")
    (calibrate if q.action=="calibrate" else run)(q,protocol)
if __name__=="__main__":main()
