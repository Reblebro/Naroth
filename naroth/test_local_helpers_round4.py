import io
import json
import os
import random
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import native_repair95
import overnight_candidate
import project_structure

ROOT = Path(__file__).resolve().parent


class NativeRepair95BranchTests(unittest.TestCase):
    def test_template_fixture_and_lower_verify_guards(self):
        with self.assertRaisesRegex(ValueError, 'group'):
            native_repair95.templates('unknown-group', random.Random(1), 'train')
        with self.assertRaisesRegex(ValueError, 'could not generate fixture'):
            native_repair95.fixture(random.Random(1), 'test', depth=20, group='arithmetic')
        self.assertFalse(native_repair95.lower_verify('def f(a, b):\n    return a @ b\n', []))


class ProjectStructureRaceGuardTests(unittest.TestCase):
    def test_source_changed_between_fstat_calls_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'changing.py'
            path.write_text('x = 1\n')
            real_fstat = os.fstat
            calls = []

            def fstat_then_change(fd):
                info = real_fstat(fd)
                calls.append(info.st_size)
                if len(calls) == 1:
                    with path.open('ab') as handle:
                        handle.write(b'x = 2\n')
                return info

            with patch.object(project_structure.os, 'fstat', side_effect=fstat_then_change):
                with self.assertRaisesRegex(ValueError, 'changed or exceeded size limit'):
                    project_structure.read_source(path)
            self.assertEqual(calls, [6, 12])


class OvernightCandidateBranchTests(unittest.TestCase):
    def test_failure_path_cli_guard_and_script_help(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            drop = temp / 'drop'
            drop.mkdir()
            env = {'HOME': str(temp)}
            with patch.dict(os.environ, env):
                with patch.object(overnight_candidate, 'ROOT', temp):
                    with self.assertRaises(FileNotFoundError):
                        overnight_candidate.run(1, 16, drop)
            report = json.loads((drop / 'overnight.json').read_text())
            self.assertEqual(report['status'], 'failed')
            self.assertEqual(report['failure_type'], 'FileNotFoundError')
            self.assertEqual(report['completed_steps'], 0)
            err = io.StringIO()
            with patch.object(sys, 'argv', ['overnight_candidate.py', '--steps', '0', '--destination', str(drop)]), redirect_stderr(err):
                with self.assertRaises(SystemExit) as exited:
                    overnight_candidate.main()
            self.assertEqual(exited.exception.code, 2)
            self.assertIn('steps 1-1200, cases 16-128', err.getvalue())
            out = io.StringIO()
            with patch.object(sys, 'argv', ['overnight_candidate.py', '--help']), redirect_stdout(out):
                with self.assertRaises(SystemExit) as exited:
                    runpy.run_path(str(ROOT / 'overnight_candidate.py'), run_name='__main__')
            self.assertEqual(exited.exception.code, 0)
            self.assertIn('--destination', out.getvalue())


if __name__ == '__main__':
    unittest.main()
