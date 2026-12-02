"""Owner-controlled recurring review service, installed with the pinned control plane.
Trusted signed worker, not arbitrary untrusted executable isolation. No signing,
approval, deployment or remote writes. Persistent reservations precede launch.
"""
import ctypes,datetime,fcntl,os,re,resource,shutil,signal,sqlite3,stat,subprocess,sys,time
from pathlib import Path
import verify as v
SCHEMA="continuance-policy-v1"
MAX=4*1024*1024

def process_identity(pid):
    # Linux /proc stat field 22, parsed after the final ')' in comm.
    raw=Path('/proc',str(pid),'stat').read_text()
    return dict(pid=pid,start_ticks=int(raw.rsplit(')',1)[1].split()[19]),boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip())

def parent_death_guard(parent):
    # Bound the direct installed worker to its original supervisor. Do not
    # claim this kills daemon-managed containers or arbitrary descendants.
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(1,int(signal.SIGKILL),0,0,0)!=0 or os.getppid()!=parent:
        os._exit(125)

def policy(path):
    if not path.exists():return None
    v.require(stat.S_IMODE(path.stat().st_mode)==0o600,"owner policy mode")
    p=v.get(path);v.require(type(p) is dict and set(p)=={"format","enabled","interval_seconds","session_seconds","daily_seconds","max_sessions","image","min_free_bytes","max_load_per_cpu","allow_battery","authority"},"policy fields")
    v.require(p["format"]==SCHEMA and p["authority"]=="review-only" and type(p["enabled"]) is bool and type(p["allow_battery"]) is bool,"policy authority")
    for k,lo,hi in (("interval_seconds",10,86400),("session_seconds",90,180),("daily_seconds",90,18000),("max_sessions",1,24),("min_free_bytes",128*1024*1024,2**40)):
        v.require(type(p[k]) is int and lo<=p[k]<=hi,"policy bounds "+k)
    v.require(p["daily_seconds"]>=p["session_seconds"] and type(p["max_load_per_cpu"]) in (int,float) and 0<p["max_load_per_cpu"]<=4 and re.fullmatch("sha256:[0-9a-f]{64}",p["image"]),"resource policy")
    return p
def health_block(state,p):
    if shutil.disk_usage(state).free<p["min_free_bytes"]:return "disk_headroom"
    if os.getloadavg()[0]/max(1,len(os.sched_getaffinity(0)))>p["max_load_per_cpu"]:return "interactive_load"
    if not p["allow_battery"]:
        for battery in Path("/sys/class/power_supply").glob("*/status"):
            try:
                if battery.read_text().strip()=="Discharging":return "battery"
            except OSError:return "power_unknown"
    path=state/"tasks.sqlite"
    if path.exists():
        with __import__("contextlib").closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task'").fetchone() and c.execute("SELECT 1 FROM task WHERE result IS NULL AND attempts<3 LIMIT 1").fetchone():return "inference_pending"
    return None
