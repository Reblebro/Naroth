"""Short real training runs for the remaining local training mains."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import torch

import cognition_train97
import continue78
import context80
import dialogue82
import dialogue83
import dialogue84
import dialogue85
import grounded90
import language87
import language89
import naroth_train98
import native
import native_conversation68
import native_growth73
import parallel_train75
import transfer79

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


class TrainingMainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def prepared_cwd(self):
        work = self.tmp / 'work'
        (work / 'seed').mkdir(parents=True)
        shutil.copyfile(ROOT / 'seed/best.pt', work / 'seed/best.pt')
        for name in ('corpus.jsonl', 'copy-corpus.jsonl', 'retrieval-train.jsonl'):
            shutil.copyfile(ROOT / name, work / name)
        base = work / 'seed/best.pt'
        model, checkpoint = native.load(base)
        warm = work / 'warm.pt'
        native.save(dict(config=model.config, model=model.state_dict(),
                         step=checkpoint['step'], validation_loss=None,
                         lineage={'base_sha256': hashlib.sha256(base.read_bytes()).hexdigest(),
                                  'base_step': checkpoint['step']}), warm)
        return work, warm, model, checkpoint

    def test_transfer79_main_warm_retain_short_run(self):
        work, warm, model, checkpoint = self.prepared_cwd()
        status = run_cli(transfer79, ['transfer79.py', '--warm', str(warm), '--mode', 'retain',
                                      '--steps', '100'], cwd=work)
        self.assertEqual(status, ('ok', None))
        out = work / 'runs79/retain'
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['mode'], 'retain')
        self.assertIsInstance(report['research_gate'], bool)
        self.assertEqual(report['config'], model.config)
        self.assertGreater(report['test']['new']['total'], 0)
        candidate = out / 'candidate.pt'
        self.assertTrue(candidate.is_file())
        restored, saved = native.load(candidate)
        self.assertEqual(saved['step'], checkpoint['step'] + report['selected_step'])
        self.assertEqual(saved['strategy'], 'retain')
        self.assertEqual(restored.config, model.config)

    def test_continue78_main_warm_language_short_run(self):
        work, warm, model, checkpoint = self.prepared_cwd()
        status = run_cli(continue78, ['continue78.py', '--warm', str(warm), '--mode', 'language',
                                      '--steps', '100'], cwd=work)
        self.assertEqual(status, ('ok', None))
        out = work / 'runs78/language'
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['mode'], 'language')
        self.assertIsInstance(report['passed'], bool)
        self.assertTrue((out / 'candidate.pt').is_file())
        restored, saved = native.load(out / 'candidate.pt')
        self.assertEqual(restored.config, model.config)
        self.assertEqual(saved['step'], checkpoint['step'] + report['selected_step'])
        self.assertEqual(saved['strategy'], 'language')

    def test_context80_main_warm_short_run(self):
        work, warm, model, checkpoint = self.prepared_cwd()
        status = run_cli(context80, ['context80.py', '--warm', str(warm), '--steps', '100',
                                     '--threads', '2'], cwd=work)
        self.assertEqual(status, ('ok', None))
        out = work / 'runs80'
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertIsInstance(report['research_gate'], bool)
        self.assertGreater(report['test']['context']['total'], 0)
        candidate = out / 'candidate.pt'
        self.assertTrue(candidate.is_file())
        restored, saved = native.load(candidate)
        self.assertEqual(restored.config, model.config)
        self.assertEqual(saved['step'], checkpoint['step'] + report['selected_step'])
        self.assertEqual(saved['strategy'], 'context80')

    def test_parallel_train75_main_warm_direct_short_run(self):
        work, warm, model, checkpoint = self.prepared_cwd()
        status = run_cli(parallel_train75, ['parallel_train75.py', '--mode', 'direct',
                                            '--steps', '100', '--threads', '2',
                                            '--warm', str(warm)], cwd=work)
        self.assertEqual(status, ('ok', None))
        out = work / 'runs75/direct'
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['mode'], 'direct')
        self.assertTrue(report['warm'])
        self.assertIsInstance(report['passed'], bool)
        self.assertEqual(report['base_sha256'],
                         hashlib.sha256((work / 'seed/best.pt').read_bytes()).hexdigest())
        self.assertTrue((out / 'candidate.pt').is_file())
        _, saved = native.load(out / 'candidate.pt')
        self.assertEqual(saved['step'], checkpoint['step'] + report['best_step'])

    def test_cognition_train97_main_short_run(self):
        out = self.tmp / 'c97'
        replay = ROOT / 'retrieval-train.jsonl'
        status = run_cli(cognition_train97, ['cognition_train97.py',
                                             '--parent', str(ROOT / 'seed/best.pt'),
                                             '--replay', str(replay), '--out', str(out),
                                             '--steps', '100'])
        self.assertEqual(status, ('ok', None))
        report = json.loads((out / 'training.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['training_rows'], 6000)
        self.assertEqual(report['dev_rows'], 600)
        self.assertEqual(report['replay_sha256'], hashlib.sha256(replay.read_bytes()).hexdigest())
        self.assertEqual(len(report['history']), 1)
        self.assertEqual(report['history'][0]['step'], 100)
        self.assertEqual(report['candidate_sha256'],
                         hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest())
        restored, checkpoint = native.load(out / 'candidate.pt')
        self.assertEqual(checkpoint['objective'], 'cognition-multidomain-v1')

    def test_naroth_train98_main_short_run(self):
        out = self.tmp / 'n98'
        replay = ROOT / 'retrieval-train.jsonl'
        status = run_cli(naroth_train98, ['naroth_train98.py',
                                          '--parent', str(ROOT / 'seed/best.pt'),
                                          '--replay', str(replay), '--out', str(out),
                                          '--steps', '100'])
        self.assertEqual(status, ('ok', None))
        report = json.loads((out / 'training.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['dev_rows'], 600)
        self.assertEqual(report['replay_sha256'], hashlib.sha256(replay.read_bytes()).hexdigest())
        self.assertEqual(len(report['history']), 1)
        self.assertEqual(report['history'][0]['step'], 100)
        self.assertEqual(report['candidate_sha256'],
                         hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest())
        restored, _ = native.load(out / 'candidate.pt')
        self.assertEqual(restored.config, native.load(ROOT / 'seed/best.pt')[0].config)

    def test_native_conversation68_main_short_real_run(self):
        work = self.tmp / 'work'
        work.mkdir()
        for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
            shutil.copyfile(ROOT / name, work / name)
        out = self.tmp / 'chat.pt'
        base = ROOT / 'seed/best.pt'
        status = run_cli(native_conversation68, ['native_conversation68.py',
                                                 '--base', str(base), '--out', str(out),
                                                 '--steps', '100'], cwd=work)
        self.assertEqual(status[0], 'SystemExit')
        self.assertIn('gate failed', status[1])
        report = json.loads((work / 'chat-evaluation.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertFalse(report['passed'])
        self.assertEqual(report['base_sha256'], hashlib.sha256(base.read_bytes()).hexdigest())
        self.assertIn('baseline', report)
        self.assertIn('candidate', report)
        self.assertFalse(out.exists())

    def test_native_growth73_main_short_real_run(self):
        work = self.tmp / 'work'
        work.mkdir()
        for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
            shutil.copyfile(ROOT / name, work / name)
        out = self.tmp / 'reason.pt'
        base = ROOT / 'seed/best.pt'
        status = run_cli(native_growth73, ['native_growth73.py', '--base', str(base),
                                           '--out', str(out), '--steps', '200'], cwd=work)
        self.assertEqual(status, ('ok', None))
        report = json.loads((work / 'reasoning-evaluation73.json').read_text())
        self.assertEqual(report['version'], 'v0.73')
        self.assertEqual(report['new_config']['layers'], report['old_config']['layers'] + 2)
        self.assertEqual(report['new_config']['context'], report['old_config']['context'] * 2)
        self.assertGreater(report['new_parameters'], report['old_parameters'])
        self.assertLessEqual(report['max_logit_error'], 1e-6)
        self.assertEqual(report['test']['total'], 96)
        self.assertEqual(report['base_sha256'], hashlib.sha256(base.read_bytes()).hexdigest())
        self.assertIsInstance(report['passed'], bool)
        self.assertIsInstance(report['reasoning_passed'], bool)
        self.assertTrue(out.is_file())
        restored, checkpoint = native.load(out)
        self.assertEqual(restored.config, report['new_config'])
        self.assertEqual(checkpoint['lineage']['base_sha256'], report['base_sha256'])
        self.assertEqual(checkpoint['step'], native.load(base)[1]['step'] + report['selected_step'])

    def test_dialogue82_83_84_main_chain_short_runs(self):
        out82 = self.tmp / 'r82'
        status = run_cli(dialogue82, ['dialogue82.py', '--steps', '100', '--out', str(out82)])
        self.assertEqual(status, ('ok', None))
        report82 = json.loads((out82 / 'report.json').read_text())
        self.assertEqual(report82['steps'], 100)
        self.assertIsInstance(report82['research_gate'], bool)
        self.assertGreater(report82['test']['total'], 0)
        self.assertTrue((out82 / 'dialogue.pt').is_file())

        out83 = self.tmp / 'r83'
        status = run_cli(dialogue83, ['dialogue83.py', '--warm', str(out82 / 'dialogue.pt'),
                                      '--steps', '100', '--out', str(out83)])
        self.assertEqual(status, ('ok', None))
        report83 = json.loads((out83 / 'report.json').read_text())
        self.assertEqual(report83['steps'], 100)
        self.assertEqual(len(report83['thresholds']), 4)
        self.assertEqual(set(report83['results']), {'dev', 'old', 'historical', 'fresh'})
        self.assertTrue((out83 / 'dialogue.pt').is_file())

        out84 = self.tmp / 'r84'
        status = run_cli(dialogue84, ['dialogue84.py', '--warm', str(out83 / 'dialogue.pt'),
                                      '--steps', '100', '--out', str(out84)])
        self.assertEqual(status, ('ok', None))
        report84 = json.loads((out84 / 'report.json').read_text())
        self.assertEqual(report84['steps'], 100)
        self.assertEqual(report84['warm_sha256'],
                         hashlib.sha256((out83 / 'dialogue.pt').read_bytes()).hexdigest())
        self.assertIsInstance(report84['research_gate'], bool)
        self.assertEqual(set(report84['results']), {'dev', 'old', 'history', 'fresh', 'blind'})
        saved = torch.load(out84 / 'candidate.pt', map_location='cpu', weights_only=True)
        self.assertEqual(set(saved), {'char', 'word', 'vocab', 'idf', 'thresholds'})

    def test_dialogue85_main_short_real_training(self):
        out = self.tmp / 'r85'
        status = run_cli(dialogue85, ['dialogue85.py', '--out', str(out), '--steps', '100'])
        self.assertEqual(status, ('ok', None))
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(report['context'], 256)
        self.assertEqual(report['base_sha256'],
                         hashlib.sha256((ROOT / 'seed/best.pt').read_bytes()).hexdigest())
        self.assertIsInstance(report['research_gate'], bool)
        self.assertEqual(set(report['results']), {'dev', 'old', 'history', 'fresh', 'blind'})
        restored, checkpoint = native.load(out / 'candidate.pt')
        self.assertEqual(restored.config['context'], 256)
        self.assertEqual(checkpoint['step'], native.load(ROOT / 'seed/best.pt')[1]['step'] + report['selected_step'])

    def test_language87_main_short_real_training(self):
        out = self.tmp / 'l87'
        status = run_cli(language87, ['language87.py', '--out', str(out), '--steps', '100'])
        self.assertEqual(status, ('ok', None))
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertGreater(report['tokens'], 259)
        self.assertGreater(report['selected_step'], 0)
        self.assertEqual(set(report['results']), {'dev', 'old', 'history', 'fresh', 'blind'})
        self.assertIsInstance(report['research_gate'], bool)
        saved = torch.load(out / 'candidate.pt', map_location='cpu', weights_only=True)
        self.assertEqual(saved['dim'], 96)
        self.assertEqual(len(saved['merges']), report['tokens'] - 259)

    def test_language89_main_short_real_training(self):
        out = self.tmp / 'l89'
        status = run_cli(language89, ['language89.py', '--out', str(out), '--steps', '100'])
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertEqual(len(report['thresholds']), 2)
        self.assertEqual(set(report['results']), {'dev', 'old', 'history', 'fresh', 'blind'})
        saved = torch.load(out / 'candidate.pt', map_location='cpu', weights_only=True)
        self.assertEqual(saved['architecture'], 'language89')
        self.assertEqual(saved['dim'], 96)
        if status[0] == 'SystemExit':
            self.assertIn('language research gate failed', status[1])
            self.assertFalse(report['research_gate'])
        else:
            self.assertEqual(status, ('ok', None))
            self.assertTrue(report['research_gate'])

    def test_grounded90_main_short_real_training(self):
        out = self.tmp / 'g90'
        status = run_cli(grounded90, ['grounded90.py', '--out', str(out), '--steps', '100'])
        self.assertEqual(status[0], 'SystemExit')
        self.assertIn('grounded language research gate failed', status[1])
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual(report['steps'], 100)
        self.assertFalse(report['research_gate'])
        self.assertEqual(set(report['results']), {'dev', 'dev_wording', 'transfer', 'transfer_wording'})
        saved = torch.load(out / 'candidate.pt', map_location='cpu', weights_only=True)
        self.assertEqual(saved['architecture'], 'grounded90')
        self.assertEqual(saved['dim'], 96)


if __name__ == '__main__':
    unittest.main()
