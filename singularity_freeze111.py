"""Freeze an actual post-activation proposal from an exact signed A slot.

External review packaging only; no construction of replacement text, no signing,
no behavior verdict, no owner or production activation. The source and authority
of the activation receipt must be independently pinned by the caller.
"""
import argparse, subprocess, sys, tempfile
from pathlib import Path
import continuance_service108 as service
import self_develop96 as d
from perpetuity import verify as v
from continuance_judge109 import blob, verify_candidate
from continuance_package110 import verify_package

def freeze(repo, activation, parent_manifest, parent_bundle, out, expected_parent, expected_plan, scope):
    raw=v.read(parent_manifest,262144)
    initial=v.read(parent_bundle)
    m=v.parse(raw)
    v.require(v.canon(m)==raw and m["sequence"]==402 and m["format"]==v.FORMAT,"exact A manifest")
    base=d.oid(repo);tree=d.git(repo,"rev-parse","HEAD^{tree}")
    v.require(d.clean(repo) and base==expected_parent==m["commit"] and tree==m["tree"],"exact activated A source")
    v.require(service.payload(repo,402,m["not_before"],"synchrony-dual")== (raw,initial),"activated A package reproducibility")
    pr=v.read(activation/"next-plan.json",2*1024*1024);p=v.parse(pr)
    a=v.get(activation/"activation.json")
    next_status=a["next"];healthy=a["activated"];first=a["first"]
    slot=v.slotname(m,raw)
    v.require(a["format"]=="naroth-synchrony-activation-v1" and a["candidate"]==base and a["retained_state"] is True and a["fixture_only"] is True and a["owner_activated"] is False and a["production_authorized"] is False,"actual activation receipt")
    v.require(healthy["active"]==slot and healthy["phase"]=="healthy" and healthy["process"]["ready"] is True and healthy["process"]["model_sha256"]==service.SHA,"healthy activated parent")
    v.require(next_status["phase"]=="candidate_ready" and next_status["source"]==base and next_status["slot"]==slot and next_status["worker_pid"]==p["pid"] and next_status["task"]==a["next_task"]==p["task"] and p["task"]!=first["task"],"distinct installed task")
    v.require(v.sha(pr)==expected_plan==a["next_plan_sha256"]==next_status["candidate"] and v.canon(p)==pr,"exact post-activation plan bytes")
    v.require(p["format"]=="continuance-plan-v1" and p["phase"]=="awaiting_review" and p["production_authorized"] is False and p["source"]==base and p["tree"]==tree and p["slot"]==slot and p["manifest_sha256"]==v.sha(raw) and p["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"] and p["prior_tasks"],"installed-source ancestry and corrected-family abstention")
    selected=p["events"]["tested"]["selected"]
    v.require(type(selected) is dict and set(selected["scope"])==set(selected["changes"])==set(selected["preimages"])==set(selected["postimages"])==scope,"externally frozen write set")
    v.require(scope=={"waypoints.py"},"lexical B profile only; further profiles need trusted scope")
    out.mkdir()
    with tempfile.TemporaryDirectory(prefix="naroth-successor-freeze-") as tmp:
        work=Path(tmp)/"candidate";d.make_clone(repo,work)
        v.require(d.oid(work)==base,"clone identity")
        for name in sorted(scope):
            old=blob(repo,base,name);new=selected["changes"][name].encode()
            v.require(v.sha(old)==selected["preimages"][name] and v.sha(new)==selected["postimages"][name] and old!=new and len(new)<=v.MAX_FILE,"worker-origin pre/postimage")
            (work/name).write_bytes(new)
        v.require(d.git(work,"diff","--name-only").splitlines()==sorted(scope) and not d.git(work,"diff","--summary"),"exact write set")
        patch=d.code.git(work,"diff","--binary","--",*sorted(scope))
        d.git(work,"add","--",*sorted(scope))
        env=d.code.git_env();stamp="@"+str(m["not_before"])+" +0000"
        env.update(GIT_AUTHOR_DATE=stamp,GIT_COMMITTER_DATE=stamp)
        subprocess.run(["git","-C",str(work),"-c","user.name=Naroth external review fixture","-c","user.email=review@invalid","-c","core.hooksPath=/dev/null","commit","--no-gpg-sign","-m","Freeze exact post-activation worker proposal "+expected_plan],env=env,check=True,stdout=subprocess.DEVNULL,timeout=30)
        cand=d.oid(work);ct=d.git(work,"rev-parse","HEAD^{tree}")
        frozen=dict(parent=base,parent_tree=tree,candidate=cand,candidate_tree=ct,scope=selected["preimages"],patch_sha256=v.sha(patch),plan_sha256=expected_plan)
        identity=verify_candidate(work,frozen,patch,pr)
        mr,bundle=service.payload(work,403,m["not_before"],"synchrony-dual")
        generated={"dependency-lock.json":v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))}
        receipt=verify_package(work,identity,mr,bundle,service.payload_paths("synchrony-dual"),generated,m["not_before"])
        cm=v.parse(mr)
        v.require(set(cm["files"])==set(m["files"]) and {k for k in m["files"] if m["files"][k]!=cm["files"][k]}==scope,"exact successor inventory")
        d.git(work,"branch","review/singularity-frozen-b",cand)
        d.git(work,"bundle","create",str(out/"candidate.bundle"),"refs/heads/review/singularity-frozen-b","^"+base)
        for name,content in (("manifest.json",mr),("bundle.zip",bundle),("candidate.patch",patch),("plan.json",pr),("dependency-lock.json",generated["dependency-lock.json"]),("activation.json",v.read(activation/"activation.json",262144)),("parent-manifest.json",raw)):
            (out/name).write_bytes(content)
        v.record(out/"freeze.json",frozen);v.record(out/"identity.json",identity);v.record(out/"package.json",receipt)
        v.record(out/"successor.json",dict(format="naroth-post-activation-freeze-v1",parent=base,candidate=cand,tree=ct,plan_sha256=expected_plan,git_bundle_sha256=v.sha((out/"candidate.bundle").read_bytes()),manifest_sha256=v.sha(mr),bundle_sha256=v.sha(bundle),patch_sha256=v.sha(patch),activation_sha256=v.sha((out/"activation.json").read_bytes()),sequence=403,fixture_only=True,semantic_verified=False,production_authorized=False))
    v.require(d.oid(repo)==base and d.clean(repo),"parent unchanged")
    print("SINGULARITY_B_FREEZE",v.canon(v.get(out/"successor.json")).decode(),flush=True)
    return v.get(out/"successor.json")

def main():
    p=argparse.ArgumentParser()
    for k in ("repo","activation","parent-manifest","parent-bundle","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--parent",required=True);p.add_argument("--plan-sha256",required=True)
    q=p.parse_args()
    freeze(q.repo,q.activation,q.parent_manifest,q.parent_bundle,q.out,q.parent,q.plan_sha256,{"waypoints.py"})
if __name__=="__main__":main()
