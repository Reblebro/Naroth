"""Recover original evidence and preflight actual native parent before dispatch."""
import argparse,json,time
from pathlib import Path
import torch,native,multiplicity99 as m,praxis100 as p,cognition_train97 as prev
def main():
    a=argparse.ArgumentParser();a.add_argument("--archive",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--commit",required=True);a.add_argument("--run",required=True);q=a.parse_args()
    torch.set_num_threads(2);cfg=p.plan();parent,_=p.load_model(q.archive/"parent/candidate.pt",cfg["parent_sha256"],"byte");compose,_=p.load_model(q.archive/"compose/candidate.pt",cfg["compose_sha256"],"byte")
    tr,dv=p.datasets();_,_,cd,_=m.datasets();_,rv=prev.replay_rows(p.ROOT/"retrieval-train.jsonl")
    base=p.development(parent,dv,cd,rv);other=p.development(compose,dv,cd,rv)
    old=m.load(q.archive/"final/evaluation.json");old_dev=m.load(q.archive/"compose/receipt.json")["selected"]["free"]["details"]
    def diversity(rows):
        return {f:dict(unique=len({r["answer"] for r in rows if r["family"]==f}),total=sum(r["family"]==f for r in rows),budget=sum(r["family"]==f and r["stop"]=="budget" for r in rows)) for f in p.FAMILIES}
    q.out.mkdir()
    for arm in p.ARMS:m.save(q.out/(arm+".json"),p.manifest(arm,q.commit,q.run))
    receipt=dict(format="naroth-praxis-diagnosis-v1",parent_sha256=cfg["parent_sha256"],compose_sha256=cfg["compose_sha256"],train=p.dataset_stats(tr),dev=p.dataset_stats(dv),parent=base,compose=other,
      historical_compose_dev=diversity(old_dev),historical_compose_final=diversity(old["free_after"]["details"]),
      tokenizer=dict(vocab=native.VOCAB,bytes_per_ascii_character=1,roundtrip=native.decode(native.encode("x*3+2 café λ"))=="x*3+2 café λ"),
      max_prompt_bytes=max(len(native.encode(r["prompt"])) for pair in tr+dv for r in pair),scope="actual generated behavior and answer distributions; no inference about private thoughts")
    m.save(q.out/"diagnosis.json",receipt)
    print("PRAXIS_PLAN",m.canonical({k:v for k,v in receipt.items() if k not in ("parent","compose")}|{"parent":{k:v for k,v in base.items() if k!="details"},"compose":{k:v for k,v in other.items() if k!="details"}}),flush=True)
if __name__=="__main__":main()
