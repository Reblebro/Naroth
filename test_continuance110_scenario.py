"""Stateful public observation and generic guard primitives.

Worker-authored exploratory natural diagnostics only; independent contract
must be frozen separately before promoting any runtime-generated repair.
"""
import json,os,tempfile,unittest
from pathlib import Path
import continuance_discovery110 as d
import genesis_cogs105 as g

ROOT=Path(__file__).resolve().parent
BASE="abbf57868a68b5f17503d8d499938df7a13c00cb"
def call(module,api,*args):return dict(module=module,api=api,args=list(args))
def path(p):return dict(path=p)
def scenario(module,api,steps,result,expected,files=None,dirs=None):
    return dict(module=module,api=api,profile=d.SCENARIO,args=[dict(dirs=dirs or [],files=files or {},steps=steps,result=result)],expected=expected)
def spec(scope,deps,rows,goal="Stateful public workflow"):
    return dict(format=d.FORMAT,goal=goal,scope=scope,dependencies=deps,public=rows,attempts=4)
class Scenario(unittest.TestCase):
    def test_contract_and_refusals(self):
        row=scenario("topics","search",[call("topics","create",path("index.db"),"Example"),call("topics","search",path("index.db"),"Example","",1)],[[1]],[[]])
        s=spec(["topics.py"],["waypoints.py","settings.py"],[row])
        c,_=d.contract(ROOT,s,BASE)
        self.assertEqual(c["public"],[row])
        import copy
        for mutate in (
            lambda r:r["args"][0]["steps"][0]["args"].__setitem__(0,path("../index.db")),
            lambda r:r["args"][0]["steps"][0].__setitem__("api","dbopen"),
            lambda r:r["args"][0]["steps"][0]["args"].__setitem__(1,{"ref":[1]}),
            lambda r:r["args"][0]["steps"][0]["args"].__setitem__(0,"/etc/passwd"),
            lambda r:r["args"][0]["result"].__setitem__(0,[0,"__class__","__dict__","x",1,2,3]),
            lambda r:r["args"][0]["steps"][0].__setitem__("module","os"),
        ):
            bad=copy.deepcopy(row);mutate(bad)
            with self.assertRaises(ValueError):d.contract(ROOT,dict(s,public=[bad]),BASE)

    def test_generic_guard_order_and_type(self):
        # Structural unit fixtures are synthetic, not claims of defects.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src="def check(items, limit):\n    if not items: return []\n    if type(limit) is not int or not 1<=limit<=100: raise ValueError('bound')\n    return items[:limit]\n"
            (root/"topics.py").write_text(src)
            c,_=d.contract(root,spec(["topics.py"],[],[dict(module="topics",api="check",args=[[],0],expected={"error":"ValueError"})]),BASE)
            baseline=dict(mask=[False],passed=0,total=1,observed=[[]])
            ops=d.enumerate_ops(root,c,baseline)
            self.assertEqual(ops[0]["kind"],"guard-order")
            changes=d.construct(root,c,c["scope"],[ops[0]],ops);ns={}
            exec(changes["topics.py"],ns)
            with self.assertRaises(ValueError):ns["check"]([],0)
            src="def check(n):\n    if not 1<=n<=100: raise ValueError('bound')\n    return n\n"
            (root/"topics.py").write_text(src)
            c,_=d.contract(root,spec(["topics.py"],[],[dict(module="topics",api="check",args=[True],expected={"error":"ValueError"})]),BASE)
            ops=d.enumerate_ops(root,c,dict(mask=[False],passed=0,total=1,observed=[True]))
            self.assertEqual(ops[0]["kind"],"guard-type")
            changes=d.construct(root,c,c["scope"],[ops[0]],ops);ns={}
            exec(changes["topics.py"],ns)
            with self.assertRaises(ValueError):ns["check"](True)
            self.assertEqual(ns["check"](2),2)

def hosted():
    image=os.environ["NAROTH_W2_IMAGE"]
    # Real public API workflow through the existing unmodified source.
    # Expected relationships come from inherited test_topics.py:
    # explicitly linked topic membership and canonical content retrieval.
    rows=[scenario("topics","search",[call("topics","create",path("index.db"),"Example"),call("topics","register",path("index.db"),"Example",path("project")),call("topics","search",path("index.db"),"Example","witnessPose",5),call("topics","verify",path("index.db"))],[[2,0,"path"],[3,"ok"]],["source.py",True],files={"project/source.py":"def witnessPose(): return 1\n"}),
          scenario("task_memory","show",[call("waypoints","index",path("index.db"),path("project")),call("waypoints","search",path("index.db"),path("project"),"witnessPose"),call("task_memory","create",path("tasks.db"),path("project"),"Find","Understand source"),call("task_memory","save",path("tasks.db"),path("index.db"),{"ref":[2]},"Found","Inspect",[{"ref":[1,0,"revision"]}]),call("task_memory","show",path("tasks.db"),path("index.db"),{"ref":[2]})],[[4,"checkpoints",0,"evidence",0,"indexed_status"]],["same_content"],files={"project/source.py":"def witnessPose(): return 1\n"})]
    c,sources=d.contract(ROOT,spec(["topics.py","task_memory.py"],["waypoints.py","settings.py"],rows),BASE)
    result=d.observe(ROOT,image,c["public"],sources)
    assert result["passed"]==result["total"]==2,result
    assert result["trace"]["format"]==d.TRACE_FORMAT
    print("W2_SCENARIO_HEALTH "+json.dumps(dict(passed=result["passed"],total=result["total"],trace_sha256=g.digest(result["trace"]),source_unchanged=True)),flush=True)

if __name__=="__main__":hosted()
