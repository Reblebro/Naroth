"""Restore an actual mid-worker checkpoint in a new process and compare trajectories."""
import argparse,shutil
from pathlib import Path
import torch,logos101 as l,multiplicity99 as m
def main():
    a=argparse.ArgumentParser();a.add_argument("--original",type=Path,required=True);a.add_argument("--resumed",type=Path,required=True);a.add_argument("--out",type=Path,required=True);q=a.parse_args()
    x,c=l.load(q.original/"resume.pt");y,b=l.load(q.resumed/"resume.pt")
    def equal(x,y):
        if torch.is_tensor(x):return torch.is_tensor(y) and torch.equal(x,y)
        if type(x)!=type(y):return False
        if isinstance(x,dict):return set(x)==set(y) and all(equal(x[k],y[k]) for k in x)
        if isinstance(x,(tuple,list)):return len(x)==len(y) and all(equal(a,b) for a,b in zip(x,y))
        return x==y
    fields=("model","optimizer","rng","torch_rng","updates","tokens","targets","positions")
    results={k:equal(c[k],b[k]) for k in fields}
    results["selected"]=c["selected"]==b["selected"];results["selected_metrics"]=l.stable(c["best"])==l.stable(b["best"])
    l.require(all(results.values()),"resume trajectory mismatch")
    m.save(q.out,dict(format="logos-resume-witness-v1",restored_at=300,completed=900,results=results,original_sha256=m.digest(q.original/"resume.pt"),resumed_sha256=m.digest(q.resumed/"resume.pt")))
    print("LOGOS_RESUME",m.canonical(results),flush=True)
if __name__=="__main__":main()
