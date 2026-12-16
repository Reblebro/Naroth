#!/usr/bin/env python3
"""Bounded, review-only self-development controller. No production activation.

The trusted controller and checks run outside candidate source. Candidate
execution occurs only in a read-only, networkless Docker sandbox. The optional
existing local Ollama backend produces proposals, not native intelligence.
"""
import argparse,contextlib,fcntl,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time,uuid
from pathlib import Path
import seth_code91 as code
import topics

ROOT=Path(__file__).resolve().parent
CHECKS=ROOT/"selfdev_checks"
TOPIC="Autonomous development experiments"
ALLOWED=frozenset(("hardware.py","build_report.py","activity_monitor.py"))
SUITES=("regression","memory_cap","memory_unknown")
AGENT_SUITES=("regression","memory_cap")
EDITABLE=frozenset(("hardware.py",))
EXPECTED_COUNTS={s:2 for s in SUITES}
TEST_TIMEOUT=60
MAX_CYCLES=5
MAX_ROUNDS=18
MAX_PATCH=128*1024
MAX_STORAGE=64*1024*1024
POLICY="selfdev-v1-review-only"
MODEL="qwen3.5:4b-q4_K_M"

def canonical(d):return json.dumps(d,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))
def digest(b):return hashlib.sha256(b).hexdigest()
def atomic(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".receipt-")
    try:
        with os.fdopen(fd,"w") as f:
            f.write(canonical(data)+"\n");f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)
def load(path):
    with path.open("rb") as f:b=f.read(2*1024*1024+1)
    if len(b)>2*1024*1024:raise ValueError("receipt limit")
    return json.loads(b)
def source_dir(root):
    """Resolve the explicit source layout, retaining flat historical checkouts."""
    root=Path(root).resolve(strict=True)
    nested=root/"naroth"
    if nested.is_symlink():
        raise ValueError("symlink source directory")
    if nested.is_dir() and (nested/"native.py").is_file():
        if (root/"native.py").exists() or (nested/"native.py").is_symlink():
            raise ValueError("ambiguous source layout")
        return nested
    return root

def repo_path(root,name):
    if not isinstance(name,str) or name in ("",".","..") or "\\" in name or "\x00" in name or Path(name).name!=name:
        raise ValueError("invalid logical source filename")
    src=source_dir(root)
    return (src/name).relative_to(Path(root).resolve(strict=True)).as_posix()

def git(root,*args):return code.git(root,*args).decode().strip()
def oid(root):return git(root,"rev-parse","HEAD")
def clean(root):return not git(root,"status","--porcelain","--untracked-files=all")
def make_clone(source,dest):
    _,head,dirty=code.snapshot(source,dest)
    git(dest,"remote","remove","origin")
    if not clean(dest):raise ValueError("clone not clean")
    return head,dirty

def docker_env():
    return {"PATH":os.environ.get("PATH",os.defpath),"HOME":"/nonexistent","LANG":"C.UTF-8"}

def image_id():
    p=subprocess.run(["docker","image","inspect","--format","{{.Id}}","python:3.12-slim"],capture_output=True,text=True,timeout=15,check=True,env=docker_env())
    i=p.stdout.strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",i):raise ValueError("unresolved sandbox image")
    return i

