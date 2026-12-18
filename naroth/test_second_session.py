import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import second_session


class SecondSessionTests(unittest.TestCase):
    def test_main_prints_follow_up_diagnostic_and_matches_exit_code(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                stdout = io.StringIO()
                with patch.object(sys, 'argv', ['second_session.py']), redirect_stdout(stdout):
                    code = second_session.main()
                self.assertEqual(list(Path(tmp).iterdir()), [])
            finally:
                os.chdir(old)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report['format'], 'seth-second-session-v1')
        self.assertEqual(report['release'], '0.49')
        self.assertIn(report['status'], ('pass', 'needs_review'))
        self.assertEqual(report['baseline']['format'], 'seth-first-session-v1')
        self.assertEqual(len(report['repairs']), len(second_session.TASKS))
        self.assertEqual(len(second_session.TASKS), 6)
        self.assertEqual(len(report['comprehension']), 2)
        checks = report['checks']
        self.assertEqual(checks['repairs_total'], len(second_session.TASKS))
        self.assertEqual(checks['repairs_passed'],
                         sum(1 for row in report['repairs'] if row['passed']))
        self.assertEqual(checks['final_checks_total'],
                         sum(row['counts']['total'] for row in report['repairs']))
        self.assertEqual(checks['final_checks_passed'],
                         sum(row['counts']['after'] for row in report['repairs']))
        self.assertEqual(checks['flow_total'], 2)
        self.assertEqual(checks['flow_passed'],
                         sum(1 for row in report['comprehension'] if row['passed']))
        passed = (report['baseline']['status'] == 'pass'
                  and checks['repairs_passed'] == checks['repairs_total']
                  and checks['flow_passed'] == checks['flow_total'])
        self.assertEqual(report['status'], 'pass' if passed else 'needs_review')
        self.assertEqual(code, 0 if passed else 1)

    def test_status_pass_requires_passing_baseline(self):
        with patch.object(second_session, 'TASKS', ()), \
                patch.object(second_session, 'FLOW', ()), \
                patch.object(second_session.fs, 'collect', return_value={'status': 'pass'}):
            report = second_session.collect()
        self.assertEqual(report['baseline']['status'], 'pass')
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['checks'], {'repairs_passed': 0, 'repairs_total': 0,
                                             'final_checks_passed': 0, 'final_checks_total': 0,
                                             'flow_passed': 0, 'flow_total': 0})


if __name__ == '__main__':
    unittest.main()
