import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import arithmetic_lessons as lesson
import behavior
import repair_review as rr

SOURCE='def f(a,b):\n    return a-b\n'
REF='def f(a,b):\n    return a+b if a>=0 else a*b\n'
SEED={'function':'f','cases':[{'args':[a,b],'expected':a+b} for a in range(1,4) for b in range(1,4)]}
LEARN=[list(range(-5,6))]*2
FINAL=[[-9,-8,8,9],list(range(-8,9))]

class ArithmeticLessonsTests(unittest.TestCase):
    def run_lesson(self, **kwargs):
        return lesson.teach(SOURCE, REF, SEED, LEARN, FINAL, **kwargs)
    def test_feedback(self):
        r=self.run_lesson(); self.assertEqual(r['status'],'learning_matched')
        self.assertEqual(len(r['rounds']),2);self.assertGreater(r['rounds'][0]['learning_failures'],0)
        self.assertEqual(r['rounds'][-1]['learning_failures'],0)
        self.assertEqual(r['final_review']['status'],'domain_matched')
        self.assertEqual(r['live_edits'],0);self.assertTrue(r['review_required'])
    def test_final_not_used_for_selection(self):
        a=self.run_lesson(); b=lesson.teach(SOURCE,REF,SEED,LEARN,[[-12,12],[10,11]])
        self.assertEqual(a['rounds'],b['rounds']);self.assertEqual(a['learned_suite'],b['learned_suite'])
    def test_overlap_learning(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,REF,SEED,LEARN,[[0],[0]])
    def test_overlap_seed(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,REF,SEED,[[-1],[-1]],[[1],[1]])
    def test_invalid_seed(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,REF,{'function':'f','cases':[{'args':[1,2],'expected':1}]},LEARN,FINAL)
    def test_bool_int_distinction(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,'def f(a,b):\n    return a==b\n',{'function':'f','cases':[{'args':[1,1],'expected':1}]},LEARN,FINAL)
    def test_reference_error(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,'def f(a,b):\n    return a//b\n',{'function':'f','cases':[{'args':[1,1],'expected':1}]},LEARN,FINAL)
    def test_unsupported(self):
        with self.assertRaises(behavior.Unsupported):lesson.teach('def f(a,b):\n    return abs(a)\n',REF,SEED,LEARN,FINAL)
    def test_round_budget(self):
        r=self.run_lesson(rounds=1);self.assertEqual(r['status'],'round_limit');self.assertEqual(r['final_review']['status'],'domain_mismatch');self.assertEqual(len(r['learned_suite']['cases']),9)
        for n in (0,7,True):
            with self.assertRaises(ValueError): self.run_lesson(rounds=n)
    def test_reuse_learned_examples(self):
        r=self.run_lesson();b=lesson.teach(SOURCE,REF,r['learned_suite'],LEARN,FINAL)
        self.assertEqual(b['status'],'learning_matched');self.assertEqual(len(b['rounds']),1)
        self.assertEqual(b['final_review']['status'],'domain_matched')
    def test_baseline_fits_seed(self):
        r=lesson.teach('def f(a,b):\n    return a+b\n',REF,SEED,LEARN,FINAL)
        self.assertEqual(r['rounds'][0]['method'],'reuse');self.assertEqual(r['status'],'learning_matched')
    def test_domain_cap(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,REF,SEED,[list(range(65))]*2,FINAL)
    def test_reference_arity(self):
        with self.assertRaises(ValueError):lesson.teach(SOURCE,'def f(a):\n    return a\n',SEED,LEARN,FINAL)
    def test_no_improvement(self):
        r=lesson.teach(REF,REF,SEED,LEARN,FINAL)
        self.assertEqual(r['final_review']['status'],'no_observed_improvement')
    def test_main_cli_lesson(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            source=base/'source.py';source.write_text(SOURCE)
            reference=base/'reference.py';reference.write_text(REF)
            seed=base/'seed.json';seed.write_text(json.dumps(SEED))
            domains=base/'domains.json';domains.write_text(json.dumps({'learning_axes':LEARN,'final_axes':FINAL}))
            old=sys.argv;sys.argv=['arithmetic_lessons.py','arithmetic-lesson',str(source),str(reference),str(seed),str(domains),'--rounds','2']
            buf=io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):lesson.main()
            finally:sys.argv=old
            r=json.loads(buf.getvalue())
            self.assertEqual(r['status'],'learning_matched');self.assertEqual(len(r['rounds']),2)
            self.assertEqual(r['final_review']['status'],'domain_matched');self.assertEqual(r['live_edits'],0)
            self.assertEqual(r['source_sha256'],rr.sha(SOURCE))
