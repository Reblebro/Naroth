import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
import frame_demo45

ROOT = Path(__file__).resolve().parent


class FrameDemo45Tests(unittest.TestCase):
    def test_main_against_temp_v44_module_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / 'naroth'
            (repo / 'frame-example-v45').mkdir(parents=True)
            (base / 'seth-native-v44').mkdir()
            shutil.copyfile(ROOT / 'project_logs.py', base / 'seth-native-v44' / 'project_logs.py')
            old_file = frame_demo45.__file__
            old_argv = sys.argv
            frame_demo45.__file__ = str(repo / 'frame_demo45.py')
            sys.argv = ['frame_demo45.py']
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    frame_demo45.main()
            finally:
                frame_demo45.__file__ = old_file
                sys.argv = old_argv
            out = json.loads(buf.getvalue())
            saved = json.loads((repo / 'frame-report-v45.json').read_text())
            previous = (repo / 'frame-example-v45' / 'previous.log').read_bytes()
            current = (repo / 'frame-example-v45' / 'current.log').read_bytes()
        self.assertEqual(len(out['cases']), 6)
        self.assertEqual(out['changed_cases'], 5)
        self.assertEqual(out['old_correct'], 1)
        self.assertEqual(out['old_changes_flagged'], 0)
        self.assertEqual(out['new_correct'], 6)
        self.assertEqual(out['new_changes_flagged'], 5)
        self.assertTrue(previous.startswith(b'Fatal signal 11\n'))
        self.assertTrue(current.startswith(b'Fatal signal 11\n'))
        self.assertTrue(any(x['status'] != 'unchanged' for x in saved['frame_changes']))


if __name__ == '__main__':
    unittest.main()
