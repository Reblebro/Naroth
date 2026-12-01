"""Revalidate exact independently accepted patches from durable task evidence.
No generated patch is changed or promoted automatically. Only isolated Git and
networkless tests; final combined review package retains attribution.
"""
import argparse,json,shutil,tempfile
from pathlib import Path
import autogenesis_worker104 as w,autogenesis_ledger104 as l,autogenesis_contract104 as p
import self_develop96 as d,selfdev_import97 as forge,topics
def main():
    a=argparse.ArgumentParser()
    for k in ("repo","artifact","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--image",required=True);q=a.parse_args();q.out.mkdir()
    def unique(name):
        xs=list(q.artifact.rglob(name));l.require(len(xs)==1,"artifact shape "+name);return xs[0]
    data=d.load(unique("development.json"));baseline=d.oid(q.repo)
    l.require(d.clean(q.repo) and data["source"]==baseline and data["production_authorized"] is False,"exact source")
    rows=[];db=unique("tasks.sqlite");knowledge=unique("waypoints.sqlite")
    with l.connect(db) as conn:
        for t in data["tasks"]:
            spec,phase,events,chain=l.task(conn,t["task"])
            l.require(spec==t["spec"] and events==t["events"] and phase==t["phase"]=="awaiting_review" and chain==t["chain"],"database evidence drift")
            c=p.BY_ID[spec["target"]];l.require(spec["base"]==baseline and d.digest(w.source(q.repo,c.path))==spec["source_sha256"],"source hash")
            a=[r for r in events["tested"]["results"] if r["status"]=="verified_candidate" and r["backend"]=="human-authored-control"]
            l.require(len(a)==1,"control result")
            patch=[r for r in events["proposed"]["rows"] if r["backend"]=="human-authored-control" and r["patch_sha256"]==a[0]["patch_sha256"]]
            l.require(len(patch)==1 and d.digest(patch[0]["patch"].encode())==a[0]["patch_sha256"],"patch identity")
            with topics.dbopen(knowledge) as kd:
                note=kd.execute("SELECT b.body,b.digest FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?",(events["awaiting_review"]["knowledge_id"],)).fetchone()
                l.require(note and d.digest(note[0].encode())==note[1]==events["awaiting_review"]["body_sha256"],"Waypoint identity")
                prior=json.loads(note[0]);l.require(prior["task"]==t["task"] and prior["test_sha256"]==l.digest(events["tested"]),"Waypoint provenance")
            rows.append(dict(contract=c,patch=patch[0],task=t["task"],knowledge=events["awaiting_review"]["knowledge_id"]))
    # Baseline observations must reproduce, not merely trust historical counts.
    before={r["contract"].id:dict(public=w.observe(q.repo,q.image,r["contract"]),hidden=w.observe(q.repo,q.image,r["contract"],True)) for r in rows}
    l.require(all(r["public"]["status"]=="failed" for r in before.values()),"baseline evidence")
    with tempfile.TemporaryDirectory(prefix="autogenesis-integration-") as tmp:
        tmp=Path(tmp);work=tmp/"review";d.make_clone(q.repo,work)
        applied=[]
        for row in sorted(rows,key=lambda r:-r["contract"].priority):
            c=row["contract"];patch=row["patch"]["patch"].encode();f=tmp/"change.patch";f.write_bytes(patch)
            d.git(work,"apply","--check","--",str(f));d.git(work,"apply","--",str(f))
            l.require(d.git(work,"diff","--name-only").splitlines()==[c.path] and not d.git(work,"diff","--summary"),"scope")
            d.git(work,"add","--",c.path);d.git(work,"-c","user.name=Naroth review","-c","user.email=naroth@invalid","commit","-m","Review verified authored control "+c.id)
            applied.append(dict(target=c.id,task=row["task"],patch_sha256=row["patch"]["patch_sha256"],commit=d.oid(work),backend="human-authored-control",waypoint=row["knowledge"]))
        after={c.id:dict(public=w.observe(work,q.image,c),hidden=w.observe(work,q.image,c,True)) for c in p.CONTRACTS}
        l.require(all(v["status"]=="passed" for r in after.values() for v in r.values()),"combined independent semantics")
        full=forge.full_tests(work,q.image,profile="current");extra=w.extra_regression(work,q.image)
        tip=d.oid(work);tree=d.git(work,"rev-parse","HEAD^{tree}");d.git(work,"branch","review/autogenesis-controls",tip)
        bundle=q.out/"integration.bundle";d.git(work,"bundle","create",str(bundle),"refs/heads/review/autogenesis-controls","^"+baseline);d.git(work,"bundle","verify",str(bundle))
        export=q.out/"reviewed-files";export.mkdir()
        hashes={}
        for c in p.CONTRACTS:
            raw=w.source(work,c.path);(export/c.path).write_bytes(raw);hashes[c.path]=d.digest(raw)
        l.require(d.clean(q.repo) and d.oid(q.repo)==baseline,"owner source unchanged")
        report=dict(format="autogenesis-combined-review-v1",base=baseline,tip=tip,tree=tree,applied=applied,before=before,after=after,regression=full["receipt"]["counts"],extra_regression=extra,files=hashes,bundle_sha256=d.digest(bundle.read_bytes()),production_authorized=False,native_repairs=0)
        d.atomic(q.out/"integration.json",report)
        print("AUTOGENESIS_COMBINED",l.canonical({k:v for k,v in report.items() if k not in ("before","after")}|{"before":{k:{s:[v["passed"],v["total"]] for s,v in r.items()} for k,r in before.items()},"after":{k:{s:[v["passed"],v["total"]] for s,v in r.items()} for k,r in after.items()}}),flush=True)
if __name__=="__main__":main()
