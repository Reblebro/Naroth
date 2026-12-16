import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native
import focus

ROOT = Path(__file__).resolve().parent


class FocusTrainingTests(unittest.TestCase):
    def test_evaluate_uses_masked_validation_rows(self):
        rows = focus.records(ROOT / 'retrieval-validation.jsonl')[:2]
        torch.manual_seed(1)
        model = native.Seth(context=32, dim=8, heads=2, layers=1)
        value = focus.evaluate(model, rows)
        self.assertIsInstance(value, float)
        self.assertTrue(torch.isfinite(torch.tensor(value)))

    def test_cli_trains_temp_checkpoints_from_committed_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            outdir = Path(tmp) / 'focus'
            out = io.StringIO()
            argv = ['focus.py', '--genesis', str(ROOT / 'seed/latest.pt'),
                    '--corpus', str(ROOT / 'retrieval-train.jsonl'),
                    '--validation', str(ROOT / 'retrieval-validation.jsonl'),
                    '--output', str(outdir), '--steps', '1', '--every', '1',
                    '--archive-every', '1', '--batch', '1', '--threads', '1']
            with patch.object(sys, 'argv', argv), redirect_stdout(out):
                focus.main()
            self.assertTrue((outdir / 'best.pt').is_file())
            self.assertTrue((outdir / 'latest.pt').is_file())
            self.assertTrue((outdir / 'step-10101.pt').is_file())
            metrics = json.loads((outdir / 'metrics.jsonl').read_text().splitlines()[-1])
            self.assertEqual(metrics['step'], 10101)
            self.assertIn('completion_validation_loss', metrics)
            self.assertLessEqual(metrics['best_loss'], metrics['completion_validation_loss'])


if __name__ == '__main__':
    unittest.main()
