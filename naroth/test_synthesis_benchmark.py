import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import behavior
import synthesis_benchmark

ROOT = Path(__file__).resolve().parent


class SynthesisBenchmarkTests(unittest.TestCase):
    def test_main_runs_one_real_task_and_writes_report(self):
        first = next(iter(synthesis_benchmark.tasks()))
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            (temp / 'seed').mkdir()
            shutil.copyfile(ROOT / 'seed/best.pt', temp / 'seed/best.pt')
            shutil.copyfile(ROOT / 'seed/composition-best.pt',
                            temp / 'seed/composition-best.pt')
            stdout = io.StringIO()
            with patch.object(synthesis_benchmark, 'ROOT', temp), \
                    patch.object(synthesis_benchmark, 'tasks', lambda: iter([first])), \
                    redirect_stdout(stdout):
                synthesis_benchmark.main()
            report = json.loads((temp / 'synthesis-v16.json').read_text())
        self.assertEqual(report['total'], 1)
        self.assertEqual(len(report['rows']), 1)
        row = report['rows'][0]
        self.assertEqual(row['function'], first[1]['function'])
        self.assertEqual(report['old_solved'], int(row['old_solved']))
        self.assertEqual(report['new_solved'],
                         int(row['new']['status'] == 'validation_pass'))
        self.assertEqual(report['old_solved'],
                         sum(int(item['old_solved']) for item in report['rows']))
        self.assertEqual(report['new_solved'],
                         sum(int(item['new_solved']) for item in report['rows']))
        self.assertGreaterEqual(report['old_total_seconds'], 0)
        self.assertGreaterEqual(report['new_total_seconds'], 0)
        self.assertGreaterEqual(row['old_seconds'], 0)
        self.assertGreaterEqual(row['new_seconds'], 0)
        self.assertEqual(row['old_audit'],
                         behavior.evaluate(first[0] + row['old_completion'] + '\n', first[2]))
        self.assertIn('40 synthetic integer/boolean functions', report['scope'])
        self.assertIn(row['function'], stdout.getvalue())
        self.assertIn('old=', stdout.getvalue())
        self.assertIn('new=', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
