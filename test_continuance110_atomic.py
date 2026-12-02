"""Hosted Forge witness for a genuinely coupled *synthetic* two-file fault.

This is not a natural source defect, independent holdout, or production update.
Both partials run in the same networkless observer before a joint candidate.
"""
import json,os,tempfile,time
from pathlib import Path
import continuance_discovery110 as d
import genesis_cogs105 as g

BASE="abbf57868a68b5f17503d8d499938df7a13c00cb"
ROOT=Path(__file__).resolve().parent
def main():
    image=os.environ["NAROTH_W2_IMAGE"]
    with tempfile.TemporaryDirectory(prefix="naroth-w2-atomic-") as tmp:
        root=Path(tmp)
        # Both predicates must agree; each half alone still rejects every
        # non-boundary input. A separate healthy zero control stays false.
        sources={"waypoints.py":"import topics\ndef query_terms(n):\n    a=n==2\n    b=topics.bound(n)\n    return a and b and bool(n)\n",
                 "topics.py":"def bound(n):\n    return n==2\n"}
        for p,body in sources.items():(root/p).write_text(body)
        spec=dict(format=d.FORMAT,goal="Both boundaries agree on nonzero non-equal input",scope=sorted(sources),
                  dependencies=[],attempts=3,public=[dict(module="waypoints",api="query_terms",args=[n],expected=v) for n,v in ((0,False),(1,True),(2,False),(3,True))])
        out=d.search(root,spec,BASE,image)
        assert out["baseline"]["passed"]==1 and out["baseline"]["total"]==4
        assert out["causal"]["reachable"]==[["topics.py","bound"]]
        assert out["status"]=="public_candidate" and len(out["attempts"])==3
        assert out["selected"]["scope"]==sorted(sources)
        a,b,c=out["attempts"];assert len(a["operations"])==len(b["operations"])==1 and len(c["operations"])==2
        assert a["status"]==b["status"]=="rejected" and c["status"]=="public-pass"
        assert a["observation"]["passed"]==b["observation"]["passed"]==2
        assert a["observation"]["mask"]==b["observation"]["mask"]==[True,False,True,False]
        assert c["observation"]["passed"]==4
        assert set(c["operations"])=={a["operations"][0],b["operations"][0]}
        assert c["partials"]==out["selected"]["partial_witnesses"]
        assert c["partials"]["individually_failed"] and c["partials"]["shared_failed_trace"]
        assert all((root/p).read_text()==s for p,s in sources.items())
        # The same candidate universe under two attempts cannot produce an
        # untested joint edit; it must abstain even when both partials improve.
        short=d.search(root,dict(spec,attempts=2),BASE,image)
        assert short["status"]=="abstained" and short["selected"] is None
        assert len(short["attempts"])==2 and all(len(x["operations"])==1 for x in short["attempts"])
        receipt=dict(format="naroth-w2-atomic-pair-fixture-v1",synthetic=True,independent=False,
                     source_unchanged=True,baseline=1,partial_a=2,partial_b=2,joint=4,total=4,
                     attempts=3,short_budget_abstained=True,trace=out["causal"],
                     partial_witnesses=c["partials"],result_sha256=g.digest(out),
                     production_authorized=False)
        dest=ROOT/"w2-evidence";dest.mkdir(exist_ok=True)
        (dest/"atomic-pair.json").write_text(g.canonical(dict(receipt=receipt,result=out,short=short))+"\n")
        print("W2_ATOMIC_PAIR "+json.dumps(receipt,sort_keys=True),flush=True)
if __name__=="__main__":main()
