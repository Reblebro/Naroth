import unittest,json
from unittest.mock import patch
import behavior as b
import calculation_construct as cc
import calculation_exercise as ce
import calculation_review as cr
from exercise_demo33 import inputs
from loop_review32 import TASKS

class ExerciseTests(unittest.TestCase):
    def sample(self):
        _,bad,_,expr,params=TASKS[0]
        return inputs(bad,expr,params)
    def test_all_fixtures(self):
        for name,bad,_,expr,params in TASKS:
            with self.subTest(name=name):
                r=ce.exercise(*inputs(bad,expr,params),literal_loops=True,pair_limit=2048)
                self.assertEqual(r['status'],'domain_matched')
                self.assertEqual(r['final_review']['counts']['candidate_pass'],r['final_review']['counts']['total'])
                self.assertEqual(r['live_edits'],0)
    def test_default_rejects_loop(self):
        s,f,h,r,a=self.sample()
        with self.assertRaises(b.Unsupported):cc.propose(s,f,h)
    def test_loop_budget(self):
        s,f,h,r,a=self.sample()
        with patch.object(cr,'MAX_DOMAIN_STEPS',1):
            with self.assertRaisesRegex(ValueError,'budget'):cc.propose(s,f,h,literal_loops=True)
    def test_disjoint(self):
        s,f,h,r,a=self.sample()
        for v in (f['cases'][0]['args'][0],h['cases'][0]['args'][0]):
            with self.assertRaisesRegex(ValueError,'disjoint'):ce.exercise(s,f,h,r,[[v]],literal_loops=True)
    def test_no_candidate_no_final(self):
        result=ce.exercise(*self.sample(),literal_loops=True,limit=0)
        self.assertEqual(result['status'],'no_candidate');self.assertIsNone(result['final_review'])
    def test_reference_mismatch(self):
        s,f,h,r,a=self.sample()
        result=ce.exercise(s,f,h,'def f(x):\n    return 0\n',a,literal_loops=True)
        self.assertEqual(result['status'],'reference_example_mismatch')
        self.assertIsNone(result['final_review'])
    def test_final_failure_no_retry(self):
        s,f,h,r,a=self.sample()
        with patch.object(cc,'propose',wraps=cc.propose) as call:
            result=ce.exercise(s,f,h,'def f(x):\n    return 0 if x == 3 else 4*x+6\n',a,literal_loops=True)
        self.assertEqual(call.call_count,1)
        self.assertEqual(result['status'],'domain_mismatch')
        self.assertEqual(result['final_review']['counts']['total']-result['final_review']['counts']['candidate_pass'],1)
    def test_reference_not_given_to_constructor(self):
        s,f,h,r,a=self.sample()
        with patch.object(cc,'propose',wraps=cc.propose) as call:
            ce.exercise(s,f,h,r,a,literal_loops=True)
        self.assertEqual(call.call_args.args,(s,f,h))
        self.assertNotIn('reference',call.call_args.kwargs)
    def test_held_failure_no_final(self):
        s,f,h,r,a=self.sample()
        h=json.loads(json.dumps(h));h['cases'][0]['expected']=123456
        result=ce.exercise(s,f,h,r,a,literal_loops=True)
        self.assertEqual(result['status'],'validation_failed');self.assertIsNone(result['final_review'])
    def test_reject_arbitrary_code(self):
        s,f,h,r,a=self.sample()
        with self.assertRaises(b.Unsupported):ce.exercise(s,f,h,'def f(x):\n    return open(x)\n',a,literal_loops=True)
