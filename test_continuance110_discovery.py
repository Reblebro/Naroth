"""Worker 2 public tests. Not independent holdout, not installed activation."""
import tempfile, unittest
from pathlib import Path
import continuance_discovery110 as d
import genesis_cogs105 as g

BASE="abbf57868a68b5f17503d8d499938df7a13c00cb"
ROOT=Path(__file__).resolve().parent
IMAGE="sha256:"+"0"*64
SPEC=dict(format=d.FORMAT,goal="Adjacent words must preserve their actual order and multiplicity.",scope=["waypoints.py"],dependencies=["settings.py"],attempts=4,public=[
    dict(module="waypoints",api="query_terms",args=["alpha beta alpha gamma"],expected=["alpha","beta","gamma","alphabeta","betaalpha","alphagamma"]),
    dict(module="waypoints",api="query_terms",args=["alpha beta"],expected=["alpha","beta","alphabeta"]),
    dict(module="waypoints",api="query_terms",args=[""],expected=[]),
])

def trusted_observer(root,image,rows,sources,changes=None):
    # Only trusted repository source and fixed typed alternatives in this
    # local test. Production adapter uses Forge, not this test callback.
    spaces={}
    for row in rows:
        mod=row["module"]
        if mod not in spaces:
            path=mod+".py";ns={"__name__":mod}
            exec(compile((changes or {}).get(path,g.read(root,path).decode()),path,"exec"),ns)
            spaces[mod]=ns
    values=[spaces[r["module"]][r["api"]](*r["args"]) for r in rows]
    mask=[v==r["expected"] for v,r in zip(values,rows)]
    return dict(mask=mask,passed=sum(mask),total=len(rows),observed=values)

