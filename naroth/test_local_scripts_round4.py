import ast
import contextlib
import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import self_dossier

ROOT = Path(__file__).resolve().parent


@contextlib.contextmanager
def run_in_directory(directory):
    old = os.getcwd()
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(old)


@contextlib.contextmanager
def redirect_script_outputs(directory, names):
    original = Path.write_text

    def redirected(path, data, *args, **kwargs):
        target = path
        if path.parent.resolve() == ROOT and path.name in names:
            target = directory / path.name
        return original(target, data, *args, **kwargs)

    with patch.object(Path, 'write_text', redirected):
        yield


class LocalScriptEntrypointTests(unittest.TestCase):
    def test_dossier_demo18_runs_real_script_and_redirects_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            repo_output = ROOT / 'self-development-v18.json'
            self.assertFalse(repo_output.exists())
            out = io.StringIO()
            with redirect_script_outputs(temp, {'self-development-v18.json'}), contextlib.redirect_stdout(out):
                runpy.run_path(str(ROOT / 'dossier_demo18.py'), run_name='__main__')
            data = json.loads((temp / 'self-development-v18.json').read_text())
            self.assertFalse(repo_output.exists())
            self.assertTrue(data['integrity_ok'])
            self.assertTrue(data['restored_revision_reused'])
            self.assertEqual(data['expanded']['modules'], len(self_dossier.MODULES))
            self.assertEqual(data['repeat_audit_status'], 'unchanged')
            self.assertEqual(data['comment_only_delta']['path'], 'hardware.py')
            self.assertEqual(data['added_function_delta']['path'], 'hardware.py')
            self.assertEqual(data['comment_only_delta']['status'], 'same_module_ast')
            self.assertTrue(all(f['status'] == 'unchanged_ast' for f in data['comment_only_delta']['functions']))
            self.assertEqual(data['comment_only_delta']['imports_added'], [])
            added = [f for f in data['added_function_delta']['functions'] if f['function'] == 'demo_added_function']
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0]['status'], 'added')
            self.assertIsInstance(data['median_repeat_seconds'], float)
            self.assertGreater(data['atlas_audit_records'], 0)
            self.assertEqual(json.loads(out.getvalue())['integrity_ok'], True)

    def test_persistent_reference_benchmark_outputs_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            argv = ['persistent_reference_benchmark.py', str(ROOT)]
            with run_in_directory(Path(tmp)), patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
                runpy.run_path(str(ROOT / 'persistent_reference_benchmark.py'), run_name='__main__')
            data = json.loads(out.getvalue())
            self.assertEqual(data['files'], 48)
            self.assertEqual(data['functions_per_file'], 80)
            self.assertEqual(data['repeats'], 15)
            self.assertGreaterEqual(data['cold_ms'], 0)
            self.assertGreaterEqual(data['warm_ms'], 0)
            self.assertEqual(data['reference'][0]['path'], '04.py')
            self.assertIn('def add', data['reference'][0]['reference'])

    def test_regression_scripts_use_temp_seed_and_write_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            seed = temp / 'seed'
            seed.mkdir()
            shutil.copyfile(ROOT / 'seed' / 'best.pt', seed / 'best.pt')
            shutil.copyfile(ROOT / 'seed' / 'composition-best.pt', seed / 'composition-best.pt')
            with run_in_directory(temp):
                for number in range(29, 34):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        runpy.run_path(str(ROOT / f'regression{number}.py'), run_name='__main__')
                    report = json.loads((temp / f'regression-v{number}.json').read_text())
                    self.assertGreater(report['combined']['total'], 0)
                    self.assertEqual(report['combined']['correct'],
                                     sum(v['correct'] for k, v in report.items() if k != 'combined'))
                    self.assertIn('plain', report)
                    self.assertIn('reference_fresh', report)
                    self.assertEqual(report, ast.literal_eval(out.getvalue()))

    def test_retrieval_curriculum_writes_real_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            out = io.StringIO()
            names = {'retrieval-train.jsonl', 'retrieval-validation.jsonl'}
            with redirect_script_outputs(temp, names), run_in_directory(temp), contextlib.redirect_stdout(out):
                runpy.run_path(str(ROOT / 'retrieval_curriculum.py'), run_name='__main__')
            self.assertEqual(out.getvalue().strip(), '12000 100')
            train = (temp / 'retrieval-train.jsonl').read_text().splitlines()
            valid = (temp / 'retrieval-validation.jsonl').read_text().splitlines()
            self.assertEqual(len(train), 12000)
            self.assertEqual(len(valid), 100)
            first = json.loads(train[0])['text']
            last = json.loads(valid[-1])['text']
            self.assertIn('def ', first)
            self.assertIn('def ', last)

    def test_repair_demo21_script_writes_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            out = io.StringIO()
            with redirect_script_outputs(temp, {'self-development-v21.json'}), contextlib.redirect_stdout(out):
                runpy.run_path(str(ROOT / 'repair_demo21.py'), run_name='__main__')
            data = json.loads((temp / 'self-development-v21.json').read_text())
            self.assertEqual(data['summary']['tasks'], 24)
            self.assertEqual(data['summary']['old_completed_source_rejected'], 24)
            self.assertIn('timing', data)
            self.assertEqual(len(data['timing']['samples_seconds']['repair']), 9)
            self.assertIn('old_completed_source_rejected', out.getvalue())


if __name__ == '__main__':
    unittest.main()
