"""Bounded durable native development worker; reuse Forge Docker and Waypoints.
No network in candidate execution. Native output, human comparator and actual
test observations have distinct attribution. No production effects.
"""
import argparse,ast,fcntl,hashlib,json,os,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
import autogenesis_ledger104 as l,autogenesis_contract104 as p,autogenesis_edits104 as edits
import self_develop96 as d,selfdev_import97 as forge,project_structure,topics
ROOT=Path(__file__).resolve().parent
MODEL_SHA=("814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707","edfefab5e1d000e8e9e153c1603b7a44898fa42ed3e3ba273919b5c098380f7b")
SOURCES=("project_review.py","crash_frames.py","project_logs.py","hardware.py")
POLICY=("autogenesis_contract104.py","autogenesis_edits104.py","autogenesis_observer104.py","autogenesis_worker104.py","autogenesis_ledger104.py","self_develop96.py","selfdev_import97.py","selfdev_full_regression97.py","project_structure.py","praxis100.py","native.py","settings.py","test_crash_frames45.py")
def policy_digest():return l.digest({n:d.digest((ROOT/n).read_bytes()) for n in POLICY})
def source(root,path):
    l.require(path in SOURCES,"source scope")
    f=root/path;l.require(f.is_file() and not f.is_symlink() and f.stat().st_size<=256*1024,"source bounds")
    return f.read_bytes()
def observe(root,image,c,hidden=False):
    rows=c.hidden if hidden else c.public
    with tempfile.TemporaryDirectory(prefix="autogenesis-probe-") as t:
        t=Path(t);view=t/"view";checks=t/"checks";view.mkdir();checks.mkdir()
        for n in SOURCES:(view/n).write_bytes(source(root,n))
        shutil.copyfile(ROOT/"autogenesis_observer104.py",checks/"probe.py")
        (checks/"cases.json").write_text(l.canonical([r[:3] for r in rows]))
        r=d.sandbox(view,checks,"regression",image,timeout=60)
        receipt=r.get("receipt")
        l.require(r["status"]=="passed" and type(receipt) is dict and set(receipt)=={"suite","tests","passed","observed"},"observation infrastructure "+r["status"])
        obs=receipt["observed"];l.require(type(obs) is list and len(obs)==len(rows),"observation count")
        # Strict comparison of actual typed observations; expected values remain on host.
        checks=[type(a) is type(b[-1]) and a==b[-1] for a,b in zip(obs,rows)]
        return dict(status="passed" if all(checks) else "failed",passed=sum(checks),total=len(rows),failures=[dict(index=i,actual=a,expected=b[-1]) for i,(a,b,ok) in enumerate(zip(obs,rows,checks)) if not ok],contract_sha256=l.digest(rows),image=image,seconds=r["seconds"])
def graph(root,c):
    rows=[project_structure.inventory(source(root,n),n) for n in SOURCES]
    return dict(scope="static AST spelling, unresolved dynamic calls",target=c.path,owner=c.symbol,files=rows,reverse_imports=[r["name"] for r in rows for i in r.get("imports",[]) if i["module"]==Path(c.path).stem])
def related(db,c,sha):
    if not db.exists():return []
    with topics.dbopen(db) as conn:
        rows=conn.execute("SELECT k.id,b.digest,b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest WHERE k.title LIKE 'Autogenesis %' ORDER BY k.id DESC LIMIT 32").fetchall()
    out=[]
    for ident,h,body in rows:
        if d.digest(body.encode())!=h:raise ValueError("Waypoint digest")
        value=json.loads(body)
        if value.get("component")==c.path or value.get("target")==c.id:
            out.append(dict(id=ident,digest=h,source_match=value.get("source_sha256")==sha,outcome=value.get("outcome"),target=value.get("target")))
    return out[:8]
def memory(db,ident,c,spec,events,chain):
    outcome=events["tested"]["outcome"]
    body=l.canonical(dict(task=ident,target=c.id,component=c.path,source_sha256=spec["source_sha256"],base=spec["base"],outcome=outcome,chain=chain,proposal_sha256=l.digest(events["proposed"]),test_sha256=l.digest(events["tested"])))
    # Idempotent content-addressed note. No repeated checkpoint side effect.
    topic="Autogenesis development";topics.create(db,topic)
    kid=topics.note(db,topic,"test","Autogenesis "+ident,body)
    return dict(knowledge_id=kid,body_sha256=d.digest(body.encode()),outcome=outcome,review_only=True,production_authorized=False)
