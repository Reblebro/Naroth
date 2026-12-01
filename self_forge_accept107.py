"""Independent hosted Self-Forge review and activation harness.
The worker never receives the test signing key, hidden checks or Git write authority.
Only signed, explicitly authorized disposable test slots are activated.
"""
import argparse,contextlib,fcntl,json,os,shutil,signal,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import bootstrap as b,build,verify as v,install_review as installer,client,task_queue,node_status
import self_forge107 as f,genesis_cogs105 as g,genesis_edits105 as edits,autogenesis_ledger104 as ledger,self_develop96 as d,topics
import selfdev_import97 as forge,autogenesis_worker104 as inherited
SHA="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
EXPECTED="94dfb23a04cd9e7ee85b48b991d83ed3f5df891ab2423141631a23c0f6aa1fcf"
NAMES=("self_forge107.py","self_forge_probe107.py","autogenesis_ledger104.py","genesis_cogs105.py","genesis_edits105.py","cognition_engine106.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py","native.py","activity_monitor.py","collaboration_room.py","task_memory.py","hardware.py","project_logs.py","build_report.py","report_bridge.py","project_review.py","self-forge/objective.json")
PATHS={n:n for n in NAMES}|{"runtime.py":"perpetuity/runtime.py","engine.py":"perpetuity/engine.py"}
def need(ok,msg):v.require(ok,msg)
def payload(repo,seq,epoch):
    commit=d.oid(repo);tree=d.git(repo,"rev-parse","HEAD^{tree}")
    files={n:d.code.git(repo,"show",commit+":"+p) for n,p in PATHS.items()}
    files["dependency-lock.json"]=v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))
    raw,data=build.build(files,seq,commit,tree,epoch)
    need((raw,data)==build.build(files,seq,commit,tree,epoch),"reproducible package")
    return raw,data
