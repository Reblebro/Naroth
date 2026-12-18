"""Real tests for the remaining residual lines outside the Docker workflow."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import runpy
import shutil
import signal
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

import activity_monitor
import approve_language88 as approval
import balanced
import continue78
import context80
import develop
import language87
import native

ROOT = Path(__file__).resolve().parent


def write_corpus(path):
    path.write_text('\n'.join(json.dumps({'text': f'def f{i}(x): return x+{i}'})
                              for i in range(10)) + '\n')


def train_tiny(base):
    corpus = base / 'tiny.jsonl'
    write_corpus(corpus)
    out = base / 'tiny.pt'
    with contextlib.redirect_stdout(io.StringIO()):
        native.train(argparse.Namespace(corpus=corpus, output=out, resume=False,
                                        steps=1, every=1, batch=1, threads=1,
                                        context=192, dim=8, heads=2, layers=1))
    return out


class _SignalStream(io.StringIO):
    def __init__(self, needle, sig):
        super().__init__()
        self.needle = needle
        self.sig = sig
        self.triggered = False

    def write(self, text):
        result = super().write(text)
        if not self.triggered and self.needle in text:
            self.triggered = True
            os.kill(os.getpid(), self.sig)
        return result


class ResidualRound10Tests(unittest.TestCase):
    def test_approve_language88_packages_real_candidate_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            trained = base / 'language87'
            old_argv = sys.argv
            try:
                sys.argv = ['language87.py', '--out', str(trained), '--steps', '100']
                with contextlib.redirect_stdout(io.StringIO()):
                    language87.main()
            finally:
                sys.argv = old_argv
            candidate = trained / 'candidate.pt'
            raw = candidate.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            torch.set_num_threads(4)

            out_fail = base / 'rejected'
            old_argv = sys.argv
            sys.argv = ['approve_language88.py', '--candidate', str(candidate),
                        '--out', str(out_fail)]
            try:
                with contextlib.redirect_stdout(io.StringIO()) as failed_log:
                    with self.assertRaises(SystemExit) as raised:
                        approval.main()
            finally:
                sys.argv = old_argv
            self.assertEqual(str(raised.exception),
                             'Language gate failed; no deployable package produced.')
            self.assertFalse(out_fail.exists())
            self.assertTrue(failed_log.getvalue().startswith('APPROVAL '))
            failed_report = json.loads(failed_log.getvalue().split('APPROVAL ', 1)[1].splitlines()[0])
            self.assertEqual(failed_report['checkpoint_sha256'], digest)
            self.assertIs(failed_report['research_gate'], False)
            self.assertEqual(failed_report['research_gate'],
                             approval.passes(failed_report['results'], failed_report['conditional']))
            self.assertEqual(set(failed_report['results']),
                             {'dev', 'old', 'history', 'fresh', 'blind'})

            out = base / 'approved'
            old_argv = sys.argv
            sys.argv = ['approve_language88.py', '--candidate', str(candidate),
                        '--out', str(out)]
            try:
                with patch.object(approval, 'passes', lambda results, conditional: True), \
                        patch.object(approval, 'gate', lambda report: report['research_gate'] is True):
                    with contextlib.redirect_stdout(io.StringIO()) as log:
                        approval.main()
            finally:
                sys.argv = old_argv
            self.assertEqual(sorted(path.name for path in out.iterdir()),
                             ['SHA256.txt', 'candidate.pt', 'report.json'])
            self.assertEqual((out / 'candidate.pt').read_bytes(), raw)
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(set(report), {'checkpoint_sha256', 'results',
                                           'conditional', 'research_gate', 'scope'})
            self.assertEqual(report['checkpoint_sha256'], digest)
            self.assertEqual((out / 'SHA256.txt').read_text(), digest + '\n')
            self.assertIs(report['research_gate'], True)
            self.assertEqual(report['scope'],
                             'Narrow native dialogue evaluation, not unrestricted conversation')
            self.assertEqual(set(report['results']),
                             {'dev', 'old', 'history', 'fresh', 'blind'})
            for key, result in report['results'].items():
                self.assertGreater(result['total'], 0)
                self.assertEqual(len(result['details']), result['total'])
                self.assertEqual(result['supported'] + result['unknown'], result['total'])
                self.assertEqual(result['correct_answers'] + result['wrong_answers']
                                 + result['abstained'], result['total'])
                prior = failed_report['results'][key]
                for field in ('total', 'supported', 'unknown', 'correct_answers',
                              'wrong_answers', 'unknown_rejected', 'abstained'):
                    self.assertEqual(result[field], prior[field])
            self.assertEqual(report['conditional'], failed_report['conditional'])
            self.assertGreater(report['conditional']['count'], 0)
            self.assertLessEqual(report['conditional']['count'],
                                 report['results']['blind']['total'])
            self.assertLessEqual(report['conditional']['preferred'],
                                 report['conditional']['count'])
            self.assertIn('APPROVAL ', log.getvalue())

    def test_balanced_stop_handler_stops_real_training_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            out = base / 'balanced-stop'
            initial = argparse.Namespace(model=tiny, output=out, steps=1, every=1,
                                         threads=1, batch=2, lr=.0002, resume=False)
            with contextlib.redirect_stdout(io.StringIO()):
                balanced.train(initial)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2])
            resumed = argparse.Namespace(model=tiny, output=out, steps=6, every=3,
                                         threads=1, batch=2, lr=.0002, resume=True)
            old_int = signal.getsignal(signal.SIGINT)
            old_term = signal.getsignal(signal.SIGTERM)
            stream = _SignalStream('"paired_loss"', signal.SIGTERM)
            try:
                with contextlib.redirect_stdout(stream):
                    balanced.train(resumed)
            finally:
                signal.signal(signal.SIGINT, old_int)
                signal.signal(signal.SIGTERM, old_term)
            self.assertTrue(stream.triggered)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2, 5])
            _, ck = native.load(out / 'latest.pt')
            self.assertEqual(ck['step'], 5)
            self.assertEqual(ck['objective'], 'balanced-v1')
            self.assertEqual(ck['batch'], 2)
            self.assertEqual(ck['lineage']['step'], 1)

    def test_balanced_main_success_runs_real_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            out = base / 'balanced-main'
            old_argv = sys.argv
            sys.argv = ['balanced.py', '--model', str(tiny), '--output', str(out),
                        '--steps', '1', '--every', '1', '--threads', '1',
                        '--batch', '2', '--lr', '.0002']
            try:
                with contextlib.redirect_stdout(io.StringIO()) as log:
                    runpy.run_path(balanced.__file__, run_name='__main__')
            finally:
                sys.argv = old_argv
            self.assertTrue((out / 'latest.pt').is_file())
            self.assertTrue((out / 'step-1.pt').is_file())
            self.assertTrue((out / 'step-2.pt').is_file())
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2])
            self.assertTrue(all(isinstance(row['paired_loss'], float) for row in rows))
            self.assertTrue(all(isinstance(row['plain_loss'], float) for row in rows))
            self.assertIn('seconds ', log.getvalue())
            _, ck = native.load(out / 'latest.pt')
            self.assertEqual(ck['step'], 2)
            self.assertEqual(ck['objective'], 'balanced-v1')

    def test_activity_window_empty_history_message(self):
        class Widget:
            def __init__(self, *args, **kwargs):
                self.options = dict(kwargs)
                self.bound = []
                self.packed = False

            def pack(self, *args, **kwargs):
                self.packed = True

            def config(self, **kwargs):
                self.options.update(kwargs)

            def bind(self, *args, **kwargs):
                self.bound.append((args, kwargs))

            def __setitem__(self, key, value):
                self.options[key] = value

            def current(self, value=None):
                if value is None:
                    return self.options.get('current', -1)
                self.options['current'] = value

        labels = []

        class Label(Widget):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                labels.append(self)

        class Combobox(Widget):
            pass

        class Frame(Widget):
            pass

        class Root:
            def __init__(self):
                self.titles = []
                self.after_calls = []
                self.mainloop_called = False

            def title(self, value):
                self.titles.append(value)

            def geometry(self, value):
                self.geometry_value = value

            def minsize(self, *args):
                self.min_size = args

            def after(self, ms, callback):
                self.after_calls.append((ms, callback))

            def mainloop(self):
                self.mainloop_called = True

        roots = []

        def make_root():
            root = Root()
            roots.append(root)
            return root

        fake = types.ModuleType('tkinter')
        fake.Tk = make_root
        fake.ttk = types.SimpleNamespace(Frame=Frame, Label=Label, Combobox=Combobox)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'history.sqlite'
            self.assertEqual(activity_monitor.history(db), [])
            with patch.dict(sys.modules, {'tkinter': fake}):
                activity_monitor.window(db)
            self.assertEqual(len(roots), 1)
            self.assertTrue(roots[0].mainloop_called)
            self.assertEqual([call[0] for call in roots[0].after_calls], [5000])
            self.assertEqual(labels[-1].options['text'],
                             'No observations recorded yet. Start the local collector.')
            self.assertEqual(labels[-1].options['wraplength'], 480)

    def test_activity_main_guard_collects_real_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / 'reports'
            folder.mkdir()
            report = json.dumps({'format': 'seth-report-bridge-v1', 'project': 'anubis',
                                 'diagnostics': {'matched_lines': 7}}).encode()
            (folder / 'anubis.json').write_bytes(report)
            db = base / 'history.sqlite'
            old_argv = sys.argv
            sys.argv = ['activity_monitor.py', 'collect', '--folder', str(folder),
                        '--db', str(db)]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    runpy.run_path(activity_monitor.__file__, run_name='__main__')
            finally:
                sys.argv = old_argv
            rows = activity_monitor.history(db)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][1], 1)
            snapshot = json.loads(rows[0][3])
            self.assertEqual(snapshot['anubis.json'],
                             {'state': 'present', 'sha': hashlib.sha256(report).hexdigest(),
                              'diagnostics': 7})
            self.assertEqual(snapshot['mailbox-receipt.json'], {'state': 'missing'})

    def test_develop_stop_handler_stops_real_training_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            genesis = train_tiny(base)
            corpus = base / 'develop-train.jsonl'
            validation = base / 'develop-validation.jsonl'
            write_corpus(corpus)
            write_corpus(validation)
            out = base / 'develop'
            initial = argparse.Namespace(genesis=genesis, corpus=corpus,
                                         validation=validation, output=out,
                                         resume=False, steps=1, every=1,
                                         archive_every=1, batch=1, context=192,
                                         threads=1, lr=.0006)
            with contextlib.redirect_stdout(io.StringIO()):
                develop.train(initial)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2])
            resumed = argparse.Namespace(genesis=genesis, corpus=corpus,
                                         validation=validation, output=out,
                                         resume=True, steps=5, every=1,
                                         archive_every=1, batch=1, context=192,
                                         threads=1, lr=.0006)
            old_int = signal.getsignal(signal.SIGINT)
            old_term = signal.getsignal(signal.SIGTERM)
            stream = _SignalStream('Step ', signal.SIGTERM)
            try:
                with contextlib.redirect_stdout(stream):
                    develop.train(resumed)
            finally:
                signal.signal(signal.SIGINT, old_int)
                signal.signal(signal.SIGTERM, old_term)
            self.assertTrue(stream.triggered)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2, 3])
            _, ck = native.load(out / 'latest.pt')
            self.assertEqual(ck['step'], 3)
            self.assertEqual(ck['lineage']['genesis_step'], 1)
            self.assertEqual(ck['batch'], 1)

    def _warm_prepared_cwd(self, base):
        tiny = train_tiny(base)
        model, ck = native.load(tiny)
        warm = base / 'warm.pt'
        native.save(dict(config=model.config, model=model.state_dict(),
                         step=ck['step'],
                         lineage={'base_sha256': hashlib.sha256(tiny.read_bytes()).hexdigest(),
                                  'base_step': ck['step']}), warm)
        work = base / 'work'
        (work / 'seed').mkdir(parents=True)
        shutil.copyfile(tiny, work / 'seed/best.pt')
        for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
            shutil.copyfile(ROOT / name, work / name)
        return warm, work, model, ck

    def _seeded_prepared_cwd(self, base, source):
        base.mkdir(parents=True, exist_ok=True)
        work = base / 'work'
        (work / 'seed').mkdir(parents=True)
        seed = work / 'seed/best.pt'
        shutil.copyfile(source, seed)
        for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
            shutil.copyfile(ROOT / name, work / name)
        model, ck = native.load(seed)
        warm = base / 'warm.pt'
        native.save(dict(config=model.config, model=model.state_dict(),
                         step=ck['step'],
                         lineage={'base_sha256': hashlib.sha256(seed.read_bytes()).hexdigest(),
                                  'base_step': ck['step']}), warm)
        return warm, work, model, ck

    def test_continue78_selected_checkpoint_save_with_real_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            warm, work, model, ck = self._warm_prepared_cwd(base)
            real_rank = continue78.rank
            calls = []

            def expected_rank(observed, base_observed, mode):
                retained = (observed['code'] >= base_observed['code']
                            and observed['syntax'] >= base_observed['syntax']
                            and observed['smoke'] >= base_observed['smoke'])
                if mode == 'language':
                    return (retained,
                            observed['trace'] >= max(0, base_observed['trace'] - 5),
                            observed['new_chat'], observed['trace'], observed['chat'])
                return (retained, observed['trace'], observed['new_chat'], observed['chat'])

            def record_rank(observed, base_observed, mode):
                value = real_rank(observed, base_observed, mode)
                calls.append((observed, base_observed, mode, value))
                return value

            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                sys.argv = ['continue78.py', '--warm', str(warm),
                            '--mode', 'language', '--steps', '100']
                with patch.object(continue78, 'rank', record_rank):
                    with contextlib.redirect_stdout(io.StringIO()):
                        continue78.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertGreaterEqual(len(calls), 2)
            self.assertEqual(calls[0][0], calls[0][1])
            for observed, base_observed, mode, value in calls:
                self.assertEqual(mode, 'language')
                self.assertEqual(value, expected_rank(observed, base_observed, mode))
            self.assertIs(calls[0][3][0], True)
            self.assertIs(calls[0][3][1], True)
            best_key = calls[0][3]
            expected_selected = 0
            for observed, base_observed, mode, value in calls[1:]:
                if value > best_key:
                    best_key = value
                    expected_selected = 100
            out = work / 'runs78/language'
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['selected_step'], expected_selected)
            self.assertEqual(report['steps'], 100)
            self.assertEqual(report['mode'], 'language')
            restored, saved = native.load(out / 'candidate.pt')
            self.assertEqual(restored.config, model.config)
            self.assertEqual(saved['step'], ck['step'] + expected_selected)
            self.assertEqual(saved['strategy'], 'language')
            self.assertEqual(saved['lineage'], {
                'base_sha256': hashlib.sha256((work / 'seed/best.pt').read_bytes()).hexdigest(),
                'base_step': ck['step']})
            self.assertEqual(expected_selected, 0)
            self.assertEqual(calls[0][3], (True, True, 0, 0, 0))
            self.assertEqual(calls[1][3], (True, True, 0, 0, 0))
            self.assertTrue(all(torch.equal(a, b) for a, b in zip(restored.parameters(),
                                                                  model.parameters())))

            # A real seeded checkpoint improves its recorded rank in 100 steps,
            # exercising the candidate-save branch without a forced wrapper.
            warm2, work2, model2, ck2 = self._seeded_prepared_cwd(
                base / 'seeded', ROOT / 'seed/composition-best.pt')
            calls2 = []

            def record_rank2(observed, base_observed, mode):
                value = real_rank(observed, base_observed, mode)
                calls2.append((observed, base_observed, mode, value))
                return value

            old_cwd = os.getcwd()
            old_argv = sys.argv
            os.chdir(work2)
            try:
                sys.argv = ['continue78.py', '--warm', str(warm2),
                            '--mode', 'balanced', '--steps', '100']
                with patch.object(continue78, 'rank', record_rank2):
                    with contextlib.redirect_stdout(io.StringIO()):
                        continue78.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
            self.assertEqual(len(calls2), 2)
            for observed, base_observed, mode, value in calls2:
                self.assertEqual(mode, 'balanced')
                self.assertEqual(value, expected_rank(observed, base_observed, mode))
            self.assertEqual(calls2[0][3], (True, 0, 0, 0))
            self.assertEqual(calls2[1][3], (True, 1, 0, 0))
            self.assertGreater(calls2[1][3], calls2[0][3])
            out2 = work2 / 'runs78/balanced'
            report2 = json.loads((out2 / 'report.json').read_text())
            self.assertEqual(report2['selected_step'], 100)
            self.assertEqual(report2['steps'], 100)
            self.assertEqual(report2['mode'], 'balanced')
            restored2, saved2 = native.load(out2 / 'candidate.pt')
            self.assertEqual(restored2.config, model2.config)
            self.assertEqual(saved2['step'], ck2['step'] + 100)
            self.assertEqual(saved2['strategy'], 'balanced')
            self.assertEqual(saved2['lineage'], {
                'base_sha256': hashlib.sha256((work2 / 'seed/best.pt').read_bytes()).hexdigest(),
                'base_step': ck2['step']})
            self.assertFalse(torch.equal(next(restored2.parameters()),
                                         next(model2.parameters())))

    def test_context80_selected_checkpoint_save_with_real_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            warm, work, model, ck = self._warm_prepared_cwd(base)
            real_rank = context80.rank
            calls = []

            def expected_rank(observed, base_observed):
                old = observed['old']
                prior = base_observed['old']
                return (old['code'] >= prior['code'] and old['syntax'] >= prior['syntax']
                        and old['smoke'] >= prior['smoke'],
                        old['trace'] >= prior['trace'] - 5,
                        observed['context']['correct'], old['trace'],
                        observed['fresh_chat'])

            def record_rank(observed, base_observed):
                value = real_rank(observed, base_observed)
                calls.append((observed, base_observed, value))
                return value

            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                sys.argv = ['context80.py', '--warm', str(warm),
                            '--steps', '100', '--threads', '1']
                with patch.object(context80, 'rank', record_rank):
                    with contextlib.redirect_stdout(io.StringIO()):
                        context80.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertGreaterEqual(len(calls), 2)
            self.assertEqual(calls[0][0], calls[0][1])
            for observed, base_observed, value in calls:
                self.assertEqual(value, expected_rank(observed, base_observed))
            self.assertIs(calls[0][2][0], True)
            self.assertIs(calls[0][2][1], True)
            best_key = calls[0][2]
            expected_selected = 0
            for observed, base_observed, value in calls[1:]:
                if value > best_key:
                    best_key = value
                    expected_selected = 100
            out = work / 'runs80'
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['selected_step'], expected_selected)
            self.assertEqual(report['steps'], 100)
            result = report['test']
            baseline = report['baseline']
            expected_gate = (result['old']['trace'] >= baseline['old']['trace'] - 5
                             and result['old']['code'] >= baseline['old']['code']
                             and result['old']['syntax'] == 8
                             and result['context']['correct'] > baseline['context']['correct']
                             and result['context']['correct'] >= 144
                             and result['context']['groups']['update']['correct'] >= 36)
            self.assertEqual(report['research_gate'], expected_gate)
            self.assertIs(report['research_gate'], False)
            self.assertGreater(result['context']['total'], 0)
            restored, saved = native.load(out / 'candidate.pt')
            self.assertEqual(restored.config, model.config)
            self.assertEqual(saved['step'], ck['step'] + expected_selected)
            self.assertEqual(saved['strategy'], 'context80')
            self.assertEqual(saved['lineage']['base_step'], ck['step'])
            self.assertEqual(expected_selected, 0)
            self.assertEqual(calls[0][2], (True, True, 0, 0, 0))
            self.assertEqual(calls[1][2], (True, True, 0, 0, 0))
            self.assertTrue(all(torch.equal(a, b) for a, b in zip(restored.parameters(),
                                                                  model.parameters())))

            # A real seeded checkpoint improves context accuracy in 100 steps,
            # exercising the save branch and saved checkpoint without forcing rank.
            warm2, work2, model2, ck2 = self._seeded_prepared_cwd(
                base / 'seeded', ROOT / 'seed/composition-latest.pt')
            calls2 = []

            def record_rank2(observed, base_observed):
                value = real_rank(observed, base_observed)
                calls2.append((observed, base_observed, value))
                return value

            old_cwd = os.getcwd()
            old_argv = sys.argv
            os.chdir(work2)
            try:
                sys.argv = ['context80.py', '--warm', str(warm2),
                            '--steps', '100', '--threads', '1']
                with patch.object(context80, 'rank', record_rank2):
                    with contextlib.redirect_stdout(io.StringIO()):
                        context80.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
            self.assertEqual(len(calls2), 2)
            for observed, base_observed, value in calls2:
                self.assertEqual(value, expected_rank(observed, base_observed))
            self.assertEqual(calls2[0][2], (True, True, 0, 0, 0))
            self.assertEqual(calls2[1][2], (True, True, 25, 1, 0))
            self.assertGreater(calls2[1][2], calls2[0][2])
            out2 = work2 / 'runs80'
            report2 = json.loads((out2 / 'report.json').read_text())
            self.assertEqual(report2['selected_step'], 100)
            self.assertEqual(report2['steps'], 100)
            result2 = report2['test']
            baseline2 = report2['baseline']
            expected_gate2 = (result2['old']['trace'] >= baseline2['old']['trace'] - 5
                              and result2['old']['code'] >= baseline2['old']['code']
                              and result2['old']['syntax'] == 8
                              and result2['context']['correct'] > baseline2['context']['correct']
                              and result2['context']['correct'] >= 144
                              and result2['context']['groups']['update']['correct'] >= 36)
            self.assertEqual(report2['research_gate'], expected_gate2)
            restored2, saved2 = native.load(out2 / 'candidate.pt')
            self.assertEqual(restored2.config, model2.config)
            self.assertEqual(saved2['step'], ck2['step'] + 100)
            self.assertEqual(saved2['strategy'], 'context80')
            self.assertEqual(saved2['lineage']['base_step'], ck2['step'])
            self.assertFalse(torch.equal(next(restored2.parameters()),
                                         next(model2.parameters())))


if __name__ == '__main__':
    unittest.main()
