"""Independent judge. Candidate selection complete before hidden requests exist
in the worker checkout. Reconstruct only enumerated source edits."""
import argparse,json,shutil,tempfile,time
from pathlib import Path
import genesis_cogs105 as g,genesis_edits105 as e,genesis_public105 as p,genesis_search105 as s,genesis_holdout105 as h
import self_develop96 as d,selfdev_import97 as forge,autogenesis_ledger104 as ledger
import autogenesis_worker104 as old
def checked(root,plan,image):
    base=d.oid(root);g.need(plan["format"]=="genesis-public-plan-v1" and plan["source"]==base and plan["production_authorized"] is False,"plan provenance")
    mode=plan["mode"];g.need(mode in s.MODES,"mode")
    results=[];files={}
    g.need(len(plan["tasks"])==len(p.CASES) and {t["key"] for t in plan["tasks"]}==set(p.CASES),"task set")
    for t in plan["tasks"]:
        key=t["key"];ev=t["events"];c=p.contract(root,base,key);g.need(t["phase"]=="awaiting_review" and ev["reproduced"]["contract"]==c,"contract drift")
        graph=g.graph(root,c["scope"]);ops,_=e.propose(root,c,graph,mode!="no-graph")
        g.need(ev["proposed"]["operations"]==ops and ev["planned"]["graph_sha256"]==g.digest(graph),"source graph drift")
        raw=h.rows(key);public_ids={g.digest(x[:2]) for x in c["public"]};held=[x for x in raw if g.digest(x[:2]) not in public_ids];excluded=[g.digest(x[:2]) for x in raw if g.digest(x[:2]) in public_ids];g.need(len(held)>=8 and len({g.digest(x[:2]) for x in held})==len(held),"independent input count")
        before=s.observe(root,image,c["public"]);before_hidden=s.observe(root,image,held)
        g.need(before["passed"]<before["total"],"baseline unexpectedly passes")
        selected=ev["tested"]["selected"]
        row=dict(key=key,selected=selected,attempts=ev["tested"]["attempts"],before=before,before_hidden=before_hidden,excluded_duplicate_inputs=excluded,status="unsatisfied")
        # Wrong alternatives remain evidence; no hidden retry.
        rejected=[r for r in ev["tested"]["results"] if r["status"]=="tested" and r["observation"]["passed"]<r["observation"]["total"]]
        row["public_mutants_rejected"]=len(rejected)
        if selected:
            op=next(o for o in ops if o["id"]==selected)
            changes=e.apply(root,c,[op],ops)
            actual=s.observe(root,image,c["public"],changes);blind=s.observe(root,image,held,changes)
            row.update(after=actual,after_hidden=blind,operation=op,files={n:g.sha(v.encode()) for n,v in changes.items()},status="verified_behavior" if actual["passed"]==actual["total"] and blind["passed"]==blind["total"] else "rejected")
            if row["status"]=="verified_behavior":
                g.need(not set(files)&set(changes),"overlapping candidate files");files.update(changes)
        results.append(row)
    regression=None
    if files:
        with tempfile.TemporaryDirectory(prefix="genesis-review-") as tmp:
            work=Path(tmp)/"candidate";d.make_clone(root,work)
            for n,txt in files.items():(work/n).write_text(txt)
            g.need(set(d.git(work,"diff","--name-only").splitlines())==set(files) and not d.git(work,"diff","--summary"),"combined scope")
            d.git(work,"add","--",*files);d.git(work,"-c","user.name=Naroth review","-c","user.email=naroth@invalid","commit","-m","Genesis typed repair review "+mode)
            full=forge.full_tests(work,image,profile="current");extra=old.extra_regression(work,image)
            regression=dict(counts=full["receipt"]["counts"],extra=extra,tree=d.git(work,"rev-parse","HEAD^{tree}"),tip=d.oid(work))
            for r in results:
                if r["status"]=="verified_behavior":r["status"]="verified_candidate"
    return dict(mode=mode,source=base,results=results,regression=regression,verified=sum(r["status"]=="verified_candidate" for r in results),attempts=sum(r["attempts"] for r in results),files=files,production_authorized=False)
def main():
    a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--plans",type=Path,required=True);a.add_argument("--image",required=True);a.add_argument("--out",type=Path,required=True);q=a.parse_args()
    q.out.mkdir();rows={}
    for mode in s.MODES:
        path=q.plans/("genesis-"+mode)/"plan.json"
        g.need(path.is_file(),"missing plan "+mode)
        plan=json.loads(path.read_text());g.need(plan["mode"]==mode,"mode identity")
        rows[mode]=checked(q.repo,plan,q.image)
    g.need(d.clean(q.repo),"original source changed")
    out=dict(format="genesis-independent-review-v1",source=d.oid(q.repo),modes=rows,scope="three authored natural-defect contracts; held-out inputs, not held-out defect families",production_authorized=False)
    d.atomic(q.out/"review.json",out)
    for mode,row in rows.items():
        print("GENESIS_JUDGE",g.canonical(dict(mode=mode,verified=row["verified"],attempts=row["attempts"],regression=row["regression"],results=[dict(key=r["key"],status=r["status"],before=[r["before"]["passed"],r["before"]["total"]],hidden_before=[r["before_hidden"]["passed"],r["before_hidden"]["total"]],after=[r["after"]["passed"],r["after"]["total"]] if "after" in r else None,hidden_after=[r["after_hidden"]["passed"],r["after_hidden"]["total"]] if "after_hidden" in r else None,rejected_mutants=r["public_mutants_rejected"],excluded_duplicates=len(r["excluded_duplicate_inputs"])) for r in row["results"]])),flush=True)
    # Export exact deterministic review-only files. No branch or main changes.
    export=q.out/"reviewed-files";export.mkdir()
    for path,src in rows["deterministic"]["files"].items():(export/path).write_text(src)
if __name__=="__main__":main()
