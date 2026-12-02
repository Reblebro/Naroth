"""Disposable, externally controlled live A -> B activation witness.

This runtime runner accepts public signed artifacts only. The authority and
independent judge must run in separate trusted environments. No private key,
GitHub token, arbitrary command, production channel or owner home is accepted.
A bounded public exchange directory permits the outer CI job to transfer the
frozen proposal to the independent judge and receive the exact signed B.
"""
import argparse, os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import verify as v, install_review as installer, client, task_queue
import autogenesis_ledger104 as ledger, topics
import continuance_service108 as service
from continuance_activate110 import verify_input
from singularity_freeze111 import freeze

A_PARENT="66ce8fe3658b68a3eb62f380fe92edb2b012d68f"
A_COMMIT="e0eb6b8674dc4c32ba688034a43d99e783d7ecca"
A_MANIFEST="b01428f36931b66564e69f9c87e66f1667b1cb5ca47a5bdcc713cbaa018765cb"
A_PLAN="2b03d25b139b5a0115d6ed54b49609243116869cb043791083133b495782b28f"
A_JUDGE="aef295f2694ae5e51718e3fc1b0619f1a877e4c8e84456838093208f57abf0dd"
A_VERDICT="3885904e55ba6412b25aaa2b3ad43d7a4ed55b1c2687a49f7c46b77b900c4be0"
MEMBERS=("freeze.json","identity.json","package.json","candidate.patch","candidate.bundle",
         "plan.json","manifest.json","bundle.zip","parent-manifest.json","parent-bundle.zip",
         "parent.sig","release.pub","activation.json")

def public_envelope(frozen,out,parent_bundle,parent_signature,public):
    """Exact W3 envelope; no signer or independent test materials are installed."""
    out.mkdir()
    for name in MEMBERS:
        data={"parent-bundle.zip":parent_bundle,"parent.sig":parent_signature,"release.pub":public}.get(name)
        if data is None:data=v.read(frozen/name)
        v.atomic(out/name,data)
    envelope=dict(format="naroth-immutable-review-envelope-v1",family="lexical-b",
                  files={n:v.sha(v.read(out/n)) for n in MEMBERS},fixture_only=True,production_authorized=False)
    return v.canon(envelope)

def exact_b(folder,frozen,key,public,parent):
    """Only the exact independently frozen B can pass the live release gate."""
    v.require(folder.is_dir() and not folder.is_symlink(),"signed B folder")
    v.require({x.name for x in folder.iterdir()}=={"manifest.json","bundle.zip","signature.bin","signing-receipt.json"},"signed B public inventory")
    raw=v.read(folder/"manifest.json",262144);bundle=v.read(folder/"bundle.zip");sig=v.read(folder/"signature.bin",64)
    v.require(raw==v.read(frozen/"manifest.json",262144) and bundle==v.read(frozen/"bundle.zip"),"exact frozen B bytes")
    m=v.verify(raw,sig,key)
    receipt=v.get(folder/"signing-receipt.json");p=parent[3]
    v.require(receipt["format"]=="naroth-fixture-signing-receipt-v1" and receipt["parent"]==p["commit"] and receipt["commit"]==m["commit"] and receipt["tree"]==m["tree"] and receipt["sequence"]==m["sequence"]==p["sequence"]+1 and receipt["manifest_sha256"]==v.sha(raw) and receipt["bundle_sha256"]==v.sha(bundle) and receipt["signature_sha256"]==v.sha(sig) and receipt["release_key_sha256"]==v.sha(public) and receipt["fixture_only"] is True and receipt["production_authorized"] is False and receipt["activated"] is False,"same-root external signing receipt")
    return raw,sig,bundle,m

