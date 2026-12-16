import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import binding87

ROOT = Path(__file__).resolve().parent


class Binding87MainTests(unittest.TestCase):
    def test_cli_trains_temp_pointer_from_committed_digit_fixture(self):
        digits = ROOT / 'trained76' / 'digit-brain.pt'
        with tempfile.TemporaryDirectory() as tmp:
            outdir = Path(tmp) / 'binding'
            out = io.StringIO()
            argv = ['binding87.py', '--digits', str(digits), '--out', str(outdir), '--steps', '50']
            with patch.object(sys, 'argv', argv), redirect_stdout(out):
                binding87.main()
            self.assertTrue((outdir / 'pointer.pt').is_file())
            report = json.loads((outdir / 'report.json').read_text())
            self.assertTrue(report['research_gate'])
            self.assertEqual(report['stress']['correct'], report['stress']['total'])
            self.assertEqual(report['digit_sha256'], hashlib.sha256(digits.read_bytes()).hexdigest())
            self.assertIn('RESULT', out.getvalue())
            self.assertGreater(report['parameters'], 0)


if __name__ == '__main__':
    unittest.main()
