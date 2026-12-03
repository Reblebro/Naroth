"""Final-only evaluation of a frozen selection. No optimization or selection here."""
import argparse,json,random,time
from pathlib import Path
import torch,native
import multiplicity99 as m
import cognition_eval97 as old
import topics

ROOT=Path(__file__).resolve().parent
RESERVE=ROOT/"multiplicity/reserve-v3.json"

def validate(data):
    m.require(data["id"]=="naroth-multiplicity-reserve-v3","reserve ID")
    rows=old.validate(data)
    m.require(all(sum(r["domain"]==d and r["family"]==f for r in rows)==8 for d in data["domains"] for f in range(5)),"family counts")
    free=data["free"]
    m.require(len(free)==48 and len({r["id"] for r in free})==48 and len({r["prompt"] for r in free})==48,"free count")
    return rows,free

@torch.inference_mode()
def broad(net,data):
    net.eval();results=[]
    for row in data["rows"]:
        ids=[native.BOS]+native.encode(row["prompt"])
        m.require(len(ids)<=net.config["context"],"unexpected truncation")
        z=net.last_logits(torch.tensor([ids]))[0,[ord(x) for x in "ABCD"]]
        m.require(bool(torch.isfinite(z).all()),"nonfinite inference")
        guess=int(z.argmax())
        results.append(dict(id=row["id"],domain=row["domain"],family=row["family"],guess=guess,correct=guess==row["answer"]))
    return dict(correct=sum(x["correct"] for x in results),total=len(results),groups={d:sum(x["correct"] for x in results if x["domain"]==d) for d in data["domains"]},rows=results)

def compare(a,b,cluster=True):
    m.require([r["id"] for r in a["rows"]]==[r["id"] for r in b["rows"]],"task identity mismatch")
    deltas=[int(y["correct"])-int(x["correct"]) for x,y in zip(a["rows"],b["rows"])]
    groups={}
    for r,v in zip(a["rows"],deltas):groups.setdefault(r["domain"],{}).setdefault(r["family"],[]).append(v)
    rng=random.Random(990607);boot=[]
    for _ in range(4000):
        value=0
        for families in groups.values():
            vals=list(families.values())
            value+=sum(sum(rng.choice(vals)) for _ in vals) if cluster else sum(rng.choice([x for g in vals for x in g]) for _ in range(sum(map(len,vals))))
        boot.append(value/len(deltas)*100)
    boot.sort()
    return dict(before=a["correct"],after=b["correct"],total=len(deltas),delta_pp=sum(deltas)/len(deltas)*100,
      relative=sum(deltas)/a["correct"]*100 if a["correct"] else None,wins=deltas.count(1),losses=deltas.count(-1),
      family_cluster_bootstrap_95_pp=[boot[100],boot[3899]],gain_established=boot[100]>0,
      families=sum(len(x) for x in groups.values()))

def record(db,decision,report,receipt_sha):
    # Only compact content-addressed evidence, never an executable prompt.
    title="Multiplicity "+decision["run"]
    with topics.dbopen(db,True) as conn:
        name="Naroth native research"
        conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",(name,))
        tid=topics.name_id(conn,name)
        for arm,row in sorted(decision["arms"].items()):
            body=m.canonical(dict(run=decision["run"],strategy=arm,source=decision["commit"],parent=decision["parent_sha256"],
              status=row["status"],candidate=row.get("candidate_sha256"),receipt=row.get("receipt_sha256"),reason=row.get("reason"),summary=row.get("summary")))
            h=topics.put_blob(conn,body);label=title+" "+arm
            conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",label,h))
            kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",label,h)).fetchone()[0]
            conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        body=m.canonical(dict(run=decision["run"],winner=decision["winner"],candidate=decision["winner_sha256"],parent=decision["parent_sha256"],
             report_sha256=receipt_sha,comparison=report["comparison"],eligibility="review_only",preferred=report["preferred"]))
        h=topics.put_blob(conn,body)
        conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",title,h))
        kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",title,h)).fetchone()[0]
        conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        return topics.checkpoint_in_transaction(conn,tid,title,"Preserve exact research lineage and negative results; no activation authority.")

