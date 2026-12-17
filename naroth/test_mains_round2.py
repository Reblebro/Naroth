"""Real local runs for remaining mains that need no Docker, network, or GUI."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import torch

import intelligence
import native
import native_repair92 as r92
import native_repair93 as r93
import native_repair94 as r94
import native_repair95 as r95
import neural76
import overnight_candidate
import release_updater

ROOT = Path(__file__).resolve().parent


def run_cli(module, argv, cwd=None):
    old_argv = sys.argv
    old_cwd = os.getcwd()
    inserted = str(ROOT) not in sys.path
    if inserted:
        sys.path.insert(0, str(ROOT))
    try:
        sys.argv = list(argv)
        if cwd is not None:
            os.chdir(cwd)
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                result = module.main()
            except SystemExit as exc:
                return ('SystemExit', str(exc))
            return ('ok', result)
    finally:
        if cwd is not None:
            os.chdir(old_cwd)
        sys.argv = old_argv
        if inserted and str(ROOT) in sys.path:
            sys.path.remove(str(ROOT))


class RepairMainTests(unittest.TestCase):
    def test_repair92_full_local_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            approved = tmp / 'approved'
            status = run_cli(r92, ['native_repair92.py', 'train', '--out', str(approved),
                                   '--steps', '25', '--threads', '1'])
            self.assertEqual(status, ('ok', 0))
            report = json.loads((approved / 'report.json').read_text())
            self.assertEqual(report['steps'], 25)
            self.assertTrue(report['research_gate'])
            self.assertEqual(report['checkpoint_sha256'],
                             hashlib.sha256((approved / 'repair.pt').read_bytes()).hexdigest())
            model = r92.load_approved(approved)
            self.assertIsInstance(model, r92.Brain)
            demo = tmp / 'demo'
            status = run_cli(r92, ['native_repair92.py', 'demo', '--model', str(approved),
                                   '--out', str(demo)])
            self.assertEqual(status, ('ok', 0))
            proposal = json.loads((demo / 'proposal.json').read_text())
            self.assertEqual(proposal['status'], 'verified_proposal')
            self.assertTrue((demo / 'candidate.py').is_file())
            self.assertIn('def score', (demo / 'candidate.py').read_text())
            self.assertTrue((demo / 'changes.patch').is_file())
            source = tmp / 'score.py'
            source.write_text("def score(x, y):\n    return (x - y) * x\n")
            pairs = ((3, 2), (4, 7), (-5, 8), (8, -4))
            search = [[list(xy), (xy[0] + xy[1]) * xy[0]] for xy in pairs]
            validation = [[list(xy), (xy[0] + xy[1]) * xy[0]]
                          for xy in ((31, 19), (-27, 12), (9, -32), (-24, -6))]
            cases = tmp / 'cases.json'
            cases.write_text(json.dumps({'search': search, 'validation': validation}))
            repaired = tmp / 'repaired'
            status = run_cli(r92, ['native_repair92.py', 'repair', '--model', str(approved),
                                   '--source', str(source), '--cases', str(cases),
                                   '--out', str(repaired)])
            self.assertEqual(status, ('ok', 0))
            repair_proposal = json.loads((repaired / 'proposal.json').read_text())
            self.assertEqual(repair_proposal['status'], 'verified_proposal')
            self.assertTrue((repaired / 'candidate.py').is_file())

    def test_repair93_main_short_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            status = run_cli(r93, ['native_repair93.py', '--steps', '50', '--out', str(out)])
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['steps'], 50)
            self.assertEqual(set(report['results']), {'one', 'two', 'three', 'unseen_shape'})
            self.assertEqual(report['checkpoint_sha256'],
                             hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest())
            self.assertTrue((out / 'candidate.pt').is_file())
            self.assertEqual(status, ('ok', 0 if report['research_gate'] else 1))

    def test_repair94_clone_and_short_training_main(self):
        torch.set_num_threads(1)
        model = r94.r.Brain()
        cloned = r94.clone(model)
        self.assertEqual(set(cloned), set(model.state_dict()))
        for name, value in model.state_dict().items():
            self.assertTrue(torch.equal(cloned[name], value))
            self.assertNotEqual(cloned[name].data_ptr(), value.data_ptr())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            status = run_cli(r94, ['native_repair94.py', '--out', str(out), '--steps', '400',
                                   '--shards', '1', '--fixtures-per-shard', '16'])
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['steps'], 400)
            self.assertEqual(report['presentations'], 12800)
            self.assertEqual(report['generated_fixtures'], 16)
            self.assertEqual(report['checkpoint_sha256'],
                             hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest())
            for name in ('short400.pt', 'candidate.pt', 'latest.pt', 'progress.json', 'report.json'):
                self.assertTrue((out / name).is_file())
            self.assertEqual(status, ('ok', 0 if report['research_gate'] else 1))

    def test_repair95_main_short_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            status = run_cli(r95, ['native_repair95.py', '--out', str(out),
                                   '--presentations', '10000', '--shards', '1',
                                   '--fixtures-per-shard', '16', '--test-per-group', '10'])
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['presentations'], 10000)
            self.assertEqual(report['generated_fixtures'], 16)
            self.assertEqual(set(report['results']), set(r95.GROUPS))
            self.assertEqual(report['checkpoint_sha256'],
                             hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest())
            for name in ('early.pt', 'candidate.pt', 'latest.pt', 'progress.json', 'report.json'):
                self.assertTrue((out / name).is_file())
            self.assertEqual(status, ('ok', 0 if report['research_gate'] else 1))


class OtherMainTests(unittest.TestCase):
    def test_neural76_main_short_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            status = run_cli(neural76, ['neural76.py', '--steps', '2500', '--threads', '2',
                                        '--out', str(out)])
            self.assertEqual(status, ('ok', None))
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['primitive_correct'], 1400)
            self.assertEqual(report['primitive_total'], 1400)
            self.assertLessEqual(report['steps'], 2500)
            for score in report['evaluation']['scores'].values():
                self.assertEqual(score['exact_trace'], score['total'])
            model = neural76.Brain()
            model.load_state_dict(torch.load(out / 'digit-brain.pt', weights_only=True))
            _, correct, total = neural76.table(model)
            self.assertEqual((correct, total), (1400, 1400))

    def test_intelligence_main_tiny_real_train(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            status = run_cli(intelligence, ['intelligence.py', 'train',
                                            '--model', str(ROOT / 'seed/best.pt'),
                                            '--output', str(out), '--steps', '1',
                                            '--every', '1', '--threads', '1', '--batch', '4'])
            self.assertEqual(status, ('ok', None))
            metrics = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()
                       if line.strip()]
            self.assertGreaterEqual(len(metrics), 1)
            self.assertIn('step', metrics[0])
            for name in ('best.pt', 'latest.pt'):
                self.assertTrue((out / name).is_file())
                model, checkpoint = native.load(out / name)
                self.assertGreater(checkpoint['step'], 0)
                self.assertIsInstance(model, native.Seth)

    def test_overnight_candidate_main_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            drop = tmp / 'drop'
            drop.mkdir()
            old_argv = sys.argv
            old_home = os.environ.get('HOME')
            sys.argv = ['overnight_candidate.py', '--steps', '1', '--cases', '16',
                        '--destination', str(drop)]
            os.environ['HOME'] = str(tmp)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = overnight_candidate.main()
            finally:
                sys.argv = old_argv
                if old_home is None:
                    os.environ.pop('HOME', None)
                else:
                    os.environ['HOME'] = old_home
            self.assertIsNone(result)
            report = json.loads((drop / 'overnight.json').read_text())
            self.assertEqual(report['format'], 'seth-candidate-v1')
            self.assertEqual(report['status'], 'complete_review_required')
            self.assertEqual(report['completed_steps'], 1)
            self.assertEqual(report['before']['total'], 16)
            self.assertEqual(report['after']['total'], 16)
            candidate = tmp / '.local/state/seth-experiments' / report['run'] / 'candidate.pt'
            self.assertTrue(candidate.is_file())
            self.assertEqual(report['candidate_sha256'],
                             hashlib.sha256(candidate.read_bytes()).hexdigest())
            restored, checkpoint = native.load(candidate)
            self.assertEqual(checkpoint['step'], report['base_step'] + 1)
            self.assertEqual(checkpoint['objective'], 'overnight-expression-v1')

    def test_release_updater_main_reports_unavailable_gh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'updates'
            status = run_cli(release_updater, ['release_updater.py', '--installed', 'v0.56',
                                               '--directory', str(root)])
            self.assertEqual(status, ('ok', 1))
            report = json.loads((root / 'status.json').read_text())
            self.assertEqual(report['state'], 'check failed')
            self.assertEqual(report['error'], 'FileNotFoundError')
            self.assertEqual(report['installed_baseline'], 'v0.56')
            self.assertFalse(report['activated'])
            self.assertEqual(list(root.iterdir()), [root / 'status.json'])


if __name__ == '__main__':
    unittest.main()
