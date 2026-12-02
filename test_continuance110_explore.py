"""Bounded exploratory differential observations on existing Naroth APIs.

No candidate generation, no inferred acceptance. The observer is supplied
the same exact source snapshot for every case. Only the reported public
behavior is evidence; a separate judge must freeze legitimate requirements.
"""
import json,os,tempfile,unittest
from pathlib import Path
import continuance_discovery110 as d
import genesis_cogs105 as g,genesis_edits105 as e
from test_continuance110_scenario import ROOT,BASE,call,path,scenario,spec

def row(limit):
    return scenario("topics","search",
        [call("topics","create",path("index.db"),"Example"),
         call("topics","search",path("index.db"),"Example","",limit),
         call("topics","search",path("index.db"),"Example","needle",limit)],
        [[1],[2]],None)

def task_row(limit):
    return scenario("task_memory","show",
        [call("task_memory","create",path("tasks.db"),path("project"),"Example","Observe validation"),
         call("task_memory","show",path("tasks.db"),path("index.db"),{"ref":[0]},limit)],
        [[1]],None,dirs=["project"])

def retrieval_row(prefix):
    return scenario("topics","search",
        [call("topics","create",path("index.db"),"Example"),
         call("topics","register",path("index.db"),"Example",path("project")),
         call("waypoints","search",path("index.db"),path("project"),prefix+" witnessPose"),
         call("topics","search",path("index.db"),"Example",prefix+" witnessPose")],
        [[2],[3]],None,files={"project/source.py":"def witnessPose(): return 1\n"})

class Preflight(unittest.TestCase):
    def test_exact_duplicate_and_invalid_syntax_do_not_consume_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src="def check(n):\n    return n > 2\n";(root/"waypoints.py").write_text(src)
            s=spec(["waypoints.py"],[],[dict(module="waypoints",api="check",args=[2],expected=True)])
            c,sources=d.contract(root,s,BASE)
            node=__import__("ast").parse(src).body[0].body[0].value
            a=e.operation("waypoints.py",src,node,"n >= 2","comparison")
            b=e.operation("waypoints.py",src,node,"n >= 2","sequence-order")
            bad=e.operation("waypoints.py",src,node,"n >= (","comparison")
            baseline=dict(mask=[False],passed=0,total=1,observed=[False])
            ranked=d.rank_transactions(d.transactions([a,b,bad]),c,baseline,[])
            admitted,rejected=d.preflight_plans(root,c,sources,ranked,[a,b,bad])
            self.assertEqual([x[0] for x in admitted],[[a]])
            self.assertEqual([x["status"] for x in rejected],["exact-duplicate","invalid-syntax"])
            self.assertEqual(rejected[0]["equivalent_operation"],a["id"])
            self.assertEqual((root/"waypoints.py").read_text(),src)

def hosted():
    image=os.environ["NAROTH_W2_IMAGE"];limits=[1,0,-1,101,True,1.0,1.5,None]
    rows=[row(x) for x in limits]+[task_row(x) for x in limits]
    s=spec(["topics.py","task_memory.py"],["waypoints.py","settings.py"],rows)
    c,sources=d.contract(ROOT,s,BASE);obs=d.observe(ROOT,image,rows,sources)
    def summarize(v):
        if type(v) is dict and "error" in v:return {"error":v["error"]}
        if type(v) is dict and "checkpoints" in v:return {"checkpoints":len(v["checkpoints"])}
        if type(v) is list:return {"results":len(v)}
        return {"type":type(v).__name__}
    findings=[]
    for i,x in enumerate(limits):
        a,b=obs["observed"][i];t=obs["observed"][i+len(limits)][0]
        findings.append(dict(limit=x,limit_type=type(x).__name__,topic_empty=summarize(a),topic_nonempty=summarize(b),task_show=summarize(t)))
    # Actual retrieval behavior with bounded prefixes. Do not label a
    # divergence a defect until an independent requirement is frozen.
    prefixes=["","noise "*16,("x"*129+" ")*16]
    rows=[retrieval_row(p) for p in prefixes]
    c,sources=d.contract(ROOT,spec(["topics.py"],["waypoints.py","settings.py"],rows),BASE)
    second=d.observe(ROOT,image,rows,sources)
    retrieval=[dict(prefix=k,waypoint_results=len(a) if type(a) is list else None,topic_results=len(b) if type(b) is list else None) for k,(a,b) in zip(("ordinary","repeated-short","repeated-long"),second["observed"])]
    evidence=dict(format="naroth-singularity-exploratory-v1",source_hashes=sources,validation=findings,retrieval=retrieval,
                  source_unchanged=True,independent=False,production_authorized=False)
    dest=ROOT/"w2-evidence";dest.mkdir(exist_ok=True)
    (dest/"exploratory.json").write_text(g.canonical(evidence)+"\n")
    print("W2_EXPLORATORY "+json.dumps(evidence,sort_keys=True),flush=True)
if __name__=="__main__":hosted()
