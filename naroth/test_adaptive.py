import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import adaptive
import benchmark
import intelligence

ROOT = Path(__file__).resolve().parent


class AdaptiveMainTests(unittest.TestCase):
    def test_main_complete_uses_committed_checkpoints(self):
        stdout = io.StringIO()
        argv = ['adaptive.py', '--general', str(ROOT / 'seed/best.pt'),
                '--specialist', str(ROOT / 'seed/composition-best.pt'),
                'complete', 'def add(x,y):\n    return ', '--tokens', '4']
        with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
            adaptive.main()
        result = json.loads(stdout.getvalue())
        self.assertEqual(result['status'], 'experimental_suggestion')
        self.assertIn(result['route'], ('general', 'composition'))
        self.assertEqual(result['step'], 10100)
        self.assertEqual(len(result['model_sha256']), 64)
        self.assertIsInstance(result['completion'], str)
        self.assertIsInstance(result['syntax_valid'], bool)
        self.assertFalse(result['verified'])

    def test_evaluate_scores_tiny_real_group_with_committed_models(self):
        item = benchmark.CASES[0]
        with patch.object(intelligence, 'groups', return_value={'plain': [item]}):
            result = adaptive.evaluate(ROOT / 'seed/best.pt',
                                       ROOT / 'seed/composition-best.pt')
        self.assertEqual(sorted(result), ['plain'])
        group = result['plain']
        self.assertEqual(group['total'], 1)
        self.assertEqual(len(group['cases']), 1)
        row = group['cases'][0]
        self.assertEqual(row['prompt'], item[0])
        self.assertEqual(row['expected'], item[1])
        self.assertEqual(row['route'], 'general')
        self.assertIn(row['baseline_match'], (False, True, 0, 1))
        self.assertIn(row['adaptive_match'], (False, True, 0, 1))
        self.assertEqual(group['baseline'], int(row['baseline_match']))
        self.assertEqual(group['adaptive'], int(row['adaptive_match']))
        self.assertEqual(group['adaptive'], group['baseline'])
        self.assertEqual(row['baseline'], row['adaptive'])
        self.assertEqual(group['specialist_routes'], 0)


if __name__ == '__main__':
    unittest.main()
