"""Disposable installed-service witness; the normal Perpetuity loop launches work.
The test-only signer approves only the initial exact source, not worker proposals."""
import argparse,os,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import verify as v,build,install_review as installer,node_status
import self_develop96 as d,autogenesis_ledger104 as ledger
SHA="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
EXPECTED="94dfb23a04cd9e7ee85b48b991d83ed3f5df891ab2423141631a23c0f6aa1fcf"
NAMES=("continuance_worker108.py","continuance_probe108.py","continuance/protocol.json","autogenesis_ledger104.py","genesis_cogs105.py","genesis_edits105.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py","native.py","hardware.py")
PATHS={n:n for n in NAMES}|{"runtime.py":"perpetuity/runtime.py","engine.py":"perpetuity/engine.py"}
def payload_paths(profile):
    v.require(profile in ("legacy","synchrony","synchrony-dual"),"fixture profile")
    public=("continuance_discovery110.py","continuance_public110.py","continuance/public-diagnostic110.json")
    if profile=="synchrony-dual":public+=("continuance/public-discovery110.json",)
    return PATHS | ({n:n for n in public} if profile!="legacy" else {})
def payload(repo,seq,epoch,profile="legacy"):
    commit=d.oid(repo);tree=d.git(repo,"rev-parse","HEAD^{tree}")
    files={n:d.code.git(repo,"show",commit+":"+p) for n,p in payload_paths(profile).items()}
    files["dependency-lock.json"]=v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))
    raw,data=build.build(files,seq,commit,tree,epoch)
    v.require((raw,data)==build.build(files,seq,commit,tree,epoch),"reproducible package")
    return raw,data
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","model","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);p.add_argument("--profile",choices=("legacy","synchrony","synchrony-dual"),default="legacy");q=p.parse_args();q.out.mkdir()
    v.require(v.sha(q.model.read_bytes())==SHA,"model hash")
    with tempfile.TemporaryDirectory(prefix="continuance-hosted-") as t:
        t=Path(t);home=t/"home";home.mkdir();channel=home/"channel";channel.mkdir();keys=t/"test-key";keys.mkdir()
        key=keys/"private";pub=keys/"public";msg=keys/"manifest";sig=keys/"sig"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True)
        model=home/"model.pt";shutil.copyfile(q.model,model)
        epoch=int(time.time());raw,bundle=payload(q.repo,401,epoch,q.profile);msg.write_bytes(raw)
        subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(msg),"-out",str(sig)],check=True)
        v.atomic(channel/(v.sha(bundle)+".zip"),bundle);v.atomic(channel/"approved.json",raw);v.atomic(channel/"approved.sig",sig.read_bytes())
        installer.install(home,raw,sig.read_bytes(),bundle,pub,str(channel),1,model_contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=SHA,probe_output_sha256=EXPECTED,architecture="byte",torch="2.6.0+cpu"))
        # No subsequent signing authority available to the service.
        key.unlink()
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control";dev=state/"continuance"
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",str(channel),"--interval","1"]
        p=None
        def launch():
            nonlocal p
            p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            return p.pid
        def stop():
            nonlocal p
            if p and p.poll() is None:
                p.terminate()
                try:p.wait(timeout=30)
                except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=10)
            p=None
        def wait(phase,timeout=90):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                v.require(p and p.poll() is None,"supervisor exited")
                r=v.get(dev/"status.json",{})
                if r.get("phase") in ((phase,) if isinstance(phase,str) else phase):return r
                time.sleep(.2)
            raise ValueError("status timeout "+str(v.get(dev/"status.json",{})))
        try:
            pid1=launch();disabled=wait("disabled");v.require(not (dev/"scheduler.json").exists(),"default-disabled launched work")
            cfg=dict(format="continuance-policy-v1",enabled=True,interval_seconds=10,session_seconds=120,daily_seconds=240,max_sessions=2,image=q.image,min_free_bytes=134217728,max_load_per_cpu=4,allow_battery=True,authority="review-only")
            v.record(control/"development.json",cfg)
            ready=wait("candidate_ready" if q.profile=="legacy" else ("candidate_ready","abstained"),150)
            status=v.get(root/"status.json");v.require(status["process"]["ready"] and status["process"]["model_sha256"]==SHA,"native runtime health")
            book=v.get(dev/"scheduler.json");v.require(book["sessions"]==1 and book["reserved"]==120,"charged schedule")
            plans=[x for x in dev.glob("*.json") if len(x.stem)==64];v.require(len(plans)==1,"single candidate")
            plan=plans[0].read_bytes();v.require((v.sha(plan)==ready["candidate"]) if ready["phase"]=="candidate_ready" else ready["candidate"] is None,"inbox identity")
            r=v.parse(plan);v.require(r["pid"]==ready["worker_pid"] and r["pid"]!=pid1 and r["pid"]!=status["process"]["pid"],"separate worker identity")
            with ledger.connect(state/"tasks.sqlite") as db:
                spec,phase,events,chain=ledger.task(db,r["task"]);v.require(phase=="awaiting_review" and events==r["events"] and chain==r["chain"],"durable receipt")
            # Second scheduled opportunity while awaiting independent review, no duplicate launch.
            time.sleep(max(1,book["next"]-int(time.time())+2));second=wait(ready["phase"]);v.require(v.get(dev/"scheduler.json")==book and second["candidate"]==ready["candidate"],"no duplicate work")
            stop();pid2=launch();resumed=wait(ready["phase"]);v.require(pid2!=pid1 and resumed["candidate"]==ready["candidate"] and v.get(dev/"scheduler.json")==book,"restart continuity")
            (state/"pause").touch();paused=wait("paused");(state/"pause").unlink();again=wait(ready["phase"])
            v.require(again["candidate"]==ready["candidate"] and v.get(dev/"scheduler.json")==book,"pause/resume")
            sanitized=node_status.development(root,state);v.require(sanitized["runtime_live"] and sanitized["candidate"]==ready["candidate"],"node status")
            (q.out/"plan.json").write_bytes(plan);(q.out/"initial-manifest.json").write_bytes(raw);(q.out/"initial-bundle.zip").write_bytes(bundle)
            v.record(q.out/"service.json",dict(format="continuance-service-witness-v1",source=d.oid(q.repo),profile=q.profile,outcome=ready["phase"],plan_sha256=v.sha(plan),supervisor_pids=[pid1,pid2],runtime=status["process"],worker_pid=r["pid"],candidate=ready["candidate"],schedule=book,disabled=disabled,second=second,resumed=resumed,paused=paused,node=sanitized,production_authorized=False,owner_activated=False))
            print("CONTINUANCE_SERVICE",v.canon(dict(source=d.oid(q.repo),profile=q.profile,outcome=ready["phase"],plan_sha256=v.sha(plan),candidate=ready["candidate"],supervisor_pids=[pid1,pid2],worker_pid=r["pid"],sessions=book["sessions"],reserved=book["reserved"],duplicate=False,paused=True,production_authorized=False)).decode(),flush=True)
        finally:stop()
if __name__=="__main__":main()
