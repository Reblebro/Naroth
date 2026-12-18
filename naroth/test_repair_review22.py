import unittest,tempfile
from pathlib import Path
import repair_review as rr
import repair,workflow,development,topics

def body(expr):return 'def f(a,b):\n    return '+expr+'\n'

class DomainTests(unittest.TestCase):
    def check(self, a='a-b', b='a+b', c='a+b', axes=None):
        return rr.review(body(a),body(b),body(c),'f',axes if axes is not None else [list(range(-4,5)),list(range(-4,5))])
    def test_match(self):
        x=self.check();self.assertEqual(x['status'],'domain_matched');self.assertEqual(x['counts']['total'],81);self.assertEqual(x['counts']['candidate_pass'],81);self.assertEqual(x['counts']['improvements'],72);self.assertEqual(x['counts']['regressions'],0)
    def test_hidden_branch(self):
        x=self.check(c='a+b if a>=0 else a-b');self.assertEqual(x['status'],'domain_mismatch');self.assertEqual(x['counts']['regressions'],32);self.assertEqual(len(x['counterexamples']),16);self.assertTrue(x['counterexamples_truncated'])
    def test_reference_error(self):
        x=self.check(c='a//b');self.assertEqual(x['status'],'reference_invalid');self.assertEqual(x['counts']['reference_errors'],9)
        errors=[f['reference']['error'] for f in x['counterexamples'] if 'error' in f['reference']]
        self.assertTrue(errors)
        self.assertEqual(set(errors),{'ZeroDivisionError'})
    def test_candidate_error(self):
        x=self.check(b='a//b');self.assertEqual(x['counts']['candidate_errors'],9)
        errors=[f['candidate']['error'] for f in x['counterexamples'] if 'error' in f['candidate']]
        self.assertTrue(errors)
        self.assertEqual(set(errors),{'ZeroDivisionError'})
    def test_exact_types(self):self.assertEqual(self.check(b='a==b',c='1')['counts']['candidate_pass'],0)
    def test_unchanged(self):self.assertEqual(self.check(a='a+b')['status'],'no_observed_improvement')
    def test_bool_distinct(self):self.assertEqual(self.check(axes=[[False,0,True,1],[0]])['counts']['total'],4)
    def test_axes(self):
        for axes in ([[0,0],[1]],[[0]],[[0.1],[1]],[[],[1]],[list(range(65)),list(range(65))]):
            with self.subTest(axes=axes),self.assertRaises(ValueError):self.check(axes=axes)
    def test_max_domain(self):self.assertEqual(self.check(axes=[list(range(64)),list(range(64))])['counts']['total'],4096)
    def test_unsupported(self):
        with self.assertRaises(ValueError):self.check(b='open(a)')
    def test_arity(self):
        with self.assertRaises(ValueError):rr.review(body('a+b'),'def f(a): return a',body('a+b'),'f',[[0],[0]])
    def test_load_size_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'input.py'
            path.write_text('a'*65537)
            with self.assertRaises(ValueError):
                rr.load(path)
    def test_reproducible(self):
        x=self.check();self.assertEqual(x,self.check());self.assertEqual(x['engine'],'finite-arithmetic-review-v1')
        self.assertEqual(x['scope'], 'Finite specified domain only, using the bounded integer/boolean interpreter. Reference correctness is assumed, not proved. No live edits, execution, deployment or approval.')
        self.assertEqual(x['sha256']['candidate'],rr.sha(body('a+b')));self.assertIn('+    return a+b',x['diff']);self.assertTrue(x['review_required']);self.assertEqual(x['live_edits'],0)

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name);self.db=root/'db';self.src=root/'src';self.src.mkdir();self.file=self.src/'f.py';self.file.write_text(body('a-b'));self.wid=workflow.create(self.db,'Arithmetic',self.src,'Investigate return');workflow.step(self.db,self.wid);iid=development.list_items(self.db,self.wid,True)[0]['id']
        def spec(r):return {'function':'f','cases':[{'args':[a,b],'expected':a+b} for a in r for b in r]}
        self.cid=repair.archive(self.db,iid,spec(range(1,4)),spec(range(5,8)))['archived_candidate']['id'];self.iid=iid
    def test_archive(self):
        old=self.file.read_bytes();x=rr.archived_review(self.db,self.cid,body('a+b'),'f',[[0,1],[0,1]]);self.assertEqual(x['status'],'domain_matched');self.assertEqual(x['archive']['candidate_id'],self.cid);self.assertEqual(old,self.file.read_bytes());self.assertTrue(topics.verify(self.db)['ok'])
    def test_stale(self):
        self.file.write_text(body('a*b'));workflow.step(self.db,self.wid)
        with self.assertRaises(ValueError):rr.archived_review(self.db,self.cid,body('a+b'),'f',[[0],[0]])
    def test_wrong_candidate_type(self):
        c=development.check_candidate(self.db,self.iid,body('a*b'))
        with self.assertRaises(ValueError):rr.archived_review(self.db,c['id'],body('a+b'),'f',[[0],[0]])
    def test_corrupt(self):
        with workflow.open_db(self.db,True) as db:
            c=development.candidate_in_db(db,self.cid);db.execute('UPDATE blobs SET body=? WHERE digest=?',(body('a*b'),c['candidate_sha256']))
        with self.assertRaises(ValueError):rr.archived_review(self.db,self.cid,body('a+b'),'f',[[0],[0]])
if __name__=='__main__':unittest.main()
