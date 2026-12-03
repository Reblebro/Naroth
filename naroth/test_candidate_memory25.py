import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import lesson_memory as m
import arithmetic_lessons as lessons
import repair_review as rr
import topics
from test_arithmetic_lessons23 import SOURCE,REF,SEED,LEARN,FINAL

class CandidateMemoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.db=Path(t.name)/'wiki.sqlite'
    def run_task(self,**kw):
        args=dict(source=SOURCE,reference=REF,seed=SEED,learning_axes=LEARN,final_axes=FINAL);args.update(kw)
        return m.run(self.db,**args)
    def test_reuse_without_search(self):
        a=self.run_task()
        with patch.object(lessons,'fit_candidate',side_effect=AssertionError('unexpected search')):
            b=self.run_task()
        self.assertTrue(b['candidate_memory_hit']);self.assertEqual(a['report']['candidate'],b['report']['candidate']);self.assertEqual(b['report']['rounds'][0]['attempts'],0)
        self.assertEqual(b['report']['rounds'][0]['method'],'remembered_candidate');self.assertEqual(b['report']['final_review']['status'],'domain_matched')
    def test_new_final_domain_rechecked(self):
        ref='def f(a,b):\n    return a+b if a>=-5 else a*b\n'
        a=self.run_task(reference=ref,final_axes=[[6,7],[2,3]])
        self.assertIsNotNone(a['proposal'])
        b=self.run_task(reference=ref,final_axes=[[-8,-9],[2,3]])
        self.assertTrue(b['candidate_memory_hit']);self.assertIsNone(b['proposal']);self.assertEqual(b['report']['final_review']['status'],'domain_mismatch')
    def test_legacy_record(self):
        identity=m.exercise_identity(SOURCE,REF,SEED,LEARN,4)
        report=lessons.teach(SOURCE,REF,SEED,LEARN,FINAL)
        kid,_=m.remember(self.db,identity,report['learned_suite'],REF)
        r=self.run_task();self.assertTrue(r['memory_hit']);self.assertFalse(r['candidate_memory_hit']);self.assertEqual(r['lesson_id'],kid);self.assertIsNotNone(r['proposal'])
    def test_candidate_must_pass_working_domain(self):
        identity=m.exercise_identity(SOURCE,REF,SEED,LEARN,4)
        m.remember(self.db,identity,SEED,REF,'def f(a,b):\n    return a+b\n')
        with self.assertRaisesRegex(ValueError,'learning-domain'):self.run_task()
    def test_signature_must_match(self):
        identity=m.exercise_identity(SOURCE,REF,SEED,LEARN,4)
        m.remember(self.db,identity,SEED,REF,'def f(x,y):\n    return x+y\n')
        with self.assertRaisesRegex(ValueError,'signature'):self.run_task()
    def test_reference_change_no_candidate_hit(self):
        self.run_task();self.assertFalse(self.run_task(reference=REF+'# revised\n')['candidate_memory_hit'])
    def test_fresh_verification_for_same_domain(self):
        self.run_task()
        with patch.object(rr,'review',wraps=rr.review) as check:
            r=self.run_task();self.assertEqual(check.call_count,1);self.assertIsNotNone(r['proposal'])
    def test_final_results_not_retained(self):
        r=self.run_task();data=json.loads(topics.read_knowledge(self.db,r['lesson_id'])['body'])
        self.assertEqual(set(data),{'identity','suite','candidate'});self.assertNotIn('final_axes',data['identity'])
    def test_detached_proposal_reproduces(self):
        self.run_task();r=self.run_task();self.assertEqual(m.check_proposal(r['proposal'],SOURCE,REF,FINAL)['status'],'review_reproduced')
    def test_bad_cached_source_rejected(self):
        with self.assertRaises(ValueError):lessons.teach(SOURCE,REF,SEED,LEARN,FINAL,remembered_candidate='def f(a,b):\n    return abs(a)\n')
