"""Trusted development-only aggregation. No reserve data is read here."""
import argparse,shutil,time
from pathlib import Path
import torch
import multiplicity99 as m
import cognition_train97 as previous
def summary(metrics):
    return dict(paired=metrics["choice"]["correct_both"],free=metrics["free"]["correct"],free_groups=metrics["free"]["groups"],replay_loss=metrics["replay_loss"],composite=m.composite(metrics))
def choose(rows,base):
    if set(rows)!=set(m.ARMS) or any(r.get("status")!="verified" for r in rows.values()):return "parent","incomplete_matrix"
    eligible=[(name,r) for name,r in rows.items() if r["selected_step"]>0 and m.eligible(r["metrics"],base)]
    if not eligible:return "parent","no_development_gain"
    name,_=min(eligible,key=lambda x:(-m.composite(x[1]["metrics"]),x[1]["parameters"],x[0]))
    return name,"development_only"
def run(a):
    start=time.monotonic();torch.set_num_threads(2)
    parent,ck=m.model(a.parent,m.plan()["parent_sha256"],2);_,_,dv,df=m.datasets()
    _,rv=previous.replay_rows(m.ROOT/"retrieval-train.jsonl")
    base=m.dev_metrics(parent,dv,df,rv);rows={};paths={}
    for arm in m.ARMS:
        try:
            contract=m.check_manifest(m.load(a.manifests/(arm+".json")),arm,a.commit,a.run,time.time())
            folder=a.arms/("multiplicity-"+arm);r=m.load(folder/"receipt.json")
            m.require(r["format"]=="naroth-worker-receipt-v1" and r["status"]=="complete" and r["id"]==contract["id"] and r["strategy"]==arm and r["commit"]==a.commit and r["run"]==a.run and r["parent_sha256"]==contract["parent_sha256"] and r["manifest_sha256"]==m.objhash(contract),"worker lineage")
            m.require(r["updates"]==contract["steps"] and r["selected_step"] in (0,100,200,300,400),"worker steps")
            m.require(0<r["wall_seconds"]<=contract["wall_seconds"] and 0<r["peak_rss_mib"]<=contract["ram_mib"] and type(r["tokens"]) is int and 0<r["tokens"]<=r["padded_positions"],"worker resource evidence")
            resume=folder/"resume.pt";m.require(resume.is_file() and not resume.is_symlink() and resume.stat().st_size<=32*1024*1024 and m.digest(resume)==r["resume_sha256"],"resume hash")
            path=folder/"candidate.pt";m.require(path.stat().st_size==r["candidate_bytes"],"candidate bytes")
            net,c=m.model(path,r["candidate_sha256"],4 if arm=="depth" and r["selected_step"] else 2)
            m.require(c["step"]==ck["step"]+r["selected_step"] and m.count(net)==r["selected_parameters"],"candidate shape/step")
            if r["selected_step"]:m.require(c["parent_sha256"]==contract["parent_sha256"] and c["manifest_sha256"]==m.objhash(contract),"checkpoint lineage")
            else:m.require(r["candidate_sha256"]==contract["parent_sha256"],"no-selection checkpoint not parent")
            metric=m.dev_metrics(net,dv,df,rv)
            for x,y in ((base,r["base"]),(metric,r["selected"])):
                m.require(x["choice"]==y["choice"] and x["free"]==y["free"] and abs(x["replay_loss"]-y["replay_loss"])<1e-5,"independent dev reproduction failed")
            rows[arm]=dict(status="verified",selected_step=r["selected_step"],parameters=m.count(net),metrics=metric,summary=summary(metric),
                candidate_sha256=r["candidate_sha256"],receipt_sha256=m.digest(folder/"receipt.json"),resume_sha256=r["resume_sha256"],tokens=r["tokens"],padded_positions=r["padded_positions"],wall_seconds=r["wall_seconds"],cpu_seconds=r["cpu_seconds"],peak_rss_mib=r["peak_rss_mib"],candidate_bytes=r["candidate_bytes"],growth_identity_max_error=r["growth_identity_max_error"])
            paths[arm]=path
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as ex:
            rows[arm]=dict(status="unavailable",reason=str(ex)[:300])
    winner,reason=choose(rows,base)
    a.out.mkdir();shutil.copyfile(a.parent if winner=="parent" else paths[winner],a.out/"winner.pt")
    decision=dict(format="naroth-selection-v1",run=a.run,commit=a.commit,parent_sha256=m.digest(a.parent),winner=winner,reason=reason,
       winner_sha256=m.digest(a.out/"winner.pt"),base=base,arms=rows,selection_seconds=time.monotonic()-start,production_authorized=False)
    m.save(a.out/"selection.json",decision)
    # Real missing-worker witness: omit one verified receipt from the same
    # decision, then ensure fallback without modifying the original rows.
    partial=dict(rows);partial.pop("depth",None)
    m.require(choose(partial,base)==("parent","incomplete_matrix"),"incomplete matrix gate")
    m.save(a.out/"failure-isolation.json",dict(simulated_missing_worker="depth",remaining=sorted(partial),fallback="parent",original_winner=winner,verified=True))
    print("SELECT",m.canonical(dict(winner=winner,reason=reason,parent=summary(base),arms={k:{x:v for x,v in r.items() if x!="metrics"} for k,r in rows.items()},winner_sha256=decision["winner_sha256"])),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("parent","manifests","arms","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("commit","run"):p.add_argument("--"+k,required=True)
    run(p.parse_args())
if __name__=="__main__":main()
