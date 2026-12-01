"""Independent final judge. Frozen public selections are replayed; never rerank."""
import argparse,json,math,random,statistics,tempfile,time
from pathlib import Path
import cognition_engine106 as e,cognition_runner106 as w,genesis_cogs105 as g,autogenesis_ledger104 as l,self_develop96 as d
ROOT=Path(__file__).resolve().parent
def inputid(r):return g.digest({k:v for k,v in r.items() if k!="expected"})
def review(q,protocol,cohort,hold,mode,cal):
    folder=q.plans/("cognition-"+mode);plan=e.read(folder/"plan.json")
    e.need(plan["format"]=="cognition-public-plan-v1" and plan["source"]==q.source and plan["protocol"]==g.digest(protocol) and plan["mode"]==mode and plan["production_authorized"] is False,"plan provenance")
    patterns=cal["patterns"]+cal["decoys"] if mode=="memory" else []
    e.need(plan["memory"]==(g.digest(cal) if mode=="memory" else None),"memory provenance")
    e.need(len(plan["tasks"])==len(cohort) and {r["id"] for r in plan["tasks"]}==set(cohort),"task coverage")
    rows=[]
    with l.connect(folder/"state/tasks.sqlite") as db,tempfile.TemporaryDirectory(prefix="cognition-judge-") as tmp:
        tmp=Path(tmp)
        for r in plan["tasks"]:
            t=cohort[r["id"]];root=tmp/t["id"];e.materialize(root,t);c=e.contract(root,t,q.source,protocol["max_attempts"])
            spec,phase,events,chain=l.task(db,r["task"])
            e.need(phase==r["phase"]=="awaiting_review" and chain==r["chain"] and events==r["events"] and spec["source_sha256"]==g.digest(c) and spec["base"]==q.source,"ledger replay")
            e.need(events["reproduced"]["contract"]==c,"contract drift")
            ops=e.enumerate_ops(root,c,t);e.need(ops==events["proposed"]["operations"],"operation catalog drift")
            final=hold[t["id"]];public=t["public"]
            a,b={inputid(x) for x in public},{inputid(x) for x in final}
            e.need(len(a)==len(public) and len(b)==len(final) and not a&b,"independent input partition")
            before=w.observe(root,q.image,public);hidden=w.observe(root,q.image,final)
            e.need(before["mask"]==events["reproduced"]["baseline"]["mask"] and before["passed"]<before["total"],"baseline evidence drift")
            result=events["tested"];seed=w.seed_for(protocol,t)
            ordered=e.order(e.transactions(ops),patterns,e.symptom(public,before),seed)
            attempts=result["attempts"]
            e.need(result["count"]==len(attempts)<=protocol["max_attempts"] and [x["plan"] for x in attempts]==[x["plan"]["id"] for x in ordered[:len(attempts)]],"frozen selection order")
            e.need(not any(x<0 for x in result["retrieved_patterns"]),"stale/irrelevant memory selected")
            passing=[x for x in attempts if x["status"]=="observed" and x["observation"]["passed"]==x["observation"]["total"]]
            selected=result["selected"];e.need((selected is None and not passing) or (len(passing)==1 and selected["id"]==passing[0]["plan"]==attempts[-1]["plan"]),"first-pass selection")
            row=dict(id=t["id"],family=t["family"],category=t["category"],attempts=len(attempts),public_before=[before["passed"],before["total"]],hidden_before=[hidden["passed"],hidden["total"]],status="abstained",selected=selected,seconds=result["seconds"],cpu_seconds=result["cpu_seconds"],retrieved=result["retrieved_patterns"],public_rejections=sum(x["status"]!="observed" or x["observation"]["passed"]!=x["observation"]["total"] for x in attempts),partial_transactions=[])
            if selected:
                changes=e.apply(root,c,selected,ops);after=w.observe(root,q.image,public,changes);blind=w.observe(root,q.image,final,changes)
                e.need(after["mask"]==passing[0]["observation"]["mask"],"public replay mismatch")
                row.update(public_after=[after["passed"],after["total"]],hidden_after=[blind["passed"],blind["total"]],status="verified" if after["passed"]==after["total"] and blind["passed"]==blind["total"] else "wrong",write_set=sorted(changes),patch_hashes={k:g.sha(v.encode()) for k,v in changes.items()})
                if len(changes)>1:
                    for m in selected["members"]:
                        single=next(p for p in e.transactions(ops) if p["members"]==[m]);part=e.apply(root,c,single,ops)
                        p=w.observe(root,q.image,public,part);h=w.observe(root,q.image,final,part)
                        row["partial_transactions"].append(dict(write_set=sorted(part),public=[p["passed"],p["total"]],hidden=[h["passed"],h["total"]],rejected=p["passed"]<p["total"] or h["passed"]<h["total"]))
            rows.append(row)
    return dict(mode=mode,rows=rows,verified=sum(r["status"]=="verified" for r in rows),wrong=sum(r["status"]=="wrong" for r in rows),abstained=sum(r["status"]=="abstained" for r in rows),median_attempts=statistics.median(r["attempts"] for r in rows),total_attempts=sum(r["attempts"] for r in rows),seconds=plan["seconds"],peak_kib=plan["peak_kib"],reserved_seconds=plan["reserved_seconds"])
