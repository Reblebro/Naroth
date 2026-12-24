"""v0.17: conditional coverage, inverse arithmetic, resource and evidence tests."""
import unittest
import synthesis as s
from test_synthesis16 import samples,spec
from compare17 import extended_tasks

class ExtendedSynthesis(unittest.TestCase):
    def test_extended_cases(self):
        tasks=list(extended_tasks())
        self.assertEqual(len(tasks),16)
        for prompt,fit,audit in tasks:
            with self.subTest(function=fit['function']):
                r=s.synthesize(prompt,fit,audit)
                self.assertEqual(r['status'],'validation_pass')
                self.assertLessEqual(r['cost'],10)
                self.assertLessEqual(r['attempted'],60000)
                self.assertLessEqual(r['directed_probes'],s.MAX_DIRECTED_PROBES)
    def test_piecewise_with_distinct_branches(self):
        fit=samples('f',lambda a,b:a+b if a>b else a-b)
        audit=samples('f',lambda a,b:a+b if a>b else a-b,vals=range(9,15))
        r=s.synthesize('def f(a,b):\n    return ',fit,audit)
        self.assertEqual(r['status'],'validation_pass')
        self.assertIn(' if ',r['completion'])
    def test_product_with_zero_factors(self):
        fit=samples('f',lambda a,b:(a+1)*(b+2))
        audit=samples('f',lambda a,b:(a+1)*(b+2),vals=range(8,14))
        r=s.synthesize('def f(a,b):\n    return ',fit,audit)
        self.assertEqual(r['status'],'validation_pass')
        self.assertLess(r['attempted'],3000)
    def test_maximum_cost(self):
        fit=samples('f',lambda a,b:a+b if a>b else a-b)
        r=s.synthesize('def f(a,b):\n    return ',fit,max_size=3)
        self.assertIsNone(r['completion'])
    def test_failed_validation_stays_failed(self):
        p='def f(a,b):\n    return '
        fit=samples('f',lambda a,b:(a+1)*(b+2))
        v=samples('f',lambda a,b:(a+1)*(b+2),vals=range(8,12))
        a=s.synthesize(p,fit,v);v['cases'][0]['expected']+=1;b=s.synthesize(p,fit,v)
        self.assertEqual(a['completion'],b['completion'])
        self.assertEqual(b['status'],'validation_failed')
    def test_cached_branch_work(self):
        r=s.synthesize('def f(a,b):\n    return ',samples('f',lambda a,b:a+b if a>b else a-b))
        self.assertGreater(r['branch_cache_hits'],0)
    def test_lazy_branch_errors(self):
        r=s.synthesize('def f(a,b):\n    return ',samples('f',lambda a,b:a//b if b else a+1))
        self.assertEqual(r['status'],'examples_fit')
    def test_bounded_no_solution(self):
        r=s.synthesize('def f(a):\n    return ',spec('f',[((0,),1123),((1,),4567)]),attempts=9)
        self.assertIsNone(r['completion']);self.assertEqual(r['attempted'],9)
