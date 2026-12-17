import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import compare17
import synthesis_benchmark

ROOT = Path(__file__).resolve().parent


class Compare17Tests(unittest.TestCase):
    def test_load_old_imports_explicit_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old_solver.py"
            path.write_text("VALUE = 17\ndef solve(x):\n    return x + 1\n")
            try:
                module = compare17.load_old(path)
                self.assertEqual(module.VALUE, 17)
                self.assertEqual(module.solve(4), 5)
            finally:
                sys.modules.pop("synthesis_baseline", None)

    def test_load_old_raises_for_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                compare17.load_old(Path(tmp) / "missing.py")

    def test_main_runs_paired_comparison_on_small_real_tasks(self):
        first = next(iter(synthesis_benchmark.tasks()))
        extended = next(iter(compare17.extended_tasks()))
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            stdout = io.StringIO()
            try:
                with patch.object(compare17, 'ROOT', temp), \
                        patch.object(synthesis_benchmark, 'tasks', lambda: iter([first])), \
                        patch.object(compare17, 'extended_tasks', lambda: iter([extended])), \
                        patch.object(sys, 'argv', ['compare17.py', str(ROOT / 'synthesis.py')]), \
                        redirect_stdout(stdout):
                    compare17.main()
                report = json.loads((temp / 'comparison-v17.json').read_text())
            finally:
                sys.modules.pop('synthesis_baseline', None)
        self.assertEqual(sorted(report['summary']), ['extended16', 'prior40'])
        self.assertEqual(len(report['rows']), 2)
        for suite, task in (('prior40', first), ('extended16', extended)):
            entry = report['summary'][suite]
            self.assertEqual(entry['old']['total'], 1)
            self.assertEqual(entry['new']['total'], 1)
            row = next(item for item in report['rows'] if item['suite'] == suite)
            self.assertEqual(row['function'], task[1]['function'])
            self.assertEqual(row['old']['status'], row['new']['status'])
            self.assertEqual(entry['old']['solved'],
                             int(row['old']['status'] == 'validation_pass'))
            self.assertEqual(entry['new']['solved'],
                             int(row['new']['status'] == 'validation_pass'))
            for key in ('seconds', 'attempts', 'branch_probes', 'directed_probes'):
                self.assertGreaterEqual(entry['old'][key], 0)
                self.assertGreaterEqual(entry['new'][key], 0)
        self.assertIn('prior40', stdout.getvalue())
        self.assertIn('extended16', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
