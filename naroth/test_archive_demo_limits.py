import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import atlas_demo
import refinement_benchmark


MAX_FILE = 256 * 1024
MAX_TOTAL = 64 * 1024 * 1024


class ArchiveLimitTests(unittest.TestCase):
    def assert_refused(self, archive, pattern):
        with patch.object(sys, 'argv', ['atlas_demo.py', str(archive)]), \
             patch.object(atlas_demo.workflow, 'create', side_effect=AssertionError('extraction proceeded')):
            with self.assertRaisesRegex(ValueError, pattern):
                atlas_demo.main()
        with patch.object(refinement_benchmark.workflow, 'create',
                          side_effect=AssertionError('extraction proceeded')):
            with self.assertRaisesRegex(ValueError, pattern):
                refinement_benchmark.run(archive)

    def test_rejects_too_many_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'many.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                for i in range(10001):
                    z.writestr(f'f{i:05}.cpp', b'x')
            self.assert_refused(archive, 'archive has too many members')

    def test_rejects_over_total_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'large.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                for i in range(MAX_TOTAL // MAX_FILE + 1):
                    z.writestr(f'f{i:05}.cpp', b'\0' * MAX_FILE)
            self.assert_refused(archive, 'archive too large')


if __name__ == '__main__':
    unittest.main()