def main():
    p=argparse.ArgumentParser()
    for k in ("parent","selection","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--commit",required=True);p.add_argument("--run",required=True);a=p.parse_args()
    torch.set_num_threads(2);start=time.monotonic()
    d=m.load(a.selection/"selection.json");m.require(d["format"]=="naroth-selection-v1" and d["commit"]==a.commit and d["run"]==a.run and d["production_authorized"] is False,"selection lineage")
    winner=a.selection/"winner.pt";parent,pc=m.model(a.parent,m.plan()["parent_sha256"],2)
    m.require(d["parent_sha256"]==m.digest(a.parent),"parent hash")
    depth=4 if d["winner"]=="depth" else 2
    m.require(d["winner"] in (*m.ARMS,"parent"),"winner identity")
    child,cc=m.model(winner,d["winner_sha256"],depth)
    if d["winner"]=="parent":m.require(d["winner_sha256"]==d["parent_sha256"],"fallback hash")
    else:m.require(d["arms"][d["winner"]]["candidate_sha256"]==d["winner_sha256"],"selected artifact hash")
    data=m.load(RESERVE);_,free=validate(data)
    before=broad(parent,data);after=broad(child,data);comp=compare(before,after)
    f0=m.free_score(parent,free);f1=m.free_score(child,free)
    historic={}
    for path in (ROOT/"cognition-broad-v1.json",ROOT/"naroth-broad-reserve-v2.json"):
        h=m.load(path);old.validate(h);b=broad(parent,h);c=broad(child,h)
        historic[h["id"]]=dict(before=b,after=c,comparison=compare(b,c))
    # Conservative preference: retain parent unless the fresh broad gain
    # clears uncertainty and independent code/dialogue retention is preserved.
    preferred=d["winner"] if comp["gain_established"] and f1["correct"]>=f0["correct"] and all(f1["groups"][g]>=f0["groups"][g] for g in ("code","dialogue")) else "parent"
    report=dict(format="naroth-final-evaluation-v1",benchmark=data["id"],dataset_sha256=m.digest(RESERVE),
      evaluator_sha256=m.digest(Path(__file__)),validator_sha256=m.digest(Path(m.__file__)),native_sha256=m.digest(Path(native.__file__)),
      selection_sha256=m.digest(a.selection/"selection.json"),parent_sha256=m.digest(a.parent),candidate_sha256=m.digest(winner),
      parent_config=parent.config,candidate_config=child.config,parent_parameters=m.count(parent),candidate_parameters=m.count(child),
      torch=torch.__version__,threads=2,scope=data["scope"],before=before,after=after,comparison=comp,
      free_before=f0,free_after=f1,historical=historic,preferred=preferred,selection=d["winner"],
      seconds=time.monotonic()-start,production_authorized=False,installed=False)
    a.out.mkdir();m.save(a.out/"evaluation.json",report)
    cp=record(a.out/"waypoints.sqlite",d,report,m.digest(a.out/"evaluation.json"))
    m.save(a.out/"review-status.json",dict(format="naroth-research-observation-v1",run=a.run,phase="review_only",active=False,
      parent_sha256=report["parent_sha256"],candidate_sha256=report["candidate_sha256"],winner=d["winner"],preferred=preferred,
      benchmark=data["id"],before=before["correct"],after=after["correct"],total=240,free_before=f0["correct"],free_after=f1["correct"],
      evaluation_sha256=m.digest(a.out/"evaluation.json"),waypoint_checkpoint=cp,observed_at=int(time.time()),production_activated=False))
    print("FINAL99",m.canonical(dict(benchmark=data["id"],before=before["groups"],after=after["groups"],comparison=comp,
      free_before={k:v for k,v in f0.items() if k!="details"},free_after={k:v for k,v in f1.items() if k!="details"},
      historical={k:dict(before=v["before"]["groups"],after=v["after"]["groups"],comparison=v["comparison"]) for k,v in historic.items()},
      selected=d["winner"],preferred=preferred,checkpoint_sha256=report["candidate_sha256"],parameters=report["candidate_parameters"],waypoint=cp)),flush=True)
if __name__=="__main__":main()
