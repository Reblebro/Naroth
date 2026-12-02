"""External activation witness for independently signed disposable fixtures.
Consumes public keys and exact signed artifacts; never creates or uses a private
key. Never installs on an owner host or publishes. Reconstructs a fresh fixture
rather than claiming that a previous runner's state persisted.
"""
import argparse,os,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import verify as v,install_review as installer,client,task_queue
import autogenesis_ledger104 as ledger,topics
import continuance_service108 as service

def verify_input(folder,plan,expected_parent,expected_candidate,expected_manifest,expected_judge,expected_verdict,now):
    from perpetuity import convergence_approval as approval,synchrony_review as review
    from perpetuity.synchrony_signer_bridge import fixture_target
    def data(name,limit=v.MAX):return v.read(folder/name,limit)
    pub=folder/"release.pub";public=data("release.pub",8192)
    delivery=review.canonical_object(data("delivery.json",262144))
    v.require(delivery["fixture_only"] is True and delivery["production_authorized"] is False and delivery["owner_approved"] is False and delivery["activated"] is False and delivery["private_keys_exported"] is False and delivery["reconstructed_parent"] is True and delivery["original_runtime_continuity"] is False,"fixture delivery provenance")
    names={"parent-manifest.json","parent-bundle.zip","parent.sig","manifest.json","bundle.zip","signature.bin","dependency-lock.json","migration.json","judge.pub","verdict.json","verdict.sig","decision.pub","decision.json","decision.sig","release.pub","anchor.json","policy.json","review.json","signing-receipt.json"}
    v.require(set(delivery["files"])==names and {p.name for p in folder.iterdir()}==names|{"delivery.json"},"exact signed delivery inventory")
    for name in sorted(names):v.require(v.sha(data(name))==delivery["files"][name],"delivery digest "+name)
    def signed(label):
        mr,sr,br=("parent-manifest.json","parent.sig","parent-bundle.zip") if label=="parent" else ("manifest.json","signature.bin","bundle.zip")
        raw=data(mr,262144);sig=data(sr,64);bundle=data(br)
        m=v.verify(raw,sig,pub,now=now);review.verify_bundle(m,bundle)
        return raw,sig,bundle,m
    parent=signed("parent");candidate=signed("candidate")
    pm,cm=parent[3],candidate[3]
    v.require(pm["commit"]==expected_parent and cm["commit"]==expected_candidate and v.sha(candidate[0])==expected_manifest,"externally pinned source and manifest")
    v.require(cm["sequence"]==pm["sequence"]+1 and pm["sequence"]==401,"fixture sequence")
    policy=review.canonical_object(data("policy.json",262144));anchor=review.canonical_object(data("anchor.json",262144))
    v.require(anchor==dict(format="naroth-fixture-anchor-v1",instance=anchor["instance"],release_key_sha256=v.sha(public),parent_manifest_sha256=v.sha(parent[0]),parent_bundle_sha256=v.sha(parent[2]),sequence=pm["sequence"],fixture_only=True,production_authorized=False),"fixture anchor")
    v.require(policy["parent"]==pm["commit"] and policy["parent_tree"]==pm["tree"] and policy["active_sequence"]==pm["sequence"] and policy["target"]==fixture_target(public,anchor["instance"]) and len({policy["judge"],policy["authority"],v.sha(public)})==3,"fixture policy identity")
    deps=data("dependency-lock.json",262144);migration=data("migration.json",262144)
    verdict=data("verdict.json",262144)
    v.require(v.sha(verdict)==expected_verdict and v.sha(data("judge.pub",8192))==expected_judge,"externally pinned judge verdict")
    record=review.checked_review(policy,candidate[0],candidate[2],deps,migration,verdict,data("verdict.sig",64),data("judge.pub",8192),now)
    v.require(record==review.canonical_object(data("review.json",262144)) and record["model_sha256"]==service.SHA and v.parse(verdict)["plan_sha256"]==v.sha(plan),"verified worker plan/review")
    decision=approval.verify_decision(record,data("decision.json",8192),data("decision.sig",64),data("decision.pub",8192),policy["authority"],policy["target"],pm["commit"],pm["sequence"],now,[],[])
    v.require(decision["state"]=="approved","fixture decision")
    receipt=review.canonical_object(data("signing-receipt.json",262144))
    expected=dict(format="naroth-fixture-signing-receipt-v1",parent=pm["commit"],commit=cm["commit"],tree=cm["tree"],sequence=cm["sequence"],manifest_sha256=v.sha(candidate[0]),bundle_sha256=v.sha(candidate[2]),signature_sha256=v.sha(candidate[1]),decision_sha256=decision["decision_sha256"],review_sha256=decision["review_sha256"],verdict_sha256=v.sha(verdict),release_key_sha256=v.sha(public),target=policy["target"],fixture_only=True,production_authorized=False,activated=False)
    v.require(receipt==expected,"signing receipt")
    return parent,candidate,receipt