def sandbox(root,checks,suite,image,timeout=TEST_TIMEOUT):
    if suite not in SUITES:raise ValueError("unknown approved test")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",image):raise ValueError("image must be digest-bound")
    root=source_dir(root);checks=checks.resolve(strict=True)
    if any("," in str(p) for p in (root,checks)):raise ValueError("unsupported mount path")
    name="seth-exp-"+uuid.uuid4().hex
    cmd=["docker","run","--rm","--pull","never","--name",name,"--network","none","--read-only",
         "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64","--memory","512m",
         "--log-driver","none","--ulimit","nofile=128:128","--ulimit","core=0:0",
         "--memory-swap","512m","--cpus","1","--user","65534:65534","--ipc","none",
         "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=32m",
         "--mount",f"type=bind,source={root},target=/work,readonly",
         "--mount",f"type=bind,source={checks},target=/checks,readonly",
         "--workdir","/work","--env","PYTHONDONTWRITEBYTECODE=1","--env","HOME=/tmp",
         image,"timeout","-k","2s","48s","python","-I","-B","/checks/probe.py",suite]
    started=time.monotonic()
    import resource
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
    try:
        with tempfile.TemporaryFile() as f:
            try:
                p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,preexec_fn=limits,env=docker_env())
                rc=p.returncode;status="passed" if rc==0 else "failed" if rc==1 else "unavailable"
            except subprocess.TimeoutExpired:rc=None;status="timeout"
            f.seek(0);output=f.read(16000).decode("utf-8","replace")
    except OSError as e:rc=None;status="unavailable";output=str(e)
    finally:
        try:subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,env=docker_env())
        except (OSError,subprocess.SubprocessError):pass
    # A zero process exit is insufficient: require the independent harness\x27s counted receipt.
    marker=[line for line in output.splitlines() if line.startswith("SETH_CHECKS ")]
    receipt=None
    if len(marker)==1:
        try:receipt=json.loads(marker[0][12:])
        except ValueError:pass
    if status in ("passed","failed"):
        if (not isinstance(receipt,dict) or receipt.get("suite")!=suite or receipt.get("tests")!=EXPECTED_COUNTS[suite]
                or type(receipt.get("passed")) is not bool or receipt["passed"]!=(status=="passed")):
            status="unavailable"
    return dict(suite=suite,status=status,exit_code=rc,seconds=round(time.monotonic()-started,3),output=output,image=image,receipt=receipt)

def evaluate(root,checks,image):
    return {s:sandbox(root,checks,s,image) for s in SUITES}

def decision(before,after):
    if any(not isinstance(r,dict) or set(r)!=set(SUITES) for r in (before,after)):return "infrastructure_unavailable"
    if any(not isinstance(x,dict) or x.get("status") not in ("passed","failed") for r in (before,after) for x in r.values()):return "infrastructure_unavailable"
    if before["regression"]["status"]!="passed":return "baseline_regression"
    if any(x["status"]!="passed" for x in after.values()):return "rejected"
    if not any(x["status"]=="failed" for x in before.values()):return "no_measured_improvement"
    return "verified_candidate"

class ScopedWorkspace(code.Workspace):
    def __init__(self,root,checks,image):
        super().__init__(source_dir(root),tests=[["trusted-suite",s] for s in AGENT_SUITES],timeout=TEST_TIMEOUT)
        self.checks=checks;self.image=image
    def files(self,prefix=""):
        return [x for x in super().files(prefix) if x in ALLOWED]
    def dispatch(self,a):
        if not isinstance(a,dict):raise ValueError("object required")
        t=a.get("tool")
        if t=="read" and a.get("path") not in ALLOWED:raise ValueError("outside owner read scope")
        if t=="replace" and a.get("path") not in EDITABLE:raise ValueError("outside owner edit scope")
        if t=="create":raise ValueError("new files not authorized")
        if t=="test":
            i=a.get("index")
            if type(i) is not int or not 0<=i<len(AGENT_SUITES):raise ValueError("invalid test")
            r=sandbox(self.root,self.checks,AGENT_SUITES[i],self.image)
            r.update(command=self.tests[i],patch_sha256=code.sha(self.patch()))
            self.events.append(r);return r
        return super().dispatch(a)

def worker(a):
    root=a.workspace.resolve(strict=True)
    ws=ScopedWorkspace(root,a.checks,a.image)
    patch,report=code.run_agent(ws,a.goal,code.Ollama(a.model,4096,150),a.rounds)
    if len(patch)>MAX_PATCH:raise ValueError("patch too large")
    (a.output/"changes.patch").write_bytes(patch)
    atomic(a.output/"agent.json",report)
    return 0