def generate(model,prompt,max_tokens=64):
    import torch,native
    ids=[native.BOS]+native.encode(prompt);l.require(len(ids)+max_tokens<=model.config["context"],"context budget")
    out=[];stop="budget";model.eval()
    with torch.inference_mode():
        for _ in range(max_tokens):
            z=model(torch.tensor([ids]))[0,-1].clone();z[native.PAD]=z[native.BOS]=-float("inf")
            l.require(torch.isfinite(z[:256]).all().item(),"model logits")
            a=int(z.argmax())
            if a in (native.EOS,10):stop="eos" if a==native.EOS else "newline";break
            ids.append(a);out.append(a)
    return native.decode(out),stop,len(out)
def proposals(q,c,src):
    import torch,praxis100 as praxis
    torch.set_num_threads(2);rows=[]
    for name,path,sha in zip(("v98","copy"),(q.v98,q.copy),MODEL_SHA):
        model,_=praxis.load_model(path,sha)
        for typed in (False,True):
            prompt=c.prompt+(" E:" if typed else "")
            # For typed mode the model must generate the actual E: prefix.
            if typed:prompt=c.prompt+" Format E:expression. Answer:"
            budget=min(64,model.config["context"]-len(prompt.encode())-1)
            l.require(budget>=12,"context insufficient")
            start=time.monotonic();raw,stop,n=generate(model,prompt,budget)
            r=dict(backend="native-"+name,representation="typed-prefix" if typed else "direct-expression",checkpoint=sha,prompt=prompt,raw=raw,stop=stop,generated_tokens=n,seconds=round(time.monotonic()-start,4))
            try:
                l.require(stop!="budget","unterminated generation")
                _,patch=edits.decode(src,c,raw,typed);r.update(patch=patch,patch_sha256=d.digest(patch.encode()),status="proposed")
            except (ValueError,SyntaxError,TypeError) as e:r.update(status="invalid",reason=str(e)[:200])
            rows.append(r)
    raw=p.baseline_expr(c.id);_,patch=edits.decode(src,c,raw)
    rows.append(dict(backend="human-authored-control",representation="direct-expression",raw=raw,status="proposed",patch=patch,patch_sha256=d.digest(patch.encode())))
    return rows
def extra_regression(work,image):
    with tempfile.TemporaryDirectory() as t:
        t=Path(t);view=t/"view";checks=t/"checks";view.mkdir();checks.mkdir()
        for n in SOURCES:(view/n).write_bytes(source(work,n))
        shutil.copyfile(ROOT/"test_crash_frames45.py",checks/"test_crash_frames45.py")
        shutil.copyfile(ROOT/"autogenesis_crash_regression104.py",checks/"probe.py")
        r=d.sandbox(view,checks,"regression",image,timeout=60)
        l.require(r["status"]=="passed","crash-frame regression: "+r["output"][-1000:])
        return dict(status=r["status"],count=r["receipt"]["count"],seconds=r["seconds"])
def evaluate(q,c,spec,rows):
    out=[]
    for r in rows:
        a={k:r[k] for k in ("backend","representation","status")}
        if r["status"]!="proposed":out.append(a);continue
        a["patch_sha256"]=r["patch_sha256"]
        try:
            patch=r["patch"].encode();l.require(d.digest(patch)==r["patch_sha256"],"patch identity")
            with tempfile.TemporaryDirectory(prefix="autogenesis-candidate-") as t:
                work=Path(t)/"work";d.make_clone(q.repo,work)
                l.require(d.oid(work)==spec["base"],"stale source")
                patchfile=Path(t)/"candidate.patch";patchfile.write_bytes(patch)
                d.git(work,"apply","--check","--",str(patchfile));d.git(work,"apply","--",str(patchfile))
                l.require(d.git(work,"diff","--name-only").splitlines()==[c.path] and not d.git(work,"diff","--summary"),"patch scope")
                compile(source(work,c.path),c.path,"exec")
                public=observe(work,q.image,c);a["public"]=public
                if public["status"]!="passed":a["status"]="public_failure";out.append(a);continue
                hidden=observe(work,q.image,c,True);a["hidden"]=hidden
                if hidden["status"]!="passed":a["status"]="heldout_failure";out.append(a);continue
                d.git(work,"add","--",c.path)
                d.git(work,"-c","user.name=Naroth isolated experiment","-c","user.email=naroth@invalid","commit","-m","Disposable verified candidate "+c.id)
                a["candidate_tree"]=d.git(work,"rev-parse","HEAD^{tree}")
                full=forge.full_tests(work,q.image,profile="current")
                a["regression"]=full["receipt"]["counts"];a["crash_regression"]=extra_regression(work,q.image)
                a["status"]="verified_candidate"
        except (ValueError,RuntimeError,TypeError,KeyError,OSError,subprocess.SubprocessError) as ex:a.update(status="rejected",reason=str(ex)[:400])
        out.append(a)
    return dict(outcome="verified_native" if any(x["status"]=="verified_candidate" and x["backend"].startswith("native-") for x in out) else "verified_control" if any(x["status"]=="verified_candidate" for x in out) else "no_verified_candidate",results=out)
