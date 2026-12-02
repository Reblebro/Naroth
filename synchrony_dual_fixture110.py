"""Frozen dual-supervisor fixture authority. External only.
The dual-profile candidate is distinct from the normal-profile review commit.
Only exact independently accepted bytes may be signed. No owner approval,
production authorization, or original fixture continuity is implied.
"""
import argparse
import secrets
import tempfile
import time
from pathlib import Path
from perpetuity import verify as v
from perpetuity import convergence_approval as approval
from perpetuity import synchrony_review as review
from perpetuity import synchrony_signer_bridge as bridge
from synchrony_normal_fixture110 import key,sign,MIGRATION,MIGRATION_SHA,MODEL

PARENT="66ce8fe3658b68a3eb62f380fe92edb2b012d68f"
PTREE="b09cfb258ac0765d8501ce5e52451b04456c14cd"
CANDIDATE="e0eb6b8674dc4c32ba688034a43d99e783d7ecca"
TREE="8fd33843157a64b9618c8216e6230c89b48c64a9"
PINS={
    "initial-manifest.json":"a4ecf291d3b55e9c9df1972363026861a66a96411662b29d16eb2c61da0f1a7c",
    "initial-bundle.zip":"ea56d697ae368c8f1c9aadce444b26dd35e333868c7806fcd839954db4f5bd49",
    "service.json":"3310c23c1ae58c87873a40317fdb04f320d211b4955f09217316dc02e93e788c",
    "plan.json":"2b03d25b139b5a0115d6ed54b49609243116869cb043791083133b495782b28f",
    "manifest.json":"b01428f36931b66564e69f9c87e66f1667b1cb5ca47a5bdcc713cbaa018765cb",
    "bundle.zip":"d60d0a0029c55607699b45fab29912d8ff1d524840245d732ce622937d207cfb",
    "candidate.bundle":"16032ef25253ef4d4c8bae5bc768a7b38f303b988f12965dd2f0adf0f34b0dc4",
    "candidate.patch":"a1ba463957533bcc4feac98e7cc1094009cd1a610c1a0c5a84aafddf3f6a69ea",
    "dependency-lock.json":"c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f",
}
REPLAY_RUN=46789106422
REPLAY_ARTIFACT=15561320522
INITIAL_ARTIFACT=15559349371
FROZEN_ARTIFACT=15559454321
# Populated only after a separately verified W3 signed-artifact handoff.
JUDGE_PINS={"run":46789579978,"artifact":15561680285,"evidence":"1fa0fc67147d4c69f3670bc873b98ce5118c7da49aaa19cad006fee1dc51b66d","observations":"19abf0d8f989e6f61c5d4dc3dd28678dd6da1ab7bf6db95e9e1e7faf5506a02c","judge":"aef295f2694ae5e51718e3fc1b0619f1a877e4c8e84456838093208f57abf0dd","verdict":"3885904e55ba6412b25aaa2b3ad43d7a4ed55b1c2687a49f7c46b77b900c4be0","signature":"98cc6096b7eccbe9f75a2d382458a11a7143e1b627c020047469dc1ba53eca76"}


def read_pinned(folder,n):
    raw=v.read(folder/n)
    v.require(v.sha(raw)==PINS[n],"exact frozen dual artifact "+n)
    return raw


