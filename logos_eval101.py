"""Logos frozen broad/constructive comparison, no model selection from final answers."""
import argparse,time
from pathlib import Path
import torch,native,logos101 as l,praxis100 as p,multiplicity99 as m,multiplicity_eval99 as old,cognition_eval97 as v1
import topics
def reverse(data):
    rows=[]
    for r in data["rows"]:
        opts=r["options"][::-1];prompt=r["prompt"].rsplit("\n",2)[0]+"\n"+" ".join("ABCD"[i]+")"+x for i,x in enumerate(opts))+"\nAnswer:"
        rows.append(dict(r,prompt=prompt,options=opts,answer=3-r["answer"]))
    return dict(data,rows=rows)
def main():
    a=argparse.ArgumentParser()
    for k in ("preferred","parent","selection","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("commit","run"):a.add_argument("--"+k,required=True)
    q=a.parse_args();torch.set_num_threads(2);start=time.monotonic();cfg=l.plan()
    d=m.load(q.selection/"selection.json");l.require(d["format"]=="logos-selection-v1" and d["run"]==q.run and d["commit"]==q.commit and d["parent_sha256"]==cfg["parent"] and d["production_authorized"] is False,"selection")
    l.require(d["winner_sha256"]==(cfg["parent"] if d["winner"]=="parent" else d["arms"][d["winner"]]["candidate_sha256"]),"winner")
    baseline,bc=l.load(q.preferred,cfg["preferred"]);parent,pc=l.load(q.parent,cfg["parent"]);net,nc=l.load(q.selection/"winner.pt",d["winner_sha256"])
    path=l.ROOT/"logos/reserve-v5.json";data=m.load(path);v1.validate(data);l.require(data["id"]=="naroth-logos-reserve-v5" and len(data["free"])==48 and len({r["prompt"] for r in data["free"]})==48,"reserve schema")
    l.require(all(sum(r["domain"]==name and r["family"]==f for r in data["rows"])==8 for name in data["domains"] for f in range(5)),"family size")
    tr,dv=l.datasets();seen={r["prompt"] for group in (tr,dv) for pair in group for r in pair}
    l.require(not seen&{r["prompt"] for r in data["free"]},"exact overlap")
    for r in data["free"]:
        if "answer" in r:l.require(l.grade(r,r["answer"])["correct"],"reference target")
    scores={};rev=reverse(data)
    for name,model in (("v98",baseline),("praxis",parent),("logos",net)):
        choice=old.broad(model,data);permuted=old.broad(model,rev)
        free=p.summarize(l.generate(model,data["free"]))
        paired=sum(x["correct"] and y["correct"] for x,y in zip(choice["rows"],permuted["rows"]))
        scores[name]=dict(choice=choice,free=free,reversed=permuted,paired_correct=paired)
    comparisons={name:old.compare(scores[name]["choice"],scores["logos"]["choice"]) for name in ("v98","praxis")}
    historical={}
    for name in ("cognition-broad-v1.json","naroth-broad-reserve-v2.json","multiplicity/reserve-v3.json","praxis/reserve-v4.json"):
        h=m.load(l.ROOT/name);v1.validate(h);b=old.broad(baseline,h);c=old.broad(net,h);historical[h["id"]]=dict(before=b,after=c,comparison=old.compare(b,c))
    free=scores["logos"]["free"];gate=free["correct"]>=18 and all(free["groups"][f]>0 for f in ("construction","code","planning")) and comparisons["v98"]["family_cluster_bootstrap_95_pp"][1]>=0 and all(v["comparison"]["after"]>=v["comparison"]["before"]-12 for v in historical.values())
    # Repair acceptance is separately established. Never authorize operational preference here.
    report=dict(format="logos-final-v1",benchmark=data["id"],scope=data["scope"],dataset_sha256=m.digest(path),evaluator_sha256=m.digest(Path(__file__)),validator_sha256=m.digest(Path(l.__file__)),selection_sha256=m.digest(q.selection/"selection.json"),preferred_sha256=cfg["preferred"],parent_sha256=cfg["parent"],candidate_sha256=d["winner_sha256"],selected=d["winner"],preferred="v98",constructive_and_retention_gate=gate,repair_gate="separate_required",scores=scores,comparisons=comparisons,historical=historical,parameters=m.count(net),seconds=time.monotonic()-start,threads=2,torch=torch.__version__,production_authorized=False,installed=False)
    q.out.mkdir();m.save(q.out/"evaluation.json",report)
    # Store compact provenance and summary, not reserve prompts/answers.
    with topics.dbopen(q.out/"waypoints.sqlite",True) as conn:
        name="Naroth native research";conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",(name,));tid=topics.name_id(conn,name)
        items=[("Logos "+q.run+" "+a,dict(run=q.run,source=q.commit,parent=cfg["parent"],arm=a,status=r["status"],candidate=r.get("candidate_sha256"),receipt=r.get("receipt_sha256"),summary=r.get("summary"),reason=r.get("reason"))) for a,r in sorted(d["arms"].items())]
        items.append(("Logos "+q.run,dict(run=q.run,source=q.commit,preferred=cfg["preferred"],candidate=d["winner_sha256"],evaluation_sha256=m.digest(q.out/"evaluation.json"),comparisons=comparisons,constructive={k:v["free"]["correct"] for k,v in scores.items()},review_only=True)))
        for title,item in items:
            digest=topics.put_blob(conn,m.canonical(item));conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",title,digest))
            kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",title,digest)).fetchone()[0];conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        cp=topics.checkpoint_in_transaction(conn,tid,"Logos "+q.run,"Review-only native relational research.")
    m.save(q.out/"review-status.json",dict(format="naroth-research-observation-v3",run=q.run,phase="review_only",active=False,backend="native-neural",candidate_sha256=d["winner_sha256"],parent_sha256=cfg["parent"],preferred_sha256=cfg["preferred"],selected=d["winner"],benchmark=data["id"],scope=data["scope"],scores={k:dict(choice=v["choice"]["correct"],total=240,free=v["free"]["correct"],free_total=48) for k,v in scores.items()},evaluation_sha256=m.digest(q.out/"evaluation.json"),observed_at=int(time.time()),waypoint_checkpoint=cp,production_activated=False))
    print("LOGOS_FINAL",m.canonical(dict(benchmark=data["id"],dataset_sha256=report["dataset_sha256"],evaluator_sha256=report["evaluator_sha256"],sha=d["winner_sha256"],selected=d["winner"],parameters=m.count(net),comparisons=comparisons,gate=gate,scores={k:dict(choice=v["choice"]["groups"],correct=v["choice"]["correct"],paired=v["paired_correct"],free={a:b for a,b in v["free"].items() if a!="details"}) for k,v in scores.items()},historical={k:v["comparison"] for k,v in historical.items()},waypoint=cp)),flush=True)
if __name__=="__main__":main()
