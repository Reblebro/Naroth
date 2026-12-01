"""Independent real GitHub Actions asset retrieval via installed engine.
Local fixture approvals, test keys, read-only API token; no production release.
"""
import argparse,fcntl,hashlib,json,os,shutil,sqlite3,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
import verify as v,engine,install_review as installer,client,task_queue,node_status,inventory
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import autogenesis_ledger104 as ledger,topics
SHA="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
EXPECTED="94dfb23a04cd9e7ee85b48b991d83ed3f5df891ab2423141631a23c0f6aa1fcf"
def main():
    p=argparse.ArgumentParser();p.add_argument("--templates",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--repo",type=Path,required=True);p.add_argument("--copy",type=Path,required=True);p.add_argument("--image",required=True);q=p.parse_args();q.out.mkdir()
    run=46687555209;commit="9c2c77d1244366ac2865b6358ab3649370c140d2"
    objects=engine.meta("actions/runs/"+str(run)+"/artifacts?per_page=100")["artifacts"]
    with tempfile.TemporaryDirectory(prefix="ascension-") as t:
        home=Path(t)/"test owner café";home.mkdir();ch=home/"channel";ch.mkdir();channel="github-fixture:"+str(ch)
        key=home/"test-only.key";pub=home/"test-only.pub";sig=home/"sig";msg=home/"msg"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True,stderr=subprocess.DEVNULL)
        fingerprint=v.sha(v.read(pub))
        def authorize(seq):
            m=v.get(q.templates/str(seq)/"template.json")
            a=[a for a in objects if a["name"]=="ascension-fixture-"+str(seq)]
            v.require(len(a)==1 and m["commit"]==commit,"fixture identity");a=a[0]
            v.require(a["id"]=={201:15511046722,202:15509917117,203:15510056519,204:15511021192}[seq],"frozen artifact ID")
            m["format"]="naroth-release-v2";m["bundle"]["asset_id"]=a["id"];m["signer"]=fingerprint;m["abi"]=sys.implementation.cache_tag;m["checkpoint_sha256"]=SHA
            m["dependency_lock_sha256"]=m["files"]["dependency-lock.json"]["sha256"]
            m["delivery"]=dict(kind="actions-fixture",run_id=run,name=a["name"],archive_sha256=a["digest"][7:],archive_size=a["size_in_bytes"])
            raw=v.canon(m);v.atomic(msg,raw)
            subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(msg),"-out",str(sig)],check=True,stderr=subprocess.DEVNULL)
            signature=sig.read_bytes();v.verify(raw,signature,pub)
            return m,raw,signature
        def announce(seq):
            m,raw,s=authorize(seq);v.atomic(ch/"approved.sig",s);v.atomic(ch/"approved.json",raw);return m,raw,s
        model=home/"owner-model.pt";shutil.copyfile(q.model,model);v.require(v.sha(v.read(model))==SHA,"model identity")
        contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=SHA,probe_output_sha256=EXPECTED,architecture="byte",torch="2.6.0+cpu")
        initial,raw,s=announce(201);bundle=engine.fixture_bytes(initial);v.require(v.sha(bundle)==initial["bundle"]["sha256"],"initial payload")
        installer.install(home,raw,s,bundle,pub,channel,1,model_contract=contract,fixture_mode=True,expected_fingerprint=fingerprint)
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control"
        (state/"conversation.json").write_text('{"messages":["owner"]}')
        knowledge=state/"waypoints.sqlite"
        topics.create(knowledge,"Owner fixture")
        original_note=topics.note(knowledge,"Owner fixture","note","Existing owner knowledge","owner fixture knowledge")
        backup=inventory.backup_sqlite(knowledge,home/"waypoints-backup.sqlite")
        ident=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
        dev_cmd=[sys.executable,"-B",str(q.repo/"autogenesis_worker104.py"),"--repo",str(q.repo),"--state",str(state),"--v98",str(q.model),"--copy",str(q.copy),"--image",q.image,"--seconds","600"]
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",channel,"--interval","1"]
        log=home/"supervisor.log"
        def start():
            return subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=log.open("ab"))
        proc=start()
        def wait(fn,seconds=100):
            end=time.monotonic()+seconds;last=None
            while time.monotonic()<end:
                if proc.poll() is not None:raise ValueError("supervisor exited "+str(proc.returncode)+" "+log.read_text()[-2000:])
                last=v.get(root/"status.json")
                if last and fn(last):return last
                time.sleep(.1)
            raise ValueError("status timeout "+str(last))
        def healthy(seq):
            r=wait(lambda r:r["phase"]=="healthy" and r["active"].startswith("slot-"+str(seq)+"-") and r["process"] and r["process"]["ready"])
            v.require(r["process"]["model_sha256"]==SHA and r["process"]["probe_output_sha256"]==EXPECTED,"native inference health");return r
        def stop():
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=25)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        try:
            A=healthy(201)
            devlog=home/"dev.log"
            with devlog.open("wb") as logf:
                worker=subprocess.Popen(dev_cmd+["--hold-after","proposed"],stdout=logf,stderr=subprocess.STDOUT,start_new_session=True)
                try:
                    deadline=time.monotonic()+90;witness=None
                    while time.monotonic()<deadline:
                        if worker.poll() is not None:raise ValueError(devlog.read_text()[-4000:])
                        with ledger.connect(state/"tasks.sqlite") as db:
                            row=db.execute("SELECT task,chain FROM dev_events WHERE phase='proposed' ORDER BY seq LIMIT 1").fetchone()
                            if row:
                                spec,phase,events,_=ledger.task(db,row[0]);witness=dict(task=row[0],chain=row[1],proposal=ledger.digest(events["proposed"]),model_sha256=spec["model_sha256"]);break
                        time.sleep(.1)
                    v.require(witness is not None,"development proposal not committed")
                    b,_,_=announce(202)
                    wait(lambda r:r["phase"]=="deferred" and r["active"]==A["active"])
                finally:
                    if worker.poll() is None:os.killpg(worker.pid,9);worker.wait(timeout=5)
                v.require(worker.returncode<0,"real interrupted worker")
            B=healthy(202);c,_,_=announce(203);C=healthy(203)
            v.require(len({x["process"]["pid"] for x in (A,B,C)})==3 and C["delivery_engine"]["slot"]==B["active"] and C["previous"]==B["active"],"activation chain")
            for m in (b,c):
                f=root/"cache"/(m["bundle"]["sha256"]+".zip");v.require(v.sha(v.read(f))==m["bundle"]["sha256"],"retrieved payload identity")
            d,_,_=announce(204);D=wait(lambda r:r["phase"]=="rolled_back")
            v.require(D["active"]==C["active"] and D["health_verified"] and D["process"]["pid"]!=C["process"]["pid"],"actual rollback")
            supervisor=proc.pid
        finally:stop()
        (ch/"approved.json").unlink()
        proc=start()
        try:
            offline=wait(lambda r:r["phase"]=="unavailable" and r["process"] and r["process"]["ready"])
            v.require(offline["active"]==C["active"] and offline["process"]["model_sha256"]==SHA,"offline restart")
            result=client.complete(root,state,"A short test:",8);v.require(v.sha(result["answer"].encode())==EXPECTED,"offline inference")
            subprocess.run(dev_cmd,check=True,timeout=300)
            with ledger.connect(state/"tasks.sqlite") as db:
                spec,phase,events,chain=ledger.task(db,witness["task"])
                v.require(phase=="awaiting_review" and len(events)==5 and ledger.digest(events["proposed"])==witness["proposal"] and db.execute("SELECT chain FROM dev_events WHERE task=? AND phase='proposed'",(witness["task"],)).fetchone()==(witness["chain"],),"development receipt continuity")
                v.require(db.execute("SELECT count(*) FROM dev_events").fetchone()[0]==15 and db.execute("SELECT count(*) FROM dev_attempts WHERE status='committed'").fetchone()[0]==15,"no duplicate development effects")
                v.require(db.execute("SELECT count(*) FROM task WHERE id=?",(ident,)).fetchone()==(1,),"existing queue preserved")
            witness.update(resumed=True,committed_stages=15,original_attempt_preserved=True)
            observed=node_status.observe(root);v.require(observed["process_live"] and observed["model_sha256"]==SHA,"node observation")
        finally:stop()
        v.require(v.sha(v.read(model))==SHA and (state/"conversation.json").read_text()=='{"messages":["owner"]}',"state preservation")
        with topics.dbopen(knowledge) as db:
            row=db.execute("SELECT b.body,b.digest FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(original_note,)).fetchone()
            v.require(row==("owner fixture knowledge",v.sha(b"owner fixture knowledge")),"owner knowledge preserved")
            v.require(db.execute("SELECT count(*) FROM knowledge WHERE title LIKE 'Autogenesis %'").fetchone()==(3,),"three development Waypoints preserved")
        report=dict(format="autogenesis-cross-update-v1",source=commit,run=run,supervisor=supervisor,chain=[A,B,C],rollback=D,offline=offline,assets=[initial["bundle"]["asset_id"],b["bundle"]["asset_id"],c["bundle"]["asset_id"],d["bundle"]["asset_id"]],manifests=[v.sha(v.canon(x)) for x in (initial,b,c,d)],bundle_digests=[x["bundle"]["sha256"] for x in (initial,b,c,d)],model_sha256=SHA,state_preserved=True,knowledge_backup=backup,development=witness,node_observation=observed,transport="actual private GitHub Actions artifact API; local signed fixture approvals",owner_activated=False)
        v.record(q.out/"delivery.json",report);print("AUTOGENESIS_CROSS_UPDATE",v.canon(report).decode(),flush=True)
if __name__=="__main__":main()
