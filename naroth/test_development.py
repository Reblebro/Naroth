import io,sys,tempfile,unittest,json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import development as d,workflow as w,topics as t,waypoints,wiki

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name);self.db=self.base/'db.sqlite';self.root=self.base/'project';self.root.mkdir();self.src=self.root/'bad.py';self.src.write_text('def add(:\n    return 1\n');self.wid=w.create(self.db,'Test',self.root,'Investigate add');self.event=w.step(self.db,self.wid);self.item=next(i for i in d.list_items(self.db,self.wid) if i['kind']=='python_parse_error');self.iid=self.item['id']
    def test_auto_plan_and_dedup(self):
        self.assertGreaterEqual(self.event['work_plan']['created'],1);self.assertEqual(d.plan(self.db,self.wid)['created'],0);self.assertEqual(w.step(self.db,self.wid)['work_plan']['created'],0)
        self.assertEqual(d.show(self.db,self.iid)['observation'],self.event['event'])
    def test_manual_candidate_static_pass_original_unchanged(self):
        old=self.src.read_bytes();r=d.check_candidate(self.db,self.iid,'def add(x):\n    return x+1\n');self.assertEqual(r['verdict'],'static_pass');self.assertEqual(self.src.read_bytes(),old);self.assertEqual(d.show(self.db,self.iid)['status'],'needs_review');self.assertEqual(t.read_knowledge(self.db,r['knowledge'])['evidence'],[self.item['revision']]);self.assertIn(r['knowledge'],t.read_checkpoint(self.db,r['checkpoint'])['knowledge']);self.assertTrue(t.verify(self.db)['ok']);self.assertIn('+def add(x):',d.candidate(self.db,r['id'],True)['diff'])
    def test_idempotent_candidate_and_canonical_body(self):
        body='def add(x):\n    return x+1\n';a=d.check_candidate(self.db,self.iid,body);b=d.check_candidate(self.db,self.iid,body);self.assertEqual(a,b);self.assertEqual(d.candidate(self.db,a['id'],body=True)['candidate_body'],body)
        with t.dbopen(self.db) as db:self.assertEqual(db.execute('SELECT count(*) FROM blobs WHERE digest=?',(a['candidate_sha256'],)).fetchone()[0],1)
    def test_invalid_candidate(self):
        a=d.check_candidate(self.db,self.iid,'return 3\n');self.assertEqual(a['verdict'],'static_failed');self.assertTrue(any(c['status']=='fail' for c in a['after']));self.assertEqual(d.check_candidate(self.db,self.iid,self.src.read_text())['verdict'],'unchanged')
    def test_does_not_execute(self):
        marker=self.base/'BAD';a=d.check_candidate(self.db,self.iid,f'from pathlib import Path\nPath({str(marker)!r}).touch()\n');self.assertEqual(a['verdict'],'static_pass');self.assertFalse(marker.exists())
    def test_stale(self):
        a=d.check_candidate(self.db,self.iid,'def add(x): return x\n');self.src.write_text('def add(x): return 2*x\n');w.step(self.db,self.wid);self.assertEqual(d.show(self.db,self.iid)['evidence_status'],'stale_index');self.assertEqual(d.candidate(self.db,a['id'])['verdict'],'static_pass');self.assertRaises(ValueError,d.check_candidate,self.db,self.iid,'x=1')
    def test_deleted(self):
        self.src.unlink();w.step(self.db,self.wid);self.assertEqual(d.show(self.db,self.iid)['evidence_status'],'unavailable_or_removed')
    def test_no_live_claim(self):
        self.src.write_text('x=1');self.assertEqual(d.show(self.db,self.iid)['evidence_status'],'current_index');r=d.check_candidate(self.db,self.iid,'x=2');self.assertIn('archived',r['scope']);self.assertEqual(self.src.read_text(),'x=1')
    def test_partial_languages_and_json(self):
        self.assertIn('not_supported',[x['status'] for x in d.static_check('a.cpp','int x;')]);self.assertIn('fail',[x['status'] for x in d.static_check('a.json','{bad}')]);self.assertIn('pass',[x['status'] for x in d.static_check('a.json','{"a":1}')]);self.assertIn('fail',[x['status'] for x in d.static_check('a.cpp','<<<<<<< A\nx\n=======\ny\n>>>>>>> B')])
    def test_unsupported_not_pass(self):
        (self.root/'a.cpp').write_text('int add();');w.step(self.db,self.wid);item=next(i for i in d.list_items(self.db,self.wid) if i['path']=='a.cpp');self.assertEqual(d.check_candidate(self.db,item['id'],'int add() {return 1;}')['verdict'],'partial_static_only')
    def test_candidate_rollback(self):
        n=t.stats(self.db)
        with patch.object(t,'checkpoint_in_transaction',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):d.check_candidate(self.db,self.iid,'x=1')
        self.assertEqual(n,t.stats(self.db));self.assertEqual(d.show(self.db,self.iid)['candidates'],[])
    def test_plan_rollback(self):
        prev=w.show(self.db,self.wid)['latest']['id'];self.src.write_text('def add(\n');n=t.stats(self.db)
        with patch.object(d,'plan_in_transaction',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):w.step(self.db,self.wid)
        self.assertEqual(n,t.stats(self.db));self.assertEqual(w.show(self.db,self.wid)['latest']['id'],prev)
    def test_backfill_existing_observation(self):
        with w.open_db(self.db,True) as db:db.execute('DELETE FROM work_items')
        self.assertGreater(d.plan(self.db,self.wid)['created'],0);self.assertEqual(d.plan(self.db,self.wid)['created'],0)
    def test_cross_workflow_scope(self):
        other=self.base/'other';other.mkdir();(other/'a.py').write_text('def add(:');wid=w.create(self.db,'Other',other,'Investigate add');r=w.step(self.db,wid)
        self.assertTrue(all(i['root']==str(other) for i in d.list_items(self.db,wid)))
        with w.open_db(self.db,True) as db:self.assertRaises(ValueError,d.plan_in_transaction,db,wid,self.event['event'])
    def test_wiki_links_and_escape(self):
        r=d.check_candidate(self.db,self.iid,'x = "<script>"\n');page=wiki.render(self.db,'candidate',{'id':[str(r['id'])]},'/token');self.assertIn('&lt;script&gt;',page);self.assertNotIn('<script>',page);self.assertIn('candidate?id=',wiki.render(self.db,'work',{'id':[str(self.iid)]},'/token'));self.assertIn('work?id=',wiki.render(self.db,'workflow',{'id':[str(self.wid)]},'/token'))
    def test_candidate_size(self):
        with self.assertRaises(ValueError):d.check_candidate(self.db,self.iid,'x'*(d.MAX_BYTES+1))
        with self.assertRaises(ValueError):d.check_candidate(self.db,self.iid,'\x00')
    def test_native_suggestion_real_weights(self):
        import torch
        torch.set_num_threads(2)
        self.src.write_text('def add(x, y):\n    return \n');(self.root/'reference.py').write_text('def add(a, b):\n    return a + b\n');w.step(self.db,self.wid);item=next(i for i in d.list_items(self.db,self.wid) if i['path']=='bad.py' and i['evidence_status']=='current_index');r=d.suggest(self.db,item['id'],Path(__file__).parent/'seed'/'best.pt','reference.py');self.assertEqual(r['status'],'candidate_archived');c=r['candidate'];self.assertIn(c['verdict'],('static_pass','static_failed'));self.assertEqual(c['origin']['kind'],'native_suggestion');
        if c['verdict']=='static_failed':
            fallback=r['symbolic_candidate'];self.assertEqual(fallback['verdict'],'static_pass');self.assertEqual(fallback['origin']['kind'],'symbolic_reference');self.assertEqual(fallback['origin']['completion'],'x + y')
        self.assertEqual(len(t.read_knowledge(self.db,c['knowledge'])['evidence']),2);self.assertIn('return ',d.candidate(self.db,c['id'],body=True)['candidate_body']);self.assertEqual(self.src.read_text(),'def add(x, y):\n    return \n')
    def test_native_ref_staleness(self):
        self.src.write_text('def add(x,y):\n    return \n');ref=self.root/'ref.py';ref.write_text('def add(a,b): return a+b\n');w.step(self.db,self.wid);item=next(i for i in d.list_items(self.db,self.wid) if i['path']=='bad.py' and i['evidence_status']=='current_index');rid=next(i['revision'] for i in d.list_items(self.db,self.wid) if i['path']=='ref.py');ref.unlink();w.step(self.db,self.wid)
        with self.assertRaises(ValueError):d.check_candidate(self.db,item['id'],'def add(x,y): return x+y',{'kind':'native_suggestion','reference':{'revision':rid}})
    def test_review_history_and_reopen(self):
        a=d.check_candidate(self.db,self.iid,'def add(x): return x+1')
        r=d.review(self.db,self.iid,'ready_for_external_test','Check real behavior separately',a['id']);self.assertEqual(d.show(self.db,self.iid)['status'],'ready_for_external_test');self.assertEqual(r,d.review(self.db,self.iid,'ready_for_external_test','Check real behavior separately',a['id']))
        self.assertIn('User-supplied',r['scope']);d.review(self.db,self.iid,'needs_review','Reopen investigation');self.assertEqual(d.show(self.db,self.iid)['status'],'needs_review');self.assertEqual(len(d.show(self.db,self.iid)['reviews']),2);self.assertTrue(t.verify(self.db)['ok'])
    def test_review_constraints(self):
        a=d.check_candidate(self.db,self.iid,'return 3');self.assertRaises(ValueError,d.review,self.db,self.iid,'ready_for_external_test','Cannot pass',a['id']);self.assertRaises(ValueError,d.review,self.db,self.iid,'ready_for_external_test','No candidate');self.assertRaises(ValueError,d.review,self.db,self.iid,'verified','No runtime proof')
        other=next(i for i in d.list_items(self.db,self.wid) if i['id']!=self.iid);self.assertRaises(ValueError,d.review,self.db,other['id'],'dismissed','wrong item',a['id']);self.assertRaises(ValueError,d.review,self.db,self.iid,'dismissed',' ')
    def test_review_stale_and_current_filter(self):
        d.review(self.db,self.iid,'reviewed','Inspected only');self.src.write_text('def add(x): return x+1');w.step(self.db,self.wid);self.assertEqual(d.show(self.db,self.iid)['status'],'historical');self.assertNotIn(self.iid,[i['id'] for i in d.list_items(self.db,self.wid,True)]);self.assertRaises(ValueError,d.review,self.db,self.iid,'needs_review','stale')
    def test_review_rollback(self):
        n=t.stats(self.db)
        with patch.object(t,'checkpoint_in_transaction',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):d.review(self.db,self.iid,'reviewed','Read')
        self.assertEqual(n,t.stats(self.db));self.assertEqual(d.show(self.db,self.iid)['reviews'],[])
    def test_review_reference_change_requires_reassessment(self):
        self.src.write_text('def add(x,y):\n    return \n');ref=self.root/'ref.py';ref.write_text('def add(a,b): return a+b\n');w.step(self.db,self.wid);item=next(i for i in d.list_items(self.db,self.wid) if i['path']=='bad.py' and i['evidence_status']=='current_index');rid=next(i['revision'] for i in d.list_items(self.db,self.wid) if i['path']=='ref.py');c=d.check_candidate(self.db,item['id'],'def add(x,y): return x+y',{'kind':'native_suggestion','reference':{'revision':rid}});d.review(self.db,item['id'],'ready_for_external_test','Inspect behavior',c['id']);self.assertEqual(d.show(self.db,item['id'])['status'],'ready_for_external_test');ref.write_text('def add(a,b): return a-b');w.step(self.db,self.wid);self.assertEqual(d.show(self.db,item['id'])['status'],'needs_review');self.assertFalse(d.show(self.db,item['id'])['review_evidence_current']);self.assertRaises(ValueError,d.review,self.db,item['id'],'ready_for_external_test','Stale',c['id'])
    def test_reference_contract_and_symbolic_scope(self):
        prompt='def add(x, y):\n    return ';reference='def add(a, b): return a + b';self.assertEqual(d.renamed_reference(prompt,reference),'x + y');self.assertEqual(d.reference_check(prompt,reference,'b')['status'],'fail');self.assertEqual(d.reference_check(prompt,reference,'x+y')['status'],'pass');        self.assertIsNone(d.renamed_reference(prompt,'def add(a,b): return f(a,b)'));self.assertIsNone(d.renamed_reference(prompt,'def add(a,b): return a + outside'))
    def test_main_runs_work_plan_cli(self):
        stdout=io.StringIO()
        with patch.object(sys,'argv',['development.py','--db',str(self.db),'work-plan',str(self.wid)]),redirect_stdout(stdout):
            d.main()
        result=json.loads(stdout.getvalue())
        self.assertEqual(result['items'],sorted(i['id'] for i in d.list_items(self.db,self.wid)))
        self.assertIn(self.iid,result['items'])
        self.assertEqual(result['created'],0)
if __name__=='__main__':unittest.main()
