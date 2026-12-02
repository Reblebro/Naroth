"""External fixture authority for the exact W3 normal replay, not a runtime.
No candidate code is executed. No production/owner authority is created.
The original supervisor's private key was erased, so this reconstructs a
disposable parent under a fresh fixture release key. Not original continuity.
"""
import argparse
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

from perpetuity import verify as v
from perpetuity import convergence_approval as approval
from perpetuity import synchrony_review as review
from perpetuity import synchrony_signer_bridge as bridge

PARENT = "517c8cbae38ca4306ae06b872e703593d9b29d10"
PARENT_TREE = "6d44041882bb52f18c311c25f803b2d979517b9f"
CANDIDATE = "a7a4cbb4c75c93c1694fceac74d02a97316f38cc"
TREE = "34c182eb1dca74259ac277d031cd83436429859d"
MODEL = "814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
MIGRATION = b'{"checkpoint_policy":"preserve-exact","fixture_only":true,"format":"naroth-fixture-migration-v1","production_authorized":false,"schema_change":false,"state_policy":"retain-in-place"}\n'
MIGRATION_SHA = "538848bf6608e6255686412342838678451488b21b5751ae7f85f0c21334ddfa"
PINS = {
    "initial-manifest.json": "8e714deafa2839cbc1af416b03146af36d91b75cb21bc4f4bf90ea13d3ea2d69",
    "initial-bundle.zip": "0dcd2a45370aaf7f0fb9b2e9b314d4a369c6243954ee3785f82ea0bf585a21a2",
    "plan.json": "ebe7e53750ec8e98f9b718bc8c6338243346f03ae63aa6cc14a8067d67a780aa",
    "service.json": "58ef5359afb16b4734c1b7ee0829367433f6db3a4c7fb1681b06209308db165a",
    "manifest.json": "a540469609d5957243a9a2882c408a1b59b3d4ce103e004d5fd7b55d1a292e2a",
    "bundle.zip": "a298ce78996b6cf0845ae7b3924b87282a3ecb5122fa6bb8618cf2883ee8481e",
    "candidate.patch": "2819fe71c807e2eecf1fe889ac4ea41978fc0e6df40d892b2d8b22f674e421e1",
    "candidate.bundle": "01df0a8ed38d49f0c502453d7e156a6ed57497217f2f1dc6b1f4ee065929ded6",
    "dependency-lock.json": "c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f",
    "evidence.json": "79b468f17eb76f8b28bfce44bae5652ef19616f4e9552896233ed35c9d3da9c9",
    "observations.json": "19abf0d8f989e6f61c5d4dc3dd28678dd6da1ab7bf6db95e9e1e7faf5506a02c",
}


def pinned(directory, name):
    data = v.read(directory/name)
    v.require(v.sha(data) == PINS[name], "frozen artifact mismatch: "+name)
    return data