def checked_patch(base,candidate,patch):
    if not patch or len(patch)>MAX_PATCH:raise ValueError("empty or oversized patch")
    if not clean(candidate):raise ValueError("candidate not clean")
    p=candidate.parent/"candidate.patch";p.write_bytes(patch)
    git(candidate,"apply","--check","--",str(p));git(candidate,"apply","--",str(p))
    changed=git(candidate,"diff","--name-only","HEAD","--").splitlines()
    if not changed or not set(changed)<={repo_path(candidate,n) for n in EDITABLE}:raise ValueError("outside authorized files")
    # Existing regular files only: no mode changes, symlinks or renames.
    if git(candidate,"diff","--summary","HEAD","--"):raise ValueError("file metadata change")
    if git(candidate,"ls-files","--others","--exclude-standard"):raise ValueError("untracked candidate content")
    for f in changed:
        if not (candidate/f).is_file() or (candidate/f).is_symlink():raise ValueError("invalid candidate file")
        compile((candidate/f).read_bytes(),f,"exec",dont_inherit=True)
    return changed

def archive(db,record):
    body=canonical(record);title="Experiment "+record["id"]
    with topics.dbopen(db,True) as conn:
        conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",(TOPIC,))
        tid=topics.name_id(conn,TOPIC);h=topics.put_blob(conn,body)
        conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",title,h))
        kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",title,h)).fetchone()[0]
        conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        cp=topics.checkpoint_in_transaction(conn,tid,title+": "+record["status"],"Read prior evidence; continue from recorded experimental baseline only.")
    return cp

def previous(db):
    if not db.exists():return None
    with topics.dbopen(db) as conn:
        row=conn.execute("SELECT b.body FROM topics t JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest WHERE t.name=? ORDER BY k.id DESC LIMIT 1",(TOPIC,)).fetchone()
    return json.loads(row[0]) if row else None

def checks_digest(checks):
    return digest(b"".join(p.name.encode()+b"\0"+p.read_bytes() for p in sorted(checks.glob("*.py"))))

def safe_state(source,state):
    source=source.resolve(strict=True)
    state=Path(state)
    if state.is_symlink():raise ValueError("symlink experiment state")
    state=state.resolve()
    if state==source or state.is_relative_to(source) or source.is_relative_to(state):raise ValueError("experiment storage must be separate from source")
    if state.exists() and (state.is_symlink() or not state.is_dir()):raise ValueError("invalid state directory")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    info=state.stat()
    if state.is_symlink() or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError("experiment storage must be owner-only")
    return source,state

