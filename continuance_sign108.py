"""Independent CI fixture signer. No worker is run here; private key is temporary
and never exported. Explicit fixture-only approval for exact reviewed bytes."""
import argparse,io,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import verify as v,build,continuance_approval as approval
def main():
    p=argparse.ArgumentParser()
    for k in ("service","review","out"):p.add_argument("--"+k,type=Path,required=True)
    q=p.parse_args();q.out.mkdir()
    record=v.get(q.review/"approval.json");initial=(q.service/"initial-manifest.json").read_bytes();ib=(q.service/"initial-bundle.zip").read_bytes()
    raw=(q.review/"manifest.json").read_bytes();data=(q.review/"bundle.zip").read_bytes()
    v.require(v.sha(raw)=="7cfd33db013516837ddbd71cb3d31d5b1ba2bd936e04f038974ef3783374099f" and v.sha(data)=="c7544bab468da64d51e319dc25f25ff0d4956fc671a2e3c607350834729c13f3","exact reviewed candidate")
    v.require(v.sha((q.service/"plan.json").read_bytes())==record["plan_sha256"],"worker provenance")
    m=v.parse(initial);cm=v.parse(raw);v.require(m["commit"]==record["parent"] and m["bundle"]["sha256"]==v.sha(ib),"exact parent")
    with tempfile.TemporaryDirectory() as t:
        t=Path(t);key=t/"private";pub=q.out/"public.pem";msg=t/"message";sig=t/"sig"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True)
        target=v.sha(v.canon(["continuance-hosted-test-v1",v.sha(pub.read_bytes()),m["commit"]]))
        now=int(time.time());decision=approval.request(record,"isolated-test",target,now+3600,now)
        result=approval.check(decision,record,raw,data,m["commit"],"isolated-test",target,[],now)
        v.record(q.out/"decision.json",decision);v.record(q.out/"decision-check.json",result);v.record(q.out/"approval.json",record)
        def sign(label,r,b):
            folder=q.out/label;folder.mkdir();msg.write_bytes(r)
            subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(msg),"-out",str(sig)],check=True)
            v.verify(r,sig.read_bytes(),pub)
            (folder/"manifest.json").write_bytes(r);(folder/"signature.bin").write_bytes(sig.read_bytes());(folder/"bundle.zip").write_bytes(b)
        sign("parent",initial,ib);sign("candidate",raw,data)
        # Explicitly injected unhealthy test control. It is not a Naroth repair.
        with zipfile.ZipFile(io.BytesIO(data)) as z:files={n:z.read(n) for n in z.namelist()}
        src=files["runtime.py"].decode();needle="    a.state.mkdir(exist_ok=True)"
        v.require(src.count(needle)==1,"negative fixture")
        files["runtime.py"]=src.replace(needle,"    raise SystemExit(19)").encode()
        bad,bb=build.build(files,403,cm["commit"],cm["tree"],m["not_before"])
        sign("unhealthy-control",bad,bb)
        # Only public key and signed bytes are exported; key lives in temporary directory.
        key.unlink()
    print("CONTINUANCE_SIGNER",v.canon(dict(candidate=record["commit"],target=target,decision=result["decision_sha256"],test_only=True,private_key_exported=False)).decode(),flush=True)
if __name__=="__main__":main()
