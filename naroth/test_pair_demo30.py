import json
import os
import tempfile
import unittest
from pathlib import Path
import pair_demo30


class PairDemo30Tests(unittest.TestCase):
    def test_run_writes_summary_and_rows_in_temp_cwd(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                pair_demo30.run()
                report = json.loads(Path('self-development-v30.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(len(report['rows']), len(pair_demo30.TASKS))
        self.assertEqual(set(report['summary']), {'single', 'paired'})
        for key in ('single', 'paired'):
            summary = report['summary'][key]
            self.assertEqual(summary['solved'],
                             sum(r[key]['report']['status'] == 'validated_proposal' and
                                 r[key]['audit']['status'] == 'domain_matched' for r in report['rows']))
            self.assertEqual(summary['held_out_total'],
                             sum(len(r[key]['report']['validation']['cases']) for r in report['rows']))
            self.assertGreaterEqual(summary['wall_ms'], 0)
        self.assertEqual(report['summary']['paired']['solved'], 12)


if __name__ == '__main__':
    unittest.main()
