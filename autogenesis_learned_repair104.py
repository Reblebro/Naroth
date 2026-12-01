"""Real learned structured output on the prior natural-source defects.
No training on their contracts. Native output is translated mechanically only.
Independent public/held-out and whole-source regression reuse Autogenesis.
"""
import argparse,time
from pathlib import Path
import torch,praxis100 as p
import autogenesis_train104 as t,autogenesis_worker104 as w,autogenesis_edits104 as e,autogenesis_contract104 as policy,autogenesis_ledger104 as l,self_develop96 as d
SHA="82dd6a8e06c9da6c71f5454f99948f09b2f98dd32b94e77e497aeea9c83fa1dd"
PROMPTS={
"revision-validity":("head and scale_head must both be valid lowercase Git hex IDs, length 40 or 64.","Check that head and scale_head are both well-formed Git hashes."),
"frame-buildid-integrity":("Reject duplicate or malformed BuildId: markers in suffix; builds holds valid IDs.","True when suffix contains duplicate BuildId: or an invalid marker. Valid matches: builds."),
"cpu-quota-validity":("q,p numeric strings or max. Positive quota and period: ceil(q/p) clamped 1..affinity; else affinity.","Compute CPU budget from q and p, ignoring negative values; at least 1, at most affinity.")
}
def main():
    a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--model",type=Path,required=True);a.add_argument("--image",required=True);a.add_argument("--out",type=Path,required=True);q=a.parse_args()
    torch.set_num_threads(2);net,ck=p.load_model(q.model,SHA);l.require(ck["arm"]=="structured" and ck["source"]=="94aed1293fcc8491dc4a9ad21f25768238d8cf3f","training provenance")
    base=d.oid(q.repo);l.require(d.clean(q.repo),"clean source");rows=[]
    for c in policy.CONTRACTS:
        public=w.observe(q.repo,q.image,c);l.require(public["status"]=="failed","defect not reproduced");src=w.source(q.repo,c.path).decode();candidates=[]
        for s in PROMPTS[c.id]:
            prompt=s+" Edit DSL:";budget=min(64,net.config["context"]-len(prompt.encode())-1);start=time.monotonic();raw,stop,n=w.generate(net,prompt,budget)
            r=dict(backend="native-structured-trained",representation="prefix-edit-DSL",raw=raw,prompt=prompt,checkpoint=SHA,stop=stop,tokens=n,seconds=time.monotonic()-start)
            try:
                l.require(stop!="budget","unterminated output")
                expr=t.convert(raw,set(c.names));_,patch=e.decode(src,c,expr);r.update(expression=expr,patch=patch,patch_sha256=d.digest(patch.encode()),status="proposed")
            except (ValueError,SyntaxError,TypeError) as ex:r.update(status="invalid",reason=str(ex)[:200])
            candidates.append(r)
        result=w.evaluate(q,c,dict(base=base),candidates)
        rows.append(dict(target=c.id,baseline=public,proposals=candidates,evaluation=result))
    l.require(d.clean(q.repo) and d.oid(q.repo)==base,"source unchanged")
    d.atomic(q.out,dict(format="autogenesis-learned-real-repair-v1",source=base,model=SHA,rows=rows,production_authorized=False))
    print("LEARNED_REAL_REPAIR",l.canonical([dict(target=r["target"],outputs=[dict(raw=p["raw"],status=p["status"],reason=p.get("reason")) for p in r["proposals"]],results=r["evaluation"]["results"]) for r in rows]),flush=True)
if __name__=="__main__":main()
