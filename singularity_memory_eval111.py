"""Independent matched synthetic memory evaluation against frozen W2 engine.

The search sees only public cases. Both arms' candidates are frozen before
independent execution. Expected independent outputs never enter the worker.
This is narrow comparison-family calibration, not natural defects, hidden
holdout security, native-model evaluation or general intelligence.
"""
import argparse,hashlib,json,subprocess,sys,tempfile,time
from pathlib import Path
BASE="62cce9523f595bdabcd3cd907dc76707e2d41ef6"
COHORT=[
    ("origin_gate","load",17,">"),
    ("permit_packet","quantity",37,">"),
    ("capacity_reached","units",117,">"),
    ("quota_met","amount",291,">"),
    ("ceiling_ok","measurement",503,"<"),
]
def canonical(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def spec_for(item):
    name,param,bound,op=item
    pred=lambda x:x>=bound if op==">" else x<=bound
    public=[bound-1,bound,bound+1]
    independent=[bound+x for x in (-47,-23,-5,-2,2,5,23,47)]
    source=f"def {name}({param}):\n    return {param} {op} {bound}\n"
    rows=[dict(module="waypoints",api=name,args=[x],expected=pred(x)) for x in public]
    held=[dict(args=[x],expected=pred(x)) for x in independent]
    assert not set(public)&set(independent)
    return source,dict(format="naroth-public-discovery-v1",goal="Inclusive comparison boundary",
                       scope=["waypoints.py"],dependencies=[],attempts=8,public=rows),held
def record(d,g,l,db,waypoints,result,image):
    c=result["contract"];sources=result["sources"]
    task=l.submit(db,dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=BASE,
              target="singularity-calibration-"+g.digest(c)[:24],source_sha256=g.digest([c,sources]),
              policy_sha256="a"*64,model_sha256=["0"*64],sandbox=image,budget_seconds=90,priority=1))
    events=dict(reproduced=dict(contract=c,baseline=result["baseline"],sources=sources),
                planned=dict(graph=result["graph_sha256"]),
                proposed=dict(operations=result["allowed"]),
                tested={k:result[k] for k in ("attempts","selected","status","reason","controls","memory")})
    for stage,receipt in events.items():
        actual,n=l.begin(db,task);assert actual==stage;l.finish(db,task,stage,n,receipt)
    ids=d.remember(waypoints,task,events)
    stage,n=l.begin(db,task);assert stage=="awaiting_review"
    l.finish(db,task,stage,n,dict(causal_waypoints=ids))
    return task,ids
PROBE="""import json,sys
from pathlib import Path
sys.path.insert(0,"/work")
import waypoints
data=json.loads(Path("/checks/inputs.json").read_text())
fn=getattr(waypoints,data["api"])
values=[fn(*row) for row in data["args"]]
print("W3_VALUES "+json.dumps(values,separators=(",",":")),flush=True)
"""
def independent(image,source,name,held):
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="naroth-memory-eval-") as t:
        t=Path(t);work=t/"work";checks=t/"checks";work.mkdir();checks.mkdir()
        (work/"waypoints.py").write_text(source,encoding="utf-8")
        (checks/"probe.py").write_text(PROBE,encoding="utf-8")
        (checks/"inputs.json").write_bytes(canonical(dict(api=name,args=[x["args"] for x in held])))
        cmd=["docker","run","--rm","--pull","never","--network","none","--read-only","--cap-drop","ALL",
             "--security-opt","no-new-privileges","--pids-limit","64","--memory","256m","--memory-swap","256m",
             "--cpus","1","--user","65534:65534","--ipc","none","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=32m",
             "--mount",f"type=bind,source={work},target=/work,readonly",
             "--mount",f"type=bind,source={checks},target=/checks,readonly",
             image,"timeout","-k","2s","20s","python","-I","-B","/checks/probe.py"]
        p=subprocess.run(cmd,capture_output=True,check=True,timeout=35)
        lines=[x for x in p.stdout.splitlines() if x.startswith(b"W3_VALUES ")]
        assert len(lines)==1 and len(lines[0])<4096
        vals=json.loads(lines[0][10:])
        assert type(vals) is list and len(vals)==len(held) and all(type(x) is bool for x in vals)
        mask=[a==b["expected"] for a,b in zip(vals,held)]
        return dict(passed=sum(mask),total=len(mask),mask=mask,seconds=round(time.monotonic()-start,6))
