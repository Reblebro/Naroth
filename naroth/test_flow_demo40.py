import unittest
from pathlib import Path
import flow_demo40

ROOT = Path(__file__).resolve().parent


class FlowDemo40Tests(unittest.TestCase):
    def test_load_previous_and_benchmark_compare_real_module(self):
        previous = flow_demo40.load_previous(ROOT / 'function_flow.py')
        self.assertTrue(hasattr(previous, 'analyze'))
        result = flow_demo40.benchmark(previous)
        self.assertEqual(result['total'], 120)
        self.assertEqual(len(result['rows']), 120)
        self.assertEqual(result['before_supported'], sum(r['before']['supported'] for r in result['rows']))
        self.assertEqual(result['after_supported'], sum(r['after']['supported'] for r in result['rows']))
        self.assertEqual(result['before_correct'], sum(r['before']['correct'] for r in result['rows']))
        self.assertEqual(result['after_correct'], sum(r['after']['correct'] for r in result['rows']))
        self.assertEqual(result['legacy_total'], 120)
        self.assertGreaterEqual(result['legacy_graphs_identical'], 0)
        self.assertIn('Targeted synthetic static value', result['scope'])


if __name__ == '__main__':
    unittest.main()
