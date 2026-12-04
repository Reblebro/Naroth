import itertools
import unittest
from unittest.mock import patch
from dataclasses import replace
import calculation_practice as p
import calculation_review as cr

class PracticeTests(unittest.TestCase):
    def test_disjoint_domains(self):
        for t in p.TASKS:
            final=set(itertools.product(*t.final))
            self.assertFalse(set(t.fit)&set(t.held))
            self.assertFalse(final & (set(t.fit)|set(t.held)))
    def test_references_match_independent_oracle(self):
        for t in p.TASKS:
            parsed=cr.parse(t.reference,'f',literal_loops=True)
            for args in (*t.fit,*t.held,*itertools.product(*t.final)):
                self.assertEqual(cr.evaluate(parsed,args),{'value':t.oracle(*args)})
    def test_actual_practice_outcomes(self):
        rows=[p.run(t) for t in p.TASKS]
        self.assertEqual([r['report']['status'] for r in rows],['domain_matched','no_candidate','domain_matched','domain_matched'])
        self.assertEqual(sum(r['oracle_counts']['after'] for r in rows),73)
        self.assertEqual(sum(r['oracle_counts']['total'] for r in rows),105)
        self.assertTrue(all(r['report']['live_edits']==0 for r in rows))
    def test_two_site_correction(self):
        r=p.run(p.TASKS[-1])
        self.assertEqual(r['report']['proposal']['edit_count'],2)
        self.assertEqual(r['oracle_counts']['after'],16)
    def test_oracle_disagrees_on_final_case(self):
        t=p.TASKS[0]
        changed=replace(t,oracle=lambda n:t.oracle(n)+(1 if n==10 else 0))
        r=p.run(changed)
        self.assertEqual(r['report']['status'],'domain_matched')
        self.assertEqual(r['oracle_counts']['after'],31)
