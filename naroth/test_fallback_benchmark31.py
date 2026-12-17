import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import fallback_benchmark31
import pair_demo30
import calculation_review as cr


class FallbackBenchmark31Tests(unittest.TestCase):
    def test_run_compares_pair_and_fallback_on_real_audit_rows(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with redirect_stdout(io.StringIO()):
                    pair_demo30.run()
                self.assertTrue((Path(tmp) / 'self-development-v30.json').is_file())
                shutil.copyfile('self-development-v30.json', 'pair-audit-v30.json')
                audit_rows = json.loads((Path(tmp) / 'pair-audit-v30.json').read_text())['rows']
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    fallback_benchmark31.run()
                report = json.loads((Path(tmp) / 'self-development-v31.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(report['scope'], fallback_benchmark31.__doc__)
        self.assertEqual(sorted(report['summary']), ['fallback', 'pairs'])
        self.assertGreater(len(audit_rows), 0)
        self.assertEqual(len(report['rows']), len(audit_rows))
        self.assertEqual([row['task'] for row in report['rows']],
                         list(range(1, len(audit_rows) + 1)))
        self.assertEqual(report['summary']['pairs']['domain_total'],
                         report['summary']['fallback']['domain_total'])
        self.assertEqual(report['summary']['pairs']['held_out_total'],
                         report['summary']['fallback']['held_out_total'])
        for label in ('pairs', 'fallback'):
            summary = report['summary'][label]
            rows = report['rows']
            self.assertEqual(summary['solved'], sum(
                1 for row in rows
                if row[label]['report']['status'] == 'validated_proposal'
                and row[label]['review']['status'] == 'domain_matched'))
            self.assertEqual(summary['held_out_pass'], sum(
                row[label]['report'].get('after_validation', {}).get('passed', 0)
                for row in rows))
            self.assertEqual(summary['held_out_total'], sum(
                len(row[label]['report']['validation']['cases']) for row in rows))
            self.assertEqual(summary['domain_pass'], sum(
                (row[label]['review'] or {}).get('counts', {}).get('candidate_pass', 0)
                for row in rows))
            self.assertEqual(summary['domain_total'], sum(
                21 ** len(cr.parse(row['baseline'], 'f')[0]) for row in rows))
            self.assertGreaterEqual(summary['held_out_pass'], 0)
            self.assertGreater(summary['domain_total'], 0)
            self.assertLessEqual(summary['domain_pass'], summary['domain_total'])
            self.assertGreaterEqual(summary['elapsed_ms'], 0)
        for row in report['rows']:
            self.assertEqual(row['baseline'], audit_rows[row['task'] - 1]['baseline'])
            self.assertEqual(row['reference'], audit_rows[row['task'] - 1]['reference'])
            for label in ('pairs', 'fallback'):
                self.assertIn('report', row[label])
                self.assertIn('review', row[label])
                self.assertGreaterEqual(row[label]['elapsed_ms'], 0)
        self.assertIn('pairs', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
