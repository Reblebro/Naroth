import ast
import unittest
import calculation_construct as cc
import calculation_practice as p
import calculation_exercise as ce

class RegroupTests(unittest.TestCase):
    def test_previous_miss(self):
        t=p.TASKS[1]
        self.assertEqual(p.run(t)['report']['status'],'no_candidate')
        new=p.run(t,regroup=True)
        self.assertEqual(new['report']['status'],'domain_matched')
        self.assertEqual(new['oracle_counts']['after'],32)
        self.assertIn('n * 2',new['report']['proposal']['candidate'])
        self.assertEqual(new['report']['live_edits'],0)
    def test_all_practice(self):
        rows=[p.run(t,regroup=True) for t in p.TASKS]
        self.assertTrue(all(r['report']['status']=='domain_matched' for r in rows))
        self.assertEqual(sum(r['oracle_counts']['after'] for r in rows),105)
    def test_reverse_grouping(self):
        variants={ast.unparse(ast.fix_missing_locations(a)) for a in cc.grouped_alternatives(ast.parse('a + (b * c)',mode='eval').body)}
        self.assertIn('(a + b) * c',variants)
    def test_no_nonbinary_expansion(self):
        self.assertEqual(list(cc.grouped_alternatives(ast.parse('a if b else c',mode='eval').body)),[])
    def test_bounded(self):
        t=p.TASKS[1]
        for budget in (0,1,7):
            r=cc.propose(t.baseline,p.suite(t,t.fit),p.suite(t,t.held),literal_loops=True,regroup=True,limit=budget)
            self.assertLessEqual(r['attempts'],budget)
            self.assertIsNone(r['candidate'])
    def test_holdout_does_not_select(self):
        t=p.TASKS[1];fit=p.suite(t,t.fit);held=p.suite(t,t.held)
        a=cc.propose(t.baseline,fit,held,literal_loops=True,regroup=True)
        held['cases'][0]['expected']=-999
        z=cc.propose(t.baseline,fit,held,literal_loops=True,regroup=True)
        self.assertEqual(a['candidate'],z['candidate'])
        self.assertEqual(z['status'],'validation_failed')
    def test_flag_type(self):
        t=p.TASKS[1]
        with self.assertRaises(ValueError):
            cc.propose(t.baseline,p.suite(t,t.fit),p.suite(t,t.held),literal_loops=True,regroup=1)
    def test_final_failure_not_retried(self):
        t=p.TASKS[1]
        r=ce.exercise(t.baseline,p.suite(t,t.fit),p.suite(t,t.held),'def f(n):\n    return 6*n+1 if n==10 else 6*n\n',[list(a) for a in t.final],literal_loops=True,regroup=True)
        self.assertEqual(r['status'],'domain_mismatch')
        self.assertEqual(r['proposal']['status'],'validated_proposal')
