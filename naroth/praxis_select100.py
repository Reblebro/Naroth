"""Independent Praxis development-only selection; fails closed on missing arms."""
import argparse,shutil
from pathlib import Path
import torch
import multiplicity99 as m,praxis100 as p,cognition_train97 as prev

def compact(x):return {k:v for k,v in x.items() if k!="details"}
def choose(rows,base):
    if set(rows)!=set(p.ARMS) or any(r["status"]!="verified" for r in rows.values()):return "parent","incomplete_matrix"
    eligible=[(arm,r) for arm,r in rows.items() if r["selected_step"]>0 and p.eligible(r["metric"],base)]
    return (min(eligible,key=lambda z:p.rank(z[1]["metric"],z[1]["parameters"],z[0]))[0],"development_only") if eligible else ("parent","no_eligible_candidate")
def main():
    a=argparse.ArgumentParser()
    for k in ("parent","manifests","arms","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("commit","run"):a.add_argument("--"+k,required=True)
    q=a.parse_args();torch.set_num_threads(2)
    cfg=p.plan();parent,ck=p.load_model(q.parent,cfg["parent_sha256"],"byte")
    _,dv=p.datasets();_,_,cd,_=m.datasets();_,rv=prev.replay_rows(p.ROOT/"retrieval-train.jsonl")
    base=p.development(parent,dv,cd,rv);rows={};paths={}
    for arm in p.ARMS:
        try:
            con=p.check_manifest(q.manifests/(arm+".json"),arm,q.commit,q.run)
            folder=q.arms/("praxis-"+arm);r=m.load(folder/"receipt.json")
            p.require(r["format"]=="naroth-praxis-receipt-v1" and r["status"]=="complete" and r["backend"]=="native-neural" and r["arm"]==arm and r["commit"]==q.commit and r["run"]==q.run and r["parent_sha256"]==cfg["parent_sha256"] and r["manifest_sha256"]==m.objhash(con),"lineage")
            p.require(r["updates"]==cfg["steps"] and r["selected_step"] in (0,300,600,900) and 0<r["seconds"]<=cfg["wall_seconds"] and 0<r["peak_mib"]<=cfg["ram_mib"] and 0<r["target_tokens"]<=r["tokens"]<=r["padded_positions"],"budget")
            f=folder/"candidate.pt";resume=folder/"resume.pt"
            p.require(f.stat().st_size==r["candidate_bytes"] and resume.stat().st_size<=32*1024*1024 and m.digest(resume)==r["resume_sha256"],"artifact digest")
            arch="copy" if arm=="copy" and r["selected_step"] else "byte"
            net,c=p.load_model(f,r["candidate_sha256"],arch)
            p.require(c["step"]==ck["step"]+r["selected_step"] and m.count(net)==r["selected_parameters"],"candidate shape")
            if r["selected_step"]:p.require(c["parent_sha256"]==cfg["parent_sha256"] and c["manifest_sha256"]==m.objhash(con),"checkpoint provenance")
            else:p.require(r["candidate_sha256"]==cfg["parent_sha256"],"invalid fallback")
            measured=p.development(net,dv,cd,rv)
            for x,y in ((base,r["base"]),(measured,r["selected"])):
                p.require(p.stable(x)==p.stable(y) and abs(x["replay_loss"]-y["replay_loss"])<1e-5,"development replay mismatch")
            rows[arm]=dict(status="verified",metric=measured,summary=compact(measured),selected_step=r["selected_step"],parameters=m.count(net),architecture=arch,candidate_sha256=r["candidate_sha256"],receipt_sha256=m.digest(folder/"receipt.json"),resume_sha256=r["resume_sha256"],
                seconds=r["seconds"],cpu_seconds=r["cpu_seconds"],peak_mib=r["peak_mib"],tokens=r["tokens"],target_tokens=r["target_tokens"],candidate_bytes=r["candidate_bytes"],initial_logit_error=r["initial_logit_error"])
            paths[arm]=f
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:rows[arm]=dict(status="unavailable",reason=str(e)[:300])
    winner,reason=choose(rows,base);q.out.mkdir()
    shutil.copyfile(q.parent if winner=="parent" else paths[winner],q.out/"winner.pt")
    decision=dict(format="naroth-praxis-selection-v1",commit=q.commit,run=q.run,winner=winner,reason=reason,parent_sha256=cfg["parent_sha256"],winner_sha256=m.digest(q.out/"winner.pt"),base=base,arms=rows,production_authorized=False)
    m.save(q.out/"selection.json",decision)
    partial=dict(rows);partial.pop("copy",None)
    p.require(choose(partial,base)==("parent","incomplete_matrix"),"missing worker")
    corrupt=dict(rows);corrupt["copy"]={"status":"unavailable","reason":"test corrupt artifact"}
    p.require(choose(corrupt,base)==("parent","incomplete_matrix"),"corrupt worker")
    m.save(q.out/"failure-isolation.json",dict(missing="parent",corrupt="parent",retained=sorted(rows),actual_failure=False))
    print("PRAXIS_SELECT",m.canonical(dict(winner=winner,reason=reason,base=compact(base),arms={k:{x:v for x,v in r.items() if x!="metric"} for k,r in rows.items()},winner_sha256=decision["winner_sha256"])),flush=True)
if __name__=="__main__":main()
