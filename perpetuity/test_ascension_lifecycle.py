import sqlite3,unittest,sys,subprocess,os,shutil,time
from pathlib import Path
import verify as v,bootstrap as b,inventory,node_status,task_queue
from test_perpetuity import Integration
class RetentionTests(Integration):
    # Inherit fixture helpers but avoid counting inherited cases in the new suite.
    def test_many_updates(self):
        self.install()
        s=b.Service(self.root,self.state,str(self.channel),self.root/"control/owner.pub")
        try:
            s.poll()
            for seq in range(2,14):
                self.publish(self.release(seq));s.poll()
                r=v.get(self.root/"status.json");self.assertEqual(r["phase"],"healthy");self.assertTrue(r["active"].startswith(f"slot-{seq}-"))
            active=v.pointer(self.root,"current");previous=v.pointer(self.root,"previous")
            self.assertTrue((self.root/"slots"/active).is_dir());self.assertTrue((self.root/"slots"/previous).is_dir())
            self.assertLessEqual(len(list((self.root/"slots").glob("slot-*"))),3)
            self.assertGreaterEqual(len(list((self.root/"retired").glob("*.json"))),10)
            self.assertTrue(node_status.observe(self.root)["ready"])
            print("RETENTION",dict(slots=len(list((self.root/"slots").glob("slot-*"))),receipts=len(list((self.root/"retired").glob("*.json"))),bytes=sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file() and not p.is_symlink())))
        finally:s.shutdown()
        self.assertFalse(node_status.observe(self.root)["ready"])
    def test_inventory_backup_and_queue(self):
        self.install();before=inventory.inspect(self.home);self.assertIn(".local/share/seth-updater/release_updater.py",before["files"])
        p=self.state/"example.sqlite";q=self.state/"backup.sqlite"
        with sqlite3.connect(p) as c:c.execute("create table notes(value text)");c.execute("insert into notes values('owner')")
        inventory.backup_sqlite(p,q)
        with sqlite3.connect(q) as c:self.assertEqual(c.execute("select value from notes").fetchone()[0],"owner")
        ident=task_queue.enqueue(self.state/"tasks.sqlite","test",8);self.assertEqual(task_queue.enqueue(self.state/"tasks.sqlite","test",8),ident)
        with task_queue.db(self.state/"tasks.sqlite") as c:self.assertEqual(c.execute("select count(*) from task").fetchone()[0],1)
def load_tests(loader,tests,pattern):
    return unittest.TestSuite([RetentionTests("test_many_updates"),RetentionTests("test_inventory_backup_and_queue")])