def run(q):
    frozen_a=v.read(q.original_plan,2*1024*1024)
    v.require(v.sha(frozen_a)==A_PLAN and v.sha(q.model.read_bytes())==service.SHA,"pinned A plan and model")
    parent,a,signing=verify_input(q.signed_a,frozen_a,A_PARENT,A_COMMIT,A_MANIFEST,A_JUDGE,A_VERDICT,int(time.time()))
    public=v.read(q.signed_a/"release.pub",8192)
    v.require(q.exchange.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()) and not q.exchange.is_symlink() and not q.exchange.exists(),"new disposable exchange")
    q.exchange.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="naroth-singularity-live-") as tmp:
        t=Path(tmp);home=t/"home";home.mkdir();channel=home/"channel";channel.mkdir();model=home/"model.pt";shutil.copyfile(q.model,model)
        def announce(item):
            raw,sig,bundle,_=item
            v.atomic(channel/(v.sha(bundle)+".zip"),bundle);v.atomic(channel/"approved.sig",sig);v.atomic(channel/"approved.json",raw)
        announce(parent)
        installer.install(home,*parent[:3],q.signed_a/"release.pub",str(channel),1,
                          model_contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=service.SHA,probe_output_sha256=service.EXPECTED,architecture="byte",torch="2.6.0+cpu"),fixture_mode=False)
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control";dev=state/"continuance"
        conv=state/"conversation.json";conv.write_bytes(b'{"messages":["isolated Singularity fixture"]}')
        ch=v.sha(conv.read_bytes());knowledge=state/"waypoints.sqlite"
        topics.create(knowledge,"Owner fixture");note=topics.note(knowledge,"Owner fixture","note","Owner","persistent fixture note")
        v.record(control/"development.json",dict(format="continuance-policy-v1",enabled=True,interval_seconds=10,session_seconds=120,daily_seconds=360,max_sessions=3,image=q.image,min_free_bytes=134217728,max_load_per_cpu=4,allow_battery=True,authority="review-only"))
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",str(channel),"--interval","1"]
        proc=None;deadline=time.monotonic()+q.seconds
        def start():
            nonlocal proc
            v.require(proc is None,"duplicate supervisor")
            # Only local process environment; no CI/API/signing credentials.
            env={"PATH":"/usr/bin:/bin:/usr/local/bin","HOME":str(home),"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
            proc=subprocess.Popen(cmd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        def stop():
            nonlocal proc
            if proc is None:return
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=30)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
            proc=None
        def wait(path,check,seconds=150):
            end=min(deadline,time.monotonic()+seconds)
            while time.monotonic()<end:
                v.require(proc is not None and proc.poll() is None,"supervisor exited")
                x=v.get(path,{})
                if check(x):return x
                time.sleep(.2)
            raise ValueError("bounded fixture status timeout "+str(v.get(path,{})))
        def active(item):
            raw,_,_,m=item;slot=v.slotname(m,raw)
            return wait(root/"status.json",lambda x:x.get("phase")=="healthy" and x.get("active")==slot and (x.get("process") or {}).get("ready") is True and x["process"]["model_sha256"]==service.SHA)
        def proposal(item,phase):
            raw,_,_,m=item;slot=v.slotname(m,raw)
            x=wait(dev/"status.json",lambda x:x.get("phase")==phase and x.get("source")==m["commit"] and x.get("slot")==slot)
            matches=[]
            for path in dev.glob("*.json"):
                if len(path.stem)!=64:continue
                data=v.read(path,2*1024*1024);obj=v.parse(data)
                if obj["source"]==m["commit"]:matches.append((data,obj))
            v.require(len(matches)==1,"exact one source proposal")
            data,p=matches[0];v.require(p["manifest_sha256"]==v.sha(raw) and p["task"]==x["task"] and p["slot"]==slot and (phase!="candidate_ready" or v.sha(data)==x["candidate"]),"installed proposal")
            return x,data,p
        def preserve(prior,task):
            with ledger.connect(state/"tasks.sqlite") as db:
                v.require(ledger.task(db,task)==prior,"prior task retained")
            with topics.dbopen(knowledge) as db:
                v.require(db.execute("SELECT b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(note,)).fetchone()==("persistent fixture note",),"retained Waypoint")
            v.require(v.sha(conv.read_bytes())==ch and v.sha(model.read_bytes())==service.SHA and v.read(control/"owner.pub",8192)==public,"retained conversation, model, trust root")
            v.require(task_queue.work(root,state) is None,"queue exactly once")
            result=client.complete(root,state,"A short test:",8)
            v.require(v.sha(result["answer"].encode())==service.EXPECTED,"native inference preserved")
        try:
            start();before=active(parent);first,_,old=proposal(parent,"candidate_ready")
            expected=v.parse(frozen_a)["events"]["tested"]["selected"];selected=old["events"]["tested"]["selected"]
            for k in ("changes","preimages","postimages","operations"):v.require(selected[k]==expected[k],"reproduce exact independently reviewed A repair")
            with ledger.connect(state/"tasks.sqlite") as db:prior=ledger.task(db,old["task"])
            job=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
            v.require(task_queue.work(root,state)==job and task_queue.work(root,state) is None,"initial queue completion")
            announce(a);after=active(a)
            nxt,raw_b,new=proposal(a,"candidate_ready")
            second=new["events"]["tested"]["selected"]
            v.require(after["previous"]==before["active"] and after["process"]["pid"]!=before["process"]["pid"] and new["task"]!=old["task"] and new["prior_tasks"] and second["preimages"]==selected["postimages"] and second["postimages"]!=selected["postimages"],"distinct runtime-generated B")
            preserve(prior,old["task"])
            act=q.exchange/"activation-a";act.mkdir()
            book=v.get(dev/"scheduler.json");v.require(book["sessions"]==2 and book["reserved"]==240,"two admitted sessions")
            v.record(act/"activation.json",dict(format="naroth-synchrony-activation-v1",parent=A_PARENT,candidate=A_COMMIT,signing_receipt=signing,initial=before,first=first,activated=after,next=nxt,next_plan_sha256=v.sha(raw_b),next_task=new["task"],reservations=book,fixture_only=True,owner_activated=False,production_authorized=False,retained_state=True,reconstructed_fixture=True,rollback_tested=False))
            v.atomic(act/"next-plan.json",raw_b)
            frozen=q.exchange/"frozen-b"
            successor=freeze(q.repo_a,act,q.signed_a/"manifest.json",q.signed_a/"bundle.zip",frozen,A_COMMIT,v.sha(raw_b),{"waypoints.py"})
            envelope=public_envelope(frozen,q.exchange/"review-b",a[2],a[1],public)
            v.atomic(q.exchange/"envelope.json",envelope)
            # A marker is written LAST; the transport consumes only immutable public outputs.
            v.record(q.exchange/"b-ready.json",dict(successor=successor,envelope_sha256=v.sha(envelope),release_key_sha256=v.sha(public),fixture_only=True,production_authorized=False))
            print("SINGULARITY_LIVE_A "+v.canon(dict(candidate=A_COMMIT,next=successor,release_key_sha256=v.sha(public))).decode(),flush=True)
            # The signer/judge are external. This runtime cannot issue a release.
            marker=q.exchange/"signed-b-ready.json"
            while not marker.exists():
                v.require(time.monotonic()<deadline and proc.poll() is None,"external B authority timeout")
                time.sleep(.5)
            m=v.get(marker);v.require(m["manifest_sha256"]==successor["manifest_sha256"] and m["release_key_sha256"]==v.sha(public),"external B delivery marker")
            b=exact_b(q.exchange/"signed-b",frozen,control/"owner.pub",public,a)
            with ledger.connect(state/"tasks.sqlite") as db:prior_b=ledger.task(db,new["task"])
            announce(b);after_b=active(b)
            v.require(after_b["previous"]==after["active"] and after_b["process"]["pid"]!=after["process"]["pid"],"second healthy activation")
            end,raw_end,last=proposal(b,"abstained")
            v.require(last["events"]["tested"]["selected"] is None and last["prior_tasks"],"both repaired families abstained")
            preserve(prior,old["task"]);preserve(prior_b,new["task"])
            book=v.get(dev/"scheduler.json");v.require(book["sessions"]==3 and book["reserved"]==360,"durable three-session budget")
            oldpid=proc.pid;stop();start();restarted=active(b)
            v.require(proc.pid!=oldpid and restarted["previous"]==after["active"] and v.get(dev/"scheduler.json")==book,"same-root restart continuity")
            preserve(prior,old["task"]);preserve(prior_b,new["task"])
            # The fixture observes offline operation without altering owner state.
            (channel/"approved.json").unlink()
            offline=wait(root/"status.json",lambda x:x.get("phase")=="unavailable" and x.get("active")==after_b["active"] and (x.get("process") or {}).get("ready") is True)
            preserve(prior,old["task"])
            receipt=dict(format="naroth-singularity-live-chain-v1",genesis=A_PARENT,a=A_COMMIT,b=b[3]["commit"],a_manifest_sha256=v.sha(a[0]),b_manifest_sha256=v.sha(b[0]),a_signature_sha256=v.sha(a[1]),b_signature_sha256=v.sha(b[1]),release_key_sha256=v.sha(public),a_task=old["task"],b_task=new["task"],corrected_task=last["task"],a_status=after,b_status=after_b,offline=offline,reservations=book,retained_state=True,restart_verified=True,fixture_only=True,production_authorized=False,owner_activated=False,reconstructed_fixture=True)
            v.record(q.exchange/"chain-result.json",receipt)
            print("SINGULARITY_LIVE_CHAIN "+v.canon(receipt).decode(),flush=True)
        finally:stop()

def main():
    p=argparse.ArgumentParser()
    for n in ("signed-a","original-plan","repo-a","model","exchange"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--image",required=True);p.add_argument("--seconds",type=int,default=600)
    q=p.parse_args();v.require(180<=q.seconds<=900,"bounded fixture duration");run(q)
if __name__=="__main__":main()
