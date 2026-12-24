"""Opt-in supervisor for existing bounded v97 sessions. CPU-only by default.
No service installation, model downloads, release promotion or production edits.
"""
import argparse,fcntl,json,os,re,signal,stat,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone
import self_develop96 as d

ROOT=Path(__file__).resolve().parent
PROFILES={"laptop":dict(session=180,daily=600,cycles=1),"desktop":dict(session=600,daily=18000,cycles=4)}
FORMAT="seth-development-supervisor-v1"
MAX_STATE=160*1024*1024
STOP=False

def config(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_size>8192:raise ValueError("private owner configuration required")
        a=json.loads(f.read(8193))
    if type(a) is not dict or set(a)!={"format","enabled","repo","state","profile","session_seconds","daily_seconds","cycles"} or a["format"]!=FORMAT or type(a["enabled"]) is not bool:raise ValueError("configuration schema")
    if a["profile"] not in PROFILES:raise ValueError("resource profile")
    cap=PROFILES[a["profile"]]
    for key,lo,hi in (("session_seconds",60,cap["session"]),("daily_seconds",60,cap["daily"]),("cycles",1,cap["cycles"])):
        if type(a[key]) is not int or not lo<=a[key]<=hi:raise ValueError("budget "+key)
    if a["session_seconds"]>a["daily_seconds"]:raise ValueError("session exceeds daily budget")
    for key in ("repo","state"):
        if type(a[key]) is not str or not Path(a[key]).is_absolute():raise ValueError("absolute path required")
    return a

def publish(state,phase,**fields):
    # Never publish raw logs, paths, model prompts or credentials. The live
    # child observation is local process evidence only, not evidence of inference.
    record=dict(format=FORMAT,phase=phase,observed_at=int(time.time()),production_activated=False,
                backend="mutation",live_inference=False,**fields)
    d.atomic(state/"supervisor-status.json",record)
    return record

def day(now):return datetime.fromtimestamp(now,timezone.utc).strftime("%Y-%m-%d")
def valid_day(value):
    if type(value) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):return False
    try:datetime.strptime(value,"%Y-%m-%d")
    except ValueError:return False
    return True
def reserve(state,a,now):
    f=state/"compute-budget.json";today=day(now)
    old=d.load(f) if f.exists() else {"date":today,"reserved_seconds":0,"last_start":0}
    if type(old) is not dict or set(old)!={"date","reserved_seconds","last_start"} or not valid_day(old["date"]) or type(old["reserved_seconds"]) is not int or not 0<=old["reserved_seconds"]<=18000 or type(old["last_start"]) is not int or old["last_start"]<0 or old["date"]>today:raise ValueError("corrupted compute ledger")
    if old["date"]!=today:old={"date":today,"reserved_seconds":0,"last_start":0}
    if now-old["last_start"]<60:return None,"cooldown"
    if old["reserved_seconds"]+a["session_seconds"]>a["daily_seconds"]:return None,"daily_budget"
    # Charge the full reservation before launch; crashes cannot refund budget.
    old["reserved_seconds"]+=a["session_seconds"];old["last_start"]=int(now)
    d.atomic(f,old);return old,None

def usage(state):
    # Bounded traversal; do not follow symlinks. Git data is counted too.
    total=0;count=0
    for base,dirs,files in os.walk(state,followlinks=False):
        if any((Path(base)/n).is_symlink() for n in dirs+files):raise ValueError("symlink in supervisor state")
        for n in files:
            s=(Path(base)/n).stat()
            if not stat.S_ISREG(s.st_mode):raise ValueError("nonregular state file")
            count+=1;total+=s.st_size
            if total>MAX_STATE or count>100000:return MAX_STATE+1
    return total

def terminate(proc):
    if proc.poll() is not None:return
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:return
    try:proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait(timeout=5)

def authorized(path,original,state):
    try:return not STOP and not (state/"pause").exists() and config(path)==original
    except (OSError,ValueError,TypeError):return False

