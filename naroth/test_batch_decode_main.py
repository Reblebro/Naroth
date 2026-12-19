import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import batch_decode as bd

ROOT = Path(__file__).resolve().parent


class BatchDecodeMainTests(unittest.TestCase):
    def test_main_real_requests_json_and_seed_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            req = Path(tmp) / 'requests.json'
            req.write_text(json.dumps([
                {'prompt': 'def add(x, y):\n    return ', 'tokens': 4},
                {'prompt': 'x = ', 'tokens': 2},
            ]))
            for batch_size in ('1', '2'):
                old = sys.argv
                sys.argv = ['batch_decode.py', '--model', str(ROOT / 'seed/best.pt'),
                            '--batch-size', batch_size, str(req)]
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        bd.main()
                finally:
                    sys.argv = old
                rows = json.loads(buf.getvalue())
                self.assertEqual(len(rows), 2)
                self.assertEqual([r['prompt'] for r in rows],
                                 ['def add(x, y):\n    return ', 'x = '])
                self.assertTrue(all(isinstance(r['completion'], str) for r in rows))


if __name__ == '__main__':
    unittest.main()
