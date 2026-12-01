"""Independent activation witness consumes signed fixture artifacts, never a key.
Recreates the exact reviewed parent; validates actual scheduled next opportunity
after activation, including honest abstention when the defect is gone."""
import argparse,contextlib,os,shutil,signal,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import verify as v,install_review as installer,continuance_approval as approval,client,task_queue,node_status,inventory
import autogenesis_ledger104 as ledger,topics
import continuance_service108 as h
def main():
    a=argparse.ArgumentParser()
    for k in ("signed","service","model","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--image",required=True);q=a.parse_args();q.out.mkdir()
    v.require(v.sha(q.model.read_bytes())==h.SHA,"model identity")
    def signed(label):
        x=q.signed/label;r=(x/"manifest.json").read_bytes();s=(x/"signature.bin").read_bytes();b=(x/"bundle.zip").read_bytes()
        m=v.verify(r,s,q.signed/"public.pem");v.require(v.sha(b)==m["bundle"]["sha256"],"signed bundle")
        return r,s,b,m
    parent=signed("parent");candidate=signed("candidate");bad=signed("unhealthy-control")
    record=v.get(q.signed/"approval.json");decision=v.get(q.signed/"decision.json");target=v.sha(v.canon(["continuance-hosted-test-v1",v.sha((q.signed/"public.pem").read_bytes()),parent[3]["commit"]]))
    with tempfile.TemporaryDirectory(prefix="continuance-activation-") as t:
        t=Path(t);home=t/"home";home.mkdir();channel=home/"channel";channel.mkdir();model=home/"model.pt";shutil.copyfile(q.model,model)
        # Simulated supported legacy state; inventory and SQLite backup, no physical host migration.
        legacy=home/".local/share/seth-native";legacy.mkdir(parents=True);legacydb=legacy/"history.sqlite"
        with contextlib.closing(sqlite3.connect(legacydb)) as db:db.execute("CREATE TABLE notes(body TEXT)");db.execute("INSERT INTO notes VALUES('fixture legacy note')");db.commit()
        legacy_before=inventory.inspect(home);backup=inventory.backup_sqlite(legacydb,t/"legacy-copy.sqlite")
        def announce(x):
            r,s,b,m=x;v.atomic(channel/(v.sha(b)+".zip"),b);v.atomic(channel/"approved.sig",s);v.atomic(channel/"approved.json",r)
        announce(parent)
        installer.install(home,*parent[:3],q.signed/"public.pem",str(channel),1,model_contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=h.SHA,probe_output_sha256=h.EXPECTED,architecture="byte",torch="2.6.0+cpu"))
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control";dev=state/"continuance"
        conv=state/"conversation.json";conv.write_text('{"messages":["fixture"]}')
        knowledge=state/"waypoints.sqlite";topics.create(knowledge,"Owner fixture");note=topics.note(knowledge,"Owner fixture","note","Owner","fixture knowledge")
        cfg=dict(format="continuance-policy-v1",enabled=True,interval_seconds=10,session_seconds=120,daily_seconds=240,max_sessions=2,image=q.image,min_free_bytes=134217728,max_load_per_cpu=4,allow_battery=True,authority="review-only")
        v.record(control/"development.json",cfg)
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",str(channel),"--interval","1"]
        p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        def wait(path,fn,timeout=150):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                v.require(p.poll() is None,"supervisor exited")
                r=v.get(path,{})
                if fn(r):return r
                time.sleep(.2)
            raise ValueError("status timeout "+str(v.get(path,{})))
        def active(seq):
            return wait(root/"status.json",lambda r:r.get("phase")=="healthy" and (r.get("active") or "").startswith("slot-"+str(seq)+"-") and r.get("process",{}).get("ready"))
        try:
            before=active(401)
            first=wait(dev/"status.json",lambda r:r.get("phase")=="candidate_ready")
            oldplan=next(v.get(f) for f in dev.glob("*.json") if len(f.stem)==64)
            frozen=v.get(q.service/"plan.json")
            v.require(oldplan["source"]==frozen["source"] and oldplan["events"]["tested"]["selected"]==frozen["events"]["tested"]["selected"],"same repair reproduced in activation fixture")
            slot,m=v.installed(root,v.pointer(root,"current"),control/"owner.pub")
            checked=approval.check(decision,record,candidate[0],candidate[2],m["commit"],"isolated-test",target,[])
            v.require(checked==v.get(q.signed/"decision-check.json"),"exact fixture decision")
            # Existing independent Perpetuity signature is the actual activation gate.
            announce(candidate);after=active(402)
            v.require(after["previous"]==before["active"] and after["process"]["pid"]!=before["process"]["pid"] and after["process"]["model_sha256"]==h.SHA,"verified process activation")
            next_status=wait(dev/"status.json",lambda r:r.get("phase")=="abstained" and r.get("source")==candidate[3]["commit"])
            plans=[v.get(f) for f in dev.glob("*.json") if len(f.stem)==64];v.require(len(plans)==2,"exact two source tasks")
            next_plan=next(x for x in plans if x["source"]==candidate[3]["commit"])
            v.require(next_plan["slot"]==after["active"] and next_plan["events"]["reproduced"]["baseline"]["passed"]==next_plan["events"]["reproduced"]["baseline"]["total"] and next_plan["events"]["tested"]["selected"] is None,"updated worker abstains")
            book=v.get(dev/"scheduler.json");v.require(book["sessions"]==2 and book["reserved"]==240,"same durable budget")
            queued=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
            announce(bad);rollback=wait(root/"status.json",lambda r:r.get("phase")=="rolled_back" and r.get("active")==after["active"])
            v.require(rollback["process"]["ready"] and rollback["process"]["model_sha256"]==h.SHA,"rollback native health")
            (channel/"approved.json").unlink();offline=wait(root/"status.json",lambda r:r.get("phase")=="unavailable" and r.get("active")==after["active"])
            result=client.complete(root,state,"A short test:",8);v.require(v.sha(result["answer"].encode())==h.EXPECTED,"offline native inference")
            v.require(task_queue.work(root,state)==queued and task_queue.work(root,state) is None,"queue exactly once")
            with ledger.connect(state/"tasks.sqlite") as db:v.require(db.execute("SELECT count(*) FROM dev_events").fetchone()==(10,),"two durable tasks")
            with topics.dbopen(knowledge) as db:v.require(db.execute("SELECT b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(note,)).fetchone()==("fixture knowledge",),"owner Waypoint")
            with contextlib.closing(sqlite3.connect(t/"legacy-copy.sqlite")) as db:v.require(db.execute("SELECT body FROM notes").fetchall()==[("fixture legacy note",)],"legacy copy")
            v.require(conv.read_text()=='{"messages":["fixture"]}' and v.sha(model.read_bytes())==h.SHA,"state and model")
            out=dict(format="continuance-activation-v1",parent=parent[3]["commit"],candidate=candidate[3]["commit"],supervisor_pid=p.pid,initial=before,first=first,activated=after,next=next_status,next_task=next_plan["task"],next_worker_pid=next_plan["pid"],rollback=rollback,offline=offline,reservations=book,queued_result_once=True,legacy_inventory=legacy_before,legacy_backup=backup,owner_state_preserved=True,fixture_only=True,owner_activated=False,production_authorized=False,attribution="one verified repair plus updated-source abstention; no second repair")
            v.record(q.out/"activation.json",out);v.record(q.out/"next-plan.json",next_plan)
            print("CONTINUANCE_ACTIVATION",v.canon(dict(parent=out["parent"],candidate=out["candidate"],next_worker_pid=out["next_worker_pid"],next_phase=next_status["phase"],rollback=True,offline=True,stages=10,reserved=240,owner_activated=False)).decode(),flush=True)
        finally:
            p.terminate()
            try:p.wait(timeout=30)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=10)
if __name__=="__main__":main()