def preflight(initial,candidate,now):
    i={n:read_pinned(initial,n) for n in ("initial-manifest.json","initial-bundle.zip","service.json","plan.json")}
    c={n:read_pinned(candidate,n) for n in ("manifest.json","bundle.zip","candidate.bundle","candidate.patch","plan.json","dependency-lock.json")}
    v.require(i["plan.json"]==c["plan.json"] and v.sha(MIGRATION)==MIGRATION_SHA,"plan/migration identity")
    pm=v.validate_manifest(review.canonical_object(i["initial-manifest.json"]),now)
    cm=v.validate_manifest(review.canonical_object(c["manifest.json"]),now)
    v.require((pm["commit"],pm["tree"],pm["sequence"])==(PARENT,PTREE,401) and
              (cm["commit"],cm["tree"],cm["sequence"])==(CANDIDATE,TREE,402),"exact dual transition")
    v.require(pm["format"]==cm["format"]==v.FORMAT and pm["bundle"]["asset_id"]==cm["bundle"]["asset_id"]==0 and
              pm["state_schema"]==cm["state_schema"]==1 and pm["model"]==cm["model"]=="preserve-installed","fixture compatibility")
    review.verify_bundle(pm,i["initial-bundle.zip"]);review.verify_bundle(cm,c["bundle.zip"])
    v.require(set(pm["files"])==set(cm["files"]) and
              {n for n in pm["files"] if pm["files"][n]!=cm["files"][n]}=={"waypoints.py"} and
              "continuance/public-discovery110.json" in cm["files"],"exact dual payload scope")
    v.require(pm["files"]["dependency-lock.json"]["sha256"]==cm["files"]["dependency-lock.json"]["sha256"]==PINS["dependency-lock.json"],"unchanged dependency lock")
    evidence=v.read(candidate/"evidence.json",262144);obs=v.read(candidate/"observations.json",262144)
    e=review.canonical_object(evidence);o=review.canonical_object(obs)
    expected=dict(format="naroth-independent-evidence-v1",parent=PARENT,parent_tree=PTREE,
        candidate=CANDIDATE,candidate_tree=TREE,patch_sha256=PINS["candidate.patch"],plan_sha256=PINS["plan.json"],
        scope=["waypoints.py"],structural_verified=True,semantic_verified=True,production_authorized=False,
        manifest_sha256=PINS["manifest.json"],bundle_sha256=PINS["bundle.zip"],git_bundle_sha256=PINS["candidate.bundle"],
        model_sha256=MODEL,dependencies_sha256=PINS["dependency-lock.json"],sequence=402,
        source_artifact=FROZEN_ARTIFACT,supervisor_artifact=INITIAL_ARTIFACT,baseline={"passed":1,"total":5},
        candidate_result={"passed":5,"total":5},public=[0,1,1],independent=[1,4,4],
        regressions={"passed":193,"total":193},crash_frames={"passed":13,"total":13},negative_controls={"passed":5,"total":5})
    v.require(all(type(e.get(k)) is type(x) and e[k]==x for k,x in expected.items()),"independent dual replay")
    pkg=dict(format="naroth-independent-package-v1",parent=PARENT,commit=CANDIDATE,tree=TREE,sequence=402,
        scope=["waypoints.py"],patch_sha256=PINS["candidate.patch"],plan_sha256=PINS["plan.json"],
        manifest_sha256=PINS["manifest.json"],bundle_sha256=PINS["bundle.zip"],bundle_size=len(c["bundle.zip"]),
        package_verified=True,semantic_verified=False,fixture_only=True,production_authorized=False)
    v.require(e.get("package")==pkg,"independent dual package")
    for name,field in (("baseline","baseline"),("candidate","candidate_result")):
        arr=o[name]["public_a"]+o[name]["independent_a"]
        v.require(len(arr)==5 and all(type(x) is bool for x in arr) and e[field]=={"passed":sum(arr),"total":5},"dual observation counts")
    return i,c,e,evidence,obs


