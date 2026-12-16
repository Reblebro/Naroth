import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import calculation_demo28 as demo


class CalculationDemoTests(unittest.TestCase):
    def test_cli_writes_targeted_review_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            try:
                os.chdir(tmp)
                out = io.StringIO()
                with redirect_stdout(out):
                    demo.main()
                report = json.loads(Path('self-development-v30.json').read_text())
            finally:
                os.chdir(previous)
            self.assertEqual(report['summary']['tasks'], 12)
            self.assertEqual(len(report['rows']), 12)
            self.assertEqual(report['summary']['new_matched'],
                             sum(r['report']['status'] == 'domain_matched' for r in report['rows']))
            self.assertIn('tasks', out.getvalue())


if __name__ == '__main__':
    unittest.main()
