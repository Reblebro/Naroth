"""Frozen comparison: exact equality, same CPU/backend, independent new processes.
Timing measurements are not state; selection and all discrete decisions must match.
"""
import argparse,torch
from pathlib import Path
import logos101 as l,multiplicity99 as m
def main():
    p=argparse.ArgumentParser()
    for k in ("original","resumed","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();_,x=l.load(a.original/"resume.pt");_,y=l.load(a.resumed/"resume.pt")
    differences=[]
    def eq(a,b,path):
        if torch.is_tensor(a):
            same=torch.is_tensor(b) and torch.equal(a,b)
            if not same and torch.is_tensor(b) and a.shape==b.shape:
                differences.append(dict(path=path,max_abs=float((a.double()-b.double()).abs().max())))
            return same
        if type(a)!=type(b):return False
        if isinstance(a,dict):
            if set(a)!=set(b):return False
            return all([eq(a[k],b[k],path+"/"+str(k)) for k in a])
        if isinstance(a,(list,tuple)):return len(a)==len(b) and all([eq(v,w,path+"/"+str(i)) for i,(v,w) in enumerate(zip(a,b))])
        return a==b
    fields=("model","optimizer","rng","torch_rng","updates","tokens","targets","positions","trace","selected")
    results={k:eq(x[k],y[k],k) for k in fields}
    results["selected_metrics"]=l.stable(x["best"])==l.stable(y["best"])
    report=dict(format="logos-exact-resume-same-host-v1",tolerance=0,results=results,differences=differences[:32],pass_gate=all(results.values()),original=m.digest(a.original/"resume.pt"),resumed=m.digest(a.resumed/"resume.pt"),scope="same hosted CPU, deterministic algorithms, no MKLDNN; not cross-hardware equivalence")
    m.save(a.out,report);print("ASCENSION_RESUME",m.canonical(report),flush=True);l.require(report["pass_gate"],"exact resume mismatch")
if __name__=="__main__":main()
