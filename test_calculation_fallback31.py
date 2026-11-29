import unittest
from unittest.mock import patch
import calculation_construct as cc
import calculation_review as cr
import behavior
from pair_demo30 import source,suite

class FallbackTests(unittest.TestCase):
    src=source('x=a+2\ny=b+3\nreturn x+y',2)
    ref=source('return a*2-b*3',2)
    def setUp(self):
        self.fit=suite(self.ref,[-6,-3,0,1,4],2)
        self.held=suite(self.ref,[-8,-2,2,5,9],2)
    def propose(self, **kw):
        return cc.propose(self.src,self.fit,self.held,limit=0,expression_fallback=True,**kw)
    def test_prior_miss(self):
        r=self.propose()
        self.assertEqual(r['status'],'validated_proposal')
        self.assertEqual(r['fallback_status'],'fit_found')
        self.assertEqual(r['candidate'].splitlines()[:3],self.src.splitlines()[:3])
        self.assertEqual(r['live_edits'],0)
        self.assertEqual(cr.review(self.src,r['candidate'],self.ref,'f',[list(range(-10,11))]*2)['status'],'domain_matched')
    def test_opt_in(self):
        with patch('synthesis.synthesize',side_effect=AssertionError('unexpected search')):
            self.assertIsNone(cc.propose(self.src,self.fit,self.held,limit=0)['candidate'])
    def test_held_out_not_search_input(self):
        a=self.propose()
        z=cc.propose(self.src,self.fit,{'function':'f','cases':[{'args':[99,98],'expected':999}]},limit=0,expression_fallback=True)
        self.assertEqual(a['candidate'],z['candidate'])
        self.assertEqual(z['status'],'validation_failed')
    def test_earlier_arithmetic_error(self):
        src=source('x=a//b\nreturn x',2)
        r=cc.propose(src,self.fit,self.held,limit=0,expression_fallback=True)
        self.assertEqual(r['fallback_status'],'whole_function_mismatch')
        self.assertIsNone(r['candidate'])
    def test_branch_rejected(self):
        src=source('if a<0:\n    return a-b\nreturn b',2)
        with patch('synthesis.synthesize',side_effect=AssertionError('unexpected search')):
            r=cc.propose(src,self.fit,self.held,limit=0,expression_fallback=True)
        self.assertEqual(r['fallback_status'],'unsupported_shape')
    def test_unsupported_call(self):
        with self.assertRaises(behavior.Unsupported):
            cc.propose(source('return abs(a)',2),self.fit,self.held,expression_fallback=True)
    def test_invalid_option(self):
        with self.assertRaises(ValueError):
            cc.propose(self.src,self.fit,self.held,expression_fallback=1)
    def test_correct_baseline(self):
        with patch('synthesis.synthesize',side_effect=AssertionError('unexpected search')):
            r=cc.propose(self.ref,self.fit,self.held,expression_fallback=True)
        self.assertEqual(r['status'],'baseline_fits_search')
    def test_small_edit_preferred(self):
        src=source('return a-b',2); ref=source('return a+b',2)
        with patch('synthesis.synthesize',side_effect=AssertionError('unexpected search')):
            r=cc.propose(src,suite(ref,[-2,0,1],2),suite(ref,[-3,2,5],2),expression_fallback=True)
        self.assertEqual(r['status'],'validated_proposal')
        self.assertEqual(r['fallback_status'],'not_attempted')
