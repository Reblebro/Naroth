"""Sign the independently verified, frozen Synchrony fixture evidence only.
No worker execution, production key, release signature, or approval decision.
"""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
from perpetuity import verify as v

PINS={
 "evidence.json":"1fa0fc67147d4c69f3670bc873b98ce5118c7da49aaa19cad006fee1dc51b66d",
 "observations.json":"19abf0d8f989e6f61c5d4dc3dd28678dd6da1ab7bf6db95e9e1e7faf5506a02c",
 "manifest.json":"b01428f36931b66564e69f9c87e66f1667b1cb5ca47a5bdcc713cbaa018765cb",
 "bundle.zip":"d60d0a0029c55607699b45fab29912d8ff1d524840245d732ce622937d207cfb",
 "candidate.bundle":"16032ef25253ef4d4c8bae5bc768a7b38f303b988f12965dd2f0adf0f34b0dc4",
 "candidate.patch":"a1ba463957533bcc4feac98e7cc1094009cd1a610c1a0c5a84aafddf3f6a69ea",
 "plan.json":"2b03d25b139b5a0115d6ed54b49609243116869cb043791083133b495782b28f",
 "dependency-lock.json":"c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f"}
SOURCE="66ce8fe3658b68a3eb62f380fe92edb2b012d68f"
CANDIDATE="e0eb6b8674dc4c32ba688034a43d99e783d7ecca"
TREE="8fd33843157a64b9618c8216e6230c89b48c64a9"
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
                 migration_sha256=v.sha(migration),dependencies_sha256=PINS["dependency-lock.json"],source_artifact=15561320522,
                 source_archive_sha256="c3e219fff25f7452cba2081a5b43eb8b1e5a04182d7385630c4f3e8cc0318234",
                 evidence_sha256=PINS["evidence.json"],parent=SOURCE,candidate=CANDIDATE,candidate_tree=TREE,
                 fixture_only=True,production_authorized=False)
        (a.out/"judge-pin.json").write_bytes(v.canon(pin))
        key.unlink()
    print("W3_SIGNED_DUAL_FIXTURE "+json.dumps(pin,sort_keys=True),flush=True)
if __name__=="__main__":main()
