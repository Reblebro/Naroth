"""Independent real GitHub Actions asset retrieval via installed engine.
Local fixture approvals, test keys, read-only API token; no production release.
"""
import argparse,fcntl,hashlib,json,os,shutil,sqlite3,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
import verify as v,engine,install_review as installer,client,task_queue,node_status,inventory
SHA="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
EXPECTED="94dfb23a04cd9e7ee85b48b991d83ed3f5df891ab2423141631a23c0f6aa1fcf"
def main():
    p=argparse.ArgumentParser();p.add_argument("--templates",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();q.out.mkdir()
    run=int(os.environ["GITHUB_RUN_ID"]);commit=os.environ["GITHUB_SHA"]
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
        with sqlite3.connect(knowledge) as db:db.execute("CREATE TABLE knowledge(digest TEXT PRIMARY KEY,body TEXT)");db.execute("INSERT INTO knowledge VALUES(?,?)",(v.sha(b"owner fixture knowledge"),"owner fixture knowledge"))
        backup=inventory.backup_sqlite(knowledge,home/"waypoints-backup.sqlite")
        ident=task_queue.enqueue(state/"tasks.sqlite","A short test:",8)
        queue_cmd=[sys.executable,"-B",str(control/"task_queue.py"),"--root",str(root),"--state",str(state)]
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
            # Block the native worker at its shared lease, after the durable
            # attempt record. Kill the worker before it can commit any result.
            with (state/"work.lock").open("a") as lease:
                fcntl.flock(lease,fcntl.LOCK_EX)
                worker=subprocess.Popen(queue_cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    end=time.monotonic()+10
                    while time.monotonic()<end:
                        with sqlite3.connect(state/"tasks.sqlite") as db:row=db.execute("SELECT attempts,result FROM task WHERE id=?",(ident,)).fetchone()
                        if row==(1,None):break
                        time.sleep(.05)
                    else:raise ValueError("interrupted queue attempt not observed")
                    b,_,_=announce(202)
                    wait(lambda r:r["phase"]=="deferred" and r["active"]==A["active"])
                finally:
                    worker.kill();worker.wait(timeout=5)
                v.require(worker.returncode<0,"actual worker interruption")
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
            v.require(subprocess.check_output(queue_cmd,text=True,timeout=70).strip()==ident,"resumed task")
            v.require(subprocess.check_output(queue_cmd,text=True,timeout=10).strip()=="None","no duplicate task")
            with sqlite3.connect(state/"tasks.sqlite") as db:rows=db.execute("SELECT attempts,result FROM task WHERE id=?",(ident,)).fetchall()
            v.require(len(rows)==1 and rows[0][0]==2 and json.loads(rows[0][1])==result,"one durable result")
            observed=node_status.observe(root);v.require(observed["process_live"] and observed["model_sha256"]==SHA,"node observation")
        finally:stop()
        v.require(v.sha(v.read(model))==SHA and (state/"conversation.json").read_text()=='{"messages":["owner"]}',"state preservation")
        with sqlite3.connect(knowledge) as db:v.require(db.execute("SELECT body FROM knowledge").fetchall()==[("owner fixture knowledge",)],"knowledge preserved")
        report=dict(format="ascension-github-fixture-v2",source=commit,run=run,supervisor=supervisor,chain=[A,B,C],rollback=D,offline=offline,assets=[initial["bundle"]["asset_id"],b["bundle"]["asset_id"],c["bundle"]["asset_id"],d["bundle"]["asset_id"]],manifests=[v.sha(v.canon(x)) for x in (initial,b,c,d)],bundle_digests=[x["bundle"]["sha256"] for x in (initial,b,c,d)],model_sha256=SHA,state_preserved=True,knowledge_backup=backup,queue=dict(interrupted=True,resumed=True,attempts=2,committed_results=1),node_observation=observed,transport="actual private GitHub Actions artifact API; local signed fixture approvals",owner_activated=False)
        v.record(q.out/"delivery.json",report);print("ASCENSION_DELIVERY",v.canon(report).decode(),flush=True)
if __name__=="__main__":main()
