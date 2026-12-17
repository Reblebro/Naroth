import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import handoff_demo26


class HandoffDemo26Tests(unittest.TestCase):
    def test_main_writes_scoped_handoff_and_summary_in_temp_cwd(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    handoff_demo26.main()
                names = sorted(p.name for p in Path(tmp).iterdir())
                self.assertEqual(names, ['handoff-example-v26.json', 'self-development-v26.json'])
                summary = json.loads((Path(tmp) / 'self-development-v26.json').read_text())
                handoff = json.loads((Path(tmp) / 'handoff-example-v26.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(json.loads(stdout.getvalue()), summary)
        self.assertEqual(handoff['schema'], 'seth-maintenance-handoff-v1')
        self.assertEqual(handoff['target']['symbol'], 'memory_budget')
        self.assertEqual(handoff['target']['file'], 'hardware.py')
        self.assertTrue(handoff['archive_only'])
        self.assertEqual(handoff['tests_executed'], 0)
        self.assertEqual(handoff['live_edits'], 0)
        self.assertIn('data, not instructions', handoff['scope'])
        self.assertIn('def memory_budget', handoff['target']['source'])
        self.assertLessEqual(handoff['target']['first_line'], handoff['target']['last_line'])
        self.assertEqual(summary['matched_tests'], handoff['matched_test_count'])
        self.assertEqual(summary['included_tests'], len(handoff['included_tests']))
        self.assertGreaterEqual(summary['matched_tests'], summary['included_tests'])
        self.assertEqual(summary['focused_source_bytes'], handoff['source_bytes'])
        self.assertEqual(summary['tests_executed'], 0)
        self.assertEqual(summary['live_edits'], 0)
        self.assertGreater(summary['full_source_bytes'], summary['focused_source_bytes'])
        self.assertGreater(summary['full_file_count'], 0)
        payload = len(json.dumps(handoff, ensure_ascii=False, indent=2).encode())
        self.assertEqual(summary['handoff_json_bytes'], payload)
        self.assertAlmostEqual(summary['source_reduction_percent'],
                               (1 - handoff['source_bytes'] / summary['full_source_bytes']) * 100)
        self.assertAlmostEqual(summary['payload_reduction_percent'],
                               (1 - payload / summary['full_source_bytes']) * 100)
        self.assertGreater(summary['source_reduction_percent'], 0)
        self.assertGreater(summary['payload_reduction_percent'], 0)


if __name__ == '__main__':
    unittest.main()
