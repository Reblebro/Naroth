"""Actual native checkpoint + versioned release process witness, controlled transport."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
import bootstrap as b,build as producer,verify as v,install_review as installer,client
HERE=Path(__file__).resolve().parent
SHA="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
EXPECTED="94dfb23a04cd9e7ee85b48b991d83ed3f5df891ab2423141631a23c0f6aa1fcf"
def main():
    a=argparse.ArgumentParser()
    for k in ("model","source","artifact","out"):a.add_argument("--"+k,type=Path,required=True)
    q=a.parse_args();q.out.mkdir()
    raw=v.read(q.artifact/"manifest.json",262144);bundle=v.read(q.artifact/"bundle.zip");m=v.parse(raw)
    v.require(v.sha(bundle)==m["bundle"]["sha256"] and m["sequence"]==103,"producer artifact")
    v.require(v.sha(v.read(q.model))==SHA,"model digest")
    with tempfile.TemporaryDirectory(prefix="perpetuity-native-") as tmp:
        home=Path(tmp)/"owner test café";home.mkdir();ch=home/"channel";ch.mkdir()
        key=home/"key";pub=home/"pub";sig=home/"sig"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True,stderr=subprocess.DEVNULL)
        def sign(raw):
            p=home/"message";p.write_bytes(raw)
            subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(p),"-out",str(sig)],check=True)
            return sig.read_bytes()
        def publish(raw,sig,blob):
            v.atomic(ch/(v.parse(raw)["bundle"]["sha256"]+".zip"),blob);v.atomic(ch/"approved.sig",sig);v.atomic(ch/"approved.json",raw)
        model=home/"owner-model.pt";shutil.copyfile(q.model,model)
        contract=dict(format="perpetuity-native-contract-v1",checkpoint=str(model),sha256=SHA,probe_output_sha256=EXPECTED,architecture="byte",torch="2.6.0+cpu")
        initial_sig=sign(raw);publish(raw,initial_sig,bundle)
        receipt=installer.install(home,raw,initial_sig,bundle,pub,str(ch),1,model_contract=contract)
        root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity";control=root/"control"
        (state/"conversations.json").write_text('{"preserve":"owner"}')
        cmd=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(control/"owner.pub"),"--channel",str(ch),"--interval","1"]
        log=home/"supervisor.log"
        def derived(seq,bad=False):
            files={n:v.read(q.source/"perpetuity"/n) for n in ("runtime.py","engine.py")}
            if not bad:
                for n in ("native.py","settings.py"):files[n]=v.read(q.source/n)
            # Distinct, source-addressed fixture snapshots, not production releases.
            files["runtime.py"]+=f"\n# isolated version {seq}\n".encode();files["engine.py"]+=f"\n# isolated engine {seq}\n".encode()
            repo=home/("fixture-"+str(seq));repo.mkdir()
            for n,data in files.items():(repo/n).write_bytes(data)
            def git(*args):return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,text=True).strip()
            git("init");git("add",".");git("-c","user.name=Perpetuity Test","-c","user.email=test@invalid","commit","-m","isolated release")
            r,blob=producer.build(files,seq,git("rev-parse","HEAD"),git("rev-parse","HEAD^{tree}"),int(time.time()))
            return r,sign(r),blob
        with log.open("wb") as stderr:
            proc=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=stderr)
            def wait(fn):
                end=time.monotonic()+90;last=None
                while time.monotonic()<end:
                    if proc.poll() is not None:raise RuntimeError("supervisor exit "+str(proc.returncode)+" "+log.read_text()[-4000:])
                    last=v.get(root/"status.json")
                    if last and fn(last):return last
                    time.sleep(.08)
                raise RuntimeError("status timeout "+str(last)+" "+log.read_text()[-4000:])
            def healthy(seq):
                s=wait(lambda r:r["phase"]=="healthy" and r["active"].startswith(f"slot-{seq}-") and r["process"] and r["process"]["ready"])
                v.require(s["process"]["backend"]=="native-neural" and s["process"]["model_sha256"]==SHA and s["process"]["probe_output_sha256"]==EXPECTED,"native health")
                return s
            try:
                A=healthy(103);publish(*derived(104));B=healthy(104)
                publish(*derived(105));C=healthy(105)
                v.require(len({x["process"]["pid"] for x in (A,B,C)})==3 and B["previous"]==A["active"] and C["previous"]==B["active"] and C["delivery_engine"]["slot"]==B["active"],"chain")
                result=client.complete(root,state,"A short test:",8)
                v.require(v.sha(result["answer"].encode())==EXPECTED,"actual client inference")
                publish(*derived(106,bad=True))
                denied=wait(lambda r:r["phase"]=="quarantined")
                v.require(denied["active"]==C["active"] and denied["process"]["model_sha256"]==SHA,"incompatible update rejected")
                supervisor_pid=proc.pid
            finally:
                proc.terminate()
                try:proc.wait(timeout=20)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        (ch/"approved.json").unlink()
        offline=client.complete(root,state,"A short test:",8)
        v.require(offline==result and v.sha(v.read(model))==SHA and (state/"conversations.json").read_text()=='{"preserve":"owner"}',"offline and state preservation")
        report=dict(format="perpetuity-native-chain-v1",source_commit=m["commit"],manifest_sha256=v.sha(raw),bundle_sha256=v.sha(bundle),signer="ephemeral test key",transport="controlled file channel",supervisor_pid=supervisor_pid,A=A,B=B,C=C,denied=denied,offline_native=True,owner_state_preserved=True,checkpoint_sha256=SHA,checkpoint_changed=False,owner_activated=False)
        v.record(q.out/"native-chain.json",report);print("NATIVE_CHAIN",v.canon(report).decode(),flush=True)
if __name__=="__main__":main()
