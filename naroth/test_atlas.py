import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import atlas, topics, workflow, development, behavior, self_review, runtime_profile, wiki

class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.db=self.base/'evidence ? #.sqlite';self.root=self.base/'project';self.root.mkdir()
        self.src=self.root/'add.py';self.src.write_text('def add(x,y): return x-y\n')
        self.wid=workflow.create(self.db,'Math',self.root,'Investigate add');workflow.step(self.db,self.wid)
        self.item=development.list_items(self.db,self.wid)[0];self.c=development.check_candidate(self.db,self.item['id'],'def add(x,y): return x+y\n')
        self.run=behavior.run(self.db,self.c['id'],{'function':'add','cases':[{'args':[1,1],'expected':2},{'args':[1,0],'expected':1}]})
    def report(self):return atlas.topic_report(self.db,'Math')
    def test_unified_report(self):
        a=self.report();self.assertEqual(a['workflows'][0]['id'],self.wid);self.assertEqual(a['work_items'][0]['id'],self.item['id']);self.assertEqual(a['candidates'][0]['id'],self.c['id']);self.assertEqual(a['candidates'][0]['evidence_status'],'current_index');self.assertEqual(a['behavior_runs'][0]['candidate_passed'],2);self.assertEqual(a['behavior_runs'][0]['id'],self.run['id']);self.assertIn(self.run['checkpoint'],[r['id'] for r in a['checkpoints']]);self.assertIn(self.run['knowledge'],[r['id'] for r in a['knowledge']]);self.assertTrue(topics.verify(self.db)['ok'])
    def test_stale_base_retains_run(self):
        self.src.write_text('def add(x,y): return 0');workflow.step(self.db,self.wid);a=self.report();self.assertEqual(a['candidates'][0]['evidence_status'],'historical_base');self.assertEqual(a['behavior_runs'][0]['candidate_passed'],2)
    def test_not_indexed(self):
        self.src.unlink();workflow.step(self.db,self.wid);self.assertEqual(self.report()['candidates'][0]['evidence_status'],'base_not_indexed')
    def test_no_disk_scan(self):
        self.src.write_text('def add(x,y): return 0');self.assertEqual(self.report()['candidates'][0]['evidence_status'],'current_index');self.assertEqual(self.report()['behavior_runs'][0]['candidate_passed'],2)
    def test_reference_drift(self):
        ref=self.root/'ref.py';ref.write_text('def ref(a,b): return a+b');workflow.step(self.db,self.wid)
        rid=next(r['revision'] for r in topics.show(self.db,'Math')['files'] if r['path']=='ref.py');
        # Attach a second exact revision as additional evidence, like the suggestion workbench.
        with topics.dbopen(self.db,True) as db:db.execute('INSERT INTO knowledge_evidence VALUES(?,?)',(self.c['knowledge'],rid))
        self.assertEqual(self.report()['candidates'][0]['evidence_status'],'current_index');ref.write_text('def ref(a,b): return a-b');workflow.step(self.db,self.wid);self.assertEqual(self.report()['candidates'][0]['evidence_status'],'reference_not_current')
    def test_shared_source_and_note(self):
        topics.create(self.db,'Other');r=self.report()['sources'][0];topics.link_revision(self.db,'Other',r['revision']);topics.link_note(self.db,'Other',self.c['knowledge']);o=atlas.overview(self.db);self.assertEqual(o['shared_source_bodies'],1);u=atlas.where_used(self.db,r['sha256']);self.assertEqual({x['name'] for x in u['source_topic_links']},{'Math','Other'});self.assertEqual(u['canonical_bodies'],1);note=next(x for x in self.report()['knowledge'] if x['id']==self.c['knowledge']);self.assertEqual(len(atlas.where_used(self.db,note['sha256'])['knowledge_topic_links']),2)
    def test_related_is_not_membership(self):
        topics.create(self.db,'Other');topics.connect_topics(self.db,'Other','Math');a=atlas.topic_report(self.db,'Other');self.assertEqual(a['related'][0]['name'],'Math');self.assertEqual(a['sources'],[]);self.assertEqual(a['candidates'],[])
    def test_delta(self):
        p=self.report()['checkpoints'];a=atlas.checkpoint_delta(self.db,p[-1]['id'],p[0]['id']);self.assertIn(self.c['knowledge'],a['delta']['knowledge']['added']);self.assertIn(self.run['knowledge'],a['delta']['knowledge']['added']);self.assertEqual(a['delta']['files']['retained_count'],1)
    def test_delta_cross_topic_rejected(self):
        topics.create(self.db,'Other');cp=topics.checkpoint(self.db,'Other','x','y');self.assertRaises(ValueError,atlas.checkpoint_delta,self.db,self.run['checkpoint'],cp)
    def test_legacy_schema_and_no_mutation(self):
        db=self.base/'legacy.db';topics.create(db,'Old');before=topics.stats(db);a=atlas.topic_report(db,'Old');self.assertFalse(a['workflows']);self.assertFalse(a['self_audits']);self.assertEqual(topics.stats(db),before)
        with sqlite3.connect(db) as conn:self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='workflows'").fetchone())
    def test_read_only_and_no_new_database(self):
        before=self.db.read_bytes();self.report();atlas.overview(self.db);self.assertEqual(self.db.read_bytes(),before)
        with atlas.snapshot(self.db) as (db,_):
            self.assertEqual(db.execute('PRAGMA query_only').fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):db.execute("DELETE FROM topics")
        missing=self.base/'missing.db';self.assertRaises(FileNotFoundError,atlas.overview,missing);self.assertFalse(missing.exists())
    def test_pagination(self):
        for name in ('Other','Third'):topics.create(self.db,name)
        first=atlas.overview(self.db,1);second=atlas.overview(self.db,1,first['next_after']);third=atlas.overview(self.db,1,second['next_after']);self.assertEqual([a['topics'][0]['name'] for a in (first,second,third)],['Math','Other','Third']);self.assertIsNone(third['next_after']);self.assertEqual(len(self.report()['workflows']),1)
    def test_audit_and_runtime(self):
        app=self.base/'app';app.mkdir();(app/'native.py').write_text('def f(x):\n'+''.join(f'    if x=={i}: return {i}\n' for i in range(9))+'    return 0\n');a=self_review.audit(self.db,app);self_review.record_review(self.db,a['id'],'native.py',1,'investigate','Review');profile={'fingerprint':{'model_sha256':'a'*64},'selected':{'backend':'cached','threads':2,'median_seconds':0.1,'matches_reference':True}};p=runtime_profile.record_profile(self.db,self_review.TOPIC,profile);r=atlas.topic_report(self.db,self_review.TOPIC);self.assertEqual(r['self_audits'][0]['id'],a['id']);self.assertEqual(r['self_reviews'][0]['decision'],'investigate');self.assertEqual(r['runtime_measurements'][0]['knowledge'],p['knowledge']);self.assertTrue(r['self_audits'][0]['latest_for_root_engine']);self.assertEqual(r['runtime_measurements'][0]['median_seconds'],.1)
    def test_wiki_and_escape(self):
        topics.create(self.db,'<script>alert(1)</script>');page=wiki.render(self.db,'atlas',{},'/token');self.assertIn('&lt;script&gt;',page);self.assertNotIn('<script>',page);page=wiki.render(self.db,'atlas-topic',{'name':['Math']},'/token');self.assertIn('cases_passed',page);self.assertIn('Compare with parent',page);self.assertIn('Where used',page)
    def test_invalid_inputs(self):
        for fn,args in [(atlas.overview,(self.db,0)),(atlas.topic_report,(self.db,'not found')),(atlas.where_used,(self.db,'bad')),(atlas.checkpoint_delta,(self.db,0,1))]:
            with self.assertRaises(ValueError):fn(*args)
    def test_missing_base_evidence(self):
        with topics.dbopen(self.db,True) as db:db.execute('DELETE FROM knowledge_evidence WHERE knowledge=?',(self.c['knowledge'],))
        r=self.report();self.assertEqual(r['candidates'][0]['evidence_status'],'missing_evidence');self.assertEqual(r['behavior_runs'][0]['evidence_status'],'missing_evidence')
    def test_behavior_status_independent_of_candidate_limit(self):
        self.src.write_text('def add(x,y): return 0');workflow.step(self.db,self.wid);i=development.list_items(self.db,self.wid,True)[0];new=development.check_candidate(self.db,i['id'],'def add(x,y): return x+y')
        a=atlas.topic_report(self.db,'Math',1);self.assertEqual(a['candidates'][0]['id'],new['id']);self.assertEqual(a['behavior_runs'][0]['candidate'],self.c['id']);self.assertEqual(a['behavior_runs'][0]['evidence_status'],'historical_base')
    def test_reverse_historical_evidence(self):
        digest=self.report()['sources'][0]['sha256'];self.src.write_text('def add(x,y): return 0');workflow.step(self.db,self.wid);a=atlas.where_used(self.db,digest);self.assertEqual(a['source_topic_links'],[]);self.assertIn(self.c['knowledge'],{r['knowledge'] for r in a['dependent_knowledge']});self.assertIn(self.run['checkpoint'],{r['checkpoint'] for r in a['source_checkpoint_links']});self.assertTrue(all(r['indexed_status']=='historical_index' for r in a['dependent_knowledge']))
    def test_snapshot_consistency(self):
        with atlas.snapshot(self.db) as (db,_):
            old=atlas.scalar(db,'SELECT count(*) FROM topics');topics.create(self.db,'After snapshot');self.assertEqual(atlas.scalar(db,'SELECT count(*) FROM topics'),old)
        self.assertEqual(atlas.overview(self.db)['totals']['topics'],old+1)
    def test_self_audit_history_not_live_index(self):
        app=self.base/'app';app.mkdir();p=app/'native.py';p.write_text('def f(x): return x');a=self_review.audit(self.db,app);p.write_text('def f(x): return x+1');b=self_review.audit(self.db,app);r=atlas.topic_report(self.db,self_review.TOPIC);self.assertEqual([x['id'] for x in r['self_audits']],[b['id'],a['id']]);self.assertEqual([x['latest_for_root_engine'] for x in r['self_audits']],[1,0]);self.assertTrue(all(x['evidence_status']=='not_currently_indexed' for x in r['sources']))
    def test_lightweight(self):
        import subprocess,sys
        subprocess.run([sys.executable,'-c','import atlas,sys; assert "torch" not in sys.modules'],cwd=Path(__file__).parent,check=True)

    def test_main_overview_prints_json(self):
        stdout=io.StringIO()
        with patch.object(sys,'argv',['atlas.py','--db',str(self.db),'atlas']),redirect_stdout(stdout):
            atlas.main()
        data=json.loads(stdout.getvalue())
        self.assertEqual(data['scope'],atlas.SCOPE)
        self.assertEqual(data['totals']['topics'],1)
        self.assertEqual(data['topics'][0]['id'],1)
        self.assertEqual(data['topics'][0]['name'],'Math')
if __name__=='__main__':unittest.main()