def private_worker_env(home):
    return {"PATH":"/usr/bin:/bin","HOME":str(home),"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
def hidden(root,image,changes=None):
    with tempfile.TemporaryDirectory(prefix="forge-independent-") as t:
        t=Path(t);f.view(root,t/"view");checks=t/"checks";checks.mkdir()
        for path,src in (changes or {}).items():(t/"view"/path).write_text(src)
        shutil.copyfile(ROOT/"self_forge_hidden107.py",checks/"probe.py")
        r=d.sandbox(t/"view",checks,"regression",image,timeout=60)
        rec=r.get("receipt");need(r["status"]=="passed" and type(rec) is dict and set(rec)=={"suite","tests","passed","observations"},"independent behavioral witness: "+str(r["output"])[-2500:])
        return rec["observations"]
def semantic(rows):
    if isinstance(rows,dict):return {k:semantic(x) for k,x in rows.items() if k!="closed"}
    return rows
def compare(before,after,path):
    need(semantic(before)==semantic(after),"independent functional regression")
    target=path[:-3];improvement=0
    for module,rows in before.items():
        for name,a in rows.items():
            if not isinstance(a,dict) or "opened" not in a:continue
            z=after[module][name]
            if module==target:
                need(z["closed"]==z["opened"],"owned connection still open")
                improvement+=z["closed"]-a["closed"]
            else:need(a["closed"]==z["closed"],"unrelated ownership changed")
    need(improvement>0,"no independently measured improvement");return improvement
def freeze(plan,slot,state,work,image):
    manifest=f.manifest(slot);need(plan["source"]==manifest["commit"]==d.oid(work) and plan["tree"]==manifest["tree"] and plan["slot"]==slot.name and plan["manifest_sha256"]==g.sha((slot/"manifest.json").read_bytes()),"active-slot provenance")
    need(plan["worker_sha256"]==manifest["files"]["self_forge107.py"]["sha256"] and plan["phase"]=="awaiting_review" and plan["production_authorized"] is False,"worker identity")
    with ledger.connect(state/"tasks.sqlite") as db:
        spec,phase,ev,chain=ledger.task(db,plan["task"]);need(phase==plan["phase"] and ev==plan["events"] and chain==plan["chain"] and spec["base"]==plan["source"],"durable stage chain")
    chosen=ev["tested"]["selected"];need(chosen is not None,"worker abstained")
    p=chosen["plan"];path=p["path"];need(path in f.SCOPE and p in ev["proposed"]["plans"],"scope")
    scan=f.discover(slot,f.SCOPE);found=next(x for x in scan if x["path"]==path)
    need(f.operations(slot,found)==p["operations"] and p["id"]==g.digest(p["operations"]),"independent typed replay")
    changes=edits.apply(slot,p["contract"],p["operations"],p["operations"],kinds=edits.KINDS+("owned-sqlite",))
    need(changes==chosen["changes"] and chosen["hashes"]=={n:g.sha(x.encode()) for n,x in changes.items()},"frozen patch identity")
    need(set(changes)=={path} and (work/PATHS[path]).read_bytes()==(slot/path).read_bytes(),"Git preimage")
    before=f.observe(slot,image);after=f.observe(slot,image,changes=changes)
    need(before["observations"]==ev["reproduced"]["baseline"]["observations"] and f.assess(before,after,path),"public replay")
    independent_before=hidden(slot,image);independent_after=hidden(slot,image,changes)
    gain=compare(independent_before,independent_after,path)
    return path,changes,dict(before=independent_before,after=independent_after,closed_additional=gain,public_before=before,public_after=after,plan_sha256=g.digest(plan))
def commit_candidate(work,path,changes):
    base=d.oid(work);p=PATHS[path];(work/p).write_text(changes[path])
    need(d.git(work,"diff","--name-only").splitlines()==[p] and not d.git(work,"diff","--summary"),"change scope")
    patch=d.code.git(work,"diff","--",p)
    d.git(work,"add","--",p)
    d.git(work,"-c","user.name=Naroth deterministic self-forge","-c","user.email=naroth-review@invalid","commit","-m","Self-Forge verified owned connection cleanup in "+p)
    need(d.clean(work),"candidate worktree clean")
    return base,patch
def regress(work,image):
    full=forge.full_tests(work,image,profile="current");extra=inherited.extra_regression(work,image)
    return dict(counts=full["receipt"]["counts"],extra=extra)
def child_docker(pid):
    try:children=Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    except OSError:return None
    for child in children:
        try:a=[os.fsdecode(x) for x in Path(f"/proc/{child}/cmdline").read_bytes().split(b"\0") if x]
        except OSError:continue
        if a and Path(a[0]).name=="docker" and "run" in a and "--name" in a:
            name=a[a.index("--name")+1]
            if name.startswith("seth-exp-"):return int(child),name
    return None
def stop_worker(p):
    if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=10)
def state_rows(state):
    with ledger.connect(state/"tasks.sqlite") as db:
        a=db.execute("SELECT task,stage,attempt,status FROM dev_attempts ORDER BY rowid").fetchall()
        ev=db.execute("SELECT task,phase,chain FROM dev_events ORDER BY rowid").fetchall()
        r=db.execute("SELECT task,stage,attempt,seconds FROM self_forge_reservations ORDER BY rowid").fetchall()
    return dict(attempts=a,events=ev,reservations=r,seconds=sum(x[-1] for x in r))
