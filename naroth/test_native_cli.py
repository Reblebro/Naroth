import io
import json
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native


class NativeTrainingTests(unittest.TestCase):
    def test_cli_train_info_and_local_corpus_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            corpus = temp / 'corpus.jsonl'
            corpus.write_text('\n'.join(json.dumps({'text': f'def f{i}(x):\n    return x + {i}\n'})
                                       for i in range(12)) + '\n')
            train_rows, val_rows, digest = native.corpus(corpus)
            self.assertEqual(len(train_rows) + len(val_rows), 12)
            self.assertEqual(len(val_rows), 1)
            self.assertEqual(len(digest), 64)
            model = native.Seth(context=8, dim=8, heads=2, layers=1)
            x, y = native.batch(train_rows, random.Random(5), 3, 8)
            self.assertEqual((x.shape, y.shape), (torch.Size([3, 8]), torch.Size([3, 8])))
            validation = native.evaluate(model, val_rows)
            self.assertIsInstance(validation, float)
            self.assertGreater(validation, 0)
            output = temp / 'best.pt'
            out = io.StringIO()
            argv = ['native.py', 'train', '--corpus', str(corpus), '--output', str(output),
                    '--steps', '1', '--every', '1', '--batch', '2', '--context', '8',
                    '--dim', '8', '--heads', '2', '--layers', '1', '--threads', '1']
            with patch.object(sys, 'argv', argv), redirect_stdout(out):
                native.main()
            self.assertTrue(output.is_file())
            saved = torch.load(output, map_location='cpu', weights_only=True)
            self.assertEqual(saved['step'], 1)
            self.assertEqual(saved['config'], {'context': 8, 'dim': 8, 'heads': 2, 'layers': 1})
            self.assertEqual(saved['corpus_sha256'], digest)
            out = io.StringIO()
            with patch.object(sys, 'argv', ['native.py', 'info', '--model', str(output)]), redirect_stdout(out):
                native.main()
            info = json.loads(out.getvalue())
            self.assertEqual(info['step'], 1)
            self.assertEqual(info['config'], {'context': 8, 'dim': 8, 'heads': 2, 'layers': 1})
            self.assertGreater(info['parameters'], 0)


if __name__ == '__main__':
    unittest.main()
