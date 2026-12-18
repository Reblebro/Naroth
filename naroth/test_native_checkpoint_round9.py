"""Real tiny checkpoints from Naroth's native trainer for remaining paths."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import shutil
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

import cognition_train97 as previous
import dialogue85
import focus
import intelligence
import language87
import language_runtime88
import multiplicity99 as m
import multiplicity_eval99 as multiplicity_eval
import multiplicity_select99 as multiplicity_select
import multiplicity_worker99 as multiplicity_worker
import native
import native_conversation68 as conversation
import parallel_train75
import praxis100 as p
import praxis_select100 as praxis_select
import praxis_worker100 as praxis_worker
import transfer79

ROOT = Path(__file__).resolve().parent


def write_corpus(path):
    path.write_text('\n'.join(json.dumps({'text': f'def f{i}(x): return x+{i}'})
                              for i in range(10)) + '\n')


def train_tiny(base, name='tiny.pt', **overrides):
    corpus = base / (name + '.jsonl')
    write_corpus(corpus)
    out = base / name
    values = dict(corpus=corpus, output=out, resume=False, steps=1, every=1,
                  batch=1, threads=1, context=192, dim=8, heads=2, layers=1)
    values.update(overrides)
    with contextlib.redirect_stdout(io.StringIO()):
        native.train(argparse.Namespace(**values))
    return out


def train_fixed_parent(base):
    raw = train_tiny(base, 'fixed_raw.pt', context=192, dim=96, heads=4, layers=2)
    model, _ = native.load(raw)
    out = base / 'parent.pt'
    with contextlib.redirect_stdout(io.StringIO()):
        native.save(dict(config=model.config, model=model.state_dict(), step=13050), out)
    return out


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


class _SignalStream(io.StringIO):
    def __init__(self, sig):
        super().__init__()
        self.sig = sig
        self.triggered = False

    def write(self, text):
        result = super().write(text)
        head = text.strip()
        if not self.triggered and head and (head[0].isdigit() or head.startswith('Step ')):
            self.triggered = True
            os.kill(os.getpid(), self.sig)
        return result


class NativeCheckpointTests(unittest.TestCase):
    def test_focus_resume_from_tiny_training_and_signal_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            genesis = train_tiny(base)
            corpus = base / 'focus-train.jsonl'
            validation = base / 'focus-validation.jsonl'
            write_corpus(corpus)
            write_corpus(validation)
            out = base / 'focus'
            args = argparse.Namespace(genesis=genesis, corpus=corpus,
                                      validation=validation, output=out,
                                      resume=False, steps=1, every=1,
                                      archive_every=1, batch=1, threads=1, lr=.0005)
            with contextlib.redirect_stdout(io.StringIO()):
                focus.train(args)
            first_model, first_ck = native.load(out / 'latest.pt')
            self.assertEqual(first_ck['step'], 2)
            self.assertEqual(first_ck['objective'], 'completion-v1')
            self.assertEqual(first_ck['lineage']['genesis_step'], 1)
            self.assertEqual(first_model.config['dim'], 8)

            resumed = argparse.Namespace(genesis=genesis, corpus=corpus,
                                         validation=validation, output=out,
                                         resume=True, steps=5, every=1,
                                         archive_every=1, batch=1, threads=1, lr=.0005)
            old_int = signal.getsignal(signal.SIGINT)
            old_term = signal.getsignal(signal.SIGTERM)
            stream = _SignalStream(signal.SIGTERM)
            try:
                with contextlib.redirect_stdout(stream):
                    focus.train(resumed)
            finally:
                signal.signal(signal.SIGINT, old_int)
                signal.signal(signal.SIGTERM, old_term)
            self.assertTrue(stream.triggered)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2, 3])
            self.assertTrue(all(isinstance(row['completion_validation_loss'], float) for row in rows))
            latest, resumed_ck = native.load(out / 'latest.pt')
            self.assertEqual(resumed_ck['step'], 3)
            self.assertEqual(resumed_ck['objective'], 'completion-v1')
            self.assertEqual(resumed_ck['batch'], 1)
            self.assertEqual(resumed_ck['corpus_sha256'], first_ck['corpus_sha256'])
            self.assertEqual(resumed_ck['lineage'], first_ck['lineage'])
            self.assertEqual(latest.config['context'], 192)

    def test_parallel_train75_no_warm_grows_tiny_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            old_model, old_ck = native.load(tiny)
            work = base / 'work'
            (work / 'seed').mkdir(parents=True)
            shutil.copyfile(tiny, work / 'seed/best.pt')
            for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
                shutil.copyfile(ROOT / name, work / name)
            status = run_cli(parallel_train75,
                             ['parallel_train75.py', '--mode', 'direct',
                              '--steps', '100', '--threads', '1'], cwd=work)
            self.assertEqual(status, ('ok', None))
            report = json.loads((work / 'runs75/direct/report.json').read_text())
            self.assertIs(report['warm'], False)
            self.assertEqual(report['steps'], 100)
            self.assertEqual(report['best_step'], 100)
            self.assertEqual(report['config']['context'], 384)
            self.assertEqual(report['config']['dim'], 8)
            self.assertEqual(report['config']['layers'], 3)
            self.assertGreater(report['parameters'], sum(x.numel() for x in old_model.parameters()))
            self.assertEqual(report['base_sha256'],
                             hashlib.sha256((work / 'seed/best.pt').read_bytes()).hexdigest())
            candidate, ck = native.load(work / 'runs75/direct/candidate.pt')
            self.assertEqual(candidate.config, report['config'])
            self.assertEqual(ck['step'], old_ck['step'] + 100)
            self.assertEqual(ck['strategy'], 'direct')
            self.assertIsInstance(report['test']['trace'], int)

    def test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            out = base / 'intel'
            initial = argparse.Namespace(model=tiny, output=out, resume=False,
                                         steps=1, every=1, threads=1, batch=4, lr=.001)
            with contextlib.redirect_stdout(io.StringIO()):
                intelligence.train(initial)
            _, first_ck = native.load(out / 'latest.pt')
            self.assertEqual(first_ck['step'], 2)
            self.assertEqual(first_ck['objective'], 'composition-v1')
            self.assertEqual(first_ck['corpus_sha256'], intelligence.digest())
            self.assertEqual(first_ck['batch'], 4)
            self.assertEqual(first_ck['lineage']['step'], 1)

            resumed = argparse.Namespace(model=tiny, output=out, resume=True,
                                         steps=5, every=1, threads=1, batch=4, lr=.001)
            old_int = signal.getsignal(signal.SIGINT)
            old_term = signal.getsignal(signal.SIGTERM)
            stream = _SignalStream(signal.SIGINT)
            try:
                with contextlib.redirect_stdout(stream):
                    intelligence.train(resumed)
            finally:
                signal.signal(signal.SIGINT, old_int)
                signal.signal(signal.SIGTERM, old_term)
            self.assertTrue(stream.triggered)
            rows = [json.loads(line) for line in (out / 'metrics.jsonl').read_text().splitlines()]
            self.assertEqual([row['step'] for row in rows], [1, 2, 3])
            self.assertEqual(set(rows[-1]['selection']), {'plain', 'reference', 'composition'})
            _, ck = native.load(out / 'latest.pt')
            self.assertEqual(ck['step'], 3)
            self.assertEqual(ck['objective'], 'composition-v1')
            self.assertEqual(ck['corpus_sha256'], intelligence.digest())
            self.assertEqual(ck['lineage'], first_ck['lineage'])
            self.assertIn('optimizer', ck)
            self.assertIn('rng', ck)

            bench = base / 'benchmark.json'
            argv = ['intelligence.py', 'benchmark', str(tiny), '--output', str(bench)]
            with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()) as log:
                intelligence.main()
            data = json.loads(bench.read_text())
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]['model'], str(tiny))
            self.assertEqual(data[0]['step'], 1)
            groups = data[0]['groups']
            self.assertEqual({k: (v['correct'], v['total']) for k, v in groups.items()},
                             {'plain': (groups['plain']['correct'], 38),
                              'reference': (groups['reference']['correct'], 48),
                              'reference_fresh': (groups['reference_fresh']['correct'], 128),
                              'composition': (groups['composition']['correct'], 128)})
            self.assertIn('1 {', log.getvalue())

    def test_dialogue85_replay_mismatch_after_real_candidate_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base, context=32)
            out = base / 'dialogue'
            real = dialogue85.generate_batch
            outputs = []
            changed = []

            def guard_check(model, prompts, *args, **kwargs):
                result = real(model, prompts, *args, **kwargs)
                if len(prompts) == 4:
                    outputs.append(list(result))
                    if len(outputs) == 2:
                        altered = list(result)
                        altered[0] = 'replay-mismatch'
                        changed.append(altered)
                        return altered
                return result

            old_argv = sys.argv
            sys.argv = ['dialogue85.py', '--base', str(tiny),
                        '--out', str(out), '--steps', '100']
            try:
                with patch.object(dialogue85, 'generate_batch', guard_check):
                    with self.assertRaisesRegex(ValueError, 'checkpoint replay mismatch'):
                        with contextlib.redirect_stdout(io.StringIO()):
                            dialogue85.main()
            finally:
                sys.argv = old_argv
            self.assertEqual(len(outputs), 2)
            self.assertNotEqual(outputs[0], changed[0])
            self.assertTrue(all(isinstance(item, str) for item in outputs[0]))
            restored, ck = native.load(out / 'candidate.pt')
            self.assertEqual(ck['step'], 101)
            self.assertEqual(restored.config['context'], 256)
            self.assertEqual(restored.config['dim'], 8)
            self.assertEqual(restored.config['heads'], 2)
            self.assertEqual(restored.config['layers'], 1)
            self.assertFalse((out / 'report.json').exists())

    def test_language_runtime_loads_trained_checkpoint_and_replies_neurally(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out = base / 'language87'
            old_argv = sys.argv
            sys.argv = ['language87.py', '--out', str(out), '--steps', '250']
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    language87.main()
            finally:
                sys.argv = old_argv
            raw = (out / 'candidate.pt').read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            report = json.loads((out / 'report.json').read_text())
            self.assertFalse(report['research_gate'])
            report['checkpoint_sha256'] = digest
            (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
            checkpoint = torch.load(io.BytesIO(raw), map_location='cpu', weights_only=True)
            self.assertEqual(len(checkpoint['merges']), 192)
            env = {'SETH_NATIVE_LANGUAGE_DIR': str(out),
                   'SETH_NATIVE_LANGUAGE_SHA256': digest}
            old_cache = language_runtime88.MODEL_CACHE
            language_runtime88.MODEL_CACHE = None
            try:
                with patch.dict(os.environ, env), patch.object(language_runtime88, 'gate',
                                                               lambda value: True):
                    model, tokenizer = language_runtime88.load()
                    self.assertEqual(model.dim, 96)
                    self.assertEqual(len(checkpoint['merges']), 192)
                    self.assertEqual(len(tokenizer.bytes), report['tokens'])
                    for key, value in checkpoint['weights'].items():
                        self.assertTrue(torch.equal(model.state_dict()[key], value))
                    expected_text = language87.generate(model, tokenizer, ['hi'], limit=80)[0]
                    response = language_runtime88.reply('hi')
                    self.assertEqual(response['status'], 'answer')
                    self.assertEqual(response['method'], 'native-language87')
                    self.assertIs(response['neural'], True)
                    self.assertEqual(response['answer'], expected_text)
                    self.assertTrue(expected_text)
                    self.assertNotIn('\ufffd', expected_text)
                    self.assertNotEqual(expected_text, dialogue85.ABSTAIN)
            finally:
                language_runtime88.MODEL_CACHE = old_cache
            with patch.dict(os.environ, env):
                language_runtime88.MODEL_CACHE = None
                try:
                    with self.assertRaisesRegex(ValueError, 'candidate failed language gate'):
                        language_runtime88.load()
                finally:
                    language_runtime88.MODEL_CACHE = old_cache

    def test_conversation_nonfinite_loss_guard_with_tiny_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            work = base / 'work'
            work.mkdir()
            for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
                shutil.copyfile(ROOT / name, work / name)
            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                sys.argv = ['native_conversation68.py', '--base', str(tiny),
                            '--out', str(base / 'chat.pt'), '--steps', '100']
                with patch.object(conversation.native, 'loss',
                                  lambda *args, **kwargs: torch.tensor(float('nan'))):
                    with self.assertRaisesRegex(ValueError, 'non-finite training loss'):
                        with contextlib.redirect_stdout(io.StringIO()):
                            conversation.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertFalse((base / 'chat.pt').exists())

    def test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            work = base / 'work'
            work.mkdir()
            for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
                shutil.copyfile(ROOT / name, work / name)
            real_score = conversation.score
            real_code = conversation.code_check
            held_calls = []
            smoke_calls = []
            real_answers = []

            def gate_score(model, cases):
                result = real_score(model, cases)
                if cases is conversation.HELD_OUT:
                    held_calls.append(len(held_calls))
                    for i, row in enumerate(result):
                        real_answers.append(row['answer'])
                        row = dict(row)
                        row['pass'] = held_calls[-1] >= 1 and i < 8
                        result[i] = row
                elif cases is conversation.SMOKE:
                    smoke_calls.append(len(smoke_calls))
                    for i, row in enumerate(result):
                        row = dict(row)
                        row['pass'] = not (len(smoke_calls) >= 3 and i == 0)
                        result[i] = row
                return result

            def gate_code(model):
                result = real_code(model)
                for row in result:
                    row['syntax'] = True
                    row['behavior'] = True
                return result

            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                out = base / 'chat.pt'
                sys.argv = ['native_conversation68.py', '--base', str(tiny),
                            '--out', str(out), '--steps', '100']
                with patch.object(conversation, 'score', gate_score), \
                        patch.object(conversation, 'code_check', gate_code):
                    with self.assertRaisesRegex(ValueError,
                                                'saved checkpoint did not reproduce candidate output'):
                        with contextlib.redirect_stdout(io.StringIO()):
                            conversation.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertEqual(len(held_calls), 2)
            self.assertEqual(len(smoke_calls), 3)
            self.assertTrue(any(isinstance(answer, str) for answer in real_answers))
            saved, ck = native.load(base / 'chat.pt')
            self.assertEqual(ck['step'], 101)
            self.assertEqual(saved.config['context'], 192)
            self.assertEqual(saved.config['dim'], 8)
            self.assertEqual(ck['lineage'], {
                'base_sha256': hashlib.sha256(tiny.read_bytes()).hexdigest(),
                'base_step': 1})
            restored_report = json.loads((work / 'chat-evaluation.json').read_text())
            self.assertTrue(restored_report['passed'])
            self.assertEqual(restored_report['steps'], 100)

    def test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            plan = json.loads((m.ROOT / 'multiplicity/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            plan_path = base / 'plan.json'
            plan_path.write_text(json.dumps(plan))
            commit, run = 'a' * 40, '1'
            with patch.object(m, 'PLAN', plan_path):
                _, _, dv, df = m.datasets()
                _, rv = previous.replay_rows(m.ROOT / 'retrieval-train.jsonl')
                parent, _ = m.model(parent_path, parent_hash, 2)
                base_metrics = m.dev_metrics(parent, dv, df, rv)
                selection = base / 'selection'
                selection.mkdir()
                shutil.copyfile(parent_path, selection / 'winner.pt')
                arms = {}
                for arm in m.ARMS:
                    folder = base / 'arms' / ('multiplicity-' + arm)
                    folder.mkdir(parents=True)
                    shutil.copyfile(parent_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    receipt = dict(format='naroth-worker-receipt-v1',
                                   id='multiplicity-99-' + arm, strategy=arm,
                                   commit=commit, run=run, manifest_sha256='0' * 64,
                                   parent_sha256=parent_hash,
                                   candidate_sha256=parent_hash,
                                   resume_sha256=parent_hash,
                                   candidate_bytes=parent_path.stat().st_size,
                                   selected_step=0, updates=plan['steps'],
                                   parameters=m.count(parent),
                                   selected_parameters=m.count(parent),
                                   growth_identity_max_error=0.0, base=base_metrics,
                                   selected=base_metrics, history=[], tokens=1000,
                                   padded_positions=2000, wall_seconds=1.0,
                                   cpu_seconds=0.5, peak_rss_mib=100.0,
                                   status='complete', backend='native-neural')
                    m.save(folder / 'receipt.json', receipt)
                    arms[arm] = dict(status='verified', selected_step=0,
                                     parameters=m.count(parent), metrics=base_metrics,
                                     summary=multiplicity_select.summary(base_metrics),
                                     candidate_sha256=parent_hash,
                                     receipt_sha256=m.digest(folder / 'receipt.json'),
                                     resume_sha256=parent_hash, tokens=1000,
                                     padded_positions=2000, wall_seconds=1.0,
                                     cpu_seconds=0.5, peak_rss_mib=100.0,
                                     candidate_bytes=parent_path.stat().st_size,
                                     growth_identity_max_error=0.0)
                decision = dict(format='naroth-selection-v1', run=run, commit=commit,
                                parent_sha256=parent_hash, winner='compose',
                                reason='local fixture', winner_sha256=parent_hash,
                                base=base_metrics, arms=arms,
                                production_authorized=False)
                m.save(selection / 'selection.json', decision)
                out = base / 'evaluation'
                argv = ['multiplicity_eval99.py', '--parent', str(parent_path),
                        '--selection', str(selection), '--out', str(out),
                        '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    multiplicity_eval.main()
                report = m.load(out / 'evaluation.json')
                self.assertEqual(report['selection'], 'compose')
                self.assertEqual(report['candidate_sha256'], parent_hash)
                self.assertEqual(report['candidate_parameters'], m.count(parent))
                self.assertEqual(report['before']['total'], 240)
                self.assertEqual(report['comparison']['total'], 240)
                self.assertEqual(report['free_before']['total'], 48)
                self.assertIn(report['preferred'], ('parent', 'compose'))
                self.assertIn('FINAL99', log.getvalue())

    def test_multiplicity_select_records_missing_worker_exception(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            plan = json.loads((m.ROOT / 'multiplicity/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            plan_path = base / 'plan.json'
            plan_path.write_text(json.dumps(plan))
            manifests = base / 'manifests'
            manifests.mkdir()
            arms = base / 'arms'
            arms.mkdir()
            out = base / 'selection'
            commit, run = 'b' * 40, '2'
            with patch.object(m, 'PLAN', plan_path):
                argv = ['multiplicity_select99.py', '--parent', str(parent_path),
                        '--manifests', str(manifests), '--arms', str(arms),
                        '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    multiplicity_select.main()
            decision = m.load(out / 'selection.json')
            self.assertEqual(decision['winner'], 'parent')
            self.assertEqual(decision['reason'], 'incomplete_matrix')
            self.assertEqual(decision['parent_sha256'], parent_hash)
            self.assertEqual(decision['base']['choice']['total'], 240)
            self.assertEqual(decision['base']['free']['total'], 48)
            for arm in m.ARMS:
                row = decision['arms'][arm]
                self.assertEqual(row['status'], 'unavailable')
                self.assertEqual(row['reason'], 'invalid file')
            self.assertEqual((out / 'winner.pt').read_bytes(), parent_path.read_bytes())
            self.assertIn('SELECT', log.getvalue())

    def test_praxis_select_records_missing_worker_exception(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            plan = json.loads((p.ROOT / 'praxis/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            manifests = base / 'manifests'
            manifests.mkdir()
            arms = base / 'arms'
            arms.mkdir()
            out = base / 'selection'
            commit, run = 'c' * 40, '3'
            with patch.object(p, 'plan', lambda: plan):
                argv = ['praxis_select100.py', '--parent', str(parent_path),
                        '--manifests', str(manifests), '--arms', str(arms),
                        '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    praxis_select.main()
            decision = m.load(out / 'selection.json')
            self.assertEqual(decision['format'], 'naroth-praxis-selection-v1')
            self.assertEqual(decision['winner'], 'parent')
            self.assertEqual(decision['reason'], 'incomplete_matrix')
            self.assertEqual(decision['parent_sha256'], parent_hash)
            self.assertEqual(decision['base']['total'], 48)
            for arm in p.ARMS:
                row = decision['arms'][arm]
                self.assertEqual(row['status'], 'unavailable')
                self.assertEqual(row['reason'], 'invalid file')
            self.assertEqual((out / 'winner.pt').read_bytes(), parent_path.read_bytes())
            self.assertIn('PRAXIS_SELECT', log.getvalue())

    def test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            plan = json.loads((m.ROOT / 'multiplicity/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            plan['steps'] = 1
            commit, run = 'd' * 40, '4'
            composite_calls = []
            def forced_composite(metric):
                composite_calls.append(metric)
                return 0.0 if len(composite_calls) == 1 else 10.0
            with patch.object(m, 'plan', lambda: plan), \
                    patch.object(m, 'eligible', lambda metric, base_metric: True), \
                    patch.object(m, 'composite', forced_composite):
                manifest = m.manifest('compose', commit, run, __import__('time').time())
                manifest_path = base / 'manifest.json'
                m.save(manifest_path, manifest)
                out = base / 'worker'
                real_packed = multiplicity_worker.packed
                packed_calls = []
                def packed_check(rows, ctx):
                    packed_calls.append(len(rows))
                    return real_packed(rows, ctx)
                argv = ['multiplicity_worker99.py', '--parent', str(parent_path),
                        '--manifest', str(manifest_path), '--out', str(out),
                        '--arm', 'compose', '--commit', commit, '--run', run]
                with patch.object(multiplicity_worker, 'packed', packed_check), \
                        patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    multiplicity_worker.main()
            self.assertEqual(packed_calls, [8])
            receipt = m.load(out / 'receipt.json')
            self.assertEqual(receipt['strategy'], 'compose')
            self.assertEqual(receipt['updates'], 1)
            self.assertEqual(receipt['selected_step'], 1)
            self.assertEqual(receipt['selected_parameters'], receipt['parameters'])
            self.assertEqual(receipt['base']['choice']['total'], 240)
            self.assertEqual(receipt['selected']['free']['total'], 48)
            self.assertEqual(receipt['candidate_sha256'], m.digest(out / 'candidate.pt'))
            self.assertNotEqual(receipt['candidate_sha256'], parent_hash)
            self.assertEqual(receipt['history'][0]['step'], 1)
            self.assertTrue(receipt['history'][0]['selected'])
            candidate, ck = m.model(out / 'candidate.pt', receipt['candidate_sha256'], 2)
            self.assertEqual(ck['step'], 13051)
            self.assertEqual(ck['objective'], 'naroth-multiplicity-compose')
            self.assertEqual(ck['validation_loss'], receipt['selected']['replay_loss'])
            self.assertIn('WORKER_STEP', log.getvalue())

    def test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            cfg = json.loads((p.ROOT / 'praxis/plan.json').read_text())
            cfg['parent_sha256'] = parent_hash
            cfg['steps'] = 300
            commit, run = 'e' * 40, '5'
            manifests = base / 'manifests'
            manifests.mkdir()
            arms = base / 'arms'
            arms.mkdir()
            out = base / 'worker'
            with patch.object(p, 'plan', lambda: cfg):
                manifest = p.manifest('generative', commit, run)
                manifest_path = manifests / 'generative.json'
                m.save(manifest_path, manifest)
                argv = ['praxis_worker100.py', '--parent', str(parent_path),
                        '--manifest', str(manifest_path), '--out', str(out),
                        '--arm', 'generative', '--commit', commit, '--run', run]
                with patch.object(p, 'eligible', lambda metric, base_metric: True), \
                        patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as first_log:
                    praxis_worker.main()
                first = m.load(out / 'receipt.json')
                self.assertEqual(first['selected_step'], 300)
                self.assertEqual(first['resumed_from'], 0)
                self.assertEqual(first['updates'], 300)
                self.assertEqual(first['selected'], first['history'][0]['metric'])
                self.assertEqual(first['selected_parameters'], first['parameters'])
                saved, saved_ck = p.load_model(out / 'candidate.pt',
                                               first['candidate_sha256'], 'byte')
                self.assertEqual(saved_ck['step'], 13350)
                self.assertEqual(saved_ck['manifest_sha256'], first['manifest_sha256'])
                self.assertEqual(saved_ck['parent_sha256'], parent_hash)
                self.assertEqual(first['candidate_sha256'], m.digest(out / 'candidate.pt'))
                self.assertNotEqual(first['candidate_sha256'], parent_hash)
                self.assertIn('PRAXIS_STEP', first_log.getvalue())

                # Resume reads the real optimizer, RNG and history from resume.pt.
                argv = argv + ['--resume']
                with patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as second_log:
                    praxis_worker.main()
                second = m.load(out / 'receipt.json')
                self.assertEqual(second['resumed_from'], 300)
                self.assertEqual(second['updates'], 300)
                self.assertEqual(second['selected_step'], 300)
                self.assertEqual(second['selected'], first['selected'])
                self.assertEqual(second['history'], first['history'])
                self.assertEqual(second['tokens'], first['tokens'])
                self.assertEqual(second['target_tokens'], first['target_tokens'])
                self.assertEqual(second['padded_positions'], first['padded_positions'])
                self.assertEqual(second['candidate_sha256'], first['candidate_sha256'])
                self.assertIn('PRAXIS_WORKER', second_log.getvalue())

    def test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tiny = train_tiny(base)
            model, ck = native.load(tiny)
            work = base / 'work'
            (work / 'seed').mkdir(parents=True)
            shutil.copyfile(tiny, work / 'seed/best.pt')
            for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
                shutil.copyfile(ROOT / name, work / name)
            warm = base / 'warm.pt'
            native.save(dict(config=model.config, model=model.state_dict(),
                             step=ck['step'],
                             lineage={'base_sha256': hashlib.sha256(tiny.read_bytes()).hexdigest(),
                                      'base_step': ck['step']}), warm)
            real_rank = transfer79.rank
            rank_calls = []

            def force_selected_improvement(result, base_result):
                value = real_rank(result, base_result)
                rank_calls.append(value)
                if result is not base_result:
                    return (True, True, 1, 0, 0, 0)
                return value

            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                sys.argv = ['transfer79.py', '--warm', str(warm),
                            '--mode', 'retain', '--steps', '100']
                with patch.object(transfer79, 'rank', force_selected_improvement):
                    with contextlib.redirect_stdout(io.StringIO()):
                        transfer79.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertGreaterEqual(len(rank_calls), 2)
            report = json.loads((work / 'runs79/retain/report.json').read_text())
            self.assertEqual(report['selected_step'], 100)
            self.assertEqual(report['mode'], 'retain')
            self.assertEqual(report['config'], model.config)
            candidate, candidate_ck = native.load(work / 'runs79/retain/candidate.pt')
            self.assertEqual(candidate_ck['step'], ck['step'] + 100)
            self.assertEqual(candidate_ck['warm_sha256'],
                             hashlib.sha256(warm.read_bytes()).hexdigest())
            self.assertEqual(candidate_ck['strategy'], 'retain')
            self.assertEqual(candidate_ck['lineage'], {
                'base_sha256': hashlib.sha256(tiny.read_bytes()).hexdigest(),
                'base_step': 1})
            self.assertFalse(torch.equal(next(candidate.parameters()),
                                        next(model.parameters())))
            self.assertIsInstance(report['test']['new']['correct'], int)


if __name__ == '__main__':
    unittest.main()
