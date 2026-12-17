import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import adaptive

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


if __name__ == '__main__':
    unittest.main()
