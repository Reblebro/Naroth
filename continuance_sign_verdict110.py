"""Sign the independently verified, frozen Synchrony fixture evidence only.
No worker execution, production key, release signature, or approval decision.
"""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
from perpetuity import verify as v

PINS={
 "evidence.json":"79b468f17eb76f8b28bfce44bae5652ef19616f4e9552896233ed35c9d3da9c9",
 "observations.json":"19abf0d8f989e6f61c5d4dc3dd28678dd6da1ab7bf6db95e9e1e7faf5506a02c",
 "manifest.json":"a540469609d5957243a9a2882c408a1b59b3d4ce103e004d5fd7b55d1a292e2a",
 "bundle.zip":"a298ce78996b6cf0845ae7b3924b87282a3ecb5122fa6bb8618cf2883ee8481e",
 "candidate.bundle":"01df0a8ed38d49f0c502453d7e156a6ed57497217f2f1dc6b1f4ee065929ded6",
 "candidate.patch":"2819fe71c807e2eecf1fe889ac4ea41978fc0e6df40d892b2d8b22f674e421e1",
 "plan.json":"ebe7e53750ec8e98f9b718bc8c6338243346f03ae63aa6cc14a8067d67a780aa",
 "dependency-lock.json":"c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f"}
SOURCE="517c8cbae38ca4306ae06b872e703593d9b29d10"
CANDIDATE="a7a4cbb4c75c93c1694fceac74d02a97316f38cc"
TREE="34c182eb1dca74259ac277d031cd83436429859d"
MODEL="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
FIELDS={"parent","parent_tree","candidate","candidate_tree","patch_sha256","plan_sha256","scope","structural_verified","semantic_verified","production_authorized","manifest_sha256","bundle_sha256","model_sha256","dependencies_sha256","sequence","baseline","candidate_result","regressions","crash_frames","negative_controls","limits"}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw={n:(a.artifact/n).read_bytes() for n in PINS}
    v.require(all(v.sha(b)==PINS[n] for n,b in raw.items()),"exact independent evidence bytes")
    e=v.parse(raw["evidence.json"]);m=v.parse(raw["manifest.json"]);obs=v.parse(raw["observations.json"])
    v.require(e["format"]=="naroth-independent-evidence-v1" and e["parent"]==SOURCE and e["candidate"]==m["commit"]==CANDIDATE and e["candidate_tree"]==m["tree"]==TREE and e["sequence"]==m["sequence"]==402,"exact review candidate")
    v.require(e["structural_verified"] is True and e["semantic_verified"] is True and e["production_authorized"] is False and e["package"]["package_verified"] is True,"independent checks")
    v.require(e["model_sha256"]==MODEL and e["scope"]==["waypoints.py"] and m["state_schema"]==1 and m["model"]=="preserve-installed","unchanged state/model policy")
    for k,n in (("patch_sha256","candidate.patch"),("plan_sha256","plan.json"),("manifest_sha256","manifest.json"),("bundle_sha256","bundle.zip"),("dependencies_sha256","dependency-lock.json")):
        v.require(e[k]==PINS[n],"bound artifact "+k)
    for k,which in (("baseline","baseline"),("candidate_result","candidate")):
        values=obs[which]["public_a"]+obs[which]["independent_a"]
        v.require(len(values)==5 and all(type(x) is bool for x in values) and e[k]=={"passed":sum(values),"total":5},"behavior counts")
    v.require(e["baseline"]=={"passed":1,"total":5} and e["candidate_result"]=={"passed":5,"total":5},"behavior acceptance")
    for k,n in (("regressions",193),("crash_frames",13),("negative_controls",5)):
        v.require(e[k]=={"passed":n,"total":n},"complete verified counts")
    # Explicit test policy, not a claim of migration execution or owner approval.
    migration=v.canon(dict(checkpoint_policy="preserve-exact",fixture_only=True,format="naroth-fixture-migration-v1",production_authorized=False,schema_change=False,state_policy="retain-in-place"))
    v.require(v.sha(migration)=="538848bf6608e6255686412342838678451488b21b5751ae7f85f0c21334ddfa","W4 agreed migration policy")
    verdict={k:e[k] for k in FIELDS}
    verdict["format"]="naroth-independent-behavior-v1"
    verdict["migration_sha256"]=v.sha(migration)
    verdict["limits"]=["Independent post-freeze public and independent cases; not adversarially secret.",
                       "Descendant path encoding repair only; invalid UTF-8 root outside scope.",
                       "Fixture only; migration policy binds preservation requirements, not proof of migration or activation.",
                       "No production authorization, release signature, or owner decision."]
    signed=v.canon(verdict)
    a.out.mkdir()
    with tempfile.TemporaryDirectory(prefix="naroth-independent-judge-") as temp:
        t=Path(temp);key=t/"private.pem";pub=t/"judge.pub";message=t/"verdict.json";sig=t/"signature.bin"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,timeout=10)
        key.chmod(0o600)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True,timeout=10)
        message.write_bytes(signed)
        subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(message),"-out",str(sig)],check=True,timeout=10)
        subprocess.run(["openssl","pkeyutl","-verify","-pubin","-inkey",str(pub),"-rawin","-in",str(message),"-sigfile",str(sig)],check=True,timeout=10)
        public=pub.read_bytes();signature=sig.read_bytes()
        v.require(len(signature)==64,"signature length")
        for n,b in (("verdict.json",signed),("verdict.sig",signature),("judge.pub",public),("migration.json",migration),("dependency-lock.json",raw["dependency-lock.json"])):
            (a.out/n).write_bytes(b)
        pin=dict(format="naroth-independent-fixture-judge-pin-v1",judge_sha256=v.sha(public),verdict_sha256=v.sha(signed),signature_sha256=v.sha(signature),
                 migration_sha256=v.sha(migration),dependencies_sha256=PINS["dependency-lock.json"],source_artifact=15560630213,
                 source_archive_sha256="a6cf3feed5ac62b19070fc37fc347940dff0f3cab8bea8a35e3b5ee38140893d",
                 evidence_sha256=PINS["evidence.json"],parent=SOURCE,candidate=CANDIDATE,candidate_tree=TREE,
                 fixture_only=True,production_authorized=False)
        (a.out/"judge-pin.json").write_bytes(v.canon(pin))
        key.unlink()
    print("W3_SIGNED_FIXTURE "+json.dumps(pin,sort_keys=True),flush=True)
if __name__=="__main__":main()
