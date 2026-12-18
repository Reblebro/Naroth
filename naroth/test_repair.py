import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import repair


class RepairMainTests(unittest.TestCase):
    def test_main_proposes_repair_from_local_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            source = temp / 'add.py'
            source.write_text('def add(x,y):\n    return x-y\n')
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
            argv = ['repair.py', 'repair-propose', str(source), str(fit), str(held)]
            with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                repair.main()
            result = json.loads(stdout.getvalue())
            self.assertEqual(result['status'], 'validated_proposal')
            self.assertEqual(result['engine'], 'arithmetic-repair-v1')
            self.assertEqual(result['method'], 'local_mutation')
            self.assertEqual(result['after_validation']['passed'], 2)
            self.assertEqual(result['scope'], 'Finite pure integer/boolean expression repair for ordinary calculation functions. Explicit expected results, no Python execution or live edits. Human review and independent regression required.')
            self.assertEqual(result['live_edits'], 0)
            self.assertIs(result['review_required'], True)
            self.assertIn('x + y', result['candidate'])


if __name__ == '__main__':
    unittest.main()
