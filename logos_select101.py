"""Independent development-only selector. No reserve data is imported."""
import argparse,shutil
from pathlib import Path
import torch,native,multiplicity99 as m,logos101 as l,cognition_train97 as prev

def choose(rows,base):
    if set(rows)!=set(l.ARMS) or any(r.get("status")!="verified" for r in rows.values()):return "parent","incomplete_matrix"
    valid=[a for a,r in rows.items() if r["selected"]>0 and l.eligible(r["metric"],base)]
    return (min(valid,key=lambda a:l.rank(rows[a]["metric"],a)),"development_only") if valid else ("parent","no_eligible_candidate")
def compact(x):return {k:v for k,v in x.items() if k!="details"}
def main():
    a=argparse.ArgumentParser()
    for k in ("parent","manifests","arms","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("run","commit"):a.add_argument("--"+k,required=True)
    q=a.parse_args();torch.set_num_threads(2);cfg=l.plan()
    parent,pc=l.load(q.parent,cfg["parent"]);_,dv=l.datasets();_,_,cd,_=m.datasets();_,rv=prev.replay_rows(l.ROOT/"retrieval-train.jsonl")
    base=l.development(parent,dv,cd,rv);rows={};paths={}
    for arm in l.ARMS:
        try:
            contract=m.load(q.manifests/(arm+".json"));l.require(contract==l.manifest(arm,q.commit,q.run),"manifest")
            folder=q.arms/("logos-"+arm);r=m.load(folder/"receipt.json")
            l.require(r["format"]=="logos-receipt-v1" and r["status"]=="complete" and r["run"]==q.run and r["commit"]==q.commit and r["arm"]==arm and r["parent"]==cfg["parent"] and r["manifest"]==m.objhash(contract),"receipt")
            l.require(r["updates"]==cfg["steps"] and r["selected"] in (0,300,600,900) and 0<r["target_tokens"]<=r["tokens"]<=r["padded_positions"] and 0<r["peak_mib"]<=cfg["ram_mib"] and 0<r["seconds"]<=cfg["wall_seconds"],"budget")
            f=folder/"candidate.pt";l.require(f.stat().st_size==r["bytes"] and m.digest(folder/"resume.pt")==r["resume_sha256"],"artifact")
            net,c=l.load(f,r["candidate_sha256"]);l.require(c["step"]==pc["step"]+r["selected"],"step")
            if r["selected"]:l.require(c["architecture"]=="logos" and c["arm"]==arm and c["manifest"]==m.objhash(contract) and c["parent_sha256"]==cfg["parent"],"checkpoint lineage")
            else:l.require(r["candidate_sha256"]==cfg["parent"],"fallback")
            metric=l.development(net,dv,cd,rv)
            for x,y in ((base,r["base"]),(metric,r["metric"])):
                l.require(l.stable(x)==l.stable(y) and abs(x["replay_loss"]-y["replay_loss"])<1e-5,"independent development verification")
            rows[arm]=dict(status="verified",selected=r["selected"],metric=metric,summary=compact(metric),candidate_sha256=r["candidate_sha256"],resume_sha256=r["resume_sha256"],receipt_sha256=m.digest(folder/"receipt.json"),params=r["params"],tokens=r["tokens"],target_tokens=r["target_tokens"],cpu=r["cpu"],seconds=r["seconds"],peak_mib=r["peak_mib"],bytes=r["bytes"],initial_error=r["initial_error"]);paths[arm]=f
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:rows[arm]=dict(status="unavailable",reason=str(e)[:300])
    winner,reason=choose(rows,base);q.out.mkdir();shutil.copyfile(q.parent if winner=="parent" else paths[winner],q.out/"winner.pt")
    decision=dict(format="logos-selection-v1",run=q.run,commit=q.commit,parent_sha256=cfg["parent"],winner=winner,winner_sha256=m.digest(q.out/"winner.pt"),reason=reason,base=base,arms=rows,production_authorized=False)
    m.save(q.out/"selection.json",decision)
    partial=dict(rows);partial.pop("binding",None);l.require(choose(partial,base)==("parent","incomplete_matrix"),"missing")
    corrupt=dict(rows);corrupt["binding"]={"status":"unavailable","reason":"tampered receipt fixture"};l.require(choose(corrupt,base)==("parent","incomplete_matrix"),"corrupt")
    m.save(q.out/"failure-isolation.json",dict(simulated_missing=True,simulated_tampered=True,fallback="parent",siblings_preserved=True))
    print("LOGOS_SELECT",m.canonical(dict(winner=winner,reason=reason,sha=decision["winner_sha256"],base=compact(base),arms={k:{a:b for a,b in v.items() if a!="metric"} for k,v in rows.items()})),flush=True)
if __name__=="__main__":main()
