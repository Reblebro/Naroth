"""Freeze a supervisor-originated plan into an unsigned review package.
Trusted external orchestration only. No signing, activation or behavioral verdict.
"""
import argparse,subprocess,sys,tempfile
from pathlib import Path
import continuance_service108 as service
import self_develop96 as d
from perpetuity import verify as v

def main():
    p=argparse.ArgumentParser()
    for n in ("repo","artifact","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--profile",choices=("synchrony","synchrony-dual"),required=True)
    p.add_argument("--parent",required=True);p.add_argument("--plan-sha256",required=True)
    q=p.parse_args()
    # Imported only here: evaluator is never part of installed payload.
    import continuance_judge109 as judge,continuance_package110 as package
    base=d.oid(q.repo);tree=d.git(q.repo,"rev-parse","HEAD^{tree}")
    v.require(base==q.parent and d.clean(q.repo),"frozen clean parent")
    raw=v.read(q.artifact/"initial-manifest.json",262144);m=v.parse(raw)
    bundle=v.read(q.artifact/"initial-bundle.zip")
    plan_bytes=v.read(q.artifact/"plan.json",2*1024*1024);plan=v.parse(plan_bytes)
    s=v.get(q.artifact/"service.json")
    v.require(v.sha(plan_bytes)==q.plan_sha256==s["candidate"]==s["plan_sha256"],"frozen plan hash")
    v.require(s["outcome"]=="candidate_ready" and s["profile"]==q.profile and s["source"]==base and s["production_authorized"] is False and s["owner_activated"] is False,"service receipt")
    v.require(m["commit"]==base and m["tree"]==tree and m["sequence"]==401 and plan["source"]==base and plan["tree"]==tree and plan["format"]=="continuance-plan-v1" and plan["phase"]=="awaiting_review" and plan["production_authorized"] is False,"plan ancestry")
    v.require(plan["manifest_sha256"]==v.sha(raw) and plan["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"],"installed worker identity")
    v.require(service.payload(q.repo,401,m["not_before"],q.profile)==(raw,bundle),"initial payload bytes")
    v.require(plan["pid"]==s["worker_pid"] and plan["pid"] not in s["supervisor_pids"],"runtime origin")
    selected=plan["events"]["tested"]["selected"]
    # Both externally frozen natural diagnostics are restricted to this file.
    scope={"waypoints.py"}
    v.require(type(selected) is dict and set(selected["scope"])==scope and set(selected["changes"])==set(selected["preimages"])==set(selected["postimages"])==scope,"externally frozen scope")
    q.out.mkdir()
    with tempfile.TemporaryDirectory(prefix="naroth-freeze-") as t:
        work=Path(t)/"candidate";d.make_clone(q.repo,work)
        v.require(d.oid(work)==base,"clone source")
        for name in sorted(scope):
            old=judge.blob(q.repo,base,name);new=selected["changes"][name].encode("utf-8")
            v.require(v.sha(old)==selected["preimages"][name] and v.sha(new)==selected["postimages"][name] and old!=new and len(new)<=v.MAX_FILE,"candidate content identity")
            (work/name).write_bytes(new)
        v.require(d.git(work,"diff","--name-only").splitlines()==sorted(scope) and not d.git(work,"diff","--summary"),"write set")
        patch=d.code.git(work,"diff","--binary","--",*sorted(scope))
        d.git(work,"add","--",*sorted(scope))
        env=d.code.git_env()
        stamp="@"+str(m["not_before"])+" +0000"
        env.update(GIT_AUTHOR_DATE=stamp,GIT_COMMITTER_DATE=stamp)
        subprocess.run(["git","-C",str(work),"-c","user.name=Naroth external review fixture","-c","user.email=review@invalid","-c","core.hooksPath=/dev/null","commit","--no-gpg-sign","-m","Freeze exact installed worker proposal "+q.plan_sha256],env=env,check=True,stdout=subprocess.DEVNULL,timeout=30)
        cand=d.oid(work);ct=d.git(work,"rev-parse","HEAD^{tree}")
        frozen=dict(parent=base,parent_tree=tree,candidate=cand,candidate_tree=ct,scope=selected["preimages"],patch_sha256=v.sha(patch),plan_sha256=q.plan_sha256)
        identity=judge.verify_candidate(work,frozen,patch,plan_bytes)
        mraw,mbundle=service.payload(work,402,m["not_before"],q.profile)
        generated={"dependency-lock.json":v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))}
        # Freeze structural evidence first, even when the independent package
        # gate refuses a legacy source mode. It is never an approval.
        d.git(work,"branch","review/synchrony-frozen",cand)
        d.git(work,"bundle","create",str(q.out/"candidate.bundle"),"refs/heads/review/synchrony-frozen","^"+base)
        for name,content in (("manifest.json",mraw),("bundle.zip",mbundle),("candidate.patch",patch),("plan.json",plan_bytes)):
            (q.out/name).write_bytes(content)
        v.record(q.out/"freeze.json",frozen);v.record(q.out/"identity.json",identity)
        try:
            receipt=package.verify_package(work,identity,mraw,mbundle,service.payload_paths(q.profile),generated,m["not_before"])
        except Exception as exc:
            v.record(q.out/"package-rejection.json",dict(format="naroth-package-rejection-v1",parent=base,commit=cand,tree=ct,reason=str(exc),package_verified=False,semantic_verified=False,production_authorized=False))
            raise
        v.record(q.out/"package.json",receipt)
        print("SYNCHRONY_FROZEN",v.canon(dict(receipt,git_bundle_sha256=v.sha((q.out/"candidate.bundle").read_bytes()))).decode(),flush=True)
    v.require(d.oid(q.repo)==base and d.clean(q.repo),"source unchanged")
if __name__=="__main__":main()