def preflight(initial, candidate, now):
    """Verify pinned artifacts and unchanged package inventory without signing."""
    v.require(v.sha(MIGRATION) == MIGRATION_SHA, "migration policy identity")
    initial_data = {n:pinned(initial,n) for n in
                    ("initial-manifest.json","initial-bundle.zip","plan.json","service.json")}
    data = {n:pinned(candidate,n) for n in
            ("manifest.json","bundle.zip","plan.json","candidate.patch","candidate.bundle","dependency-lock.json")}
    v.require(initial_data["plan.json"] == data["plan.json"], "plan identity")
    pm = v.validate_manifest(review.canonical_object(initial_data["initial-manifest.json"]),now)
    cm = v.validate_manifest(review.canonical_object(data["manifest.json"]),now)
    v.require((pm["commit"],pm["tree"],pm["sequence"]) == (PARENT,PARENT_TREE,401) and
              (cm["commit"],cm["tree"],cm["sequence"]) == (CANDIDATE,TREE,402),
              "exact normal transition")
    v.require(pm["format"] == cm["format"] == v.FORMAT and
              pm["bundle"]["asset_id"] == cm["bundle"]["asset_id"] == 0 and
              pm["model"] == cm["model"] == "preserve-installed" and
              pm["state_schema"] == cm["state_schema"] == 1, "fixture compatibility")
    review.verify_bundle(pm,initial_data["initial-bundle.zip"])
    review.verify_bundle(cm,data["bundle.zip"])
    v.require(set(pm["files"]) == set(cm["files"]) and
              {n for n in pm["files"] if pm["files"][n] != cm["files"][n]} == {"waypoints.py"},
              "only reviewed runtime file may change")
    v.require(pm["files"]["dependency-lock.json"]["sha256"] ==
              cm["files"]["dependency-lock.json"]["sha256"] == PINS["dependency-lock.json"],
              "retained dependency lock")
    e = review.canonical_object(pinned(candidate,"evidence.json"))
    pinned(candidate,"observations.json")
    expected = dict(format="naroth-independent-evidence-v1",parent=PARENT,parent_tree=PARENT_TREE,
        candidate=CANDIDATE,candidate_tree=TREE,patch_sha256=PINS["candidate.patch"],
        plan_sha256=PINS["plan.json"],scope=["waypoints.py"],structural_verified=True,
        semantic_verified=True,production_authorized=False,manifest_sha256=PINS["manifest.json"],
        bundle_sha256=PINS["bundle.zip"],git_bundle_sha256=PINS["candidate.bundle"],
        model_sha256=MODEL,dependencies_sha256=PINS["dependency-lock.json"],sequence=402,
        source_artifact=15551420765,baseline={"passed":1,"total":5},
        candidate_result={"passed":5,"total":5},public=[0,1,1],independent=[1,4,4],
        regressions={"passed":193,"total":193},crash_frames={"passed":13,"total":13},
        negative_controls={"passed":5,"total":5})
    v.require(all(type(e.get(k)) is type(x) and e[k] == x for k,x in expected.items()),
              "independent replay identity")
    pkg = e.get("package",{})
    expected_pkg = dict(format="naroth-independent-package-v1",parent=PARENT,commit=CANDIDATE,
        tree=TREE,sequence=402,scope=["waypoints.py"],patch_sha256=PINS["candidate.patch"],
        plan_sha256=PINS["plan.json"],manifest_sha256=PINS["manifest.json"],
        bundle_sha256=PINS["bundle.zip"],bundle_size=len(data["bundle.zip"]),
        package_verified=True,semantic_verified=False,fixture_only=True,production_authorized=False)
    v.require(pkg == expected_pkg, "independent package receipt")
    return initial_data, data, e


def key(path):
    subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(path)],
                   check=True,timeout=5,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(path),"-pubout"],timeout=5)


def sign(raw, private, temp):
    msg=temp/"signing-message"
    msg.write_bytes(raw)
    return subprocess.check_output(["/usr/bin/openssl","pkeyutl","-sign","-rawin",
                    "-inkey",str(private),"-in",str(msg)],timeout=5)


