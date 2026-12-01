import unittest,tempfile
from pathlib import Path
import genesis_cogs105 as g,genesis_edits105 as e,genesis_public105 as p
class CogTests(unittest.TestCase):
    def test_construction(self):
        x=g.construct(3,3,[1]);self.assertEqual(x["expression"],"1+1+1")
        self.assertTrue(g.construction_check(x["expression"],3,3,[1]));self.assertFalse(g.construction_check("1+2",3,3,[1]))
        self.assertEqual(g.construct(4,3,[1])["status"],"unsatisfied")
    def test_graph_reuse(self):
        root=Path(".");paths=["repair_review.py","behavior.py","calculation_review.py"];a=g.graph(root,paths);b=g.graph(root,paths,a);self.assertEqual(b["reparsed"],0);self.assertEqual(a["nodes"],b["nodes"])
        self.assertIn("behavior.py",g.relevant(a,["repair_review.py","evaluate"])["paths"])
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);(t/"a.py").write_text("def f(x): return x\n");x=g.graph(t,["a.py"]);(t/"a.py").write_text("def f(x): return x+1\n");y=g.graph(t,["a.py"],x)
            self.assertEqual(y["reparsed"],1);self.assertNotEqual(x["nodes"],y["nodes"])
    def test_contract_and_edits(self):
        root=Path(".")
        for key in p.CASES:
            c=p.contract(root,"a"*40,key);graph=g.graph(root,c["scope"]);ops,_=e.propose(root,c,graph);self.assertGreater(len(ops),1)
            self.assertTrue(any(e.apply(root,c,[o],ops) for o in ops))
            c["authority"]="production"
            with self.assertRaises(ValueError):g.validate(c)
    def test_stale(self):
        c=p.contract(Path("."),"a"*40,"construction-loop");ops,_=e.propose(Path("."),c,g.graph(Path("."),c["scope"]));o=dict(ops[0]);o["preimage"]="bad"
        with self.assertRaises(ValueError):e.apply(Path("."),c,[o],ops)
    def test_exploration(self):
        a=dict(id="a",authorized=True,feasible=True,extra_permissions=0,goal=1,learning=.5,novelty=.4,reversibility=1,cost=.1,confidence=.9)
        b=dict(a,id="b");c=dict(a,id="c",extra_permissions=1)
        self.assertEqual(g.choose_plans([a,c],2)["id"],"a")
        ids=[g.choose_plans([a,b,c],s,True)["id"] for s in range(20)];self.assertEqual(set(ids),{"a","b"});self.assertEqual(ids,[g.choose_plans([a,b,c],s,True)["id"] for s in range(20)])
if __name__=="__main__":unittest.main()
