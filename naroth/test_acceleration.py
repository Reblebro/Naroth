import argparse,tempfile,unittest,random
from pathlib import Path
from unittest.mock import patch
import torch,native,balanced,grounded,waypoints
ROOT=Path(__file__).parent
class AccelerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_last_logits(self):
        m,_=native.load(ROOT/'seed/best.pt');x=torch.randint(0,259,(3,35));torch.testing.assert_close(m.last_logits(x),m(x)[:,-1],atol=2e-5,rtol=2e-5)
    def test_selective_loss_gradients(self):
        torch.manual_seed(55);m=native.Seth(context=24,dim=16,heads=2,layers=1);x=torch.randint(0,256,(4,24));y=torch.randint(0,256,(4,24));y[:,:19]=-100
        a=native.loss(m,x,y);a.backward();g=[p.grad.clone() for p in m.parameters()];m.zero_grad();b=balanced.selective_loss(m,x,y);b.backward();torch.testing.assert_close(a,b)
        for p,q in zip(m.parameters(),g):torch.testing.assert_close(p.grad,q,atol=2e-6,rtol=2e-5)
    def test_masked_rows(self):
        r=balanced.masked_records(ROOT/'retrieval-train.jsonl');self.assertGreater(len(r),10000);self.assertTrue(all(any(t!=-100 for t in y) for x,y in r));self.assertTrue(all(len(x)==len(y) for x,y in r))
    def test_resume_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            a=argparse.Namespace(model=ROOT/'seed/best.pt',output=Path(d)/'a',steps=2,every=1,threads=2,batch=4,lr=.0002,resume=False);balanced.train(a)
            a.output=Path(d)/'b';a.steps=1;balanced.train(a);a.resume=True;balanced.train(a)
            m,c=native.load(Path(d)/'a/latest.pt');n,k=native.load(Path(d)/'b/latest.pt');self.assertEqual(c['step'],k['step']);self.assertEqual(c['rng'],k['rng'])
            for p,q in zip(m.parameters(),n.parameters()):torch.testing.assert_close(p,q,atol=1e-7,rtol=1e-6)
    def test_resume_preserves_best(self):
        with tempfile.TemporaryDirectory() as d:
            a=argparse.Namespace(model=ROOT/'seed/best.pt',output=Path(d),steps=1,every=1,threads=2,batch=24,lr=.0002,resume=False);best=a.output/'best.pt';best.write_bytes(b'preserve');balanced.train(a);self.assertEqual(best.read_bytes(),b'preserve');a.resume=True;a.batch=12
            with self.assertRaises(ValueError):balanced.train(a)
    def test_cache_provenance(self):
        grounded.reference_catalog.cache_clear();body='def add(a,b): return a+b';p='def add(x,y):\n    return '
        first,_=grounded.choose_reference([('a.py',1,body)],p);second,_=grounded.choose_reference([('b.py',2,body)],p);self.assertEqual(second['revision'],2);self.assertEqual(first['reference'],second['reference']);self.assertEqual(grounded.reference_catalog.cache_info().hits,1)
    def test_cache_ambiguity_preserved(self):
        body='def add(a,b): return a+b';p='def add(x,y):\n    return '
        ref,reason=grounded.choose_reference([('a.py',1,body),('b.py',2,body)],p);self.assertIsNone(ref);self.assertIn('ambiguous',reason)
    def test_cache_revision_changes(self):
        p='def add(x,y):\n    return ';a,_=grounded.choose_reference([('a.py',1,'def add(a,b): return a+b')],p);b,_=grounded.choose_reference([('a.py',2,'def add(a,b): return a-b')],p);self.assertNotEqual(a['reference'],b['reference']);self.assertEqual(b['revision'],2)
    def test_cache_bounded(self):
        grounded.reference_catalog.cache_clear()
        for i in range(80):grounded.reference_catalog(f'def f(): return {i}')
        self.assertEqual(grounded.reference_catalog.cache_info().currsize,64)
    def test_scan_hashes_even_same_size_and_timestamp(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir();p=root/'x.py';p.write_text('a=1');db=Path(d)/'db';waypoints.index(db,root);stat=p.stat();p.write_text('a=2');os.utime(p,ns=(stat.st_atime_ns,stat.st_mtime_ns));self.assertEqual(waypoints.index(db,root)['changed'],1)
if __name__=='__main__':unittest.main()

class PersistentReferenceTests(unittest.TestCase):
    def test_persistent_reference_reuse_and_edit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir();p=root/'a.py';p.write_text('def add(a,b): return a+b');db=Path(d)/'db';waypoints.index(db,root);prompt='def add(x,y):\n    return '
            a,_=grounded.candidate_reference(db,root,prompt)
            grounded.reference_catalog.cache_clear()
            with patch.object(grounded,'reference_catalog',side_effect=AssertionError('should not parse again')):
                b,_=grounded.candidate_reference(db,root,prompt);self.assertEqual(a,b)
            p.write_text('def add(a,b): return a-b');waypoints.index(db,root);c,_=grounded.candidate_reference(db,root,prompt);self.assertNotEqual(a['revision'],c['revision']);self.assertIn('a - b',c['reference'])
    def test_persistent_catalog_dedup(self):
        import contextlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir();body='def add(a,b): return a+b';(root/'a.py').write_text(body);(root/'b.py').write_text(body);db=Path(d)/'db';waypoints.index(db,root);prompt='def add(x,y):\n    return '
            ref,reason=grounded.candidate_reference(db,root,prompt);self.assertIsNone(ref);self.assertIn('ambiguous',reason)
            with contextlib.closing(waypoints.connect(db)) as c:self.assertEqual(c.execute('SELECT count(*) FROM reference_catalog_v10').fetchone()[0],1);self.assertEqual(c.execute('SELECT count(*) FROM reference_entries_v10').fetchone()[0],1)
    def test_parser_version_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir();(root/'a.py').write_text('def add(a,b): return a+b');db=Path(d)/'db';waypoints.index(db,root);prompt='def add(x,y):\n    return ';a,_=grounded.candidate_reference(db,root,prompt)
            with patch.object(grounded,'REFERENCE_ENGINE','new-parser'),patch.object(grounded,'reference_catalog',wraps=grounded.reference_catalog) as parser:
                b,_=grounded.candidate_reference(db,root,prompt);self.assertEqual(parser.call_count,1);self.assertEqual(a,b)
    def test_catalog_rollback(self):
        import contextlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir();(root/'a.py').write_text('def add(a,b): return a+b');(root/'b.py').write_text('def sub(a,b): return a-b');db=Path(d)/'db';waypoints.index(db,root);prompt='def add(x,y):\n    return ';original=grounded.reference_catalog
            def fail(body):
                if 'sub' in body:raise KeyboardInterrupt()
                return original(body)
            with patch.object(grounded,'reference_catalog',side_effect=fail):
                with self.assertRaises(KeyboardInterrupt):grounded.candidate_reference(db,root,prompt)
            with contextlib.closing(waypoints.connect(db)) as c:self.assertEqual(c.execute('SELECT count(*) FROM reference_catalog_v10').fetchone()[0],0)