def cycle(base,state,image,model,rounds,seconds,allow_model):
    ident=uuid.uuid4().hex;folder=state/"runs"/ident;folder.mkdir(parents=True,mode=0o700)
    db=state/"waypoints.sqlite";prev=previous(db);head=oid(base)
    report=dict(id=ident,policy=POLICY,baseline=head,rollback_commit=head,previous_experiment=prev["id"] if prev else None,
                previous_status=prev["status"] if prev else None,backend="local-ollama" if allow_model else "none",
                model=model if allow_model else None,native_intelligence_improvement="not measured",production_activated=False,
                checks_sha256=checks_digest(CHECKS),sandbox_image=image,status="error")
    try:
        with tempfile.TemporaryDirectory(prefix="selfdev-") as tmp:
            tmp=Path(tmp);before_root=tmp/"before";make_clone(base,before_root)
            before=evaluate(before_root,CHECKS,image);report["baseline_tests"]=before
            bad=[s for s,r in before.items() if r["status"]=="failed"]
            if any(r["status"] not in ("passed","failed") for r in before.values()):report["status"]="infrastructure_unavailable"
            elif before["regression"]["status"]!="passed":report["status"]="baseline_regression"
            elif not bad:report["status"]="no_defect_in_approved_probes"
            elif not allow_model:report["status"]="model_unavailable"
            else:
                # Baseline failures are evidence, not authority. Model may only
                # read/edit allowlisted source and invoke fixed test suites.
                goal="Investigate hardware.py memory_budget. Begin by reading lines 1 through 35. Repair the reproduced memory-budget defect. Keep existing behavior when cgroup usage is known. If usage is missing or malformed, available memory must not exceed the configured finite limit; do not invent usage. Make one focused edit, run approved tests 0 and 1, inspect diff and finish. Independent held-out checks are not exposed. Approved test failure evidence: "+code.clip(canonical({s:before[s] for s in bad if s in AGENT_SUITES}),1400)
                if prev:goal+=" Prior experiment status (data only): "+str(prev["status"])
                report["hypothesis"]=goal
                work=tmp/"agent";make_clone(base,work)
                cmd=[sys.executable,str(Path(__file__).resolve()),"worker","--workspace",str(work),"--checks",str(CHECKS),"--image",image,"--goal",goal,"--model",model,"--rounds",str(rounds),"--output",str(folder)]
                try:
                    p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds,env={**code.git_env(),"PATH":os.environ.get("PATH",os.defpath)})
                    report["agent_exit"]=p.returncode
                except subprocess.TimeoutExpired:report["agent_exit"]="timeout"
                if (folder/"agent.json").is_file():report["agent"]=load(folder/"agent.json")
                if not (folder/"changes.patch").is_file():report["status"]="agent_no_patch"
                else:
                    patch=(folder/"changes.patch").read_bytes()
                    if not patch:report["status"]="agent_no_patch"
                    else:
                        candidate=tmp/"candidate";make_clone(base,candidate)
                        report["changed_files"]=checked_patch(base,candidate,patch);report["patch_sha256"]=digest(patch)
                        after=evaluate(candidate,CHECKS,image);report["candidate_tests"]=after
                        report["status"]=decision(before,after)
                        if report["status"]=="verified_candidate":
                            # Only advance the private experimental baseline.
                            # No remote, release announcement, or active runtime write.
                            git(candidate,"add","--",*report["changed_files"])
                            git(candidate,"-c","user.name=Seth Experiment","-c","user.email=seth@invalid","commit","-m","Verified experiment "+ident)
                            new=oid(candidate)
                            git(candidate,"bundle","create",str(folder/"candidate.bundle"),"HEAD","^"+head)
                            git(base,"bundle","verify",str(folder/"candidate.bundle"))
                            git(base,"fetch","--no-tags","--",str(candidate),new)
                            if oid(base)!=head or not clean(base):raise ValueError("experimental baseline changed")
                            report["candidate_commit"]=new;report["candidate_tree"]=git(candidate,"rev-parse","HEAD^{tree}")
                            report["bundle_sha256"]=digest((folder/"candidate.bundle").read_bytes())
                            atomic(state/"pending-promotion.json",dict(id=ident,baseline=head,candidate=new))
                            git(base,"checkout","--detach",new)
                            report["experimental_baseline_advanced"]=True
    except (OSError,ValueError,KeyError,TypeError,SyntaxError,subprocess.SubprocessError) as e:
        report.update(status="error",error=code.clip(str(e),1200))
    report["next_baseline"]=oid(base)
    # Record evidence before starting the next cycle. No model-authored
    # instructions are interpreted by the controller.
    report["waypoint_checkpoint"]=archive(db,report)
    atomic(folder/"report.json",report)
    atomic(state/"last.json",report)
    (state/"pending-promotion.json").unlink(missing_ok=True)
    print("CYCLE",canonical({k:v for k,v in report.items() if k not in ("baseline_tests","candidate_tests","agent","hypothesis")}),flush=True)
    return report

def recover(base,state):
    pending=state/"pending-promotion.json"
    if not pending.exists():return None
    r=load(pending);old,new=r["baseline"],r["candidate"]
    if not all(re.fullmatch(r"[0-9a-f]{40,64}",x) for x in (old,new)) or oid(base) not in (old,new) or not clean(base):raise ValueError("unresolved promotion state")
    # If the complete receipt survived, retain the verified experimental commit.
    last=load(state/"last.json") if (state/"last.json").is_file() else {}
    if last.get("id")==r["id"] and last.get("status")=="verified_candidate" and last.get("candidate_commit")==new and oid(base)==new:
        pending.unlink();return "completed"
    if oid(base)==new:git(base,"checkout","--detach",old)
    receipt=dict(id=uuid.uuid4().hex,status="interrupted_promotion_rolled_back",baseline=old,interrupted_experiment=r["id"],production_activated=False,policy=POLICY)
    receipt["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",receipt);atomic(state/"last.json",receipt);pending.unlink()
    return "rolled_back"

