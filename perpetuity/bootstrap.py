"""Stable Perpetuity control plane. The active signed engine proposes releases;
the pinned bootstrap alone verifies signatures, manages pointers and recovery.
Run under an owner-installed user service; no privilege or production authority.
"""
import argparse,base64,fcntl,json,os,resource,secrets,select,signal,subprocess,sys,tempfile,time
from pathlib import Path
import verify as v
from continuance import Development,parent_death_guard
PY=sys.executable
STOP=False
def stop(*_):
    global STOP
    STOP=True
def env(engine=False):
    # Runtime receives no inherited GitHub or shell tokens. Engine uses the
    # owner's explicitly configured gh CLI identity when GitHub mode is enabled.
    e={"PATH":"/usr/bin:/bin","HOME":str(Path.home()),"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1","GH_PROMPT_DISABLED":"1"}
    if engine and os.environ.get("GH_TOKEN"):e["GH_TOKEN"]=os.environ["GH_TOKEN"]
    return e
def run_json(cmd,timeout=15,engine=False,compute_fd=None):
    parent=os.getpid()
    def bound():
        if compute_fd is not None:parent_death_guard(parent)
        resource.setrlimit(resource.RLIMIT_FSIZE,(512*1024,512*1024))
    with tempfile.TemporaryFile() as out:
        subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,env=env(engine),cwd=Path.home(),timeout=timeout,check=True,preexec_fn=bound,pass_fds=() if compute_fd is None else (compute_fd,))
        out.seek(0);return v.parse(out.read(512*1024+1))
