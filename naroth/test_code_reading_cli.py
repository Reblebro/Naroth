import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import code_reading as cr

ROOT = Path(__file__).resolve().parent


class CodeReadingCliTests(unittest.TestCase):
    def test_main_train_one_update_and_predict(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out = base / 'reading.pt'
            report = base / 'report.json'
            def run(*args):
                old = sys.argv
                sys.argv = ['code_reading.py', *map(str, args)]
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        cr.main()
                finally:
                    sys.argv = old
                return buf.getvalue()
            trained = run('train', '--base', ROOT / 'seed/best.pt',
                          '--output', out, '--report', report, '--steps', 1)
            data = json.loads(report.read_text())
            self.assertEqual(data['training_updates'], 1)
            self.assertEqual(data['selected_step'], 1)
            self.assertEqual(data['before']['total'], 360)
            self.assertEqual(data['after']['total'], 360)
            self.assertEqual(data['base_sha256'], hashlib.sha256((ROOT / 'seed/best.pt').read_bytes()).hexdigest())
            self.assertEqual(data['checkpoint_sha256'], hashlib.sha256(out.read_bytes()).hexdigest())
            self.assertEqual(set(data['before']['families']), {'operation', 'input', 'helper'})
            self.assertIn('after', trained)
            prompt = cr.examples(1, 3803, 'test')[0][0]
            predicted = json.loads(run('predict', prompt, '--model', out))
            self.assertIn(predicted['prediction'], cr.LABELS)
            self.assertEqual(set(predicted['scores']), set(cr.LABELS))
            self.assertAlmostEqual(sum(predicted['scores'].values()), 1.0, places=6)
            self.assertFalse(predicted['verified'])


if __name__ == '__main__':
    unittest.main()
