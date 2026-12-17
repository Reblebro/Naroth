import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import lesson_memory as m
import repair_review as rr
import topics
from test_arithmetic_lessons23 import SOURCE,REF,SEED,LEARN,FINAL

class LessonMemoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.db=Path(t.name)/'wiki.sqlite'
    def run_task(self,**kwargs):
        args=dict(source=SOURCE,reference=REF,seed=SEED,learning_axes=LEARN,final_axes=FINAL)
        args.update(kwargs);return m.run(self.db,**args)
    def test_persistent_reuse(self):
        a=self.run_task(); b=self.run_task()
        self.assertFalse(a['memory_hit']);self.assertTrue(a['lesson_created']);self.assertTrue(b['memory_hit']);self.assertFalse(b['lesson_created'])
        self.assertEqual(a['lesson_id'],b['lesson_id']);self.assertEqual([len(x['report']['rounds']) for x in (a,b)],[2,1]);self.assertIsNotNone(b['proposal'])
        t=topics.show(self.db,m.TOPIC);self.assertEqual(len(t['knowledge']),1);self.assertEqual(len(t['checkpoints']),1);self.assertTrue(topics.verify(self.db)['ok'])
    def test_source_change(self):
        self.run_task();self.assertFalse(self.run_task(source=SOURCE+'\n# changed\n')['memory_hit'])
    def test_reference_change(self):
        self.run_task();self.assertFalse(self.run_task(reference=REF+'\n# changed\n')['memory_hit'])
    def test_domain_change(self):
        self.run_task();self.assertFalse(self.run_task(learning_axes=[list(range(-4,5))]*2)['memory_hit'])
    def test_final_domain_not_identity(self):
        a=self.run_task();b=self.run_task(final_axes=[[-20,20],[12,13]]);self.assertTrue(b['memory_hit']);self.assertEqual(a['lesson_id'],b['lesson_id'])
    def test_round_budget(self):
        self.run_task();a=self.run_task(rounds=1);self.assertFalse(a['memory_hit']);self.assertIsNone(a['lesson_id']);self.assertIsNone(a['proposal'])
    def test_corrupt_body(self):
        a=self.run_task();entry=topics.read_knowledge(self.db,a['lesson_id'])
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE blobs SET body=? WHERE digest=?',('{}',entry['sha256']))
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.run_task()
    def test_proposal_fingerprint(self):
        a=self.run_task();p=a['proposal'];digest=p.pop('fingerprint');self.assertEqual(digest,rr.sha(m.canonical(p)));self.assertTrue(p['review_required']);self.assertEqual(p['live_edits'],0);self.assertEqual(p['review']['sources']['baseline'],SOURCE)
    def test_unsupported_source(self):
        with self.assertRaises(ValueError):self.run_task(source='def f(a,b):\n    return abs(a)\n')
    def test_no_improvement_no_proposal(self):
        a=self.run_task(source=REF);self.assertIsNone(a['proposal']);self.assertEqual(a['report']['final_review']['status'],'no_observed_improvement')
    def test_disjoint_final(self):
        self.run_task();
        with self.assertRaises(ValueError):self.run_task(final_axes=[[1],[1]])
    def test_invalid_lesson_values(self):
        identity=m.exercise_identity(SOURCE,REF,SEED,LEARN,4)
        s=json.loads(json.dumps(SEED));s['cases'].append({'args':[0,0],'expected':99})
        with self.assertRaises(ValueError):m.verified_suite(identity,s,REF)
    def test_final_inputs_not_learned(self):
        identity=m.exercise_identity(SOURCE,REF,SEED,LEARN,4)
        s=json.loads(json.dumps(SEED));s['cases'].append({'args':[99,2],'expected':101})
        with self.assertRaises(ValueError):m.verified_suite(identity,s,REF)
    def test_seed_arity(self):
        with self.assertRaises(ValueError):self.run_task(seed={'function':'f','cases':[{'args':[1],'expected':2}]})
    def test_final_failure_no_proposal(self):
        # An exception on the reference in the final domain makes the review invalid.
        a=self.run_task(reference='def f(a,b):\n    return a+b if a>=-5 else a//0\n')
        self.assertIsNone(a['proposal']);self.assertEqual(a['report']['final_review']['status'],'reference_invalid')

    def test_reproduce_package(self):
        p=self.run_task()['proposal'];r=m.check_proposal(p,SOURCE,REF,FINAL);self.assertEqual(r['status'],'review_reproduced');self.assertEqual(r['live_edits'],0)
    def test_detached_stale_source(self):
        p=self.run_task()['proposal']
        with self.assertRaises(ValueError):m.check_proposal(p,SOURCE+'# changed\n',REF,FINAL)
    def test_changed_package(self):
        p=self.run_task()['proposal'];p['review']['counts']['candidate_pass']=0
        with self.assertRaisesRegex(ValueError,'fingerprint'):m.check_proposal(p,SOURCE,REF,FINAL)
    def test_rehashed_false_evidence(self):
        p=self.run_task()['proposal'];p['review']['counts']['candidate_pass']=0;p.pop('fingerprint');p['fingerprint']=rr.sha(m.canonical(p))
        with self.assertRaisesRegex(ValueError,'could not be reproduced'):m.check_proposal(p,SOURCE,REF,FINAL)
    def test_changed_domain(self):
        p=self.run_task()['proposal']
        with self.assertRaises(ValueError):m.check_proposal(p,SOURCE,REF,[[-12,12],[10,11]])

    def test_main_cli_learn_and_proposal_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            def write(name,value):
                p=base/name;p.write_text(value if isinstance(value,str) else json.dumps(value));return p
            source=write('source.py',SOURCE);reference=write('reference.py',REF)
            seed=write('seed.json',SEED);domains=write('domains.json',{'learning_axes':LEARN,'final_axes':FINAL})
            def cli(*args):
                old=sys.argv;sys.argv=['lesson_memory.py','--db',str(self.db),*map(str,args)]
                buf=io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):m.main()
                finally:sys.argv=old
                return json.loads(buf.getvalue())
            first=cli('arithmetic-learn',source,reference,seed,domains)
            second=cli('arithmetic-learn',source,reference,seed,domains)
            self.assertTrue(first['lesson_created']);self.assertFalse(first['memory_hit']);self.assertIsNotNone(first['proposal'])
            self.assertTrue(second['memory_hit']);self.assertFalse(second['lesson_created'])
            proposal=write('proposal.json',first['proposal'])
            checked=cli('arithmetic-proposal-check',proposal,source,reference,domains)
            self.assertEqual(checked['status'],'review_reproduced');self.assertEqual(checked['live_edits'],0)
            self.assertEqual(checked['fingerprint'],first['proposal']['fingerprint'])

if __name__=='__main__':unittest.main()