def compare(a,b,seed):
    x={r["id"]:r for r in a["rows"]};y={r["id"]:r for r in b["rows"]};families=sorted({r["family"] for r in x.values()})
    groups={f:[k for k,r in x.items() if r["family"]==f] for f in families}
    def delta(ids):return statistics.median(x[k]["attempts"] for k in ids)-statistics.median(y[k]["attempts"] for k in ids)
    def ratio(ids):
        base=statistics.median(x[k]["attempts"] for k in ids)
        return 100*delta(ids)/base if base else None
    rng=random.Random(seed);samples=sorted(ratio([k for f in rng.choices(families,k=len(families)) for k in groups[f]]) for _ in range(2000))
    f={k:dict(cold=sum(x[i]["status"]=="verified" for i in ids),memory=sum(y[i]["status"]=="verified" for i in ids),n=len(ids),cold_attempts=sum(x[i]["attempts"] for i in ids),memory_attempts=sum(y[i]["attempts"] for i in ids)) for k,ids in groups.items()}
    reduction=ratio(list(x))
    return dict(families=f,median_reduction_percent=reduction,family_bootstrap_95=[samples[49],samples[1949]],paired_attempt_difference={k:x[k]["attempts"]-y[k]["attempts"] for k in x},target_met=reduction>=25 and b["verified"]>=a["verified"] and b["wrong"]<=a["wrong"],scope="four-family cluster bootstrap; exploratory small seeded cohort, not general intelligence")
def main():
    p=argparse.ArgumentParser()
    for k in ("plans","calibration","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--source",required=True);p.add_argument("--image",required=True);q=p.parse_args()
    protocol=e.read(ROOT/"cognition/protocol.json");cohort={t["id"]:t for t in e.read(ROOT/"cognition/public.json")};hold=e.read(ROOT/"cognition/holdout.json")
    cal=e.read(q.calibration/"calibration.json");e.need(cal["source"]==q.source and cal["protocol"]==g.digest(protocol),"calibration identity")
    e.need(e.memory(q.calibration/"waypoints.sqlite")==cal["patterns"],"calibration memory drift")
    e.need(set(cohort)==set(hold) and len(cohort)==protocol["cohort"]["target"],"cohort identity")
    data={a:review(q,protocol,cohort,hold,a,cal) for a in protocol["arms"]};comparison=compare(data["cold"],data["memory"],protocol["seed"])
    report=dict(format="cognition-independent-judge-v1",source=q.source,protocol=g.digest(protocol),holdout=g.sha((ROOT/"cognition/holdout.json").read_bytes()),arms=data,comparison=comparison,production_authorized=False,scope="seeded disposable projects; unseen dependency family, not natural open-ended discovery or broad intelligence")
    q.out.mkdir();d.atomic(q.out/"review.json",report)
    print("COGNITION_FINAL",g.canonical(dict(arms={k:{j:v for j,v in r.items() if j!="rows"}|{"tasks":[{j:r0[j] for j in ("id","family","status","attempts","public_before","hidden_before","retrieved","partial_transactions")}|{"public_after":r0.get("public_after"),"hidden_after":r0.get("hidden_after")} for r0 in r["rows"]]} for k,r in data.items()},comparison=comparison)),flush=True)
if __name__=="__main__":main()
