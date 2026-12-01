import ast,json,tempfile,unittest
from pathlib import Path
import self_forge107 as f,genesis_cogs105 as g,genesis_edits105 as e
class Tests(unittest.TestCase):
    def test_scope(self):
        q=f.read(f.HERE/"self-forge/objective.json");self.assertEqual(f.objective(q),q)
        with self.assertRaises(ValueError):f.objective(dict(q,authority="production"))
        with self.assertRaises(ValueError):f.objective(dict(q,scope=["bootstrap.py"]))
    def test_structural_discovery(self):
        src="import sqlite3\ndef db(path):\n    return sqlite3.connect(path)\ndef first(path):\n    with sqlite3.connect(path) as conn:\n        conn.execute('SELECT 1')\ndef escaping(path):\n    with sqlite3.connect(path) as c:\n        return c\n"
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/"a.py").write_text(src);r=f.discover(root,["a.py"])
            self.assertEqual(len(r),1);self.assertEqual([x["function"] for x in r[0]["sites"]],["first"])
            ops=f.operations(root,r[0]);c=g.contract("close owned resource",{"a.py":g.sha(src.encode())},["a.py","first"],["preserve transaction"],[{}],"a"*40,8)
            after=e.apply(root,c,ops,ops,kinds=("owned-sqlite",))
            self.assertIn("as conn, conn:",after["a.py"]);self.assertIn("return c",after["a.py"])
            (root/"a.py").write_text(after["a.py"]);self.assertEqual(f.discover(root,["a.py"]),[])
            with self.assertRaises(ValueError):e.apply(root,c,ops,ops,kinds=("owned-sqlite",))
    def test_known_good_and_runtime(self):
        # Real scope, without executing the source.
        root=f.HERE
        found=f.discover(root,["activity_monitor.py","collaboration_room.py","waypoints.py","task_memory.py"])
        self.assertNotIn("collaboration_room.py",{x["path"] for x in found})
    def test_baseline_comparison(self):
        a=dict(cases=[dict(module="m")],observations=[dict(opened=1,unclosed=1,result=42,error=None)])
        b=dict(a,observations=[dict(opened=1,unclosed=0,result=42,error=None)])
        self.assertTrue(f.assess(a,b,"m.py"));self.assertFalse(f.assess(b,b,"m.py"))
        self.assertFalse(f.assess(a,dict(b,observations=[dict(opened=1,unclosed=0,result=0,error=None)]),"m.py"))
if __name__=="__main__":unittest.main()
