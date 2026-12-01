"""Final reserve only after separate frozen selection. No training."""
import argparse,time
from pathlib import Path
import torch,native,praxis100 as p,multiplicity99 as m,multiplicity_eval99 as b,cognition_eval97 as old
import autogenesis_reserve104 as v
def main():
    a=argparse.ArgumentParser()
    for k in ("v98","copy","selection","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--commit",required=True);a.add_argument("--run",required=True);q=a.parse_args();torch.set_num_threads(2);start=time.monotonic()
    cfg=m.load(v.ROOT/"autogenesis/structured-plan.json");d=m.load(q.selection/"selection.json")
    m.require(d["source"]==q.commit and d["run"]==q.run and d["production_authorized"] is False,"selection identity")
    data=v.validate();models=[("v98",q.v98,cfg["preferred_sha256"]),("copy",q.copy,cfg["parent_sha256"]),("selected",q.selection/"winner.pt",d["sha"])]
    scores={};history={}
    for name,path,sha in models:
        net,_=p.load_model(path,sha);choice=b.broad(net,data);raw=p.generate(net,data["free"])
        for r in raw:r["correct"]=bool(r["correct"] and r["stop"]!="budget")
        scores[name]=dict(sha=sha,parameters=m.count(net),choice=choice,free=p.summarize(raw))
        hist={}
        for f in ("cognition-broad-v1.json","naroth-broad-reserve-v2.json","multiplicity/reserve-v3.json","praxis/reserve-v4.json"):
            h=m.load(v.ROOT/f);old.validate(h);hist[h["id"]]=b.broad(net,h)
        history[name]=hist
    comparison={k:b.compare(scores[k]["choice"],scores["selected"]["choice"]) for k in ("v98","copy")}
    retention={k:b.compare(history["v98"][k],history["selected"][k]) for k in history["v98"]}
    result=dict(format="autogenesis-final-v1",benchmark=data["id"],dataset=m.digest(v.RESERVE),validator=m.digest(Path(v.__file__)),evaluator=m.digest(Path(__file__)),selection=m.digest(q.selection/"selection.json"),source=q.commit,run=q.run,winner=d["winner"],preferred="v98",production_authorized=False,scope=data["scope"],scores=scores,comparison=comparison,retention=retention,historical=history,threads=2,torch=torch.__version__,temperature=0,answer_budget=40,seconds=time.monotonic()-start)
    q.out.mkdir();m.save(q.out/"evaluation.json",result);print("EDIT_FINAL",m.canonical(dict(benchmark=data["id"],winner=d["winner"],comparison=comparison,retention=retention,scores={k:dict(sha=x["sha"],parameters=x["parameters"],choice=x["choice"]["correct"],domains=x["choice"]["groups"],free={a:c for a,c in x["free"].items() if a!="details"}) for k,x in scores.items()})),flush=True)
if __name__=="__main__":main()
