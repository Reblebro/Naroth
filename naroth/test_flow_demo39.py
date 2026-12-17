import unittest
import flow_demo39


class FlowDemo39Tests(unittest.TestCase):
    def test_benchmark_scores_all_generated_cases(self):
        result = flow_demo39.benchmark()
        self.assertEqual(result['total'], 120)
        self.assertEqual(len(result['rows']), 120)
        self.assertEqual(result['v39_correct'], sum(r['correct'] for r in result['rows']))
        self.assertEqual(result['v38_supported'], sum(r['v38'] != 'unsupported' for r in result['rows']))
        self.assertIn('Targeted synthetic multi-function comprehension', result['scope'])


if __name__ == '__main__':
    unittest.main()
