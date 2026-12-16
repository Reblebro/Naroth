import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import efficiency_benchmark
import retrieval_benchmark
import strength_benchmark
import synthesis_audit
import synthesis_benchmark


class LocalBenchmarkTests(unittest.TestCase):
    def test_synthesis_benchmark_tasks_are_disjoint_and_deterministic(self):
        tasks = list(synthesis_benchmark.tasks())
        self.assertEqual(len(tasks), 40)
        self.assertEqual(len(synthesis_benchmark.FAMILIES), 20)
        names = set()
        for prompt, fit, audit in tasks:
            self.assertTrue(prompt.startswith('def '))
            self.assertEqual(fit['function'], audit['function'])
            names.add(fit['function'])
            self.assertGreaterEqual(len(fit['cases']), 24)
            self.assertEqual(len(audit['cases']), 48)
            fit_args = {tuple(c['args']) for c in fit['cases']}
            audit_args = {tuple(c['args']) for c in audit['cases']}
            self.assertFalse(fit_args & audit_args)
        self.assertEqual(len(names), 40)
        self.assertEqual(tasks[0][0], 'def sum_values_0(x, y):\n    return ')

    def test_strength_benchmark_cases_cover_fresh_identifiers(self):
        cases = strength_benchmark.cases()
        self.assertEqual(len(cases), 48)
        self.assertEqual(cases, strength_benchmark.cases())
        self.assertTrue(all(isinstance(p, str) and isinstance(e, str) and p.endswith('return ')
                            for p, e in cases))
        fresh = strength_benchmark.cases(20261128, 12)
        self.assertEqual(len(fresh), 12)
        self.assertNotEqual({p for p, _ in cases}, {p for p, _ in fresh})

    def test_retrieval_score_matches_exact_ast(self):
        self.assertTrue(retrieval_benchmark.score('a+b', 'a + b'))
        self.assertFalse(retrieval_benchmark.score('a-b', 'a+b'))
        self.assertFalse(retrieval_benchmark.score('bad(', 'a'))
        self.assertFalse(retrieval_benchmark.score(None, 'a'))

    def test_synthesis_audit_cli_writes_report_to_selected_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with patch.object(synthesis_audit, 'ROOT', Path(tmp)), redirect_stdout(out):
                synthesis_audit.main()
            report = json.loads((Path(tmp) / 'synthesis-audit-v16.json').read_text())
            self.assertEqual(report['total'], 12)
            self.assertEqual(report['solved'], sum(r['result']['status'] == 'validation_pass' for r in report['rows']))
            self.assertEqual(len(report['rows']), 12)
            self.assertIn('synthetic functions', report['scope'])
            self.assertIn('12', out.getvalue().splitlines()[-1])

    def test_efficiency_measure_returns_median_time(self):
        calls = []

        def work():
            calls.append(1)
            return 'ignored'

        timing = efficiency_benchmark.measure(work, 5)
        self.assertEqual(len(calls), 5)
        self.assertIsInstance(timing, float)
        self.assertGreaterEqual(timing, 0)

    def test_efficiency_run_measures_fixed_local_fixture(self):
        result = efficiency_benchmark.run()
        self.assertEqual(result['reference_fixture_files'], 48)
        self.assertGreater(result['training_all_positions'], result['training_scored_positions'])
        self.assertGreater(result['training_scored_positions'], 0)
        self.assertGreater(result['training_full_ms'], 0)
        self.assertGreater(result['training_selective_ms'], 0)
        self.assertGreaterEqual(result['reference_cold_ms'], 0)
        self.assertGreaterEqual(result['reference_warm_ms'], 0)
        self.assertIsInstance(result['reference_cache']['hits'], int)
        self.assertIn('No measured watts', result['scope'])

    def test_strength_evaluate_runs_committed_seed_on_group(self):
        model = Path(__file__).resolve().parent / 'seed' / 'best.pt'
        result = strength_benchmark.evaluate(model, {'tiny': [('def add(x,y):\n    return ', 'x+y')]})
        self.assertEqual(result['model'], str(model))
        self.assertIsInstance(result['step'], int)
        group = result['groups']['tiny']
        self.assertEqual((group['total'], len(group['cases'])), (1, 1))
        self.assertEqual(group['correct'], sum(x['match'] for x in group['cases']))
        self.assertEqual(group['cases'][0]['expected'], 'x+y')
        self.assertGreaterEqual(group['seconds'], 0)


if __name__ == '__main__':
    unittest.main()
