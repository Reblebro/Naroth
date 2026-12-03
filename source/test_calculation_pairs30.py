import ast
import unittest
from unittest.mock import patch
import calculation_construct as cc
import calculation_review as cr
import behavior
from pair_demo30 import source, suite, TASKS


class PairedCalculationTests(unittest.TestCase):
    def setUp(self):
        bad,oracle,n=TASKS[0]
        self.src=source(bad,n)
        self.ref=source('return '+oracle,n)
        self.fit=suite(self.ref,[-4,-1,0,2,5],n)
        self.held=suite(self.ref,[-9,-2,1,3,8],n)

    def test_two_sites_required(self):
        self.assertEqual(cc.propose(self.src,self.fit,self.held)['status'],'no_candidate')
        r=cc.propose(self.src,self.fit,self.held,pair_limit=2048)
        self.assertEqual(r['status'],'validated_proposal')
        self.assertEqual(r['edit_count'],2)
        self.assertEqual(r['edit_lines'],[3,4])
        self.assertEqual(r['live_edits'],0)
        self.assertEqual(cr.review(self.src,r['candidate'],self.ref,'f',[list(range(-20,21))])['status'],'domain_matched')

    def test_held_out_cannot_select_pair(self):
        a=cc.propose(self.src,self.fit,self.held,pair_limit=2048)
        z=cc.propose(self.src,self.fit,{'function':'f','cases':[{'args':[-9],'expected':999}]},pair_limit=2048)
        self.assertEqual(z['status'],'validation_failed')
        self.assertEqual((a['candidate'],a['attempts'],a['pair_attempts']),(z['candidate'],z['attempts'],z['pair_attempts']))

    def test_pair_limits(self):
        for invalid in (-1,2049,True,1.5):
            with self.assertRaises(ValueError): cc.propose(self.src,self.fit,self.held,pair_limit=invalid)
        r=cc.propose(self.src,self.fit,self.held,limit=0,pair_limit=2048)
        self.assertEqual(r['pair_attempts'],0)
        self.assertIsNone(r['candidate'])
        r=cc.propose(self.src,self.fit,self.held,pair_limit=1)
        self.assertLessEqual(r['pair_attempts'],1)

    def test_single_preferred(self):
        src=source('return a-2',1);ref=source('return a+2',1)
        r=cc.propose(src,suite(ref,[-1,2],1),suite(ref,[-3,5],1),pair_limit=2048)
        self.assertEqual(r['edit_count'],1)
        self.assertEqual(r['pair_attempts'],0)

    def test_two_edits_utf8_same_line(self):
        src='def f(é):\n    x=é+2; y=é-3  # preserve α\n    return x+y\n'
        _,stmts=cr.parse(src,'f');a,z=list(cc.sites(stmts))[:2]
        result=cc.replace_pair(src,(a,'é*2'),(z,'é+3'))
        self.assertEqual(result,'def f(é):\n    x=(é*2); y=(é+3)  # preserve α\n    return x+y\n')
        cr.parse(result,'f')

    def test_reject_same_site(self):
        expr=next(cc.sites(cr.parse(self.src,'f')[1]))
        with self.assertRaises(ValueError):cc.replace_pair(self.src,(expr,'1'),(expr,'2'))

    def test_reject_calls_and_imports(self):
        for bad in ('def f(a):\n    return abs(a)\n','import os\n'+self.src):
            with self.assertRaises(behavior.Unsupported):cc.propose(bad,self.fit,self.held,pair_limit=2048)

    def test_deterministic(self):
        a=cc.propose(self.src,self.fit,self.held,pair_limit=2048)
        self.assertEqual(a,cc.propose(self.src,self.fit,self.held,pair_limit=2048))

    def test_prior_unsolved_case(self):
        bad,oracle,n=TASKS[9];s=source(bad,n);ref=source('return '+oracle,n)
        r=cc.propose(s,suite(ref,[-4,-1,0,2,5],n),suite(ref,[-9,-2,1,3,8],n),pair_limit=2048)
        self.assertEqual(r['status'],'validated_proposal');self.assertEqual(r['edit_count'],2)

    def test_correct_original_unchanged(self):
        r=cc.propose(self.ref,self.fit,self.held,pair_limit=2048)
        self.assertEqual(r['status'],'baseline_fits_search');self.assertEqual(r['pair_attempts'],0)
        self.assertIsNone(r['candidate'])

if __name__=='__main__':unittest.main()
