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

            before = (out / 'metrics.jsonl').read_bytes()
            bad_batch = argparse.Namespace(genesis=genesis, corpus=corpus,
                                           validation=validation, output=out,
                                           resume=True, steps=5, every=1,
                                           archive_every=1, batch=2, threads=1, lr=.0005)
            with self.assertRaisesRegex(ValueError, 'Resume requires same dataset, objective and batch'):
                focus.train(bad_batch)
            self.assertEqual((out / 'metrics.jsonl').read_bytes(), before)
            other_corpus = base / 'focus-other.jsonl'
            write_corpus(other_corpus)
            other_corpus.write_text(other_corpus.read_text().replace('x+0', 'x+99'))
            bad_corpus = argparse.Namespace(genesis=genesis, corpus=other_corpus,
                                            validation=validation, output=out,
                                            resume=True, steps=5, every=1,
                                            archive_every=1, batch=1, threads=1, lr=.0005)
            with self.assertRaisesRegex(ValueError, 'Resume requires same dataset, objective and batch'):
                focus.train(bad_corpus)
            self.assertEqual((out / 'metrics.jsonl').read_bytes(), before)
            bad_objective = base / 'focus-bad-objective'
            shutil.copytree(out, bad_objective)
            _, ck = native.load(out / 'latest.pt')
            ck['objective'] = 'other-objective'
            native.save(ck, bad_objective / 'latest.pt')
            bad_obj_args = argparse.Namespace(genesis=genesis, corpus=corpus,
                                              validation=validation, output=bad_objective,
                                              resume=True, steps=5, every=1,
                                              archive_every=1, batch=1, threads=1, lr=.0005)
            with self.assertRaisesRegex(ValueError, 'Resume requires same dataset, objective and batch'):
                focus.train(bad_obj_args)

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
            real_check = parallel_train75.check_identity
            checks = []

            def record_check(old, new):
                value = real_check(old, new)
                checks.append((old.config, new.config, value))
                return value

            with patch.object(parallel_train75, 'check_identity', record_check):
                status = run_cli(parallel_train75,
                                 ['parallel_train75.py', '--mode', 'direct',
                                  '--steps', '100', '--threads', '1'], cwd=work)
            self.assertEqual(status, ('ok', None))
            self.assertEqual(len(checks), 1)
            checked_old, checked_new, identity_error = checks[0]
            self.assertEqual(checked_old, old_model.config)
            self.assertEqual((checked_new['layers'], checked_new['context'], checked_new['dim']), (3, 384, 8))
            self.assertEqual(identity_error, 0.0)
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

            before = (out / 'metrics.jsonl').read_bytes()
            bad_batch = argparse.Namespace(model=tiny, output=out, resume=True,
                                           steps=1, every=1, threads=1, batch=8, lr=.001)
            with self.assertRaisesRegex(ValueError, 'Incompatible training checkpoint'):
                intelligence.train(bad_batch)
            self.assertEqual((out / 'metrics.jsonl').read_bytes(), before)
            for field, value, name in (('objective', 'other-objective', 'bad-objective'),
                                       ('corpus_sha256', '0' * 64, 'bad-corpus')):
                bad_out = base / name
                shutil.copytree(out, bad_out)
                _, bad_ck = native.load(bad_out / 'latest.pt')
                bad_ck[field] = value
                native.save(bad_ck, bad_out / 'latest.pt')
                bad_args = argparse.Namespace(model=tiny, output=bad_out, resume=True,
                                              steps=1, every=1, threads=1, batch=4, lr=.001)
                with self.assertRaisesRegex(ValueError, 'Incompatible training checkpoint'):
                    intelligence.train(bad_args)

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

            self.assertIs(language_runtime88.gate(report), False)
            bad_report = base / 'bad-report'
            shutil.copytree(out, bad_report)
            changed = json.loads((bad_report / 'report.json').read_text())
            changed['checkpoint_sha256'] = '0' * 64
            (bad_report / 'report.json').write_text(json.dumps(changed, indent=2) + '\n')
            with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': str(bad_report),
                                         'SETH_NATIVE_LANGUAGE_SHA256': digest}), \
                    patch.object(language_runtime88, 'gate', lambda value: True):
                language_runtime88.MODEL_CACHE = None
                try:
                    with self.assertRaisesRegex(ValueError, 'report/checkpoint identity mismatch'):
                        language_runtime88.load()
                finally:
                    language_runtime88.MODEL_CACHE = old_cache
            bad_raw = base / 'bad-raw'
            shutil.copytree(out, bad_raw)
            altered = torch.load(io.BytesIO(raw), map_location='cpu', weights_only=True)
            altered_weights = {key: value.clone() for key, value in altered['weights'].items()}
            first_key = next(iter(altered_weights))
            altered_weights[first_key].view(-1)[0] += 0.5
            buf = io.BytesIO()
            torch.save({'merges': altered['merges'], 'dim': altered['dim'],
                        'weights': altered_weights}, buf)
            (bad_raw / 'candidate.pt').write_bytes(buf.getvalue())
            with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': str(bad_raw),
                                         'SETH_NATIVE_LANGUAGE_SHA256': digest}), \
                    patch.object(language_runtime88, 'gate', lambda value: True):
                language_runtime88.MODEL_CACHE = None
                try:
                    with self.assertRaisesRegex(ValueError, 'checkpoint identity mismatch'):
                        language_runtime88.load()
                finally:
                    language_runtime88.MODEL_CACHE = old_cache
            bad_shape = base / 'bad-shape'
            shutil.copytree(out, bad_shape)
            buf = io.BytesIO()
            torch.save({'merges': altered['merges'], 'dim': 95,
                        'weights': altered['weights']}, buf)
            shape_raw = buf.getvalue()
            shape_digest = hashlib.sha256(shape_raw).hexdigest()
            (bad_shape / 'candidate.pt').write_bytes(shape_raw)
            shape_report = json.loads((bad_shape / 'report.json').read_text())
            shape_report['checkpoint_sha256'] = shape_digest
            (bad_shape / 'report.json').write_text(json.dumps(shape_report, indent=2) + '\n')
            with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': str(bad_shape),
                                         'SETH_NATIVE_LANGUAGE_SHA256': shape_digest}), \
                    patch.object(language_runtime88, 'gate', lambda value: True):
                language_runtime88.MODEL_CACHE = None
                try:
                    with self.assertRaisesRegex(ValueError, 'unexpected model shape'):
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
            real_save = conversation.native.save
            held_calls = []
            smoke_calls = []
            real_answers = []
            candidate_hash = []
            replay_hashes = []

            def state_hash(model):
                digest = hashlib.sha256()
                for parameter in model.parameters():
                    digest.update(parameter.detach().cpu().contiguous().numpy().tobytes())
                return digest.hexdigest()

            def gate_score(model, cases):
                result = real_score(model, cases)
                if cases is conversation.HELD_OUT:
                    index = len(held_calls)
                    held_calls.append(index)
                    for i, row in enumerate(result):
                        real_answers.append(row['answer'])
                        if index == 1:
                            row = dict(row)
                            row['pass'] = i < 8
                            result[i] = row
                elif cases is conversation.SMOKE:
                    index = len(smoke_calls)
                    smoke_calls.append(index)
                    if index == 1:
                        candidate_hash.append(state_hash(model))
                    if index == 2:
                        replay_hashes.append(state_hash(model))
                    for i, row in enumerate(result):
                        if index == 1:
                            row = dict(row)
                            row['pass'] = True
                            result[i] = row
                        elif index == 2 and candidate_hash and state_hash(model) == candidate_hash[0]:
                            row = dict(row)
                            row['pass'] = True
                            result[i] = row
                return result

            def gate_code(model):
                result = real_code(model)
                for row in result:
                    row['syntax'] = True
                    row['behavior'] = True
                return result

            def altered_save(obj, path):
                if Path(path) == out and isinstance(obj, dict) and 'model' in obj:
                    changed = dict(obj)
                    changed['model'] = {key: torch.zeros_like(value)
                                        for key, value in obj['model'].items()}
                    return real_save(changed, path)
                return real_save(obj, path)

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
                        patch.object(conversation, 'code_check', gate_code), \
                        patch.object(conversation.native, 'save', altered_save):
                    with self.assertRaisesRegex(ValueError,
                                                'saved checkpoint did not reproduce candidate output'):
                        with contextlib.redirect_stdout(io.StringIO()):
                            conversation.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertEqual(held_calls, [0, 1])
            self.assertEqual(smoke_calls, [0, 1, 2])
            self.assertEqual(len(candidate_hash), 1)
            self.assertEqual(len(replay_hashes), 1)
            self.assertNotEqual(replay_hashes[0], candidate_hash[0])
            self.assertTrue(any(isinstance(answer, str) for answer in real_answers))
            saved, ck = native.load(base / 'chat.pt')
            self.assertNotEqual(state_hash(saved), candidate_hash[0])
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
                reserve = m.load(multiplicity_eval.RESERVE)
                child_model, _ = m.model(parent_path, parent_hash, 2)
                samples = []
                for row in reserve['rows']:
                    ids = [native.BOS] + native.encode(row['prompt'])
                    samples.append((torch.tensor([ids]), torch.tensor([row['answer']])))
                opt = torch.optim.AdamW(child_model.parameters(), lr=.002)
                torch.manual_seed(99)
                for _ in range(300):
                    child_model.train()
                    opt.zero_grad(set_to_none=True)
                    chosen = torch.randperm(len(samples))[:12].tolist()
                    loss = 0
                    for index in chosen:
                        x, y = samples[index]
                        z = child_model.last_logits(x)[0, [ord(c) for c in 'ABCD']]
                        loss = loss + torch.nn.functional.cross_entropy(z.unsqueeze(0), y)
                    loss = loss / len(chosen)
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(child_model.parameters(), 1.)
                    opt.step()
                child_path = base / 'child.pt'
                native.save(dict(config=child_model.config, model=child_model.state_dict(),
                                 step=13050), child_path)
                child_hash = m.digest(child_path)
                selection = base / 'selection'
                selection.mkdir()
                shutil.copyfile(child_path, selection / 'winner.pt')
                arms = {}
                for arm in m.ARMS:
                    folder = base / 'arms' / ('multiplicity-' + arm)
                    folder.mkdir(parents=True)
                    arm_path = child_path if arm == 'compose' else parent_path
                    arm_hash = child_hash if arm == 'compose' else parent_hash
                    shutil.copyfile(arm_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    receipt = dict(format='naroth-worker-receipt-v1',
                                   id='multiplicity-99-' + arm, strategy=arm,
                                   commit=commit, run=run, manifest_sha256='0' * 64,
                                   parent_sha256=parent_hash,
                                   candidate_sha256=arm_hash,
                                   resume_sha256=parent_hash,
                                   candidate_bytes=arm_path.stat().st_size,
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
                                     candidate_sha256=arm_hash,
                                     receipt_sha256=m.digest(folder / 'receipt.json'),
                                     resume_sha256=parent_hash, tokens=1000,
                                     padded_positions=2000, wall_seconds=1.0,
                                     cpu_seconds=0.5, peak_rss_mib=100.0,
                                     candidate_bytes=arm_path.stat().st_size,
                                     growth_identity_max_error=0.0)
                decision = dict(format='naroth-selection-v1', run=run, commit=commit,
                                parent_sha256=parent_hash, winner='compose',
                                reason='real reserve improvement', winner_sha256=child_hash,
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
                self.assertEqual(report['candidate_sha256'], child_hash)
                self.assertEqual(report['candidate_parameters'], m.count(parent))
                self.assertEqual(report['before']['total'], 240)
                self.assertEqual(report['after']['correct'], report['comparison']['after'])
                self.assertGreater(report['after']['correct'], report['before']['correct'])
                self.assertGreaterEqual(report['after']['correct'], 90)
                self.assertEqual(report['before']['correct'], 57)
                self.assertIs(report['comparison']['gain_established'], True)
                self.assertEqual(report['comparison']['total'], 240)
                self.assertEqual(report['free_before']['correct'], 0)
                self.assertEqual(report['free_after']['correct'], 0)
                self.assertEqual(report['free_before']['total'], 48)
                self.assertEqual(report['preferred'], 'compose')
                review = m.load(out / 'review-status.json')
                self.assertEqual(review['preferred'], 'compose')
                self.assertIs(review['production_activated'], False)
                self.assertIn('FINAL99', log.getvalue())

                bad_selection = base / 'bad-selection'
                shutil.copytree(selection, bad_selection)
                bad_decision = m.load(bad_selection / 'selection.json')
                bad_decision['arms']['compose']['candidate_sha256'] = '0' * 64
                m.save(bad_selection / 'selection.json', bad_decision)
                bad_out = base / 'evaluation-bad'
                bad_argv = ['multiplicity_eval99.py', '--parent', str(parent_path),
                            '--selection', str(bad_selection), '--out', str(bad_out),
                            '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', bad_argv), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, 'selected artifact hash'):
                        multiplicity_eval.main()
                self.assertFalse(bad_out.exists())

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
            isolation = m.load(out / 'failure-isolation.json')
            self.assertEqual(isolation, dict(simulated_missing_worker='depth',
                                              remaining=sorted(a for a in m.ARMS if a != 'depth'),
                                              fallback='parent', original_winner=decision['winner'],
                                              verified=True))
            gate_out = base / 'selection-gate'
            real_choose = multiplicity_select.choose

            def defective_choose(rows, base_metric):
                if len(rows) != len(m.ARMS):
                    return ('depth', 'development_only')
                return real_choose(rows, base_metric)

            gate_argv = ['multiplicity_select99.py', '--parent', str(parent_path),
                         '--manifests', str(manifests), '--arms', str(arms),
                         '--out', str(gate_out), '--commit', commit, '--run', run]
            with patch.object(m, 'PLAN', plan_path), \
                    patch.object(multiplicity_select, 'choose', defective_choose), \
                    patch.object(sys, 'argv', gate_argv), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, 'incomplete matrix gate'):
                    multiplicity_select.main()
            self.assertFalse((gate_out / 'failure-isolation.json').exists())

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
            isolation = m.load(out / 'failure-isolation.json')
            self.assertEqual(isolation, dict(missing='parent', corrupt='parent',
                                              retained=sorted(p.ARMS), actual_failure=False))
            gate_out = base / 'selection-gate'
            real_choose = praxis_select.choose

            def defective_choose(rows, base_metric):
                if len(rows) != len(p.ARMS):
                    return ('copy', 'no_eligible_candidate')
                return real_choose(rows, base_metric)

            gate_argv = ['praxis_select100.py', '--parent', str(parent_path),
                         '--manifests', str(manifests), '--arms', str(arms),
                         '--out', str(gate_out), '--commit', commit, '--run', run]
            with patch.object(p, 'plan', lambda: plan), \
                    patch.object(praxis_select, 'choose', defective_choose), \
                    patch.object(sys, 'argv', gate_argv), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, 'missing worker'):
                    praxis_select.main()
            self.assertFalse((gate_out / 'failure-isolation.json').exists())

    def test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_model, _ = native.load(ROOT / 'seed/best.pt')
            parent_path = base / 'parent.pt'
            native.save(dict(config=parent_model.config, model=parent_model.state_dict(),
                             step=13050), parent_path)
            parent_hash = m.digest(parent_path)
            plan = json.loads((m.ROOT / 'multiplicity/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            commit = 'd' * 40

            def run_worker(steps, run, label):
                plan['steps'] = steps
                with patch.object(m, 'plan', lambda: plan):
                    manifest = m.manifest('compose', commit, run, __import__('time').time())
                manifest_path = base / ('manifest-' + label + '.json')
                m.save(manifest_path, manifest)
                out = base / ('worker-' + label)
                real_packed = multiplicity_worker.packed
                packed_calls = []

                def packed_check(rows, ctx):
                    packed_calls.append(len(rows))
                    return real_packed(rows, ctx)

                argv = ['multiplicity_worker99.py', '--parent', str(parent_path),
                        '--manifest', str(manifest_path), '--out', str(out),
                        '--arm', 'compose', '--commit', commit, '--run', run]
                with patch.object(m, 'plan', lambda: plan), \
                        patch.object(multiplicity_worker, 'packed', packed_check), \
                        patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    multiplicity_worker.main()
                return out, packed_calls, log.getvalue()

            out, packed_calls, log = run_worker(15, '4', 'not-selected')
            self.assertEqual(packed_calls, [8] * 15)
            receipt = m.load(out / 'receipt.json')
            self.assertEqual(receipt['strategy'], 'compose')
            self.assertEqual(receipt['updates'], 15)
            self.assertEqual(receipt['selected_step'], 0)
            self.assertEqual(len(receipt['history']), 1)
            self.assertEqual(receipt['history'][0]['step'], 15)
            self.assertIs(receipt['history'][0]['selected'], False)
            self.assertEqual(receipt['selected'], receipt['base'])
            metric = receipt['history'][0]['metric']
            self.assertIs(m.eligible(metric, receipt['base']), False)
            self.assertGreater(m.composite(metric), m.composite(receipt['base']))
            self.assertEqual(receipt['candidate_sha256'], parent_hash)
            self.assertEqual((out / 'candidate.pt').read_bytes(), parent_path.read_bytes())
            self.assertIn('WORKER_STEP', log)

            out, packed_calls, log = run_worker(30, '5', 'selected')
            self.assertEqual(packed_calls, [8] * 30)
            receipt = m.load(out / 'receipt.json')
            self.assertEqual(receipt['updates'], 30)
            self.assertEqual(receipt['selected_step'], 30)
            self.assertEqual(len(receipt['history']), 1)
            self.assertEqual(receipt['history'][0]['step'], 30)
            self.assertIs(receipt['history'][0]['selected'], True)
            metric = receipt['history'][0]['metric']
            self.assertIs(m.eligible(metric, receipt['base']), True)
            self.assertGreater(m.composite(metric), m.composite(receipt['base']))
            self.assertEqual(receipt['selected'], metric)
            self.assertEqual(receipt['selected_parameters'], receipt['parameters'])
            self.assertEqual(receipt['base']['choice']['total'], 240)
            self.assertEqual(receipt['selected']['free']['total'], 48)
            self.assertEqual(receipt['candidate_sha256'], m.digest(out / 'candidate.pt'))
            self.assertNotEqual(receipt['candidate_sha256'], parent_hash)
            candidate, ck = m.model(out / 'candidate.pt', receipt['candidate_sha256'], 2)
            self.assertEqual(ck['step'], 13080)
            self.assertEqual(ck['objective'], 'naroth-multiplicity-compose')
            self.assertEqual(ck['validation_loss'], receipt['selected']['replay_loss'])
            self.assertIn('WORKER_STEP', log)

    def test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            parent_path = train_fixed_parent(base)
            parent_hash = m.digest(parent_path)
            cfg = json.loads((p.ROOT / 'praxis/plan.json').read_text())
            cfg['parent_sha256'] = parent_hash
            cfg['steps'] = 600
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
                with patch.object(sys, 'argv', argv), \
                        contextlib.redirect_stdout(io.StringIO()) as first_log:
                    praxis_worker.main()
                first = m.load(out / 'receipt.json')
                self.assertEqual(first['selected_step'], 600)
                self.assertEqual(first['resumed_from'], 0)
                self.assertEqual(first['updates'], 600)
                self.assertEqual(len(first['history']), 2)
                early = first['history'][0]
                late = first['history'][1]
                self.assertEqual((early['step'], late['step']), (300, 600))
                self.assertIs(p.eligible(early['metric'], first['base']), False)
                self.assertIs(early['selected'], False)
                self.assertIs(p.eligible(late['metric'], first['base']), True)
                self.assertIs(late['selected'], True)
                self.assertEqual(first['selected'], late['metric'])
                self.assertEqual(first['selected_parameters'], first['parameters'])
                saved, saved_ck = p.load_model(out / 'candidate.pt',
                                               first['candidate_sha256'], 'byte')
                self.assertEqual(saved_ck['step'], 13650)
                self.assertEqual(saved_ck['validation_loss'], first['selected']['replay_loss'])
                self.assertEqual(saved_ck['manifest_sha256'], first['manifest_sha256'])
                self.assertEqual(saved_ck['parent_sha256'], parent_hash)
                self.assertEqual(first['candidate_sha256'], m.digest(out / 'candidate.pt'))
                self.assertNotEqual(first['candidate_sha256'], parent_hash)
                self.assertIn('PRAXIS_STEP', first_log.getvalue())

                # Resume reads the real optimizer, RNG and history from resume.pt.
                resume_argv = argv + ['--resume']
                with patch.object(sys, 'argv', resume_argv), \
                        contextlib.redirect_stdout(io.StringIO()) as second_log:
                    praxis_worker.main()
                second = m.load(out / 'receipt.json')
                self.assertEqual(second['resumed_from'], 600)
                self.assertEqual(second['updates'], 600)
                self.assertEqual(second['selected_step'], 600)
                self.assertEqual(second['selected'], first['selected'])
                self.assertEqual(second['history'], first['history'])
                self.assertEqual(second['tokens'], first['tokens'])
                self.assertEqual(second['target_tokens'], first['target_tokens'])
                self.assertEqual(second['padded_positions'], first['padded_positions'])
                self.assertEqual(second['candidate_sha256'], first['candidate_sha256'])
                self.assertIn('PRAXIS_WORKER', second_log.getvalue())

                for field, value in (('manifest_sha256', '0' * 64),
                                     ('parent_sha256', '0' * 64),
                                     ('updates', 601)):
                    bad_out = base / ('bad-resume-' + field)
                    shutil.copytree(out, bad_out)
                    bad_ck = torch.load(bad_out / 'resume.pt', map_location='cpu', weights_only=True)
                    bad_ck[field] = value
                    native.save(bad_ck, bad_out / 'resume.pt')
                    bad_argv = ['praxis_worker100.py', '--parent', str(parent_path),
                                '--manifest', str(manifest_path), '--out', str(bad_out),
                                '--arm', 'generative', '--commit', commit, '--run', run,
                                '--resume']
                    with patch.object(sys, 'argv', bad_argv), \
                            contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(ValueError, 'resume provenance'):
                            praxis_worker.main()

    def test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = ROOT / 'seed' / 'composition-latest.pt'
            model, ck = native.load(source)
            work = base / 'work'
            (work / 'seed').mkdir(parents=True)
            shutil.copyfile(source, work / 'seed/best.pt')
            for name in ('corpus.jsonl', 'copy-corpus.jsonl'):
                shutil.copyfile(ROOT / name, work / name)
            warm = base / 'warm.pt'
            native.save(dict(config=model.config, model=model.state_dict(),
                             step=ck['step'],
                             lineage={'base_sha256': hashlib.sha256(
                                 (work / 'seed/best.pt').read_bytes()).hexdigest(),
                                      'base_step': ck['step']}), warm)
            real_rank = transfer79.rank
            rank_calls = []

            def record_rank(result, base_result):
                value = real_rank(result, base_result)
                rank_calls.append((result, base_result, value))
                return value

            def expected_rank(result, base_result):
                old = result['old']
                prior = base_result['old']
                return (old['code'] >= prior['code'] and old['syntax'] >= prior['syntax']
                        and old['smoke'] >= prior['smoke'],
                        old['trace'] >= prior['trace'] - 4,
                        result['new']['correct'], old['trace'],
                        result['fresh_chat'], old['chat'])

            old_cwd = os.getcwd()
            old_argv = sys.argv
            inserted = str(ROOT) not in sys.path
            if inserted:
                sys.path.insert(0, str(ROOT))
            os.chdir(work)
            try:
                sys.argv = ['transfer79.py', '--warm', str(warm),
                            '--mode', 'retain', '--steps', '600']
                with patch.object(transfer79, 'rank', record_rank):
                    with contextlib.redirect_stdout(io.StringIO()):
                        transfer79.main()
            finally:
                os.chdir(old_cwd)
                sys.argv = old_argv
                if inserted and str(ROOT) in sys.path:
                    sys.path.remove(str(ROOT))
            self.assertEqual(len(rank_calls), 3)
            for result, base_result, value in rank_calls:
                self.assertEqual(value, expected_rank(result, base_result))
            self.assertEqual(rank_calls[0][0], rank_calls[0][1])
            self.assertEqual(rank_calls[0][2], (True, True, 0, 0, 0, 0))
            self.assertEqual(rank_calls[1][2], (True, True, 0, 2, 0, 0))
            self.assertEqual(rank_calls[2][2], (True, True, 0, 2, 0, 0))
            best_key = rank_calls[0][2]
            expected_selected = 0
            for step, (result, base_result, value) in zip((500, 600), rank_calls[1:]):
                if value > best_key:
                    best_key = value
                    expected_selected = step
            self.assertEqual(expected_selected, 500)
            report = json.loads((work / 'runs79/retain/report.json').read_text())
            self.assertEqual(report['selected_step'], expected_selected)
            self.assertEqual(report['mode'], 'retain')
            self.assertEqual(report['config'], model.config)
            candidate, candidate_ck = native.load(work / 'runs79/retain/candidate.pt')
            self.assertEqual(candidate_ck['step'], ck['step'] + expected_selected)
            self.assertEqual(candidate_ck['warm_sha256'],
                             hashlib.sha256(warm.read_bytes()).hexdigest())
            self.assertEqual(candidate_ck['strategy'], 'retain')
            self.assertEqual(candidate_ck['lineage'], {
                'base_sha256': hashlib.sha256((work / 'seed/best.pt').read_bytes()).hexdigest(),
                'base_step': ck['step']})
            self.assertFalse(torch.equal(next(candidate.parameters()),
                                         next(model.parameters())))
            self.assertIsInstance(report['test']['new']['correct'], int)


if __name__ == '__main__':
    unittest.main()
