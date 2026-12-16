import io, json, sqlite3, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import topics, waypoints, workflow, wiki

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
        self.root=self.base/'project';self.root.mkdir();self.db=self.base/'state.sqlite';self.src=self.root/'main.py';self.src.write_text('def f(x):\n    return x + 1\n')
        self.id=workflow.create(self.db,'!Scale',self.root,'Review sources')
    def run_step(self):return workflow.step(self.db,self.id)
    def test_initial_and_idempotent(self):
        a=self.run_step();b=self.run_step();self.assertEqual(a['status'],'checkpointed');self.assertEqual(b['status'],'unchanged');self.assertEqual(a['checkpoint'],b['checkpoint']);self.assertEqual(len(workflow.show(self.db,self.id)['events']),1)
        self.assertEqual(workflow.create(self.db,'!Scale',self.root,'Review sources'),self.id)
    def test_change_and_history(self):
        a=self.run_step();rid=workflow.show(self.db,self.id)['latest']['manifest']['files']['main.py'];self.src.write_text('def f(x):\n    return x + 2\n');b=self.run_step()
        self.assertEqual(b['report']['modified'],['main.py']);self.assertEqual(topics.read_checkpoint(self.db,b['checkpoint'])['parent'],a['checkpoint']);self.assertEqual(waypoints.revision(self.db,rid)['body'],'def f(x):\n    return x + 1\n');self.assertEqual(workflow.show(self.db,self.id)['events'][0]['previous'],a['event'])
    def test_deleted(self):
        a=self.run_step();self.src.unlink();b=self.run_step();self.assertEqual(b['report']['removed'],['main.py']);self.assertEqual(b['indexed'],0);self.assertEqual(len(topics.read_checkpoint(self.db,a['checkpoint'])['files']),1)
    def test_unavailable_not_stale(self):
        a=self.run_step();rid=workflow.show(self.db,self.id)['latest']['manifest']['files']['main.py'];self.src.write_bytes(b'x'*(256*1024+1));b=self.run_step()
        self.assertEqual(b['report']['unavailable'],['main.py']);self.assertEqual(b['report']['removed'],[]);self.assertFalse(waypoints.search(self.db,self.root,'return'));self.assertTrue(waypoints.revision(self.db,rid)['body']);self.assertEqual(self.run_step()['status'],'unchanged')
        self.src.write_text('f = 2');self.assertEqual(self.run_step()['report']['added'],['main.py'])
    def test_unavailable_then_deleted(self):
        self.src.write_bytes(b'\xff');self.run_step();self.src.unlink();self.assertEqual(self.run_step()['report']['removed'],['main.py'])
    def test_atomic_rollback(self):
        a=self.run_step();rid=workflow.show(self.db,self.id)['latest']['manifest']['files']['main.py'];self.src.write_text('def f(x):\n    return x + 3\n')
        with patch.object(topics,'checkpoint_in_transaction',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.run_step()
        self.assertEqual(workflow.show(self.db,self.id)['latest']['id'],a['event']);self.assertEqual(topics.show(self.db,'!Scale')['files'][0]['revision'],rid);self.assertEqual(len(topics.show(self.db,'!Scale')['knowledge']),1)
        self.assertEqual(self.run_step()['report']['modified'],['main.py']);self.assertTrue(topics.verify(self.db)['ok'])
    def test_manual_index_before_restart(self):
        self.run_step();self.src.write_text('f = 2');waypoints.index(self.db,self.root);self.assertEqual(self.run_step()['report']['modified'],['main.py'])
    def test_diagnostics_not_execution(self):
        self.src.write_text('import pathlib\npathlib.Path("BAD").touch()\n');(self.root/'broken.py').write_text('def a(:\n');(self.root/'x.cpp').write_text('<<<<<<< HEAD\nint a;\n=======\nint b;\n>>>>>>> branch\n');r=self.run_step();kinds={x['kind'] for x in r['report']['findings']};self.assertEqual(kinds,{'python_parse_error','possible_merge_conflict'});self.assertFalse((self.root/'BAD').exists());self.assertEqual(len(topics.read_knowledge(self.db,r['knowledge'])['evidence']),3)
    def test_cross_topic_dedup(self):
        self.run_step();other=self.base/'other';other.mkdir();(other/'alias.py').write_text(self.src.read_text());wid=workflow.create(self.db,'Animation',other,'Read');workflow.step(self.db,wid)
        with topics.dbopen(self.db) as db:
            rows=db.execute('SELECT digest FROM revisions WHERE digest IS NOT NULL').fetchall();self.assertEqual(len(rows),2);self.assertEqual(len(set(rows)),1)
    def test_scope(self):
        other=self.base/'private.py';other.write_text('private = 1');(self.root/'link.py').symlink_to(other);(self.root/'.secret.py').write_text('private = 1');self.run_step();self.assertEqual(list(workflow.show(self.db,self.id)['latest']['manifest']['files']),['main.py'])
    def test_symlink_directory_not_indexed(self):
        outside=self.base/'outside';outside.mkdir();(outside/'secret.py').write_text('def secret(): pass\n')
        (self.root/'linked').symlink_to(outside,target_is_directory=True)
        self.run_step()
        self.assertEqual(list(workflow.show(self.db,self.id)['latest']['manifest']['files']),['main.py'])
    def test_replaced_root(self):
        a=self.run_step();self.root.rename(self.base/'saved');other=self.base/'other';other.mkdir();(other/'new.py').write_text('x = 9');self.root.symlink_to(other,target_is_directory=True)
        with self.assertRaises(ValueError):self.run_step()
        self.assertEqual(workflow.show(self.db,self.id)['latest']['id'],a['event'])
    def test_missing_root_preserves_state(self):
        a=self.run_step();self.root.rename(self.base/'renamed');
        with self.assertRaises(OSError):self.run_step()
        self.assertEqual(workflow.show(self.db,self.id)['latest']['id'],a['event'])
    def test_workflow_wiki(self):
        a=self.run_step();page=wiki.render(self.db,'workflow',{'id':[str(self.id)]},'/token');self.assertIn('Review sources',page);self.assertIn('main.py',page);self.assertIn(f'checkpoint?id={a["checkpoint"]}',page);self.assertIn('workflow?id=',wiki.render(self.db,'topic',{'name':['!Scale']},'/token'))
    def test_watch_cycles(self):
        results=[]
        with patch.object(workflow.time,'sleep') as sleep:workflow.watch(self.db,self.id,5,3,results.append)
        self.assertEqual([r['status'] for r in results],['checkpointed','unchanged','unchanged']);self.assertEqual(sleep.call_count,2)
    def test_new_source_formats(self):
        for name in ['Makefile','Build-Windows.ps1','app.kt','build.gradle','CMakeLists.txt']:(self.root/name).write_text('text')
        r=self.run_step();self.assertEqual(r['indexed'],6);self.assertIn('Build-Windows.ps1',r['report']['entry_points']);self.assertIn('Makefile',r['report']['entry_points'])
    def test_goal_lookup_and_scope(self):
        (self.root/'render.cpp').write_text('void witnessPose() {}')
        other=self.base/'outside';other.mkdir();(other/'x.cpp').write_text('void witnessPose() {}');waypoints.index(self.db,other)
        wid=workflow.create(self.db,'!Scale',self.root,'Investigate witnessPose');r=workflow.step(self.db,wid);links=r['report']['goal_source_links'];self.assertEqual([x['path'] for x in links],['render.cpp']);self.assertIn(links[0]['revision'],topics.read_knowledge(self.db,r['knowledge'])['evidence'])
    def test_migration_existing_v04(self):
        old=self.base/'old.db';topics.create(old,'!Scale');topics.register(old,'!Scale',self.root);old_cp=topics.checkpoint(old,'!Scale','Old','Continue');wid=workflow.create(old,'!Scale',self.root,'Review');new=workflow.step(old,wid);self.assertEqual(topics.read_checkpoint(old,new['checkpoint'])['parent'],old_cp);self.assertTrue(topics.verify(old)['ok'])
    def test_partial_conflict_markers_not_flagged(self):
        (self.root/'partial.cpp').write_text('<<<<<<< HEAD\nint a;\n>>>>>>> branch\n')
        r=self.run_step();self.assertEqual(r['report']['findings'],[])
    def test_waypoints_cli_index_search_revision(self):
        wdb=self.base/'waypoints-cli.sqlite'
        out=io.StringIO()
        with patch.object(sys,'argv',['waypoints.py','--db',str(wdb),'index',str(self.root)]),redirect_stdout(out):
            waypoints.main()
        result=json.loads(out.getvalue())
        self.assertEqual(result['changed'],1)
        out=io.StringIO()
        with patch.object(sys,'argv',['waypoints.py','--db',str(wdb),'search',str(self.root),'return']),redirect_stdout(out):
            waypoints.main()
        hits=json.loads(out.getvalue())
        self.assertTrue(hits)
        self.assertEqual(hits[0]['path'],'main.py')
        self.assertIn('return x + 1',hits[0]['body'])
        out=io.StringIO()
        with patch.object(sys,'argv',['waypoints.py','--db',str(wdb),'revision',str(hits[0]['revision'])]),redirect_stdout(out):
            waypoints.main()
        revision=json.loads(out.getvalue())
        self.assertEqual(revision['path'],'main.py')
        self.assertEqual(revision['body'],'def f(x):\n    return x + 1\n')
    def test_workflow_cli_commands(self):
        cli_db=self.base/'workflow-cli.sqlite'
        def run(*args):
            out=io.StringIO()
            with patch.object(sys,'argv',['workflow.py','--db',str(cli_db),*args]),redirect_stdout(out):
                workflow.main()
            return json.loads(out.getvalue())
        created=run('workflow-new','!Scale',str(self.root),'Review CLI')
        self.assertEqual(created['status'],'checkpointed')
        wid=created['workflow']
        self.assertEqual(run('workflow-step',str(wid))['status'],'unchanged')
        shown=run('workflow-show',str(wid))
        self.assertEqual(shown['workflow']['goal'],'Review CLI')
        self.assertEqual(shown['latest']['id'],created['event'])
        self.assertEqual([r['id'] for r in run('workflow-list')],[wid])
        self.assertEqual(run('workflow-watch',str(wid),'--interval','5','--cycles','1')['status'],'unchanged')
if __name__=='__main__':unittest.main()