def run_worker(slot,state,image,out,home,interrupt=False):
    cmd=[sys.executable,"-B",str(slot/"self_forge107.py"),"--state",str(state),"--objective",str(slot/"self-forge/objective.json"),"--image",image,"--out",str(out/"plan.json")]
    env=private_worker_env(home);out.mkdir();recovery=None
    if interrupt:
        with (out/"interrupted.log").open("wb") as log:
            p=subprocess.Popen(cmd,cwd=slot,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True);pid=p.pid;container=None
            try:
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    need(p.poll() is None,"worker exited before sandbox: "+(out/"interrupted.log").read_text()[-1200:])
                    hit=child_docker(pid)
                    if hit:child,container=hit;stop_worker(p);break
                    time.sleep(.005)
                need(container is not None and p.returncode==-9,"actual in-stage kill")
            finally:
                stop_worker(p)
                if container:subprocess.run(["docker","rm","-f",container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
        interrupted=state_rows(state);need(interrupted["seconds"]==20 and len(interrupted["attempts"])==1 and not interrupted["events"],"first reservation")
        with (out/"boundary.log").open("wb") as log:
            p=subprocess.Popen(cmd+["--hold","reproduced"],cwd=slot,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                deadline=time.monotonic()+60;committed=None
                while time.monotonic()<deadline:
                    need(p.poll() is None,"worker exited before boundary: "+(out/"boundary.log").read_text()[-1200:])
                    s=state_rows(state)
                    if len(s["events"])==1:committed=s;stop_worker(p);break
                    time.sleep(.05)
                need(committed is not None and p.returncode==-9,"committed boundary interruption")
            finally:stop_worker(p)
        need(committed["seconds"]==40 and committed["attempts"][0][-1]=="interrupted","reservation retained")
        (state/"pause").touch();subprocess.run(cmd,cwd=slot,env=env,check=True,timeout=30);need(state_rows(state)==committed,"pause preserves state");(state/"pause").unlink()
        recovery=dict(in_stage=dict(worker_pid=pid,docker_child=child,container=container),interrupted=interrupted,committed=committed,pause=True)
    start=time.monotonic()
    with (out/"worker.log").open("wb") as log:
        p=subprocess.run(cmd,cwd=slot,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    need(p.returncode==0,"worker failure: "+(out/"worker.log").read_text()[-4000:])
    result=f.read(out/"plan.json");need(result["pid"]>1 and result["slot"]==slot.name,"worker origin")
    if recovery:
        final=state_rows(state);need(final["events"][0]==recovery["committed"]["events"][0] and len(final["events"])==5 and final["seconds"]==165,"exact continuation")
        recovery["final"]=final;d.atomic(out/"recovery.json",recovery)
    return result,recovery,round(time.monotonic()-start,6)
def main():
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--image",required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();q.out.mkdir()
    repo=q.repo.resolve();base=d.oid(repo);need(d.clean(repo),"clean exact repository");need(v.sha(v.read(q.model))==SHA,"preferred v98 archive identity")
    with tempfile.TemporaryDirectory(prefix="self-forge-hosted-") as td:
        host=Path(td);home=host/"owner-fixture";home.mkdir();workerhome=host/"worker-home";workerhome.mkdir();channel=home/"channel";channel.mkdir();keys=host/"test-signer";keys.mkdir()
        key=keys/"private.pem";pub=keys/"public.pem";msg=keys/"input";sig=keys/"signature"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True,stderr=subprocess.DEVNULL)
        model=home/"model.pt";shutil.copyfile(q.model,model)
        model_contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=SHA,probe_output_sha256=EXPECTED,architecture="byte",torch="2.6.0+cpu")
        work=host/"candidate-repository";d.make_clone(repo,work);need(d.oid(work)==base,"source snapshot")
        epoch=int(time.time())
        def approve(raw,data):
            m=v.parse(raw);need(m["bundle"]["sha256"]==v.sha(data),"bundle hash");v.atomic(msg,raw)
            subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(msg),"-out",str(sig)],check=True,stderr=subprocess.DEVNULL)
            s=sig.read_bytes();v.verify(raw,s,pub);v.atomic(channel/(m["bundle"]["sha256"]+".zip"),data);v.atomic(channel/"approved.sig",s);v.atomic(channel/"approved.json",raw);return s
        raw,data=payload(work,301,epoch);s=approve(raw,data)
        installer.install(home,raw,s,data,pub,str(channel),1,model_contract=model_contract)
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control"
        conversation=state/"conversation.json";conversation.write_text('{"messages":["owner fixture"]}')
        knowledge=state/"waypoints.sqlite";topics.create(knowledge,"Owner fixture");owner_note=topics.note(knowledge,"Owner fixture","note","Original","owner fixture knowledge")
        queued=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
        svc=b.Service(root,state,str(channel),control/"owner.pub")
        def healthy(seq):
            svc.poll();st=v.get(root/"status.json")
            need(st["phase"]=="healthy" and st["active"].startswith("slot-"+str(seq)+"-") and st["process"]["ready"] and st["process"]["model_sha256"]==SHA and st["process"]["probe_output_sha256"]==EXPECTED,"active native health "+str(st))
            slot,m=v.installed(root,st["active"],control/"owner.pub");need(m["commit"]==d.oid(work),"active Git source")
            return st,slot,m
        initial,slot,m=healthy(301);baseline_regression=regress(work,q.image);rows=[];old=None
        try:
            for label,seq in (("A",302),("B",303)):
                active,slot,m=healthy(seq-1);folder=q.out/label
                plan,recovery,seconds=run_worker(slot,state,q.image,folder,workerhome,interrupt=label=="A")
                path,changes,evidence=freeze(plan,slot,state,work,q.image)
                need(path!=old,"second independent module");old=path
                parent,patch=commit_candidate(work,path,changes);candidate=d.oid(work)
                regression=regress(work,q.image)
                raw,data=payload(work,seq,epoch);manifest=v.parse(raw)
                need(manifest["commit"]==candidate and manifest["files"][path]["sha256"]==g.sha(changes[path].encode()),"candidate package source")
                (folder/"candidate.patch").write_bytes(patch);(folder/"manifest.json").write_bytes(raw);(folder/"bundle.zip").write_bytes(data)
                approval=approve(raw,data);active_after,newslot,_=healthy(seq)
                need(active_after["active"]!=active["active"] and active_after["process"]["pid"]!=active["process"]["pid"] and active_after["previous"]==active["active"],"actual activation")
                evidence.update(label=label,base=parent,commit=candidate,tree=manifest["tree"],path=PATHS[path],patch_sha256=g.sha(patch),bundle_sha256=g.sha(data),manifest_sha256=g.sha(raw),fixture_signature_sha256=g.sha(approval),worker_pid=plan["pid"],worker_slot=plan["slot"],worker_sha256=plan["worker_sha256"],source_before=active["process"],source_after=active_after["process"],attempts=len(plan["events"]["tested"]["attempts"]),seconds=seconds,regression=regression,recovery=recovery,attribution="self-generated deterministic AST; no native model proposal",production_authorized=False)
                d.atomic(folder/"verification.json",evidence)
                topics.create(knowledge,"Self-Forge independently verified repairs")
                topics.note(knowledge,"Self-Forge independently verified repairs","finding","Verified "+candidate,g.canonical(dict(path=PATHS[path],invariant="owned SQLite context closes after commit/rollback",source=parent,candidate=candidate,patch=evidence["patch_sha256"],verification=g.digest(evidence),confidence="independent normal/exception witness",limits="known SQLite ownership, nonescaping local binding")))
                rows.append(evidence)
                print("SELF_FORGE_ACCEPTED",g.canonical({k:evidence[k] for k in ("label","base","commit","tree","path","closed_additional","patch_sha256","bundle_sha256","worker_pid","worker_slot","attempts","regression")}),flush=True)
            btip=d.oid(work);bslot=v.pointer(root,"current");bproc=svc.health["pid"]
            need(rows[1]["base"]==rows[0]["commit"] and rows[1]["worker_slot"]==rows[0]["source_after"]["slot"],"B from activated A")
            d.git(work,"branch","review/self-forge-candidates",btip);bundle=q.out/"candidate-chain.bundle";d.git(work,"bundle","create",str(bundle),"refs/heads/review/self-forge-candidates","^"+base);d.git(work,"bundle","verify",str(bundle))
            bad=work/"perpetuity/runtime.py";src=bad.read_text();needle="    a.state.mkdir(exist_ok=True)";need(src.count(needle)==1,"unhealthy fixture insertion")
            bad.write_text(src.replace(needle,"    raise SystemExit(19)"));d.git(work,"add","--","perpetuity/runtime.py");d.git(work,"-c","user.name=Independent negative control","-c","user.email=fixture@invalid","commit","-m","TEST ONLY unhealthy runtime C")
            raw,data=payload(work,304,epoch);approve(raw,data);svc.poll();rollback=v.get(root/"status.json")
            need(rollback["phase"]=="rolled_back" and rollback["active"]==bslot and rollback["health_verified"] and rollback["process"]["pid"]!=bproc and rollback["process"]["model_sha256"]==SHA,"actual rollback "+str(rollback))
            c=v.parse(raw);need(v.slotname(c,raw) in v.ledger(root)["quarantined"],"failed candidate quarantined")
            (channel/"approved.json").unlink();svc.shutdown();svc=b.Service(root,state,str(channel),control/"owner.pub");svc.poll();offline=v.get(root/"status.json")
            need(offline["phase"]=="unavailable" and offline["active"]==bslot and offline["process"]["ready"],"offline restart")
            completion=client.complete(root,state,"A short test:",8);need(v.sha(completion["answer"].encode())==EXPECTED,"native answer preserved")
            need(task_queue.work(root,state)==queued and task_queue.work(root,state) is None,"preserved queue resumes once")
            with ledger.connect(state/"tasks.sqlite") as db:
                stages=db.execute("SELECT task,phase,chain FROM dev_events ORDER BY rowid").fetchall();need(len(stages)==10 and len({(x[0],x[1]) for x in stages})==10,"two distinct durable cycles")
                for row in rows:
                    need(db.execute("SELECT count(*) FROM dev_tasks WHERE json_extract(spec,'$.base')=?",(row["base"],)).fetchone()==(1,),"generation ledger identity")
            with topics.dbopen(knowledge) as db:
                need(db.execute("SELECT b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(owner_note,)).fetchone()==("owner fixture knowledge",),"owner Waypoint preserved")
                need(db.execute("SELECT count(*) FROM knowledge WHERE title LIKE 'Verified %'").fetchone()==(2,),"independently verified Waypoints")
            need(conversation.read_text()=='{"messages":["owner fixture"]}' and v.sha(v.read(model))==SHA,"owner data/model preservation")
            status=node_status.observe(root);need(status["process_live"] and status["model_sha256"]==SHA,"actual read-only status")
            report=dict(format="self-forge-hosted-v1",source=base,initial=initial,baseline_regression=baseline_regression,generations=rows,rollback=rollback,unhealthy_control=dict(commit=c["commit"],manifest_sha256=g.sha(raw),bundle_sha256=g.sha(data),attribution="injected test-only control"),offline=offline,model_sha256=SHA,owner_state_preserved=True,queue_resumed_once=True,stages=10,candidate_chain_sha256=g.sha(bundle.read_bytes()),node_status=status,production_authorized=False,owner_activated=False,transport="existing Perpetuity local signed test-only channel")
            d.atomic(q.out/"acceptance.json",report)
            # Preserve content-addressed development evidence, not ephemeral test keys.
            with sqlite3.connect(state/"tasks.sqlite") as db,sqlite3.connect(q.out/"tasks.sqlite") as dest:db.backup(dest)
            with sqlite3.connect(knowledge) as db,sqlite3.connect(q.out/"waypoints.sqlite") as dest:db.backup(dest)
            print("SELF_FORGE_FINAL",g.canonical(dict(source=base,verified=2,distinct_modules=[x["path"] for x in rows],candidate_b=btip,rollback=True,offline=True,model=SHA,stages=10,owner_activated=False,chain_sha256=report["candidate_chain_sha256"])),flush=True)
        finally:svc.shutdown()
    need(d.clean(repo) and d.oid(repo)==base,"review source unchanged")
if __name__=="__main__":main()
