"""Integrate exact producer bytes, independent temporary signer, real native probe.
The diagnostic process is distinct from native inference, and both are labeled.
"""
import argparse,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
import build as producer,verify as v,bootstrap as b,install_review as installer
def main():
    a=argparse.ArgumentParser()
    for k in ("artifact","model","native-source","out"):a.add_argument("--"+k,type=Path,required=True)
    q=a.parse_args();sha="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
    q.out.mkdir()
    original=v.read(q.artifact/"manifest.json",262144);bundle=v.read(q.artifact/"bundle.zip");m=v.parse(original)
    assert v.sha(bundle)==m["bundle"]["sha256"]
    with tempfile.TemporaryDirectory() as t:
        h=Path(t);key=h/"key.pem";pub=h/"public.pem";sig=h/"signature"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(q.artifact/"manifest.json"),"-out",str(sig)],check=True)
        ch=h/"channel";ch.mkdir();v.atomic(ch/"approved.json",original);v.atomic(ch/"approved.sig",sig.read_bytes());v.atomic(ch/(m["bundle"]["sha256"]+".zip"),bundle)
        receipt=installer.install(h,original,sig.read_bytes(),bundle,pub,str(ch),1)
        root=h/".local/share/naroth-perpetuity";state=h/".local/state/naroth-perpetuity"
        s=b.Service(root,state,str(ch),root/"control/owner.pub")
        try:
            s.poll();status=v.get(root/"status.json")
            assert status["phase"]=="healthy" and status["process"]["ready"]
            slot,_=v.installed(root,receipt["initial"],root/"control/owner.pub")
            # Verify actual archived model through exact historical source, NOT
            # an assertion that the diagnostic process itself runs inference.
            probe=h/"probe";probe.mkdir()
            for n in ("native.py","settings.py"):shutil.copyfile(q.native_source/n,probe/n)
            shutil.copyfile(Path(__file__).with_name("native_health.py"),probe/"native_health.py")
            cmd=[sys.executable,"-B",str(probe/"native_health.py"),"--model",str(q.model),"--sha256",sha]
            outputs=[json.loads(subprocess.check_output(cmd,timeout=60,text=True)) for _ in range(2)]
            assert outputs[0]==outputs[1] and outputs[0]["parameters"]==266400 and outputs[0]["step"]==13050
            result=dict(format="perpetuity-exact-artifact-v1",manifest_sha256=v.sha(original),bundle_sha256=v.sha(bundle),source_commit=m["commit"],source_tree=m["tree"],test_signer="ephemeral isolated Ed25519, not owner approval",slot=receipt["initial"],diagnostic_status=status,native_probe=outputs[0],repeatable=True,owner_activated=False,model_changed=False)
            v.record(q.out/"acceptance.json",result);print("EXACT_ACCEPTANCE",v.canon(result).decode(),flush=True)
        finally:s.shutdown()
if __name__=="__main__":main()
