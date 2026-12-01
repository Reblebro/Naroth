import sqlite3,tempfile,unittest,threading
from pathlib import Path
import autogenesis_ledger104 as l,autogenesis_contract104 as p,autogenesis_edits104 as e
class LedgerTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.path=Path(t.name)/"tasks.sqlite"
        with sqlite3.connect(self.path) as db:db.execute("CREATE TABLE task(id TEXT PRIMARY KEY,prompt TEXT)");db.execute("INSERT INTO task VALUES('owner','keep')")
    def spec(self,target="test"):
        return dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base="a"*40,target=target,source_sha256="b"*64,policy_sha256="c"*64,model_sha256=["d"*64],sandbox="sha256:"+"e"*64,budget_seconds=60,priority=1)
    def test_dag_dedup_order(self):
        with l.connect(self.path) as c:
            a=l.submit(c,self.spec());self.assertEqual(a,l.submit(c,self.spec()))
            b=l.submit(c,self.spec("next"),[a]);self.assertEqual(l.next_task(c),a)
            with self.assertRaises(ValueError):l.submit(c,self.spec("bad"),["f"*64])
            for s in l.STAGES:
                stage,n=l.begin(c,a);self.assertEqual(stage,s);l.finish(c,a,s,n,{"stage":s})
            self.assertEqual(l.next_task(c),b);self.assertEqual(c.execute("SELECT prompt FROM task").fetchone(),("keep",))
    def test_orphan_and_corruption(self):
        with l.connect(self.path) as c:
            a=l.submit(c,self.spec());stage,n=l.begin(c,a)
        with l.connect(self.path) as c:
            self.assertEqual(l.begin(c,a),(stage,2))
            with self.assertRaises(ValueError):l.finish(c,a,stage,1,{})
            l.finish(c,a,stage,2,{"observed":True})
            c.execute("UPDATE dev_blobs SET body='{}'")
            with self.assertRaises(ValueError):l.task(c,a)
    def test_pause(self):
        with l.connect(self.path) as c:
            a=l.submit(c,self.spec());l.pause(c,a);self.assertIsNone(l.next_task(c));l.pause(c,a,False);self.assertEqual(l.next_task(c),a)
    def test_concurrent_submit(self):
        ids=[];errors=[]
        with l.connect(self.path):pass
        def f():
            try:
                with l.connect(self.path) as c:ids.append(l.submit(c,self.spec()))
            except Exception as e:errors.append(e)
        workers=[threading.Thread(target=f) for _ in range(4)]
        for t in workers:t.start()
        for t in workers:t.join()
        self.assertEqual(errors,[]);self.assertEqual(len(ids),4);self.assertEqual(len(set(ids)),1)
    def test_rollback(self):
        with l.connect(self.path) as c:
            a=l.submit(c,self.spec())
            try:
                with l.tx(c):
                    c.execute("UPDATE dev_tasks SET phase='failed'");raise RuntimeError("interrupted transaction")
            except RuntimeError:pass
            self.assertEqual(l.task(c,a)[1],"queued")
class EditTests(unittest.TestCase):
    def test_all_scopes(self):
        for c in p.CONTRACTS:
            text=Path(c.path).read_text();out,patch=e.decode(text,c,p.baseline_expr(c.id));self.assertNotEqual(out,text)
            self.assertIn("+++ b/"+c.path,patch);self.assertEqual(e.decode(text,c,"E:"+p.baseline_expr(c.id),True),(out,patch))
            for bad in ("__import__('os')","x.__class__","open('secret')","E:0\nimport os"):
                with self.assertRaises((ValueError,SyntaxError)):e.decode(text,c,bad)
    def test_wrong_preimage(self):
        with self.assertRaises(ValueError):e.decode("def frame(): return None",p.BY_ID["frame-buildid-integrity"],"True")
if __name__=="__main__":unittest.main()