def approve(initial,candidate,judge,out,judge_key_sha,verdict_sha,now):
    """The explicit CLI mode authorizes ONLY this isolated test fixture.
    Judge key and verdict digests must come from the trusted W3 run handoff,
    not an untrusted artifact. The synthetic decision is not actual owner approval.
    """
    i,c,e=preflight(initial,candidate,now)
    public=v.read(judge/"judge.pub",8192)
    verdict=v.read(judge/"verdict.json",256*1024)
    vsig=v.read(judge/"verdict.sig",64)
    migration=v.read(judge/"migration.json",8192)
    v.require(v.sha(public)==judge_key_sha=="b5252dd91df20ca995b38e5980947e2e34dd344672d6927e990d149b52ec8fc0" and
              v.sha(verdict)==verdict_sha=="bc6bfdf6bd11b0cfea038449704f1e7933a54d06588da1d7005ea1a0e92713bb" and
              v.sha(vsig)=="80de73a8106ae5c7a06d4dd992c702ea13a7d47ac7e9642c88597e12df52f3ce" and
              migration==MIGRATION and v.read(judge/"dependency-lock.json",8192)==c["dependency-lock.json"],
              "trusted judge and migration pins")
    q=review.canonical_object(verdict)
    fields=("parent","parent_tree","candidate","candidate_tree","patch_sha256","plan_sha256",
            "scope","structural_verified","semantic_verified","production_authorized",
            "manifest_sha256","bundle_sha256","model_sha256","dependencies_sha256","sequence",
            "baseline","candidate_result","regressions","crash_frames","negative_controls")
    v.require(all(q.get(k)==e[k] and type(q[k]) is type(e[k]) for k in fields),
              "signed verdict disagrees with independent replay")
    v.require(q.get("migration_sha256")==MIGRATION_SHA,"signed migration policy")
    review.judge_signature(verdict,vsig,public,judge_key_sha)
    v.require(not out.exists(),"refuse overwriting fixture output")
    with tempfile.TemporaryDirectory(prefix="naroth-normal-authority-") as t:
        t=Path(t)
        release=key(t/"release-private.pem")
        owner=key(t/"decision-private.pem")
        instance=secrets.token_hex(32)
        anchor=dict(format="naroth-fixture-anchor-v1",instance=instance,
            release_key_sha256=v.sha(release),parent_manifest_sha256=PINS["initial-manifest.json"],
            parent_bundle_sha256=PINS["initial-bundle.zip"],sequence=401,
            fixture_only=True,production_authorized=False)
        policy=dict(format=review.POLICY_FORMAT,parent=PARENT,parent_tree=PARENT_TREE,
            active_sequence=401,target=bridge.fixture_target(release,instance),
            authority=v.sha(owner),judge=judge_key_sha,model_sha256=MODEL,
            dependencies_sha256=PINS["dependency-lock.json"],migration_sha256=MIGRATION_SHA,
            revoked_judges=[],channel="isolated-test")
        record=review.checked_review(policy,c["manifest.json"],c["bundle.zip"],
                    c["dependency-lock.json"],migration,verdict,vsig,public,now)
        raw_decision=v.canon(approval.decision(record,"approved",now,now+3600))
        dsig=sign(raw_decision,t/"decision-private.pem",t)
        psig=sign(i["initial-manifest.json"],t/"release-private.pem",t)
        sig,receipt=bridge.sign_transition(policy=policy,anchor=anchor,
            parent_manifest=i["initial-manifest.json"],parent_signature=psig,
            parent_bundle=i["initial-bundle.zip"],candidate_manifest=c["manifest.json"],
            candidate_bundle=c["bundle.zip"],dependencies=c["dependency-lock.json"],
            migration=migration,verdict=verdict,verdict_signature=vsig,judge_public_key=public,
            decision=raw_decision,decision_signature=dsig,decision_public_key=owner,
            release_public_key=release,release_private_key=t/"release-private.pem",
            revoked_decisions=set(),revoked_authorities=set(),now=now)
        # Do not export private keys, transient message files or any owner state.
        files={"parent-manifest.json":i["initial-manifest.json"],
               "parent-bundle.zip":i["initial-bundle.zip"],"parent.sig":psig,
               "manifest.json":c["manifest.json"],"bundle.zip":c["bundle.zip"],"signature.bin":sig,
               "dependency-lock.json":c["dependency-lock.json"],"migration.json":migration,
               "judge.pub":public,"verdict.json":verdict,"verdict.sig":vsig,
               "decision.pub":owner,"decision.json":raw_decision,"decision.sig":dsig,
               "release.pub":release,"anchor.json":v.canon(anchor),"policy.json":v.canon(policy),
               "review.json":v.canon(record),"signing-receipt.json":v.canon(receipt)}
    out.mkdir(mode=0o700)
    for name,data in files.items():v.atomic(out/name,data)
    result=dict(format="naroth-normal-fixture-delivery-v1",source_replay_run=46788155860,
        source_replay_artifact=15560630213,source_supervisor_artifact=15551420765,
        source_judge_run=46788567884,source_judge_artifact=15559569118,
        parent=PARENT,candidate=CANDIDATE,files={n:v.sha(x) for n,x in files.items()},
        fixture_only=True,production_authorized=False,owner_approved=False,
        reconstructed_parent=True,original_runtime_continuity=False,activated=False,
        private_keys_exported=False,fixture_decision_only=True)
    v.record(out/"delivery.json",result)
    print("W4_NORMAL_SIGNED",v.canon(result).decode(),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("preflight","sign-isolated-fixture"))
    for n in ("initial","candidate"):parser.add_argument("--"+n,type=Path,required=True)
    for n in ("judge","out"):parser.add_argument("--"+n,type=Path)
    parser.add_argument("--judge-key-sha256")
    parser.add_argument("--verdict-sha256")
    a=parser.parse_args();now=int(time.time())
    if a.mode=="preflight":
        preflight(a.initial,a.candidate,now)
        print("W4_NORMAL_PREFLIGHT",v.canon(dict(parent=PARENT,candidate=CANDIDATE,
            migration_sha256=MIGRATION_SHA,package_sha256=PINS["bundle.zip"],
            signed=False,production_authorized=False)).decode(),flush=True)
    else:
        v.require(a.judge is not None and a.out is not None and
                  approval.hexid(a.judge_key_sha256) and approval.hexid(a.verdict_sha256),
                  "explicit isolated fixture and trusted judge pins required")
        approve(a.initial,a.candidate,a.judge,a.out,a.judge_key_sha256,a.verdict_sha256,now)


if __name__=="__main__":main()
