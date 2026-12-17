import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import benchmark
import retrieval_curriculum
import runtime_regression


class RuntimeRegressionTests(unittest.TestCase):
    def test_main_writes_comparison_for_small_real_cases(self):
        item = next(iter(retrieval_curriculum.build(48, 62397, 'check_')))
        ref, header, last = item['text'].splitlines()
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                stdout = io.StringIO()
                with patch.object(benchmark, 'CASES', benchmark.CASES[:1]), \
                        patch.object(retrieval_curriculum, 'build',
                                     lambda *args, **kwargs: iter([item])), \
                        redirect_stdout(stdout):
                    runtime_regression.main()
                report = json.loads(Path('runtime-regression-v06.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(report['step'], 10100)
        self.assertEqual(report['threads'], 2)
        self.assertIn('Previously used elementary coding benchmark', report['scope'])
        self.assertEqual(sorted(report['summary']), ['plain', 'retrieved'])
        for group in ('plain', 'retrieved'):
            summary = report['summary'][group]
            self.assertEqual(summary['total'], 1)
            self.assertEqual(summary['identical'], 1)
            for backend in ('baseline', 'cached'):
                self.assertIn(summary[backend]['correct'], (0, 1))
                self.assertLessEqual(summary[backend]['correct'], summary['total'])
                self.assertGreaterEqual(summary[backend]['total_seconds'], 0)
        self.assertEqual(len(report['cases']), 2)
        plain = report['cases'][0]
        retrieved = report['cases'][1]
        self.assertEqual(plain['group'], 'plain')
        self.assertEqual(plain['prompt'], benchmark.CASES[0][0])
        self.assertEqual(plain['expected'], benchmark.CASES[0][1])
        self.assertEqual(retrieved['group'], 'retrieved')
        self.assertEqual(retrieved['prompt'], ref + '\n' + header + '\n    return ')
        self.assertEqual(retrieved['expected'], last.removeprefix('    return '))
        for entry in (plain, retrieved):
            self.assertTrue(entry['identical'])
            self.assertEqual(entry['baseline']['raw'], entry['cached']['raw'])
            for backend in ('baseline', 'cached'):
                self.assertIn(entry[backend]['match'], (False, True, 0, 1))
                self.assertIsInstance(entry[backend]['raw'], str)
                self.assertGreaterEqual(entry[backend]['seconds'], 0)
        self.assertEqual(json.loads(stdout.getvalue()), report['summary'])


if __name__ == '__main__':
    unittest.main()
