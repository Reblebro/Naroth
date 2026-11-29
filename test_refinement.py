"""Regression checks for existing systems, not an intelligence benchmark."""
import json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import behavior, topics, waypoints, workflow

class Refinements(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'repo';self.root.mkdir();self.db=self.base/'knowledge.sqlite'
        self.wid=workflow.create(self.db,'Example',self.root,'Investigate witness pose')
    def put(self,name,body):
        p=self.root/name;p.write_text(body);return p
    def step(self):return workflow.step(self.db,self.wid)
    def test_diverse_search(self):
        self.put('large.cpp','witnessPose();\n'*3000);self.put('small.hpp','void witnessPose();\n');self.put('test.cpp','witnessPose();\n')
        waypoints.index(self.db,self.root)
        r=waypoints.search(self.db,self.root,'witnessPose',3)
        self.assertEqual({x['path'] for x in r},{'large.cpp','small.hpp','test.cpp'})
    def test_spaced_identifier(self):
        self.put('main.cpp','void witnessPose() {}\n');waypoints.index(self.db,self.root)
        self.assertEqual(waypoints.search(self.db,self.root,'witness pose')[0]['path'],'main.cpp')
    def test_more_chunks_after_distinct_files(self):
        self.put('a.cpp','render();\n'*200);self.put('b.cpp','render();\n');waypoints.index(self.db,self.root)
        r=waypoints.search(self.db,self.root,'render',5);self.assertEqual(len(r),5);self.assertNotEqual(r[0]['path'],r[1]['path'])
    def test_goal_links_diverse(self):
        self.put('large.cpp','witnessPose();\n'*3000);self.put('small.hpp','void witnessPose();\n')
        r=self.step()['report']['goal_source_links'];self.assertEqual({x['path'] for x in r},{'large.cpp','small.hpp'})
    def test_search_no_old_source(self):
        p=self.put('a.cpp','witnessPose();\n');waypoints.index(self.db,self.root);p.write_text('void other();');waypoints.index(self.db,self.root);self.assertEqual(waypoints.search(self.db,self.root,'witness pose'),[])
    def test_topic_exact_words_outrank_substrings(self):
        self.put('address.py','address = 1');self.put('function.py','def add(a,b): return a+b');self.step()
        r=topics.search(self.db,'Example','add');self.assertEqual(r[0]['path'],'function.py')
    def test_topic_spaced_identifier(self):
        self.put('a.cpp','void witnessPose();');self.put('b.cpp','// witness and pose');self.step()
        self.assertEqual({r['path'] for r in topics.search(self.db,'Example','witness pose') if r['type']=='source'},{'a.cpp','b.cpp'})
    def test_diagnostics_incremental(self):
        a=self.put('a.py','def f(:\n');self.put('b.py','def g(): return 1\n');r=self.step()['report'];self.assertEqual(r['diagnostic_cache'],{'hits':0,'misses':2});a.write_text('def f(): return 2\n')
        with patch.object(workflow,'inspect_body',wraps=workflow.inspect_body) as inspect:
            r=self.step()['report'];self.assertEqual(inspect.call_count,1);self.assertEqual(r['diagnostic_cache'],{'hits':1,'misses':1});self.assertFalse(r['findings'])
    def test_diagnostics_content_reuse_and_provenance(self):
        self.put('a.py','def f(:\n');self.put('b.py','def f(:\n');r=self.step()['report'];self.assertEqual(r['diagnostic_cache'],{'hits':1,'misses':1});self.assertEqual({x['path'] for x in r['findings']},{'a.py','b.py'});self.assertEqual(len({x['revision'] for x in r['findings']}),2)
    def test_different_parser_does_not_reuse(self):
        self.put('a.txt','def f(:\n');self.put('b.py','def f(:\n');r=self.step()['report'];self.assertEqual(r['diagnostic_cache'],{'hits':0,'misses':2});self.assertEqual([x['path'] for x in r['findings']],['b.py'])
    def test_cache_restored_content(self):
        p=self.put('a.py','def f(:\n');self.step();p.write_text('def f(): return 1');self.step();p.write_text('def f(:\n');r=self.step()['report'];self.assertEqual(r['diagnostic_cache'],{'hits':1,'misses':0});self.assertEqual(len(r['findings']),1)
    def test_cache_engine_version(self):
        p=self.put('a.py','def f(:\n');self.step();self.put('b.txt','x');
        with patch.object(workflow,'DIAGNOSTIC_ENGINE','future'):r=self.step()['report']
        self.assertEqual(r['diagnostic_cache'],{'hits':0,'misses':2})
    def test_cache_atomic(self):
        p=self.put('a.py','def f(:\n');self.step();p.write_text('def f(): return 1')
        with patch.object(topics,'checkpoint_in_transaction',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.step()
        with topics.dbopen(self.db) as db:self.assertEqual(db.execute('SELECT count(*) FROM diagnostic_cache_v09').fetchone()[0],1)
        self.assertEqual(self.step()['report']['diagnostic_cache'],{'hits':0,'misses':1})
    def corrupt_manifest(self,cp,mutate):
        with topics.dbopen(self.db,True) as db:
            old=db.execute('SELECT b.body FROM topic_checkpoints c JOIN blobs b ON b.digest=c.digest WHERE c.id=?',(cp,)).fetchone()[0];d=json.loads(old);mutate(d)
            new=topics.put_blob(db,json.dumps(d,sort_keys=True));db.execute('UPDATE topic_checkpoints SET digest=? WHERE id=?',(new,cp))
    def test_integrity_bad_evidence(self):
        self.put('a.py','x=1');r=self.step();self.corrupt_manifest(r['checkpoint'],lambda d:d['knowledge_evidence'].__setitem__(str(r['knowledge']),[9999]));v=topics.verify(self.db);self.assertFalse(v['ok']);self.assertTrue(any(x[1]=='invalid knowledge evidence' for x in v['checkpoint_errors']));self.assertFalse(v['bad_hashes'])
    def test_integrity_bad_related(self):
        self.put('a.py','x=1');cp=self.step()['checkpoint'];self.corrupt_manifest(cp,lambda d:d.update(related=[9999]));self.assertFalse(topics.verify(self.db)['ok'])
    def test_integrity_duplicate_refs(self):
        self.put('a.py','x=1');cp=self.step()['checkpoint'];self.corrupt_manifest(cp,lambda d:d['files'].extend(d['files']));self.assertFalse(topics.verify(self.db)['ok'])
    def test_integrity_cross_topic_parent(self):
        self.put('a.py','x=1');cp=self.step()['checkpoint'];topics.create(self.db,'Other');other=topics.checkpoint(self.db,'Other','test','test')
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE topic_checkpoints SET parent=? WHERE id=?',(cp,other))
        self.assertFalse(topics.verify(self.db)['ok'])
    def test_integrity_wrong_current_path(self):
        self.put('a.py','x=1');self.put('b.py','x=2');self.step()
        with topics.dbopen(self.db,True) as db:
            rid=db.execute("SELECT revision FROM current WHERE path='a.py'").fetchone()[0];db.execute("UPDATE current SET revision=? WHERE path='b.py'",(rid,))
        self.assertFalse(topics.verify(self.db)['ok']);self.assertTrue(topics.verify(self.db)['current_pointer_errors'])
    def test_valid_history(self):
        p=self.put('a.py','x=1');self.step();p.write_text('x=2');self.step();p.unlink();self.step();self.assertTrue(topics.verify(self.db)['ok'])
    def test_minimum_literal(self):
        spec=behavior.validate_spec({'function':'f','cases':[{'args':[],'expected':-2**63}]})
        self.assertEqual(behavior.evaluate('def f(): return -9223372036854775808',spec)['status'],'pass')
        self.assertEqual(behavior.evaluate('def f(): return 9223372036854775808',spec)['status'],'unsupported')
        self.assertEqual(behavior.evaluate('def f(): return -(-9223372036854775808)',spec)['cases'][0]['status'],'error')
    def test_reject_keyword_name(self):
        with self.assertRaises(ValueError):behavior.validate_spec({'function':'for','cases':[{'args':[],'expected':0}]})

if __name__=='__main__':unittest.main()
