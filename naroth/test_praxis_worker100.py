import io
import json
import math
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native
import multiplicity99 as m
import praxis100 as p
import praxis_worker100 as worker

ROOT = Path(__file__).resolve().parent


class PraxisWorker100Tests(unittest.TestCase):
    def test_main_runs_bounded_300_step_worker_in_temp(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            torch.manual_seed(123)
            parent = native.Seth(**m.PARENT_CONFIG)
            parent.eval()
            parent_path = temp / 'parent.pt'
            native.save(dict(config=parent.config, model=parent.state_dict(), step=13050),
                        parent_path)
            parent_hash = m.digest(parent_path)
            cfg = json.loads((ROOT / 'praxis/plan.json').read_text())
            cfg['parent_sha256'] = parent_hash
            cfg['steps'] = 300
            commit, run = 'a' * 40, '1'
            with patch.object(p, 'plan', lambda: cfg):
                manifest = p.manifest('generative', commit, run)
                manifest_path = temp / 'manifest.json'
                m.save(manifest_path, manifest)
                out = temp / 'worker'
                stdout = io.StringIO()
                argv = ['praxis_worker100.py', '--parent', str(parent_path),
                        '--manifest', str(manifest_path), '--out', str(out),
                        '--arm', 'generative', '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    worker.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['candidate.pt', 'receipt.json', 'resume.pt'])
                receipt = m.load(out / 'receipt.json')
                self.assertEqual(receipt['format'], 'naroth-praxis-receipt-v1')
                self.assertEqual(receipt['status'], 'complete')
                self.assertEqual(receipt['backend'], 'native-neural')
                self.assertEqual(receipt['arm'], 'generative')
                self.assertEqual(receipt['run'], run)
                self.assertEqual(receipt['commit'], commit)
                self.assertEqual(receipt['manifest_sha256'], m.objhash(manifest))
                self.assertEqual(receipt['parent_sha256'], parent_hash)
                self.assertEqual(receipt['candidate_sha256'], m.digest(out / 'candidate.pt'))
                self.assertEqual(receipt['resume_sha256'], m.digest(out / 'resume.pt'))
                self.assertEqual(receipt['candidate_bytes'],
                                 (out / 'candidate.pt').stat().st_size)
                self.assertLessEqual((out / 'resume.pt').stat().st_size, 32 * 1024 * 1024)
                self.assertLessEqual(receipt['candidate_bytes'], cfg['checkpoint_limit'])
                self.assertEqual(receipt['updates'], 300)
                self.assertEqual(receipt['resumed_from'], 0)
                self.assertIn(receipt['selected_step'], (0, 300))
                self.assertEqual(receipt['architecture'], 'byte')
                self.assertEqual(receipt['parameters'], m.count(parent))
                self.assertEqual(receipt['selected_parameters'], m.count(parent))
                self.assertEqual(receipt['initial_logit_error'], 0.0)
                self.assertEqual(receipt['base']['total'], 48)
                self.assertEqual(receipt['selected']['total'], 48)
                self.assertEqual(set(receipt['base']['groups']), set(p.FAMILIES))
                self.assertEqual(set(receipt['selected']['groups']), set(p.FAMILIES))
                self.assertEqual(len(receipt['history']), 1)
                self.assertEqual(receipt['history'][0]['step'], 300)
                self.assertEqual(receipt['history'][0]['metric']['total'], 48)
                self.assertIsInstance(receipt['history'][0]['selected'], bool)
                self.assertTrue(math.isfinite(receipt['history'][0]['supervised_loss']))
                if receipt['selected_step'] == 0:
                    self.assertEqual(receipt['selected'], receipt['base'])
                else:
                    self.assertEqual(receipt['selected'],
                                     receipt['history'][0]['metric'])
                self.assertGreater(receipt['tokens'], 0)
                self.assertGreater(receipt['target_tokens'], 0)
                self.assertLessEqual(receipt['target_tokens'], receipt['tokens'])
                self.assertGreaterEqual(receipt['padded_positions'], receipt['tokens'])
                self.assertGreater(receipt['seconds'], 0)
                self.assertGreaterEqual(receipt['cpu_seconds'], 0)
                self.assertGreater(receipt['peak_mib'], 0)
                self.assertIn('PRAXIS_STEP', stdout.getvalue())
                self.assertIn('PRAXIS_WORKER', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
