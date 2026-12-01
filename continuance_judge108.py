"""Separate runner: independently replay exact frozen plan, final cases and regressions.
No signing. Emits a reproducible unsigned review bundle and exact approval record."""
import argparse,json,tempfile
from pathlib import Path
import continuance_worker108 as w,continuance_service108 as h,genesis_cogs105 as g,genesis_edits105 as e,self_develop96 as d,selfdev_import97 as forge,autogenesis_worker104 as inherited
from perpetuity import verify as v
def main():
    a=argparse.ArgumentParser()
    for k in ("repo","artifact","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--image",required=True);q=a.parse_args();q.out.mkdir()
    base=d.oid(q.repo);plan=w.read(q.artifact/"plan.json");s=w.read(q.artifact/"service.json")
    v.require(plan["source"]==s["source"]==base and s["candidate"]==v.sha((q.artifact/"plan.json").read_bytes()) and plan["production_authorized"] is False and s["production_authorized"] is False,"frozen source")
    raw=(q.artifact/"initial-manifest.json").read_bytes();m=v.parse(raw)
    v.require(m["commit"]==base and m["tree"]==d.git(q.repo,"rev-parse","HEAD^{tree}") and plan["manifest_sha256"]==v.sha(raw) and m["files"]["continuance_worker108.py"]["sha256"]==plan["worker_sha256"],"installed source")
    v.require(h.payload(q.repo,401,m["not_before"])==(raw,(q.artifact/"initial-bundle.zip").read_bytes()),"initial bundle reconstruction")
    c=plan["events"]["reproduced"]["contract"];ops=w.operations(q.repo);v.require(ops==plan["events"]["proposed"]["operations"],"enumeration drift")
    selected=plan["events"]["tested"]["selected"];v.require(selected is not None,"no candidate")
    changes=e.apply(q.repo,c,[selected["operation"]],ops,kinds=(w.KIND,));v.require(changes==selected["changes"] and g.sha(changes["hardware.py"].encode())==selected["sha256"],"operation identity")
    public=w.read(q.repo/"continuance/protocol.json")["public"];hidden=w.read(q.repo/"continuance/holdout.json")
    ids=lambda rows:{g.digest([r["api"],r["args"]]) for r in rows}
    v.require(len(ids(public))==len(public) and len(ids(hidden))==len(hidden) and not ids(public)&ids(hidden),"holdout overlap")
    bp=w.observe(q.repo,q.image,public);ap=w.observe(q.repo,q.image,public,changes)
    bh=w.observe(q.repo,q.image,hidden);ah=w.observe(q.repo,q.image,hidden,changes)
    v.require(bp["passed"]<bp["total"] and bh["passed"]<bh["total"] and ap["passed"]==ap["total"] and ah["passed"]==ah["total"],"independent semantics")
    # Alternative control must fail: integer floor rounds down.
    negative=e.apply(q.repo,c,[ops[0]],ops,kinds=(w.KIND,));neg=w.observe(q.repo,q.image,hidden,negative);v.require(neg["passed"]<neg["total"],"negative control")
    with tempfile.TemporaryDirectory() as t:
        work=Path(t)/"candidate";d.make_clone(q.repo,work);(work/"hardware.py").write_text(changes["hardware.py"])
        v.require(d.git(work,"diff","--name-only").splitlines()==["hardware.py"],"write set")
        patch=d.code.git(work,"diff","--","hardware.py");d.git(work,"add","hardware.py")
        d.git(work,"-c","user.name=Naroth review","-c","user.email=review@invalid","commit","-m","Continuance generated exact integer ceiling repair")
        full=forge.full_tests(work,q.image,profile="current");extra=inherited.extra_regression(work,q.image)
        candidate=d.oid(work);r,b=h.payload(work,402,m["not_before"]);cm=v.parse(r)
        (q.out/"manifest.json").write_bytes(r);(q.out/"bundle.zip").write_bytes(b);(q.out/"candidate.patch").write_bytes(patch)
        d.git(work,"branch","review/continuance-candidate",candidate);d.git(work,"bundle","create",str(q.out/"candidate.bundle"),"refs/heads/review/continuance-candidate","^"+base)
        record=dict(format="continuance-approval-review-v1",decision="pending_owner_review",parent=base,commit=candidate,tree=cm["tree"],manifest_sha256=v.sha(r),bundle_sha256=v.sha(b),patch_sha256=v.sha(patch),plan_sha256=s["candidate"],scope=["hardware.py"],channel="review-only",target="disposable Linux fixture only",model_sha256=h.SHA,sequence=402,public=[bp["passed"],ap["passed"],ap["total"]],hidden=[bh["passed"],ah["passed"],ah["total"]],negative_control=[neg["passed"],neg["total"]],regressions=full["receipt"]["counts"],extra=extra,risks="narrow positive-integer quota domain; no owner migration or production authority",rollback="retain prior signed slot",production_authorized=False)
        v.record(q.out/"approval.json",record);print("CONTINUANCE_JUDGE",v.canon(record).decode(),flush=True)
if __name__=="__main__":main()
