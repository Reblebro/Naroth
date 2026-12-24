import json
import itertools
import unittest
from unittest.mock import patch
import second_session as s

class SecondSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(s.fs,'model_check',return_value={'forward_ok':True}):
            cls.report=s.collect()
    def test_new_problems(self):
        self.assertEqual(self.report['checks']['repairs_total'],6)
        self.assertFalse(set(t.name for t in s.TASKS)&set(t.name for t in s.fs.practice.TASKS))
    def test_counts(self):
        c=self.report['checks']; rows=self.report['repairs']
        self.assertEqual(c['repairs_passed'],sum(x['passed'] for x in rows))
        self.assertEqual(c['final_checks_passed'],sum(x['counts']['after'] for x in rows))
        self.assertEqual(c['final_checks_total'],112)
        self.assertEqual(self.report['status'],'pass' if c['repairs_passed']==6 and c['flow_passed']==2 else 'needs_review')
    def test_flow(self):
        self.assertEqual(self.report['checks']['flow_passed'],2)
        self.assertNotIn('ignored',self.report['comprehension'][0]['brief']['return_inputs'])
    def test_old_baseline_retained(self):
        self.assertEqual(self.report['baseline']['status'],'pass')
        self.assertEqual(self.report['baseline']['checks']['repairs_passed'],4)
    def test_candidate_evidence(self):
        rows=self.report['repairs']
        self.assertEqual(len(rows),len(s.TASKS))
        passed=[row for row in rows if row['passed']]
        self.assertGreater(len(passed),0)
        for row in rows:
            if row['passed']:
                self.assertEqual(row['status'],'domain_matched')
                self.assertTrue(row['candidate']);self.assertTrue(row['diff'])
            else:
                self.assertEqual(row['status'],'no_candidate')
                self.assertIsNone(row.get('candidate'));self.assertIsNone(row.get('diff'))
        self.assertTrue(json.dumps(self.report,allow_nan=False))
    def test_disjoint_domains(self):
        for task in s.TASKS:
            self.assertFalse(set(itertools.product(*task.final))&set(task.fit+task.held))
    def test_exception_not_leaked(self):
        with patch.object(s.fs,'collect',return_value={'status':'pass'}),patch.object(s,'run',side_effect=RuntimeError('/private/path')):
            report=s.collect()
        self.assertEqual(report['checks']['repairs_passed'],0)
        self.assertEqual(report['checks']['final_checks_total'],112)
        self.assertNotIn('/private/path',json.dumps(report))