def sign_isolated(initial,candidate,judge,out,now):
    v.require(type(JUDGE_PINS) is dict,"no trusted dual judge handoff pinned")
    i,c,e,eraw,obs=preflight(initial,candidate,now)
    p=JUDGE_PINS
    v.require(v.sha(eraw)==p["evidence"] and v.sha(obs)==p["observations"],"signed replay input pins")
    public=v.read(judge/"judge.pub",8192);verdict=v.read(judge/"verdict.json",262144);vsig=v.read(judge/"verdict.sig",64)
    migration=v.read(judge/"migration.json",8192)
    v.require(v.sha(public)==p["judge"] and v.sha(verdict)==p["verdict"] and v.sha(vsig)==p["signature"] and
        migration==MIGRATION and v.read(judge/"dependency-lock.json",8192)==c["dependency-lock.json"],"exact independent dual signature pins")
    q=review.canonical_object(verdict)
    fields=("parent","parent_tree","candidate","candidate_tree","patch_sha256","plan_sha256","scope",
        "structural_verified","semantic_verified","production_authorized","manifest_sha256","bundle_sha256",
        "model_sha256","dependencies_sha256","sequence","baseline","candidate_result","regressions","crash_frames","negative_controls")
    v.require(all(q.get(k)==e[k] and type(q[k]) is type(e[k]) for k in fields) and
        q.get("migration_sha256")==MIGRATION_SHA,"signed dual verdict differs from replay")
    review.judge_signature(verdict,vsig,public,p["judge"])
    v.require(not out.exists(),"refuse output overwrite")
    with tempfile.TemporaryDirectory(prefix="naroth-dual-fixture-authority-") as t:
        t=Path(t);release=key(t/"release-private.pem");owner=key(t/"decision-private.pem")
        instance=secrets.token_hex(32)
        anchor=dict(format="naroth-fixture-anchor-v1",instance=instance,release_key_sha256=v.sha(release),
            parent_manifest_sha256=PINS["initial-manifest.json"],parent_bundle_sha256=PINS["initial-bundle.zip"],
            sequence=401,fixture_only=True,production_authorized=False)
        policy=dict(format=review.POLICY_FORMAT,parent=PARENT,parent_tree=PTREE,active_sequence=401,
            target=bridge.fixture_target(release,instance),authority=v.sha(owner),judge=p["judge"],model_sha256=MODEL,
            dependencies_sha256=PINS["dependency-lock.json"],migration_sha256=MIGRATION_SHA,revoked_judges=[],channel="isolated-test")
        record=review.checked_review(policy,c["manifest.json"],c["bundle.zip"],c["dependency-lock.json"],migration,verdict,vsig,public,now)
        # The explicit isolated fixture command is the bounded test policy,
        # never a claim of owner approval or permission for production.
        decision=v.canon(approval.decision(record,"approved",now,now+3600))
        dsig=sign(decision,t/"decision-private.pem",t);psig=sign(i["initial-manifest.json"],t/"release-private.pem",t)
        sig,receipt=bridge.sign_transition(policy=policy,anchor=anchor,parent_manifest=i["initial-manifest.json"],
            parent_signature=psig,parent_bundle=i["initial-bundle.zip"],candidate_manifest=c["manifest.json"],
            candidate_bundle=c["bundle.zip"],dependencies=c["dependency-lock.json"],migration=migration,verdict=verdict,
            verdict_signature=vsig,judge_public_key=public,decision=decision,decision_signature=dsig,decision_public_key=owner,
            release_public_key=release,release_private_key=t/"release-private.pem",revoked_decisions=set(),revoked_authorities=set(),now=now)
        files={"parent-manifest.json":i["initial-manifest.json"],"parent-bundle.zip":i["initial-bundle.zip"],"parent.sig":psig,
            "manifest.json":c["manifest.json"],"bundle.zip":c["bundle.zip"],"signature.bin":sig,"dependency-lock.json":c["dependency-lock.json"],
            "migration.json":migration,"judge.pub":public,"verdict.json":verdict,"verdict.sig":vsig,"decision.pub":owner,
            "decision.json":decision,"decision.sig":dsig,"release.pub":release,"anchor.json":v.canon(anchor),"policy.json":v.canon(policy),
            "review.json":v.canon(record),"signing-receipt.json":v.canon(receipt)}
    out.mkdir(mode=0o700)
    for n,data in files.items():v.atomic(out/n,data)
    delivery=dict(format="naroth-dual-fixture-delivery-v1",source_replay_run=REPLAY_RUN,source_replay_artifact=REPLAY_ARTIFACT,
        source_supervisor_artifact=INITIAL_ARTIFACT,source_judge_run=p["run"],source_judge_artifact=p["artifact"],
        parent=PARENT,candidate=CANDIDATE,files={n:v.sha(x) for n,x in files.items()},fixture_only=True,production_authorized=False,
        owner_approved=False,reconstructed_parent=True,original_runtime_continuity=False,activated=False,private_keys_exported=False,fixture_decision_only=True)
    v.record(out/"delivery.json",delivery);print("W4_DUAL_SIGNED",v.canon(delivery).decode(),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("preflight","sign-isolated-fixture"))
    for n in ("initial","candidate"):p.add_argument("--"+n,type=Path,required=True)
    for n in ("judge","out"):p.add_argument("--"+n,type=Path)
    q=p.parse_args();now=int(time.time())
    if q.mode=="preflight":
        _,_,_,raw,obs=preflight(q.initial,q.candidate,now)
        print("W4_DUAL_PREFLIGHT",v.canon(dict(parent=PARENT,candidate=CANDIDATE,evidence_sha256=v.sha(raw),
            observations_sha256=v.sha(obs),migration_sha256=MIGRATION_SHA,package_sha256=PINS["bundle.zip"],
            signed=False,production_authorized=False)).decode(),flush=True)
    else:
        v.require(q.judge is not None and q.out is not None,"explicit isolated fixture paths")
        sign_isolated(q.initial,q.candidate,q.judge,q.out,now)
if __name__=="__main__":main()
