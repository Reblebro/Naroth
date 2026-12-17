import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import develop

ROOT = Path(__file__).resolve().parent


class DevelopMainTests(unittest.TestCase):
    def test_main_trains_one_step_in_temp_from_committed_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            corpus = temp / 'corpus.jsonl'
            validation = temp / 'validation.jsonl'
            corpus.write_text('\n'.join(json.dumps({'text': f'def f{i}(x):\n    return x+{i}\n'})
                                       for i in range(4)) + '\n')
            validation.write_text(json.dumps({'text': 'def f(x):\n    return x+1\n'}) + '\n')
            out = temp / 'run'
            stdout = io.StringIO()
            argv = ['develop.py', '--genesis', str(ROOT / 'seed/best.pt'),
                    '--corpus', str(corpus), '--validation', str(validation),
                    '--output', str(out), '--steps', '1', '--every', '1',
                    '--archive-every', '1', '--batch', '1', '--context', '8', '--threads', '1']
            with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                develop.main()
            self.assertTrue((out / 'latest.pt').is_file())
            self.assertTrue((out / 'best.pt').is_file())
            self.assertTrue((out / 'step-10101.pt').is_file())
            metrics = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([m['step'] for m in metrics], [10100, 10101])
            self.assertTrue(all(m['best_loss'] <= m['validation_loss'] for m in metrics))
            self.assertIn('parameters; context 8', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
