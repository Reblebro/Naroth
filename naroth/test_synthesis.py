import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import synthesis


class SynthesisMainTests(unittest.TestCase):
    def test_main_synthesizes_expression_from_local_specs(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            fit = temp / 'fit.json'
            fit.write_text(json.dumps({'function': 'add', 'cases': [
                {'args': [2, 0], 'expected': 2},
                {'args': [2, 3], 'expected': 5},
                {'args': [-4, 2], 'expected': -2}]}))
            held = temp / 'held.json'
            held.write_text(json.dumps({'function': 'add', 'cases': [
                {'args': [1, 1], 'expected': 2},
                {'args': [5, 2], 'expected': 7}]}))
            stdout = io.StringIO()
            argv = ['synthesis.py', 'synthesize', 'def add(x,y):\n    return ',
                    str(fit), '--validation', str(held)]
            with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                synthesis.main()
            result = json.loads(stdout.getvalue())
            self.assertEqual(result['status'], 'validation_pass')
            self.assertIn(result['completion'], ('x + y', 'y + x'))
            self.assertEqual(result['validation']['passed'], 2)


if __name__ == '__main__':
    unittest.main()