def setup(q):
    l.require(d.clean(q.repo),"source dirty")
    l.require(not q.state.resolve().is_relative_to(q.repo.resolve()),"state outside source")
    q.state.mkdir(parents=True,exist_ok=True,mode=0o700)
    for path,sha in zip((q.v98,q.copy),MODEL_SHA):l.require(path.is_file() and not path.is_symlink() and d.digest(path.read_bytes())==sha,"model digest")
    base=d.oid(q.repo)
    with l.connect(q.state/"tasks.sqlite") as db:
        for c in p.CONTRACTS:
            l.submit(db,dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=base,target=c.id,source_sha256=d.digest(source(q.repo,c.path)),policy_sha256=policy_digest(),model_sha256=list(MODEL_SHA),sandbox=q.image,budget_seconds=600,priority=c.priority))
def run(q):
    setup(q);deadline=time.monotonic()+q.seconds;start=time.monotonic()
    with (q.state/"development.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with (q.state/"work.lock").open("a") as work:
            fcntl.flock(work,fcntl.LOCK_SH|fcntl.LOCK_NB)
            with l.connect(q.state/"tasks.sqlite") as db:
                while time.monotonic()<deadline and not (q.state/"pause").exists():
                    ident=l.next_task(db)
                    if ident is None:break
                    spec,phase,events,chain=l.task(db,ident);c=p.BY_ID[spec["target"]]
                    src=source(q.repo,c.path).decode();l.require(d.oid(q.repo)==spec["base"] and d.clean(q.repo) and d.digest(src.encode())==spec["source_sha256"] and spec["policy_sha256"]==policy_digest() and spec["sandbox"]==q.image,"stale task")
                    attempt=l.begin(db,ident)
                    if attempt is None:continue
                    stage,n=attempt
                    if stage=="reproduced":
                        r=observe(q.repo,q.image,c)
                        # An actually passing contract is not a defect.
                        l.require(r["status"]=="failed","natural defect not reproduced")
                        result=dict(public=r,source_sha256=spec["source_sha256"],natural_source=True)
                    elif stage=="planned":
                        p.sites(src,c)
                        result=dict(backend="deterministic-source-analysis",hypothesis=c.description,preimage=c.span,graph=graph(q.repo,c),prior_waypoints=related(q.state/"waypoints.sqlite",c,spec["source_sha256"]),validation="public then heldout then full regression",native_reasoning_claim=False)
                    elif stage=="proposed":result=dict(rows=proposals(q,c,src))
                    elif stage=="tested":result=evaluate(q,c,spec,events["proposed"]["rows"])
                    else:result=memory(q.state/"waypoints.sqlite",ident,c,spec,events,chain)
                    l.finish(db,ident,stage,n,result)
                    print("AUTOGENESIS_STAGE",l.canonical(dict(task=ident,target=c.id,stage=stage,attempt=n,receipt=l.digest(result))),flush=True)
                    if q.hold_after==stage:
                        # Harness kills a real process after the durable boundary.
                        while True:time.sleep(1)
                print("AUTOGENESIS_SESSION",l.canonical(dict(seconds=round(time.monotonic()-start,3),eligible=l.next_task(db))),flush=True)
def report(q):
    rows=[]
    with l.connect(q.state/"tasks.sqlite") as db:
        for ident, in db.execute("SELECT id FROM dev_tasks ORDER BY id"):
            spec,phase,events,chain=l.task(db,ident)
            attempts=db.execute("SELECT stage,attempt,status FROM dev_attempts WHERE task=? ORDER BY stage,attempt",(ident,)).fetchall()
            rows.append(dict(task=ident,spec=spec,phase=phase,events=events,chain=chain,attempts=attempts))
    result=dict(format="autogenesis-review-v1",source=d.oid(q.repo),tasks=rows,production_authorized=False)
    d.atomic(q.out,result)
    print("AUTOGENESIS_REPORT",l.canonical(dict(tasks=[dict(target=r["spec"]["target"],phase=r["phase"],outcome=r["events"].get("tested",{}).get("outcome"),proposals=[dict(backend=x["backend"],status=x["status"]) for x in r["events"].get("tested",{}).get("results",[])]) for r in rows])),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","state","v98","copy"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);p.add_argument("--seconds",type=int,default=300);p.add_argument("--hold-after",choices=l.STAGES);p.add_argument("--out",type=Path);p.add_argument("--report",action="store_true");q=p.parse_args()
    l.require(1<=q.seconds<=600,"session budget")
    if q.report:report(q)
    else:run(q)
if __name__=="__main__":main()
