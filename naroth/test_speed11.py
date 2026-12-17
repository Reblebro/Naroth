import contextlib, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import torch, native, batch_decode, waypoints, grounded, topics, speed_benchmark11, benchmark, retrieval_curriculum

ROOT=Path(__file__).parent
class Speed11Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2);cls.model,_=native.load(ROOT/'seed/best.pt')
    def test_batch_raw_equivalence(self):
        req=[('def add(x,y):\n    return ',48),('def add(a,b): return a + b\ndef add(x,y):\n    return ',48),('',0),('a'*220,8),('µβ🦉',9),('def add(x,y):\n    return ',1)]
        expected=[self.model.generate_baseline(p,n) for p,n in req]
        for b in (1,2,8,32):self.assertEqual(batch_decode.generate_many(self.model,req,b),expected)
    def test_batch_random_rollover(self):
        torch.manual_seed(142);m=native.Seth(context=12,dim=16,heads=2,layers=1).eval()
        req=[('abcdefg',21),('a'*30,25),('',19),('xyz',0),('a',5)]
        self.assertEqual(batch_decode.generate_many(m,req,4),[m.generate_baseline(p,n) for p,n in req])
    def test_batch_bounds(self):
        for bad in (0,33,True):
            with self.assertRaises(ValueError):batch_decode.generate_many(self.model,[('hi',1)],bad)
        for req in ([('a',513)],[('a',-1)],[('a',True)],[('a'*65537,1)]):
            with self.assertRaises(ValueError):batch_decode.generate_many(self.model,req)
        self.assertEqual(batch_decode.generate_many(self.model,[]),[])
    def test_batch_finite_budgets_and_eos(self):
        # Use a deterministic model: tied embeddings all zero, norm bias zero
        # yields byte 0 (PAD/BOS masked) and never EOS. Every budget is honored.
        m=native.Seth(context=8,dim=16,heads=2,layers=1)
        with torch.no_grad():
            for p in m.parameters():p.zero_()
        self.assertEqual(batch_decode.generate_many(m,[('a',0),('b',3),('abc',10)]),['','\0'*3,'\0'*10])
    def test_lightweight_ground(self):
        r=subprocess.run([sys.executable,'-c',"import grounded,topic_ground; import sys; assert 'torch' not in sys.modules"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
    def test_index_special_paths_and_project_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=d/'one';b=d/'two';a.mkdir();b.mkdir();db=d/'db'
            names=['q"uote.py','name-one.py','name_one.py','名字.py','CASE.py','space name.py','___.py','foo\nbar.py']
            for r in (a,b):
                for name in names:(r/name).write_text('oldtoken\n'*75)
                waypoints.index(db,r)
            for name in names:(a/name).write_text('newtoken\n'*55)
            waypoints.index(db,a)
            self.assertFalse(waypoints.search(db,a,'oldtoken',100));self.assertEqual(len({r['path'] for r in waypoints.search(db,a,'newtoken',100)}),len(names));self.assertEqual(len({r['path'] for r in waypoints.search(db,b,'oldtoken',100)}),len(names))
            (a/names[0]).unlink();waypoints.index(db,a);self.assertNotIn(names[0],{r['path'] for r in waypoints.search(db,a,'newtoken',100)})
    def test_index_revisions_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);r=d/'r';r.mkdir();f=r/'x.py';f.write_text('originaltoken');db=d/'db';waypoints.index(db,r);old=waypoints.search(db,r,'originaltoken');f.write_text('changedtoken')
            with contextlib.closing(waypoints.connect(db)) as conn:
                conn.execute('BEGIN IMMEDIATE');waypoints.index_in_transaction(conn,r);conn.rollback()
            self.assertEqual(waypoints.search(db,r,'originaltoken'),old);self.assertFalse(waypoints.search(db,r,'changedtoken'))
    def test_bulk_lookup_boundary_and_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);r=d/'r';r.mkdir();db=d/'db'
            for i in range(405):(r/f'f{i:04}.py').write_text(f'def f{i}(x): return x + {i}')
            waypoints.index(db,r);prompt='def f404(a):\n    return '
            a,_=grounded.candidate_reference(db,r,prompt);self.assertEqual(a['path'],'f0404.py');grounded.reference_catalog.cache_clear()
            with patch.object(grounded,'reference_catalog',side_effect=AssertionError('reparse')):b,_=grounded.candidate_reference(db,r,prompt)
            self.assertEqual(a,b);(r/'alias.py').write_text('def f404(x): return x + 404');waypoints.index(db,r);ref,reason=grounded.candidate_reference(db,r,prompt);self.assertIsNone(ref);self.assertIn('ambiguous',reason)
            ref,_=grounded.candidate_reference(db,r,prompt,'alias.py');self.assertEqual(ref['path'],'alias.py')
    def test_topic_pin_and_unrelated_membership(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);r=d/'r';r.mkdir();f=r/'a.py';f.write_text('originaltoken');db=d/'db';topics.create(db,'mine');topics.register(db,'mine',r);old=topics.show(db,'mine')['files'][0]['revision'];topics.link_revision(db,'mine',old)
            f.write_text('newtoken');waypoints.index(db,r);topics.create(db,'other');topics.link_revision(db,'other',old)
            self.assertEqual([x['status'] for x in topics.show(db,'mine')['files']],['historical','current']);self.assertEqual(len(topics.show(db,'other')['files']),1)
            kid=topics.note(db,'mine','finding','title','body',[old]);cp=topics.checkpoint(db,'mine','s','n');self.assertEqual(topics.read_checkpoint(db,cp)['knowledge_evidence'],{str(kid):[old]})
    def test_topic_zero_score_title_and_unicode(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db';topics.create(db,'topic');body='no matches\n'*60;k=topics.note(db,'topic','note','uniquetitle',body);rows=topics.search(db,'topic','uniquetitle');self.assertEqual(rows[0]['id'],k);self.assertEqual(rows[0]['start_line'],1);self.assertEqual(rows[0]['excerpt'],'\n'.join(body.splitlines()[:35]));topics.note(db,'topic','note','another','Straße');self.assertEqual(topics.search(db,'topic','STRASSE')[0]['score'],4)
    def test_median_measures_repeated_local_function(self):
        calls=[]
        result,value=speed_benchmark11.median(lambda:calls.append(1) or 11,3)
        self.assertEqual(len(calls),3)
        self.assertEqual(value,11)
        self.assertEqual(len(result['samples_ms']),3)
        self.assertGreaterEqual(result['median_ms'],min(result['samples_ms']))
        self.assertLessEqual(result['median_ms'],max(result['samples_ms']))
    def test_storage_benchmarks_local_store_and_archive(self):
        with tempfile.TemporaryDirectory() as d:
            archive=Path(d)/'archive.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('fixture/probe.py','witness pose witness pose\n')
            result=speed_benchmark11.storage(ROOT,archive)
            self.assertEqual(result['files'],600)
            self.assertEqual(result['reference'][0]['path'],'file_0004.py')
            self.assertTrue(result['integrity']['ok'])
            self.assertIn('scale',result)
            self.assertTrue(result['scale']['integrity']['ok'])
            self.assertTrue(result['scale']['matches'])
    def test_inference_compares_methods_on_small_real_workloads(self):
        check=list(retrieval_curriculum.build(48,62397,'check_'))[:1]
        speed=list(retrieval_curriculum.build(128,890123,'speed_'))[:1]
        with patch.object(benchmark,'CASES',benchmark.CASES[:1]), patch.object(retrieval_curriculum,'build',side_effect=[check,speed]):
            result=speed_benchmark11.inference()
        self.assertEqual(result['threads'],2)
        self.assertEqual(result['step'],10100)
        self.assertEqual(set(result['workloads']),{'previous_86','additional_128'})
        self.assertEqual(result['workloads']['previous_86']['prompts'],2)
        self.assertEqual(result['workloads']['additional_128']['prompts'],1)
        expected=['sequential_baseline','sequential_cached','batch_4','batch_8','batch_16','batch_32']
        for workload in result['workloads'].values():
            self.assertEqual([row['method'] for row in workload['rows']],expected)
            for row in workload['rows']:
                self.assertTrue(row['all_outputs_identical'])
                self.assertEqual(len(row['samples_ms']),5)
                self.assertGreaterEqual(row['median_ms'],min(row['samples_ms']))
                self.assertLessEqual(row['median_ms'],max(row['samples_ms']))
        self.assertIn('CPU greedy batch throughput',result['scope'])
if __name__=='__main__':unittest.main()