def main():
    a=argparse.ArgumentParser()
    for n in ("signed","plan","model","out"):a.add_argument("--"+n,type=Path,required=True)
    for n in ("image","parent","candidate","manifest-sha256","plan-sha256","judge-sha256","verdict-sha256"):a.add_argument("--"+n,required=True)
    a.add_argument("--expect-next",choices=("candidate_ready","abstained"),required=True);q=a.parse_args()
    plan_raw=v.read(q.plan,2*1024*1024)
    v.require(v.sha(plan_raw)==q.plan_sha256 and v.sha(q.model.read_bytes())==service.SHA,"pinned plan/model")
    frozen=v.parse(plan_raw)
    parent,candidate,receipt=verify_input(q.signed,plan_raw,q.parent,q.candidate,q.manifest_sha256,q.judge_sha256,q.verdict_sha256,int(time.time()))
    v.require(frozen["source"]==parent[3]["commit"] and frozen["tree"]==parent[3]["tree"] and frozen["manifest_sha256"]==v.sha(parent[0]) and frozen["production_authorized"] is False,"frozen parent")
    dual="continuance/public-discovery110.json" in candidate[3]["files"]
    v.require((q.expect_next=="candidate_ready")==dual,"expected profile")
    q.out.mkdir()
    with tempfile.TemporaryDirectory(prefix="naroth-synchrony-activation-") as tmp:
        t=Path(tmp);home=t/"home";home.mkdir();channel=home/"channel";channel.mkdir();model=home/"model.pt";shutil.copyfile(q.model,model)
        def announce(item):
            raw,sig,bundle,_=item
            v.atomic(channel/(v.sha(bundle)+".zip"),bundle)
            v.atomic(channel/"approved.sig",sig);v.atomic(channel/"approved.json",raw)
        announce(parent)
        installer.install(home,*parent[:3],q.signed/"release.pub",str(channel),1,model_contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=service.SHA,probe_output_sha256=service.EXPECTED,architecture="byte",torch="2.6.0+cpu"),fixture_mode=False)
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control";dev=state/"continuance"
        conv=state/"conversation.json";conv.write_bytes(b'{"messages":["isolated fixture note"]}')
        conv_hash=v.sha(conv.read_bytes())
        knowledge=state/"waypoints.sqlite";topics.create(knowledge,"Owner fixture");note=topics.note(knowledge,"Owner fixture","note","Owner","fixture knowledge")
        cfg=dict(format="continuance-policy-v1",enabled=True,interval_seconds=10,session_seconds=120,daily_seconds=240,max_sessions=2,image=q.image,min_free_bytes=134217728,max_load_per_cpu=4,allow_battery=True,authority="review-only")
        v.record(control/"development.json",cfg)
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",str(channel),"--interval","1"]
        p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        def wait(path,check,timeout=150):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                v.require(p.poll() is None,"fixture supervisor exited")
                x=v.get(path,{})
                if check(x):return x
                time.sleep(.2)
            raise ValueError("fixture status timeout "+str(v.get(path,{})))
        def active(seq):
            return wait(root/"status.json",lambda x:x.get("phase")=="healthy" and (x.get("active") or "").startswith("slot-"+str(seq)+"-") and (x.get("process") or {}).get("ready"))
        def plans():
            return [v.get(x) for x in dev.glob("*.json") if len(x.stem)==64]
        try:
            before=active(401)
            first=wait(dev/"status.json",lambda x:x.get("phase")=="candidate_ready" and x.get("source")==q.parent)
            old=next(x for x in plans() if x["source"]==q.parent)
            selected=old["events"]["tested"]["selected"];expected=frozen["events"]["tested"]["selected"]
            for k in ("changes","preimages","postimages","operations"):
                v.require(selected[k]==expected[k],"same independently reviewed repair reproduced")
            with ledger.connect(state/"tasks.sqlite") as db:
                prior=ledger.task(db,old["task"])
            # Verify actual queue result before activation; keep the durable result.
            job=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
            v.require(task_queue.work(root,state)==job and task_queue.work(root,state) is None,"initial exactly-once queue")
            announce(candidate);after=active(402)
            v.require(after["previous"]==before["active"] and after["process"]["pid"]!=before["process"]["pid"] and after["process"]["model_sha256"]==service.SHA,"actual healthy candidate process")
            nxt=wait(dev/"status.json",lambda x:x.get("source")==q.candidate and x.get("phase")==q.expect_next)
            pp=plans();v.require(len(pp)==2,"one plan per installed source")
            new=next(x for x in pp if x["source"]==q.candidate)
            v.require(new["task"]!=old["task"] and new["slot"]==after["active"] and new["manifest_sha256"]==v.sha(candidate[0]),"updated installed worker provenance")
            second=new["events"]["tested"]["selected"]
            if q.expect_next=="candidate_ready":
                v.require(second and second["preimages"]==selected["postimages"] and second["postimages"]!=selected["postimages"],"distinct repair from activated source")
                v.require(new.get("prior_tasks"),"corrected family abstention not retained")
            else:v.require(second is None,"honest corrected-family abstention")
            book=v.get(dev/"scheduler.json")
            v.require(book["sessions"]==2 and book["reserved"]==240,"durable budget")
            with ledger.connect(state/"tasks.sqlite") as db:
                v.require(ledger.task(db,old["task"])==prior,"prior development evidence retained")
            with topics.dbopen(knowledge) as db:
                v.require(db.execute("SELECT b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(note,)).fetchone()==("fixture knowledge",),"owner fixture Waypoint")
            v.require(task_queue.work(root,state) is None and v.sha(conv.read_bytes())==conv_hash and v.sha(model.read_bytes())==service.SHA,"retained queue/conversation/model")
            result=client.complete(root,state,"A short test:",8)
            v.require(v.sha(result["answer"].encode())==service.EXPECTED,"native inference")
            v.record(q.out/"activation.json",dict(format="naroth-synchrony-activation-v1",parent=q.parent,candidate=q.candidate,signing_receipt=receipt,initial=before,first=first,activated=after,next=nxt,next_plan_sha256=v.sha(v.canon(new)),next_task=new["task"],reservations=book,fixture_only=True,owner_activated=False,production_authorized=False,retained_state=True,reconstructed_fixture=True,rollback_tested=False))
            v.record(q.out/"next-plan.json",new)
            print("SYNCHRONY_ACTIVATION",v.canon(dict(parent=q.parent,candidate=q.candidate,next_phase=nxt["phase"],next_task=new["task"],reserved=240,fixture_only=True,owner_activated=False,production_authorized=False)).decode(),flush=True)
        finally:
            p.terminate()
            try:p.wait(timeout=30)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=10)
if __name__=="__main__":main()