class Service:
    def __init__(self,root,state,channel,key):
        self.root=root;self.state=state;self.channel=channel;self.key=key;self.proc=None;self.identity=None;self.health=None;self.contact=None;self.delivery_engine=None;self.development=Development(root,state,key)
    def slot(self,name):return v.installed(self.root,name,self.key)
    def status(self,phase,**fields):
        s=dict(format="naroth-perpetuity-status-v1",phase=phase,checked=int(time.time()),last_contact=self.contact,delivery_engine=self.delivery_engine,active=v.pointer(self.root,"current"),previous=v.pointer(self.root,"previous"),process=self.health if self.proc and self.proc.poll() is None else None,**fields)
        v.record(self.root/"status.json",s);return s
    def engine(self,name,action,*args,timeout=100):
        slot,m=self.slot(name)
        return run_json([PY,"-B",str(slot/"engine.py"),action,"--channel",self.channel,*args],timeout=timeout,engine=True)
    def check_engine(self,name):
        r=self.engine(name,"selftest");v.require(r.get("protocol")==1 and r.get("engine")=="perpetuity","engine protocol")
    def contract_args(self,m):
        c=v.model_contract(self.root)
        if c:
            v.require({"native.py","settings.py"}<=set(m["files"]),"native runtime incomplete")
            return ["--model-contract",str(self.root/"control/model.json")],dict(backend="native-neural",model_sha256=c["sha256"],probe_output_sha256=c["probe_output_sha256"])
        return [],dict(backend="diagnostic-only")
    def preflight(self,name):
        slot,m=self.slot(name);self.check_engine(name)
        args,health=self.contract_args(m)
        if m["format"]=="naroth-release-v2":
            lock=v.get(slot/"dependency-lock.json");v.require(lock=={"python_abi":sys.implementation.cache_tag,"torch":"2.6.0+cpu" if args else None},"dependency compatibility")
        with tempfile.TemporaryDirectory() as t:
            r=run_json([PY,"-B",str(slot/"runtime.py"),"--state",t,"--identity",name,"--preflight",*args],timeout=30)
        v.require(r==dict(protocol=1,source=m["files"]["runtime.py"]["sha256"],ready=True,**(health if args else {})),"preflight health")
    def shutdown(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
            for f in (self.proc.stdin,self.proc.stdout):
                if f:f.close()
        self.proc=None;self.identity=None;self.health=None
    def start(self,name):
        self.shutdown();slot,m=self.slot(name)
        args,_=self.contract_args(m)
        self.proc=subprocess.Popen([PY,"-B",str(slot/"runtime.py"),"--state",str(self.state),"--identity",name,*args],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env(),cwd=slot,start_new_session=True,bufsize=0)
        self.identity=name
        self.probe(name);self.probe(name)
    def probe(self,name):
        slot,m=self.slot(name);p=self.proc
        v.require(p and p.poll() is None and self.identity==name,"runtime not running")
        nonce=secrets.token_hex(16)
        p.stdin.write(v.canon({"nonce":nonce}));p.stdin.flush()
        args,health=self.contract_args(m)
        deadline=time.monotonic()+(20 if args else 5);buf=b""
        while not buf.endswith(b"\n"):
            remaining=deadline-time.monotonic();v.require(remaining>0,"health timeout")
            ready,_,_=select.select([p.stdout],[],[],remaining);v.require(ready,"health timeout")
            x=os.read(p.stdout.fileno(),1);v.require(x and len(buf)<8192,"health protocol");buf+=x
        r=v.parse(buf)
        expected=dict(protocol=1,pid=p.pid,identity=name,source=m["files"]["runtime.py"]["sha256"],nonce=nonce,ready=True,sqlite=True,**health)
        v.require(r==expected and p.poll() is None,"runtime health mismatch")
        exe=Path("/proc")/str(p.pid)/"exe"
        v.require(exe.resolve(strict=True)==Path(PY).resolve(strict=True),"interpreter identity")
        cmd=(Path("/proc")/str(p.pid)/"cmdline").read_bytes().split(b"\0")
        v.require(os.fsencode(slot/"runtime.py") in cmd and os.fsencode(name) in cmd,"process identity")
        v.require(v.pointer(self.root,"current")==name,"pointer moved")
        self.health=dict(pid=p.pid,slot=name,source=r["source"],ready=True,sqlite=True,checked=int(time.time()),**health)
        return self.health
    def quarantine(self,name,halt=False):
        l=v.ledger(self.root)
        if name not in l["quarantined"]:l["quarantined"].append(name)
        l["halted"]=halt;v.record(self.root/"ledger.json",l)
    def recover(self):
        j=v.get(self.root/"pending.json")
        if j is None:return False
        v.require(set(j)=={"format","old","previous","candidate"} and j["format"]=="perpetuity-pending-v1","journal")
        v.require(all(x is None or type(x) is str and v.SLOT.fullmatch(x) for x in (j["old"],j["previous"],j["candidate"])) and j["old"] and j["candidate"],"journal identity")
        v.require((self.root/"ledger.json").is_file(),"release ledger missing")
        if v.ledger(self.root)["halted"]:raise ValueError("unresolved rollback")
        try:
            v.require(v.pointer(self.root,"current") in (j["old"],j["candidate"]),"concurrent pointer change")
            self.slot(j["old"]);self.shutdown();v.set_pointer(self.root,"current",j["old"]);v.set_pointer(self.root,"previous",j["previous"])
            self.start(j["old"]);self.quarantine(j["candidate"])
            self.status("rolled_back",candidate=j["candidate"],health_verified=True)
            (self.root/"pending.json").unlink();v.sync(self.root)
            return True
        except Exception:
            self.quarantine(j["candidate"],True);self.status("failed",reason="rollback_unverified",health_verified=False);raise
    def offer(self,name):
        slot,manifest=self.slot(name);self.delivery_engine=dict(slot=name,sha256=manifest["files"]["engine.py"]["sha256"])
        r=self.engine(name,"offer")
        v.require(type(r) is dict and set(r)=={"manifest","signature"},"offer fields")
        raw=base64.b64decode(r["manifest"],validate=True);sig=base64.b64decode(r["signature"],validate=True)
        m=v.verify(raw,sig,self.key);v.channel_policy(self.root,self.channel,m);self.contact=int(time.time())
        return raw,sig,m
    def stage(self,name,raw,sig,m):
        b=m["bundle"];cache=self.root/"cache"/(b["sha256"]+".zip")
        if cache.exists():
            try:
                bundle=v.read(cache);v.require(len(bundle)==b["size"] and v.sha(bundle)==b["sha256"],"cache invalid")
            except (ValueError,OSError):cache.unlink();bundle=None
        else:bundle=None
        if bundle is None:
            v.require(len(list((self.root/"cache").glob("*.zip")))<8,"cache capacity; review required")
            with tempfile.TemporaryDirectory(dir=self.root/"cache") as t:
                path=Path(t)/"bundle.zip";manifest_path=Path(t)/"manifest.json";v.atomic(manifest_path,raw)
                slot,_=self.slot(name)
                def bound():resource.setrlimit(resource.RLIMIT_FSIZE,(v.MAX,v.MAX))
                subprocess.run([PY,"-B",str(slot/"engine.py"),"bundle","--channel",self.channel,"--out",str(path),"--digest",b["sha256"],"--asset",str(b["asset_id"]),"--manifest",str(manifest_path)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env(True),cwd=Path.home(),timeout=100,check=True,preexec_fn=bound)
                bundle=v.read(path);v.require(len(bundle)==b["size"] and v.sha(bundle)==b["sha256"],"download digest");v.atomic(cache,bundle)
        return v.stage(self.root,raw,sig,bundle,self.key).name
    def activate(self,old,candidate):
        self.preflight(candidate);self.slot(candidate)
        v.require(v.pointer(self.root,"current")==old,"concurrent pointer change")
        j=dict(format="perpetuity-pending-v1",old=old,previous=v.pointer(self.root,"previous"),candidate=candidate)
        v.record(self.root/"pending.json",j)
        self.status("activating",candidate=candidate)
        try:
            self.shutdown();v.set_pointer(self.root,"current",candidate)
            self.start(candidate);self.check_engine(candidate);self.slot(candidate)
            v.set_pointer(self.root,"previous",old)
            self.status("healthy",candidate=candidate,health_verified=True)
            (self.root/"pending.json").unlink();v.sync(self.root)
        except Exception:
            self.recover()
    def poll(self):
        v.verify_policy(self.root,self.key,self.channel)
        if v.ledger(self.root)["halted"]:return self.status("failed",reason="rollback_unverified")
        if (self.root/"pending.json").exists():
            with (self.state/"work.lock").open("a") as lease:
                try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:return self.status("deferred",reason="recovery_waiting_for_work")
                if self.recover():return
        old=v.pointer(self.root,"current");v.require(old,"initial installation required")
        if not self.proc or self.proc.poll() is not None:self.start(old)
        else:self.probe(old)
        if (self.root/"pause").exists():return self.status("paused")
        try:raw,sig,m=self.offer(old)
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:return self.status("unavailable",reason=type(e).__name__)
        name=v.slotname(m,raw);l=v.ledger(self.root);seq=m["sequence"];ident=v.sha(raw)
        if seq<l["high"] or (str(seq) in l["seen"] and l["seen"][str(seq)]!=ident):return self.status("rejected",reason="replay_or_conflict")
        if name in l["quarantined"]:return self.status("quarantined",candidate=name)
        if name==old:return self.status("healthy",health_verified=True)
        l["high"]=max(l["high"],seq);l["seen"][str(seq)]=ident;v.record(self.root/"ledger.json",l)
        try:
            with (self.state/"work.lock").open("a") as lease:
                try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:return self.status("deferred",reason="work_busy",candidate=name)
                v.collect(self.root,self.key,extra=(name,))
            candidate=self.stage(old,raw,sig,m)
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError,RuntimeError) as e:return self.status("rejected",reason=type(e).__name__,candidate=name)
        # Cooperative shared lease: only Naroth jobs using this contract are drained.
        with (self.state/"work.lock").open("a") as lease:
            try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return self.status("deferred",reason="work_busy",candidate=name)
            try:self.activate(old,candidate)
            except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError,RuntimeError) as e:
                if (self.root/"pending.json").exists():raise
                self.quarantine(candidate);return self.status("quarantined",reason=type(e).__name__,candidate=name)
    def loop(self,interval):
        with (self.root/"control.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                while not STOP:
                    self.poll()
                    self.development.tick(self.health)
                    phase=v.get(self.root/"status.json",{}).get("phase")
                    failures=min(5,getattr(self,"failures",0)+1) if phase=="unavailable" else 0;self.failures=failures
                    end=time.monotonic()+min(3600,interval*2**failures)
                    while not STOP and time.monotonic()<end:time.sleep(min(.2,max(0,end-time.monotonic())))
            finally:self.development.stop();self.shutdown()
def initial(root,state,raw,sig,bundle,key):
    root.mkdir(mode=0o700,parents=True,exist_ok=True);state.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name in ("slots","cache"): (root/name).mkdir(mode=0o700,exist_ok=True)
    with (root/"control.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if v.pointer(root,"current"):
            slot,m=v.installed(root,v.pointer(root,"current"),key);l=v.ledger(root)
            v.require(l["high"]>=m["sequence"] and l["seen"].get(str(m["sequence"]))==slot.name.split("-",2)[2],"installed ledger mismatch");return slot.name
        cfg=v.get(root/"control/install.json",{});v.channel_policy(root,cfg.get("channel",""),v.verify(raw,sig,key))
        dest=v.stage(root,raw,sig,bundle,key);s=Service(root,state,cfg.get("channel",""),key)
        s.preflight(dest.name)
        m=v.parse(raw);l=v.ledger(root);v.require(l["high"] in (0,m["sequence"]) and l["seen"].get(str(m["sequence"]),v.sha(raw))==v.sha(raw),"initial ledger conflict")
        v.record(root/"ledger.json",dict(high=m["sequence"],seen={str(m["sequence"]):v.sha(raw)},quarantined=[],halted=False))
        v.set_pointer(root,"current",dest.name)
        try:s.start(dest.name);s.status("healthy",health_verified=True)
        except Exception:v.set_pointer(root,"current",None);raise
        finally:s.shutdown()
        s.status("installed_offline",health_verified=True)
        return dest.name
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--state",type=Path,required=True);p.add_argument("--key",type=Path,required=True);p.add_argument("--channel",required=True);p.add_argument("--interval",type=int,default=300);a=p.parse_args()
    v.require(1<=a.interval<=3600,"poll interval")
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    Service(a.root,a.state,a.channel,a.key).loop(a.interval)
if __name__=="__main__":main()