def session_outcome(state,ledger,rc,reason):
    summary={};verified=False;fresh=False
    try:
        summary_path=state/"summary.json"
        data=d.load(summary_path)
        if (type(data) is dict and data.get("format")=="seth-development-status-v2" and type(data.get("all_probes_passed")) is bool
                and type(data.get("verified")) is int and summary_path.stat().st_mtime>=ledger["last_start"]):
            fresh=True
            summary={"audit_passed":data["all_probes_passed"],"summary_historical":True}
            last=d.load(state/"last.json")
            verified=(type(last) is dict and last.get("policy")=="selfdev-v2-review-only" and last.get("status")=="verified_candidate"
                      and type(last.get("finished_at")) is int and last["finished_at"]>=ledger["last_start"]
                      and last.get("candidate_commit")==data.get("experimental_head")
                      and data["verified"]>0)
            if verified:summary.update(last_verified_candidate=last["candidate_commit"],waypoint_checkpoint=last.get("waypoint_checkpoint"))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
    phase=("paused" if reason=="authorization_or_pause" else
           "completed" if rc==0 and reason=="child_exit" and fresh and summary.get("audit_passed") is True else
           "awaiting_review" if rc==2 and reason=="child_exit" and verified else "blocked")
    return phase,summary

def run(path):
    a=config(path)
    if not a["enabled"]:return 0
    source,state=d.safe_state(Path(a["repo"]),Path(a["state"]))
    # Separate supervisor lock; v97 retains its own exclusive session lock.
    with (state/"supervisor.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 3
        if not authorized(path,a,state):publish(state,"paused",reason="authorization_or_pause");return 0
        if usage(state)>MAX_STATE:publish(state,"blocked",reason="storage_budget");return 2
        try:d.image_id()
        except (OSError,ValueError,subprocess.SubprocessError):
            publish(state,"blocked",reason="sandbox_unavailable");return 2
        ledger,why=reserve(state,a,int(time.time()))
        if ledger is None:publish(state,"idle",reason=why);return 0
        baseline=d.oid(source)
        cmd=[sys.executable,"-B",str(ROOT/"self_evolve97.py"),"run","--repo",str(source),"--state",str(state),
             "--engine","mutation","--cycles",str(a["cycles"]),"--session-seconds",str(a["session_seconds"])]
        # No inherited tokens, user Git config or GPU acceleration.
        env={**d.code.git_env(),"PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
        start=time.monotonic();proc=None;reason="child_exit"
        try:
            publish(state,"observing",source_commit=baseline,reserved_seconds=ledger["reserved_seconds"],child_observed=False)
            proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
            deadline=start+a["session_seconds"]+10
            while proc.poll() is None:
                if not authorized(path,a,state):reason="authorization_or_pause";terminate(proc);break
                if time.monotonic()>=deadline:reason="deadline";terminate(proc);break
                if usage(state)>MAX_STATE:reason="storage_budget";terminate(proc);break
                publish(state,"session_running",source_commit=baseline,reserved_seconds=ledger["reserved_seconds"],child_observed=True,
                        elapsed_seconds=int(time.monotonic()-start))
                time.sleep(2)
            rc=proc.wait(timeout=5)
            phase,summary=session_outcome(state,ledger,rc,reason)
            publish(state,phase,reason=reason,source_commit=baseline,exit_code=rc,elapsed_seconds=round(time.monotonic()-start,3),child_observed=False,**summary)
            return 0 if phase in ("completed","paused","awaiting_review") else 2
        finally:
            if proc is not None:terminate(proc)

def stopped(*_):
    global STOP
    STOP=True
def main():
    q=argparse.ArgumentParser(description=__doc__);q.add_argument("--config",type=Path,required=True);a=q.parse_args()
    signal.signal(signal.SIGTERM,stopped);signal.signal(signal.SIGINT,stopped)
    return run(a.config)
if __name__=="__main__":raise SystemExit(main())
