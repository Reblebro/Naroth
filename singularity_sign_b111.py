"""Sign the independently verified, frozen Synchrony fixture evidence only.
No worker execution, production key, release signature, or approval decision.
"""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
from perpetuity import verify as v

PINS={
 "evidence.json":"a1f37d7ade6ca058ca6cda97d36d4438432f498187e3026ec0bb0b5741c2e010",
 "observations.json":"a0e4d0aa9debda1104c26ae0fd89907fbea04d409325a1c73e1f9ca6682eb934",
 "manifest.json":"1747c5baaae3ce6728431adddfe51e5fa28731b7aec31308b0f436cf4b2e6294",
 "bundle.zip":"56101ef94c38f6ad044ef943f17af593b8dfbab71a5a52891661291daec01b09",
 "candidate.bundle":"528c215f613fa1819ed821e6473481c273f2f01cbdb86e35a90a8a17ddb77e91",
 "candidate.patch":"329d299701d1175922d3b7785082360ac286a678d8321d3b8a5d55ee32e2e6c4",
 "plan.json":"a8b63cb481b41792767d144c57244a06277e44c11104492d490fb28177027ccc",
 "dependency-lock.json":"c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f"}
SOURCE="e0eb6b8674dc4c32ba688034a43d99e783d7ecca"
CANDIDATE="f89347b6bcbc1928b93e07c245a71bc25c6ddd91"
TREE="bc48f3e7bc32e48e84a993b817557f754a824e72"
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
    v.require(e["format"]=="naroth-independent-evidence-v1" and e["parent"]==SOURCE and e["candidate"]==m["commit"]==CANDIDATE and e["candidate_tree"]==m["tree"]==TREE and e["sequence"]==m["sequence"]==403,"exact review candidate")
    v.require(e["structural_verified"] is True and e["semantic_verified"] is True and e["production_authorized"] is False and e["package"]["package_verified"] is True,"independent checks")
    v.require(e["model_sha256"]==MODEL and e["scope"]==["waypoints.py"] and m["state_schema"]==1 and m["model"]=="preserve-installed","unchanged state/model policy")
    for k,n in (("patch_sha256","candidate.patch"),("plan_sha256","plan.json"),("manifest_sha256","manifest.json"),("bundle_sha256","bundle.zip"),("dependencies_sha256","dependency-lock.json")):
        v.require(e[k]==PINS[n],"bound artifact "+k)
    for k,which in (("baseline","baseline"),("candidate_result","candidate")):
        values=obs[which]["public_b"]+obs[which]["independent_b"]
        v.require(len(values)==15 and all(type(x) is bool for x in values) and e[k]=={"passed":sum(values),"total":15},"behavior counts")
    v.require(e["baseline"]=={"passed":7,"total":15} and e["candidate_result"]=={"passed":15,"total":15},"behavior acceptance")
    v.require(all(obs["baseline"]["public_a"]+obs["baseline"]["independent_a"]+obs["candidate"]["public_a"]+obs["candidate"]["independent_a"]),"A preserved")
    v.require(e["activation_sha256"]=="bdd11c26d420c04be4ebddebb0bfb450cc0fc685346997b707bb6c04b46c2e71" and e["envelope_sha256"]=="51ed598260051c9e3af68c459e20ddd12808c27b452ad997c42d91c497afd967","exact activation and envelope evidence")
    for k,n in (("regressions",193),("crash_frames",13),("negative_controls",5)):
        v.require(e[k]=={"passed":n,"total":n},"complete verified counts")
    # Explicit test policy, not a claim of migration execution or owner approval.
    migration=v.canon(dict(checkpoint_policy="preserve-exact",fixture_only=True,format="naroth-fixture-migration-v1",production_authorized=False,schema_change=False,state_policy="retain-in-place"))
    v.require(v.sha(migration)=="538848bf6608e6255686412342838678451488b21b5751ae7f85f0c21334ddfa","W4 agreed migration policy")
    verdict={k:e[k] for k in FIELDS}
    verdict["format"]="naroth-independent-behavior-v1"
    verdict["migration_sha256"]=v.sha(migration)
    verdict["limits"]=["Independent post-freeze public and independent cases; not adversarially secret.",
                       "Lexical B repair only; first repaired filesystem family preserved.",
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
                 migration_sha256=v.sha(migration),dependencies_sha256=PINS["dependency-lock.json"],source_artifact=15562368095,
                 source_archive_sha256="c5617917c964f17b6c2b80c2dead4dbefe3363266be2bd1eb4206bac38d5d537",
                 evidence_sha256=PINS["evidence.json"],parent=SOURCE,candidate=CANDIDATE,candidate_tree=TREE,
                 fixture_only=True,production_authorized=False)
        (a.out/"judge-pin.json").write_bytes(v.canon(pin))
        key.unlink()
    print("W3_SIGNED_ACTUAL_B_FIXTURE "+json.dumps(pin,sort_keys=True),flush=True)
if __name__=="__main__":main()
