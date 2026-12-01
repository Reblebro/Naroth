import tempfile,unittest,ast
from pathlib import Path
import cognition_engine106 as e,genesis_cogs105 as g
ROOT=Path(__file__).resolve().parent
class Tests(unittest.TestCase):
    def fixtures(self):return e.read(ROOT/"cognition/public.json")
    def test_partitions(self):
        t=self.fixtures();h=e.read(ROOT/"cognition/holdout.json");cal=e.read(ROOT/"cognition/calibration.json")
        self.assertEqual(len(t),12);self.assertEqual(len({r["family"] for r in t}),4)
        self.assertNotIn("dependency",{r["family"] for r in cal});self.assertEqual(len({g.digest(r["files"]) for r in t+cal}),17)
        for r in t:
            e.validate_task(r);a={g.digest({k:v for k,v in x.items() if k!="expected"}) for x in r["public"]};b={g.digest({k:v for k,v in x.items() if k!="expected"}) for x in h[r["id"]]}
            self.assertFalse(a&b);self.assertEqual(len(b),len(h[r["id"]]))
    def test_catalog_scope_and_stale(self):
        for t in self.fixtures():
            with tempfile.TemporaryDirectory() as x:
                root=Path(x)/"project";e.materialize(root,t);c=e.contract(root,t,"a"*40,32);ops=e.enumerate_ops(root,c,t);plans=e.transactions(ops)
                self.assertTrue(plans);self.assertLessEqual(len(plans),128);self.assertTrue(e.apply(root,c,plans[0],ops))
                before={p:g.read(root,p) for p in c["scope"]};bad=dict(plans[0],id="bad")
                with self.assertRaises(ValueError):e.apply(root,c,bad,ops)
                self.assertEqual(before,{p:g.read(root,p) for p in c["scope"]})
                p=next(iter(c["scope"]));(root/p).write_text(t["files"][p]+"# drift\n")
                with self.assertRaises(ValueError):e.apply(root,c,plans[0],ops)
    def test_two_file_atomic(self):
        t=next(t for t in self.fixtures() if t["family"]=="dependency")
        with tempfile.TemporaryDirectory() as x:
            root=Path(x)/"project";e.materialize(root,t);c=e.contract(root,t,"a"*40,32);ops=e.enumerate_ops(root,c,t)
            p=next(p for p in e.transactions(ops) if len(p["members"])==2);changed=e.apply(root,c,p,ops)
            self.assertEqual(set(changed),{"producer.py","consumer.py"});self.assertEqual({n:g.read(root,n).decode() for n in c["scope"]},t["files"])
    def test_role_binding(self):
        a=e.lexical("from math import ceil as up\nx=1\ndef f(x):\n    def inner(): return x\n    return inner()\n","a.py")
        scopes={s["name"]:s for s in a}
        self.assertTrue(next(s for s in scopes["top"]["symbols"] if s["name"]=="up")["imported"])
        self.assertTrue(next(s for s in scopes["inner"]["symbols"] if s["name"]=="x")["free"])
        self.assertTrue(next(s for s in scopes["f"]["symbols"] if s["name"]=="x")["parameter"])
    def test_stale_memory(self):
        m=dict(signature={"kind":"compare","before":"Gt"},action="GtE")
        p=dict(schema=e.SCHEMA,status="verified-calibration",signature=m["signature"],action=m["action"],symptoms=["decision"])
        self.assertTrue(e.signature_match(p,m,["decision"]))
        self.assertFalse(e.signature_match(dict(p,status="stale"),m,["decision"]))
        self.assertFalse(e.signature_match(p,m,["numeric"]))
        self.assertFalse(e.signature_match(p,dict(m,action="Lt"),["decision"]))
if __name__=="__main__":unittest.main()
