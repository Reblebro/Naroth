import io,json,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import waypoints,task_memory as t,focus

class TaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name);self.root=self.base/'repo';self.root.mkdir();self.db=self.base/'tasks.db';self.idx=self.base/'index.db';self.p=self.root/'lib.rs';self.p.write_text('fn render() {}');waypoints.index(self.idx,self.root);self.rev=waypoints.search(self.idx,self.root,'render')[0]['revision'];self.t=t.create(self.db,self.root,'Render','Understand render function')
    def test_reopen_and_deduplicate(self):
        a=t.save(self.db,self.idx,self.t,'Found render','Inspect callers',[self.rev]);self.assertEqual(a,t.save(self.db,self.idx,self.t,'Found render','Inspect callers',[self.rev]));b=t.save(self.db,self.idx,self.t,'Inspected callers','Read tests',[self.rev]);r=t.show(self.db,self.idx,self.t);self.assertEqual(r['checkpoints'][0]['parent'],a);self.assertEqual(r['checkpoints'][0]['id'],b);self.assertEqual(r['checkpoints'][1]['evidence'][0]['indexed_status'],'same_content')
    def test_revision_change(self):
        t.save(self.db,self.idx,self.t,'Found render','Inspect callers',[self.rev]);self.p.write_text('fn render_new() {}');waypoints.index(self.idx,self.root);self.assertEqual(t.show(self.db,self.idx,self.t)['checkpoints'][0]['evidence'][0]['indexed_status'],'changed');self.p.unlink();waypoints.index(self.idx,self.root);self.assertEqual(t.show(self.db,self.idx,self.t)['checkpoints'][0]['evidence'][0]['indexed_status'],'not_currently_indexed')
    def test_cross_project_evidence_rejected(self):
        other=self.base/'other';other.mkdir();(other/'file.py').write_text('other = 1');waypoints.index(self.idx,other);rev=waypoints.search(self.idx,other,'other')[0]['revision'];
        with self.assertRaises(ValueError):t.save(self.db,self.idx,self.t,'x','y',[rev])
        self.assertEqual(t.show(self.db,self.idx,self.t)['checkpoints'],[])
    def test_list_tasks(self):
        a=t.save(self.db,self.idx,self.t,'x','y');self.assertEqual(t.list_tasks(self.db)[0]['latest_checkpoint'],a)
    def test_masked_reference(self):
        p=self.base/'dataset';p.write_text('{"text":"def learn_x(a): return a + 1\\ndef learn_x(b):\\n    return b + 1\\n"}\n');x,y=focus.records(p)[0];prefix='def learn_x(a): return a + 1\ndef learn_x(b):\n    return ';self.assertEqual(y[:len(prefix)],[-100]*len(prefix));self.assertEqual(y[len(prefix)],ord('b'));self.assertEqual(len(x),len(y))
    def test_cli_commands(self):
        cli=self.base/'tasks-cli.db'
        def run(*args):
            out=io.StringIO()
            with patch.object(sys,'argv',['task_memory.py','--db',str(cli),'--index-db',str(self.idx),*args]),redirect_stdout(out):
                t.main()
            return json.loads(out.getvalue())
        tid=run('task-new',str(self.root),'CLI Task','Track render')['task']
        cid=run('task-save',str(tid),'CLI summary','CLI next','--revision',str(self.rev))['checkpoint']
        shown=run('task-show',str(tid),'--limit','5')
        self.assertEqual(shown['task']['title'],'CLI Task')
        self.assertEqual(shown['checkpoints'][0]['id'],cid)
        self.assertEqual(shown['checkpoints'][0]['evidence'][0]['indexed_status'],'same_content')
        listed=run('task-list')
        self.assertEqual(listed[0]['id'],tid)
        self.assertEqual(listed[0]['latest_checkpoint'],cid)
if __name__=='__main__':unittest.main()