def rollback(base,state,ident):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):raise ValueError("invalid experiment id")
    r=load(state/"runs"/ident/"report.json")
    if r.get("status")!="verified_candidate" or r.get("candidate_commit")!=oid(base) or not clean(base):raise ValueError("rollback must match current verified experimental head")
    old=r["rollback_commit"];new=oid(base)
    if not re.fullmatch(r"[0-9a-f]{40,64}",old) or git(base,"rev-parse",new+"^")!=old:raise ValueError("invalid rollback parent")
    git(base,"checkout","--detach",old)
    receipt=dict(id=uuid.uuid4().hex,status="experimental_rollback",baseline=new,next_baseline=old,reverted_experiment=ident,production_activated=False,policy=POLICY)
    receipt["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",receipt);atomic(state/"last.json",receipt)
    print("ROLLBACK",canonical(receipt),flush=True)
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("run");r.add_argument("--repo",type=Path,required=True);r.add_argument("--state",type=Path,required=True)
    r.add_argument("--cycles",type=int,default=2);r.add_argument("--rounds",type=int,default=12);r.add_argument("--agent-seconds",type=int,default=600)
    r.add_argument("--model",default=MODEL);r.add_argument("--enable-existing-ollama",action="store_true")
    r.add_argument("--rollback-experiment",help="Explicitly restore the parent of the current private experimental commit")
    w=sub.add_parser("worker")
    for key in ("workspace","checks","output"):w.add_argument("--"+key,type=Path,required=True)
    for key in ("image","goal","model"):w.add_argument("--"+key,required=True)
    w.add_argument("--rounds",type=int,required=True)
    a=p.parse_args()
    if a.cmd=="worker":return worker(a)
    if not 1<=a.cycles<=MAX_CYCLES or not 1<=a.rounds<=MAX_ROUNDS or not 30<=a.agent_seconds<=900:p.error("budget")
    source,state=safe_state(a.repo,a.state)
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        base=state/"experimental-repo"
        if not base.exists():
            original,dirty=make_clone(source,base)
            atomic(state/"origin.json",dict(source=str(source),commit=original,source_was_dirty=dirty,policy=POLICY))
        else:
            origin=load(state/"origin.json")
            if origin["source"]!=str(source) or origin["policy"]!=POLICY or not clean(base) or git(base,"remote"):raise ValueError("state mismatch")
        recover(base,state)
        if a.rollback_experiment:return rollback(base,state,a.rollback_experiment)
        try:image=image_id()
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            # Infrastructure failures are preserved as a diagnostic, no fallback.
            report=dict(id=uuid.uuid4().hex,status="infrastructure_unavailable",error=str(e),policy=POLICY,baseline=oid(base),production_activated=False)
            report["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",report);atomic(state/"last.json",report);print("CYCLE",canonical(report),flush=True);return 2
        reports=[]
        for _ in range(a.cycles):
            # Limit retained reports/patches, excluding the single Git clone.
            if sum(p.stat().st_size for p in (state/"runs").rglob("*") if p.is_file())>MAX_STORAGE:break
            reports.append(cycle(base,state,image,a.model,a.rounds,a.agent_seconds,a.enable_existing_ollama))
        summary=dict(cycles=len(reports),verified=sum(r["status"]=="verified_candidate" for r in reports),statuses=[r["status"] for r in reports],initial_source=load(state/"origin.json")["commit"],experimental_head=oid(base),production_activated=False,native_intelligence_improvement="not measured")
        atomic(state/"summary.json",summary);print("SUMMARY",canonical(summary),flush=True)
        return 0 if reports and all(r["status"] in ("verified_candidate","no_defect_in_approved_probes") for r in reports) else 2
if __name__=="__main__":raise SystemExit(main())