def run():
    ap=argparse.ArgumentParser();ap.add_argument("--engine",type=Path,required=True)
    ap.add_argument("--image",required=True);ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    engine=a.engine.resolve()
    actual=subprocess.check_output(["git","-C",str(engine),"rev-parse","HEAD"]).decode().strip()
    assert actual==BASE
    sys.path.insert(0,str(engine))
    import continuance_discovery110 as d,genesis_cogs105 as g,autogenesis_ledger104 as l
    assert Path(d.__file__).resolve().parent==engine
    # Freeze the complete independent cohort before training or construction.
    all_cases=[spec_for(item) for item in COHORT]
    cohort_sha=sha(canonical(all_cases))
    public={g.digest(row["args"]) for _,spec,_ in all_cases for row in spec["public"]}
    final={g.digest(row["args"]) for _,_,held in all_cases[1:] for row in held}
    assert not public&final and len(final)==32
    a.out.mkdir()
    (a.out/"cohort.json").write_bytes(canonical(dict(cohort_sha256=cohort_sha,cases=all_cases,
               synthetic=True,secret_holdout=False,engine=BASE)))
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="naroth-memory-matched-") as t:
        t=Path(t);train=t/"train";train.mkdir();source,spec,_=all_cases[0]
        (train/"waypoints.py").write_text(source,encoding="utf-8")
        training_start=time.monotonic()
        first=d.search(train,spec,BASE,a.image,seconds=60)
        assert first["status"]=="public_candidate" and first["selected"]
        with l.connect(t/"tasks.sqlite") as db:
            task,ids=record(d,g,l,db,t/"waypoints.sqlite",first,a.image)
            memory,state=d.read_memory(t/"waypoints.sqlite",db)
            assert state=="loaded" and len(memory)==len(ids)>0
        training_wall=round(time.monotonic()-training_start,6)
        # Hold memory constant. No new evaluation task can enter it.
        memhash=sha(canonical(memory));frozen=[]
        for i,(item,(source,spec,held)) in enumerate(zip(COHORT[1:],all_cases[1:])):
            root=t/("task-"+str(i));root.mkdir();(root/"waypoints.py").write_text(source,encoding="utf-8")
            record_pair={}
            for arm in (("cold","memory") if i%2==0 else ("memory","cold")):
                begin=time.monotonic()
                result=d.search(root,spec,BASE,a.image,seconds=60,memory=memory if arm=="memory" else ())
                duration=round(time.monotonic()-begin,6)
                assert (root/"waypoints.py").read_text()==source and sha(canonical(memory))==memhash
                select=result["selected"]
                obs_seconds=result["baseline"].get("seconds",0)+sum(x["observation"].get("seconds",0) for x in result["attempts"])
                record_pair[arm]=dict(status=result["status"],attempts=len(result["attempts"]),wall_seconds=duration,
                    observation_seconds=round(obs_seconds,6),positive_preferences=result["memory"]["positive_preferences"],
                    source_sha256=sha(source.encode()),pool_sha256=sha(canonical(result["allowed"])),
                    public_baseline=result["baseline"]["mask"],selected=select,
                    frozen_sha256=sha(canonical(select)),public_passed=result["attempts"][-1]["observation"]["passed"] if select else 0)
            assert record_pair["cold"]["pool_sha256"]==record_pair["memory"]["pool_sha256"]
            assert record_pair["cold"]["public_baseline"]==record_pair["memory"]["public_baseline"]
            frozen.append(dict(task=item[0],family="matched" if i<3 else "contrast",arms=record_pair))
        # Freeze both arms of every task before any independent execution.
        (a.out/"frozen.json").write_bytes(canonical(frozen))
        for i,row in enumerate(frozen):
            for arm,x in row["arms"].items():
                selected=x.pop("selected")
                if selected is None:
                    x["independent"]=dict(passed=0,total=8,not_executed=True)
                else:
                    assert sha(canonical(selected))==x["frozen_sha256"]
                    source=selected["changes"]["waypoints.py"]
                    x["independent"]=independent(a.image,source,row["task"],all_cases[i+1][2])
        totals={}
        for arm in ("cold","memory"):
            rows=[x["arms"][arm] for x in frozen]
            totals[arm]=dict(attempts=sum(x["attempts"] for x in rows),wall_seconds=round(sum(x["wall_seconds"] for x in rows),6),
                observation_seconds=round(sum(x["observation_seconds"] for x in rows),6),
                tasks_solved=sum(x["independent"]["passed"]==x["independent"]["total"] for x in rows),
                independent_passed=sum(x["independent"]["passed"] for x in rows),independent_total=32)
        receipt=dict(format="naroth-independent-matched-memory-v1",engine=BASE,image=a.image,cohort_sha256=cohort_sha,
            synthetic=True,secret_holdout=False,production_authorized=False,training=dict(attempts=len(first["attempts"]),
            wall_seconds=training_wall,memory_records=len(memory),memory_sha256=memhash),tasks=frozen,totals=totals,
            elapsed_seconds=round(time.monotonic()-start,6),cpu_seconds=None,
            limits=["Human-designed synthetic comparison family only.","Same public case pool and budgets; alternating arm order.",
                    "Final expectations withheld from construction; repository-visible cohort, not secret holdout.",
                    "No neural proposal, natural-defect or broad intelligence measurement."])
        (a.out/"receipt.json").write_bytes(canonical(receipt))
        print("W3_MEMORY_MATCHED "+json.dumps(receipt,sort_keys=True),flush=True)
if __name__=="__main__":run()
