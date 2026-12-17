import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import first_session
import calculation_practice as practice


class FirstSessionTests(unittest.TestCase):
    def test_main_prints_diagnostic_and_matches_exit_code(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                stdout = io.StringIO()
                with patch.object(sys, 'argv', ['first_session.py']), redirect_stdout(stdout):
                    code = first_session.main()
                self.assertEqual(list(Path(tmp).iterdir()), [])
            finally:
                os.chdir(old)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report['format'], 'seth-first-session-v1')
        self.assertEqual(report['release'], '0.49')
        self.assertIn(report['status'], ('pass', 'needs_review'))
        self.assertIn(report['runtime']['threads'], (1, 2))
        self.assertEqual(sorted(report['models']), ['composition', 'general', 'reading'])
        checks = report['checks']
        self.assertEqual(checks['models_total'], 3)
        self.assertEqual(checks['models_passed'],
                         sum(1 for row in report['models'].values() if row['forward_ok']))
        self.assertEqual(len(report['repairs']), len(practice.TASKS))
        self.assertEqual(checks['repairs_total'], len(practice.TASKS))
        self.assertEqual(checks['repairs_passed'],
                         sum(1 for row in report['repairs'] if row['passed']))
        self.assertEqual(checks['comprehension_passed'], report['comprehension']['passed'])
        passed = (checks['models_passed'] == checks['models_total']
                  and checks['repairs_passed'] == checks['repairs_total']
                  and checks['comprehension_passed'])
        self.assertEqual(report['status'], 'pass' if passed else 'needs_review')
        self.assertEqual(code, 0 if passed else 1)


if __name__ == '__main__':
    unittest.main()
