"""Frozen Praxis evaluation; selection is already committed as an artifact."""
import argparse,time
from pathlib import Path
import torch,native
import multiplicity99 as m,multiplicity_eval99 as old,praxis100 as p,cognition_eval97 as v1
import topics

def paired_free(a,b):
    p.require([r["id"] for r in a["details"]]==[r["id"] for r in b["details"]],"free identity")
    return dict(before=a["correct"],after=b["correct"],total=a["total"],wins=sum(not x["correct"] and y["correct"] for x,y in zip(a["details"],b["details"])),losses=sum(x["correct"] and not y["correct"] for x,y in zip(a["details"],b["details"])))
def record(db,decision,report,sha):
    # Canonical per-arm content, independent of timestamps; no secret data.
    with topics.dbopen(db,True) as conn:
        name="Naroth native research";conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",(name,));tid=topics.name_id(conn,name)
        rows=[("Praxis "+decision["run"]+" "+arm,dict(run=decision["run"],source=decision["commit"],parent=decision["parent_sha256"],arm=arm,status=r["status"],candidate=r.get("candidate_sha256"),receipt=r.get("receipt_sha256"),reason=r.get("reason"),summary=r.get("summary"))) for arm,r in sorted(decision["arms"].items())]
        rows.append(("Praxis "+decision["run"],dict(run=decision["run"],winner=decision["winner"],preferred=report["preferred"],evaluation_sha256=sha,parent=report["parent_sha256"],candidate=report["candidate_sha256"],comparison=report["comparison"],free=report["constructive_comparison"],eligibility="review_only")))
        for title,item in rows:
            h=topics.put_blob(conn,m.canonical(item));conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",title,h))
            kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",title,h)).fetchone()[0]
            conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        return topics.checkpoint_in_transaction(conn,tid,"Praxis "+decision["run"],"Review-only native constructive evaluation, including failed experiments.")
def main():
    a=argparse.ArgumentParser()
    for k in ("parent","compose","selection","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("commit","run"):a.add_argument("--"+k,required=True)
    q=a.parse_args();torch.set_num_threads(2);start=time.monotonic();cfg=p.plan()
    d=m.load(q.selection/"selection.json");p.require(d["format"]=="naroth-praxis-selection-v1" and d["run"]==q.run and d["commit"]==q.commit and d["parent_sha256"]==cfg["parent_sha256"] and d["production_authorized"] is False,"selection identity")
    parent,pc=p.load_model(q.parent,cfg["parent_sha256"],"byte");compose,_=p.load_model(q.compose,cfg["compose_sha256"],"byte")
    winner=d["winner"];p.require(winner in (*p.ARMS,"parent"),"winner")
    net,nc=p.load_model(q.selection/"winner.pt",d["winner_sha256"],"copy" if winner=="copy" else "byte")
    p.require(d["winner_sha256"]==(cfg["parent_sha256"] if winner=="parent" else d["arms"][winner]["candidate_sha256"]),"selected hash")
    path=p.ROOT/"praxis/reserve-v4.json";data=m.load(path);v1.validate(data)
    p.require(data["id"]=="naroth-praxis-reserve-v4" and len(data["free"])==48 and len({r["prompt"] for r in data["free"]})==48,"reserve schema")
    p.require(all(sum(r["domain"]==domain and r["family"]==f for r in data["rows"])==8 for domain in data["domains"] for f in range(5)),"reserve family counts")
    for r in data["free"]:
        if "answer" in r:p.require(p.grade(r,r["answer"])["correct"],"reserve target")
    tr,dv=p.datasets();seen={r["prompt"] for group in (tr,dv) for pair in group for r in pair}
    p.require(not seen&{r["prompt"] for r in data["free"]},"constructive exact leakage")
    before=old.broad(parent,data);after=old.broad(net,data);other=old.broad(compose,data);comparison=old.compare(before,after)
    f0=p.summarize(p.generate(parent,data["free"]));f1=p.summarize(p.generate(net,data["free"]));f2=p.summarize(p.generate(compose,data["free"]))
    historical={}
    for filename in ("cognition-broad-v1.json","naroth-broad-reserve-v2.json","multiplicity/reserve-v3.json"):
        h=m.load(p.ROOT/filename);v1.validate(h);b=old.broad(parent,h);c=old.broad(net,h)
        historical[h["id"]]=dict(before=b,after=c,comparison=old.compare(b,c))
    preferred=winner if f1["correct"]>=12 and f1["represented"]>=3 and all(f1["groups"][g]>=f0["groups"][g] for g in ("code","dialogue")) and comparison["family_cluster_bootstrap_95_pp"][1]>=0 else "parent"
    report=dict(format="naroth-praxis-final-v1",benchmark=data["id"],scope=data["scope"],dataset_sha256=m.digest(path),evaluator_sha256=m.digest(Path(__file__)),validator_sha256=m.digest(Path(p.__file__)),native_sha256=m.digest(Path(native.__file__)),selection_sha256=m.digest(q.selection/"selection.json"),parent_sha256=cfg["parent_sha256"],candidate_sha256=d["winner_sha256"],compose_sha256=cfg["compose_sha256"],candidate_architecture=nc.get("architecture","byte"),parameters=m.count(net),parent_parameters=m.count(parent),before=before,after=after,comparison=comparison,compose=other,compose_comparison=old.compare(before,other),free_before=f0,free_after=f1,free_compose=f2,constructive_comparison=paired_free(f0,f1),historical=historical,preferred=preferred,selected=winner,production_authorized=False,installed=False,threads=2,torch=torch.__version__,seconds=time.monotonic()-start)
    q.out.mkdir();m.save(q.out/"evaluation.json",report)
    cp=record(q.out/"waypoints.sqlite",d,report,m.digest(q.out/"evaluation.json"))
    m.save(q.out/"review-status.json",dict(format="naroth-research-observation-v2",run=q.run,phase="review_only",active=False,backend="native-neural",checkpoint_sha256=d["winner_sha256"],parent_sha256=cfg["parent_sha256"],preferred=preferred,selected=winner,benchmark=data["id"],scope=data["scope"],before=before["correct"],after=after["correct"],total=240,free_before=f0["correct"],free_after=f1["correct"],free_total=48,evaluation_sha256=m.digest(q.out/"evaluation.json"),waypoint_checkpoint=cp,observed_at=int(time.time()),production_activated=False))
    compact=lambda x:{k:v for k,v in x.items() if k!="details"}
    print("PRAXIS_FINAL",m.canonical(dict(benchmark=data["id"],dataset_sha256=report["dataset_sha256"],evaluator_sha256=report["evaluator_sha256"],before=before["groups"],after=after["groups"],comparison=comparison,compose=other["groups"],compose_comparison=report["compose_comparison"],free_before=compact(f0),free_after=compact(f1),free_compose=compact(f2),historical={k:dict(before=v["before"]["groups"],after=v["after"]["groups"],comparison=v["comparison"]) for k,v in historical.items()},selected=winner,preferred=preferred,sha256=d["winner_sha256"],parameters=m.count(net),waypoint=cp)),flush=True)
if __name__=="__main__":main()
