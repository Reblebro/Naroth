import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import cognition_eval97 as c

ROOT = Path(__file__).resolve().parent


class CognitionEvalTests(unittest.TestCase):
    def data(self):
        return copy.deepcopy(c.json.loads(c.DATA.read_text()))

    def test_validate_accepts_frozen_battery(self):
        data = self.data()
        rows = c.validate(data)
        self.assertEqual(len(rows), 240)
        self.assertEqual(len(data['domains']), 6)
        for domain in data['domains']:
            sub = [r for r in rows if r['domain'] == domain]
            self.assertEqual(len(sub), 40)
            self.assertEqual([sum(r['answer'] == i for r in sub) for i in range(4)], [10] * 4)

    def test_validate_rejects_duplicate_row(self):
        data = self.data()
        data['rows'][1] = dict(data['rows'][0], prompt=data['rows'][1]['prompt'])
        with self.assertRaises(AssertionError):
            c.validate(data)

    def test_check_expr_arithmetic_and_rejects_unsafe(self):
        self.assertEqual(c.check_expr('x * 3 + 1', 4), 13)
        self.assertEqual(c.check_expr('(x - 1) // 2', 5), 2)
        for expr in ("__import__('os')", 'x ** 2', 'abs(x)'):
            with self.subTest(expr=expr), self.assertRaises((ValueError, SyntaxError)):
                c.check_expr(expr, 2)

    def test_compare_paired_scores_and_mismatch(self):
        rows_a = [{'id': str(i), 'domain': 'd1' if i < 120 else 'd2', 'correct': i < 50} for i in range(240)]
        rows_b = [{'id': r['id'], 'domain': r['domain'], 'correct': i < 60} for i, r in enumerate(rows_a)]
        a = dict(benchmark='b', dataset_sha256='d' * 64, evaluator_sha256='e' * 64,
                 native_source_sha256='n' * 64, config={'context': 192}, torch='2.6.0',
                 scope='s', seed=1, choice_order='frozen', threads=2, temperature=0,
                 answer_tokens=1, total=240, correct=50, groups={'d1': {}, 'd2': {}}, rows=rows_a)
        b = dict(a, correct=60, rows=rows_b)
        result = c.compare(a, b)
        self.assertEqual((result['before'], result['after'], result['total']), (50, 60, 240))
        self.assertEqual(result['wins'], 10)
        self.assertEqual(result['losses'], 0)
        self.assertEqual(result['delta_pp'], 10 / 2.4)
        self.assertEqual(result['relative'], 20.0)
        interval = result['paired_stratified_bootstrap_95_pp']
        self.assertEqual(len(interval), 2)
        self.assertLessEqual(interval[0], interval[1])
        with self.assertRaisesRegex(ValueError, 'unmatched benchmark'):
            c.compare(a, dict(b, benchmark='other'))

    def test_evaluate_real_seed_on_frozen_battery(self):
        model = ROOT / 'seed/best.pt'
        report = c.evaluate(model)
        self.assertEqual(report['benchmark'], 'seth-broad-mc-v1')
        self.assertEqual(report['total'], 240)
        self.assertEqual(len(report['rows']), 240)
        self.assertEqual(len(report['groups']), 6)
        self.assertTrue(all(group['total'] == 40 for group in report['groups'].values()))
        self.assertEqual(report['correct'], sum(group['correct'] for group in report['groups'].values()))
        self.assertEqual(report['correct'], sum(row['correct'] for row in report['rows']))
        self.assertEqual(report['truncated'], sum(row['truncated'] for row in report['rows']))
        self.assertEqual(report['checkpoint_sha256'], c.sha(model))
        self.assertEqual(report['dataset_sha256'], c.sha(c.DATA))
        self.assertEqual(report['evaluator_sha256'], c.sha(Path(c.__file__)))
        self.assertEqual(report['native_source_sha256'], c.sha(Path(c.native.__file__)))
        self.assertEqual(report['step'], 10100)
        self.assertGreater(report['parameters'], 0)
        self.assertGreaterEqual(report['seconds'], 0)

    def test_main_writes_report_and_prints_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evaluation.json'
            stdout = io.StringIO()
            argv = ['cognition_eval97.py', '--model', str(ROOT / 'seed/best.pt'), '--out', str(out)]
            with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                c.main()
            self.assertTrue(out.is_file())
            report = json.loads(out.read_text())
            self.assertEqual(report['benchmark'], 'seth-broad-mc-v1')
            self.assertEqual(report['total'], 240)
            self.assertEqual(len(report['rows']), 240)
            self.assertEqual(report['checkpoint_sha256'], c.sha(ROOT / 'seed/best.pt'))
            self.assertIn('COGNITION', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
