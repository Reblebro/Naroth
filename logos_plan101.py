import argparse,time
from pathlib import Path
import torch,native,praxis100 as p,multiplicity99 as m,logos101 as l
def main():
    a=argparse.ArgumentParser()
    for k in ("parent","preferred","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("commit","run"):a.add_argument("--"+k,required=True)
    q=a.parse_args();torch.set_num_threads(2);cfg=l.plan()
    parent,_=l.load(q.parent,cfg["parent"]);l.load(q.preferred,cfg["preferred"])
    tr,dv=l.datasets();q.out.mkdir();stats=dict(train=p.dataset_stats(tr),dev=p.dataset_stats(dv),max_prompt_bytes=max(len(native.encode(r["prompt"])) for pair in tr+dv for r in pair))
    for arm in l.ARMS:m.save(q.out/(arm+".json"),l.manifest(arm,q.commit,q.run))
    m.save(q.out/"curriculum.json",stats);print("LOGOS_PLAN",m.canonical(stats),flush=True)
if __name__=="__main__":main()