class Discovery(unittest.TestCase):
    def test_natural_adjacency_public_experiment(self):
        out=d.search(ROOT,SPEC,BASE,IMAGE,trusted_observer)
        self.assertEqual(out["baseline"]["passed"],2)
        self.assertEqual(out["status"],"public_candidate")
        self.assertEqual(out["attempts"][-1]["observation"]["passed"],3)
        self.assertEqual(out["selected"]["scope"],["waypoints.py"])
        self.assertFalse(out["production_authorized"])
        self.assertEqual(g.sha(g.read(ROOT,"waypoints.py")),out["sources"]["waypoints.py"])
        print("W2 public exploratory baseline 2/3 -> 3/3; attempts",len(out["attempts"]))

    def test_sequence_order_preserves_admission_bound(self):
        # Additional public controls, not hidden evaluator cases. A repeated
        # prefix must not reduce the number of distinct admitted words.
        unique=["w"+str(i) for i in range(17)]
        text=" ".join(["w0"]*17+unique[1:])
        expected=unique[:16]+["w0w0"]+[unique[i]+unique[i+1] for i in range(15)]
        spec=dict(SPEC,public=SPEC["public"]+[dict(module="waypoints",api="query_terms",args=[text],expected=expected)])
        out=d.search(ROOT,spec,BASE,IMAGE,trusted_observer)
        self.assertEqual(out["status"],"public_candidate")
        self.assertEqual(out["selected"]["operations"][0]["kind"],"sequence-consumer")
        self.assertEqual(out["attempts"][-1]["observation"]["passed"],4)
        # Long non-admitted token is not an excuse to invent adjacency.
        text="left "+"x"*129+" right"
        rows=[dict(module="waypoints",api="query_terms",args=[text],expected=["left","right"])]
        self.assertEqual(trusted_observer(ROOT,IMAGE,rows,out["sources"],out["selected"]["changes"])["passed"],1)

    def test_preserve_other_profile_rejects_overfit(self):
        # Synthetic competing hypotheses. The first public-passing
        # alternative fixes the new boundary but breaks an existing one.
        # Cross-profile preservation rejects it and finds a viable alternative.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"waypoints.py").write_text("def check(n):\n    return n > 2\n")
            old=dict(SPEC,dependencies=[],public=[dict(module="waypoints",api="check",args=[3],expected=True),dict(module="waypoints",api="check",args=[1],expected=False)],attempts=8)
            new=dict(old,public=[dict(module="waypoints",api="check",args=[2],expected=True)])
            c,sources=d.contract(root,old,BASE)
            control=d.healthy_control(c,sources,trusted_observer(root,IMAGE,c["public"],sources))
            cold=d.search(root,new,BASE,IMAGE,trusted_observer)
            self.assertEqual(cold["status"],"public_candidate")
            self.assertLess(trusted_observer(root,IMAGE,c["public"],sources,cold["selected"]["changes"])["passed"],2)
            guarded=d.search(root,new,BASE,IMAGE,trusted_observer,controls=[control])
            self.assertEqual(guarded["status"],"public_candidate")
            self.assertTrue(any(a["status"]=="control-regression" for a in guarded["attempts"]))
            self.assertEqual(guarded["attempts"][-1]["controls"][0]["passed"],2)
            self.assertEqual(guarded["attempts"][-1]["controls"][0]["status"],"preserved")
            self.assertEqual(trusted_observer(root,IMAGE,c["public"],sources,guarded["selected"]["changes"])["passed"],2)
            self.assertEqual((root/"waypoints.py").read_text(),"def check(n):\n    return n > 2\n")

    def test_control_only_preserves_passing_observations(self):
        c,sources=d.contract(ROOT,SPEC,BASE)
        baseline=trusted_observer(ROOT,IMAGE,c["public"],sources)
        control=d.healthy_control(c,sources,baseline)
        self.assertEqual(len(control["rows"]),2)
        self.assertEqual(control["rows"],SPEC["public"][1:])
        with self.assertRaisesRegex(ValueError,"receipt"):
            d.healthy_control(c,sources,dict(baseline,passed=3))
        with self.assertRaisesRegex(ValueError,"receipt"):
            d.healthy_control(c,sources,dict(baseline,mask=[True,True,True]))

    def test_control_scope_and_stale_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for p in SPEC["scope"]+SPEC["dependencies"]:
                (root/p).write_bytes(g.read(ROOT,p))
            c,sources=d.contract(root,SPEC,BASE)
            control=d.healthy_control(c,sources,trusted_observer(root,IMAGE,c["public"],sources))
            # Snapshot from another source generation must not be used.
            (root/"settings.py").write_text("# drift\n")
            with self.assertRaisesRegex(ValueError,"stale"):
                d.search(root,SPEC,BASE,IMAGE,trusted_observer,controls=[control])

    def test_observed_cross_module_helper_scope(self):
        # Synthetic trace contract test only; actual trace is exercised by
        # the hosted networkless runtime witness. A direct public call into
        # a helper may expand editable scope, but a read-only dependency may not.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"waypoints.py").write_text("import topics\ndef query_terms(n):\n    return topics.bound(n)\n")
            (root/"topics.py").write_text("def bound(n):\n    return n > 2\n")
            spec=dict(SPEC,scope=["waypoints.py","topics.py"],dependencies=[],public=[dict(module="waypoints",api="query_terms",args=[2],expected=True)])
            c,sources=d.contract(root,spec,BASE)
            trace=dict(format=d.TRACE_FORMAT,paths=["topics.py","waypoints.py"],cases=[dict(functions=[[1,2],[0,1]],edges=[[1,2,0,1]],lines=[[1,2,3],[0,1,2]],errors=[],truncated=False)])
            d.validate_trace(trace,c["public"],sources,root)
            baseline=dict(mask=[False],passed=0,total=1,observed=[False],trace=trace)
            self.assertEqual(d.dynamic_scope(root,c,baseline)["reachable"],[["topics.py","bound"]])
            ops=d.enumerate_ops(root,c,baseline)
            self.assertTrue(ops);self.assertEqual({x["path"] for x in ops},{"topics.py"})
            self.assertTrue(all(d.operation_binding(root,c,baseline,o)["status"]=="executed-span" for o in ops))
            read_only=dict(spec,scope=["waypoints.py"],dependencies=["topics.py"])
            c,_=d.contract(root,read_only,BASE)
            self.assertEqual(d.dynamic_scope(root,c,baseline)["reachable"],[])
            self.assertEqual(d.enumerate_ops(root,c,baseline),[])
            with self.assertRaisesRegex(ValueError,"trace"):
                d.validate_trace(dict(trace,paths=["waypoints.py","topics.py"]),spec["public"],sources,root)

    def test_correct_source_abstains(self):
        spec=dict(SPEC,public=SPEC["public"][1:])
        out=d.search(ROOT,spec,BASE,IMAGE,trusted_observer)
        self.assertEqual(out["status"],"abstained")
        self.assertEqual(out["attempts"],[])
        self.assertIsNone(out["selected"])

    def test_shadowed_builtin_no_sequence_hypothesis(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"waypoints.py").write_text("def query_terms(x, list):\n    return list(dict.fromkeys(x))\n")
            (root/"settings.py").write_text("")
            c,_=d.contract(root,SPEC,BASE)
            self.assertEqual(d.enumerate_ops(root,c,dict(mask=[False,True,True])),[])

    def test_stale_read_dependency_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for p in SPEC["scope"]+SPEC["dependencies"]:
                (root/p).write_bytes(g.read(ROOT,p))
            c,sources=d.contract(root,SPEC,BASE)
            ops=d.enumerate_ops(root,c,dict(mask=[False,True,True]))
            self.assertTrue(ops)
            (root/"settings.py").write_text("# drift\n")
            with self.assertRaisesRegex(ValueError,"stale"):
                d.construct(root,c,sources,[ops[0]],ops)

    def test_contract_refusals(self):
        for spec in (dict(SPEC,scope=["continuance_judge109.py"]),dict(SPEC,public=[SPEC["public"][0]]*2),dict(SPEC,attempts=99)):
            with self.subTest(spec=spec),self.assertRaises(ValueError):
                d.contract(ROOT,spec,BASE)

    def test_cross_file_transaction_is_disposable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src="def query_terms(x):\n    return list(dict.fromkeys(x))\n"
            for p in ("waypoints.py","topics.py"):
                (root/p).write_text(src)
            spec=dict(SPEC,scope=["waypoints.py","topics.py"],dependencies=[],public=[
                dict(module=m,api="query_terms",args=[[1,1]],expected=[1,1]) for m in ("waypoints","topics")])
            c,sources=d.contract(root,spec,BASE)
            ops=d.enumerate_ops(root,c,dict(mask=[False,False]))
            pair=next(p for p in d.transactions(ops) if len(p)==2)
            changes=d.construct(root,c,sources,pair,ops)
            self.assertEqual(set(changes),set(spec["scope"]))
            self.assertEqual(trusted_observer(root,IMAGE,spec["public"],sources,changes)["passed"],2)
            self.assertEqual(trusted_observer(root,IMAGE,spec["public"],sources,{pair[0]["path"]:changes[pair[0]["path"]]})["passed"],1)
            self.assertEqual(trusted_observer(root,IMAGE,spec["public"],sources,{pair[1]["path"]:changes[pair[1]["path"]]})["passed"],1)
            self.assertTrue(all((root/p).read_text()==src for p in spec["scope"]))

if __name__=="__main__":unittest.main()
