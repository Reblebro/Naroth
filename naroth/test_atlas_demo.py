import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
import atlas_demo


class AtlasDemoTests(unittest.TestCase):
    def test_main_zip_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'source.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('src/game-expedition.cpp', 'void witnessPose(){ int pose = 1; }\n')
                z.writestr('README.md', 'witnessPose documentation\n')
            old = sys.argv
            sys.argv = ['atlas_demo.py', str(archive)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    atlas_demo.main()
            finally:
                sys.argv = old
        r = json.loads(buf.getvalue())
        self.assertEqual(r['indexed_scale_files'], 2)
        self.assertTrue(r['integrity'])
        self.assertEqual(r['original_work_items'], 2)
        self.assertEqual(r['arithmetic'][0]['candidate_passed'], 3)
        self.assertGreater(r['self_audit']['modules'], 0)
        self.assertEqual(r['timing_repeats'], 15)
        self.assertGreaterEqual(r['median_scale_atlas_ms'], 0)


if __name__ == '__main__':
    unittest.main()
