import unittest
from pathlib import Path
import benchmark
import topic_benchmark

ROOT = Path(__file__).resolve().parent


class BenchmarkTests(unittest.TestCase):
    def test_run_scores_committed_seed_on_fixed_cases(self):
        result = benchmark.run(ROOT / 'seed/best.pt')
        self.assertEqual(result['model'], str(ROOT / 'seed/best.pt'))
        self.assertEqual(result['step'], 10100)
        self.assertEqual(result['total'], len(benchmark.CASES))
        self.assertEqual(len(result['cases']), len(benchmark.CASES))
        self.assertEqual(result['matched'], sum(c['match'] for c in result['cases']))
        self.assertEqual(result['valid'], sum(c['valid'] for c in result['cases']))
        self.assertGreater(result['matched'], 0)

    def test_topic_benchmark_runs_real_topic_links(self):
        result = topic_benchmark.run()
        self.assertEqual(result['step'], 10100)
        self.assertEqual(result['total'], 48)
        self.assertEqual(len(result['cases']), 48)
        self.assertEqual(result['correct'], sum(c['match'] for c in result['cases']))
        self.assertEqual(result['references'],
                         sum(c['status'] == 'experimental_suggestion' for c in result['cases']))
        self.assertEqual(result['storage']['topics'], 2)
        self.assertGreater(result['correct'], 0)


if __name__ == '__main__':
    unittest.main()