class Development:
    def __init__(self,root,state,key):
        self.root=root;self.state=state;self.key=key;self.dir=state/"continuance";self.proc=None;self.admitted_policy=None;self.identity=None;self.launch_lease=None
    def status(self,phase,**kw):
        r=dict(format="naroth-development-status-v1",phase=phase,checked=int(time.time()),authority="review-only",**kw);v.record(self.dir/"status.json",r);return r
    def stop(self):
        if self.proc and self.proc.poll() is None:
            v.require(self.identity==process_identity(self.proc.pid) and os.getpgid(self.proc.pid)==self.proc.pid,'worker identity drift')
            os.killpg(self.proc.pid,signal.SIGTERM)
            try:self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:os.killpg(self.proc.pid,signal.SIGKILL);self.proc.wait(timeout=4)
        self.proc=None;self.admitted_policy=None;self.identity=None
    def tick(self,health):
        self.dir.mkdir(mode=0o700,exist_ok=True)
        try:
            with (self.dir/"scheduler.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if self.proc and self.proc.poll() is not None:
                    self.proc=None;self.identity=None;self.admitted_policy=None
                if self.proc:
                    return self._tick(health)
                # Separate lifetime lease inherited by the direct worker.
                # A restarted supervisor cannot launch during the spawn/receipt gap.
                with (self.dir/"worker-live.lock").open("a") as live:
                    try:fcntl.flock(live,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except BlockingIOError:return self.status("deferred",reason="worker_lease_busy")
                    self.launch_lease=live.fileno()
                    try:return self._tick(health)
                    finally:self.launch_lease=None
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,subprocess.SubprocessError) as ex:
            self.stop();return self.status("blocked",reason=type(ex).__name__)
    def _tick(self,health):
        p=policy(self.root/"control/development.json")
        if not p or not p["enabled"] or ((self.state/"pause").exists() or (self.root/"pause").exists()):
            self.stop();return self.status("paused" if p and p["enabled"] else "disabled")
        # Bind each launch to the exact validated policy; changes revoke its admission.
        policy_id=v.sha(v.canon(p))
        if self.proc and self.proc.poll() is None and self.admitted_policy!=policy_id:
            self.stop();return self.status("deferred",reason="policy_changed")
        if self.proc and self.proc.poll() is None and (not health or not health.get("ready") or health.get("slot")!=self.name or (self.root/"pending.json").exists()):
            self.stop();return self.status("deferred",reason="runtime_changed")
        now=int(time.time());day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        book=v.get(self.dir/"scheduler.json",dict(format="continuance-scheduler-v1",day=day,reserved=0,sessions=0,next=0,records={}))
        v.require(book["format"]=="continuance-scheduler-v1" and len(book["records"])<=24,"scheduler state")
        if book["day"]!=day:book.update(day=day,reserved=0,sessions=0)
        if self.proc:
            if self.proc.poll() is None:
                if time.monotonic()-self.started>=self.duration:
                    self.stop();return self.status("deferred",reason="session_expired")
                block=health_block(self.state,p)
                if block:
                    self.stop();return self.status("deferred",reason=block,reserved_seconds=book["reserved"])
                return self.status("running",slot=self.name,pid=self.proc.pid,reserved_seconds=book["reserved"])
            else:self.proc=None
        if not health or not health.get("ready") or (self.root/"pending.json").exists():return self.status("deferred",reason="runtime_not_ready")
        name=v.pointer(self.root,"current");slot,m=v.installed(self.root,name,self.key)
        v.require(health["slot"]==name,"active process drift")
        if "continuance_worker108.py" not in m["files"]:return self.status("idle",reason="worker_not_installed")
        ident=v.sha(v.canon([name,m["files"]["continuance_worker108.py"]["sha256"],p["image"]]))
        dest=self.dir/(ident+".json")
        old=book["records"].get(ident)
        if dest.exists():
            raw=v.read(dest,MAX);r=v.parse(raw)
            v.require(r["format"]=="continuance-plan-v1" and r["source"]==m["commit"] and r["slot"]==name and r["manifest_sha256"]==v.sha(v.read(slot/"manifest.json")) and r["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"] and r["phase"]=="awaiting_review" and r["production_authorized"] is False,"proposal provenance")
            selected=r["events"]["tested"]["selected"]
            # One pending proposal for this installed source. Not an approval or independent verdict.
            phase="candidate_ready" if selected else "abstained"
            if not old or old.get("result")!=v.sha(raw):
                book["records"][ident]=dict(result=v.sha(raw),phase=phase);v.record(self.dir/"scheduler.json",book)
            return self.status(phase,source=m["commit"],slot=name,candidate=v.sha(raw) if selected else None,task=r["task"],reserved_seconds=book["reserved"],reason="awaiting_independent_review" if selected else "no_public_failure",worker_pid=r["pid"])
        if now<book["next"]:return self.status("idle",reason="scheduled_wait",next=book["next"])
        if old and old.get("launches",0)>=3:return self.status("blocked",reason="retry_limit")
        if book["reserved"]+p["session_seconds"]>p["daily_seconds"] or book["sessions"]>=p["max_sessions"]:return self.status("deferred",reason="daily_budget")
        if len(book["records"])>=24:return self.status("blocked",reason="review_storage_capacity")
        # Bound only this service's plan storage, not the entire owner's state.
        if sum(x.stat().st_size for x in self.dir.glob("*.json"))>16*1024*1024:return self.status("blocked",reason="review_storage_capacity")
        block=health_block(self.state,p)
        if block:return self.status("deferred",reason=block)
        # Nonblocking cooperative lease test; worker itself acquires the shared lease.
        with (self.state/"work.lock").open("a") as lease:
            try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return self.status("deferred",reason="work_busy")
        # Shared exclusive compute admission: distinct from the activation lease.
        with (self.state/"compute.lock").open("a") as compute:
            try:fcntl.flock(compute,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return self.status("deferred",reason="compute_busy")
            book["reserved"]+=p["session_seconds"];book["sessions"]+=1;book["next"]=now+p["interval_seconds"]
            book["records"][ident]=dict(launches=(old or {}).get("launches",0)+1)
            v.record(self.dir/"scheduler.json",book)
            home=self.dir/"worker-home";home.mkdir(mode=0o700,exist_ok=True)
            env={"PATH":"/usr/bin:/bin","HOME":str(home),"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
            v.require(self.launch_lease is not None,'missing worker lifetime lease')
            parent=os.getpid()
            def bounds():
                parent_death_guard(parent)
                resource.setrlimit(resource.RLIMIT_FSIZE,(MAX,MAX));resource.setrlimit(resource.RLIMIT_CPU,(p["session_seconds"],p["session_seconds"]+1))
            self.proc=subprocess.Popen([sys.executable,"-B",str(slot/"continuance_worker108.py"),"--state",str(self.state),"--out",str(dest),"--image",p["image"]],cwd=slot,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,preexec_fn=bounds,pass_fds=(self.launch_lease,compute.fileno()))
            self.name=name;self.started=time.monotonic();self.duration=p["session_seconds"];self.admitted_policy=policy_id
            try:self.identity=process_identity(self.proc.pid)
            except (OSError,ValueError,IndexError):
                self.proc.kill();self.proc.wait(timeout=4);self.proc=None;raise ValueError("worker identity unavailable")
            v.record(self.dir/"worker-receipt.json",dict(format="continuance-worker-lease-v1",process=self.identity,source=m["commit"],slot=name,reservation=book["reserved"],policy=policy_id,admitted=now,expires=now+self.duration))
            return self.status("running",source=m["commit"],slot=name,pid=self.proc.pid,reserved_seconds=book["reserved"])
