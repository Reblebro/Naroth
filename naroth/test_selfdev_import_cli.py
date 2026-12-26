import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_selfdev_import97 import local_fixture


class SelfdevImportCliTests(unittest.TestCase):
    def test_cli_with_real_artifact_source_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact, source, digest = local_fixture(Path(tmp))
            here = Path(__file__).resolve().parent
            proc = subprocess.run(
                [sys.executable, '-B', str(here / 'test_selfdev_import97.py'),
                 '--artifact', str(artifact), '--source', str(source), '--digest', digest],
                cwd=here, capture_output=True, text=True, timeout=60,
            )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('OK', proc.stderr)
        self.assertIn('Ran 11 tests', proc.stderr)


if __name__ == '__main__':
    unittest.main()
