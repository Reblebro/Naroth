"""Real local tests for remaining reachable validation and guard branches."""
import ast
import contextlib
import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import acorn
import approve_context89
import behavior as behavior_mod
import binding87
import build_report
import calculation_review as cr
import collaboration_room as room
import context86
import context_runtime89
import exploration_chat
import language_runtime88 as language
import native_chat_adapter
import native_repair92
import native_reason81
import project_review
import project_structure
import self_review
import topics
import torch
from neural76 import facts


class ContextRuntimeRealTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        base = Path(cls._tmp.name)
        pointer = base / 'pointer.pt'
        old = sys.argv
        sys.argv = ['context86.py']
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                torch.manual_seed(87)
                model = binding87.train(50)
            torch.save(model.state_dict(), pointer)
            digits = Path('trained76/digit-brain.pt').resolve()
            cls.out = base / 'approved'
            sys.argv = ['approve_context89.py', '--pointer', str(pointer),
                        '--digits', str(digits), '--out', str(cls.out)]
            with contextlib.redirect_stdout(io.StringIO()):
                approve_context89.main()
        finally:
            sys.argv = old
        cls.pointer_sha = hashlib.sha256((cls.out / 'pointer.pt').read_bytes()).hexdigest()
        cls.digit_sha = hashlib.sha256((cls.out / 'digit-brain.pt').read_bytes()).hexdigest()
        cls.message = ('User: Remember amber = 3.\nSeth: Noted.\n'
                       'User: What is amber?\nSeth:')

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def environment(self, folder=None, pointer_sha=None):
        return {
            'SETH_NATIVE_CONTEXT_DIR': str(folder or self.out),
            'SETH_NATIVE_CONTEXT_SHA256': pointer_sha or self.pointer_sha,
            'SETH_NEURAL_DIGIT_MODEL': str(self.out / 'digit-brain.pt'),
            'SETH_NEURAL_DIGIT_SHA256': self.digit_sha,
        }

    def test_report_passes_rejects_missing_or_wrong_shapes(self):
        self.assertFalse(context_runtime89.report_passes({}))
        self.assertFalse(context_runtime89.report_passes([]))

    def test_real_approved_context_load_reply_cache_and_busy(self):
        context_runtime89.CACHE = None
        native_reason81.CACHE = None
        with patch.dict(os.environ, self.environment()):
            answer = context_runtime89.reply(self.message)
            self.assertEqual(answer['status'], 'ok')
            self.assertEqual(answer['answer'], '3.')
            self.assertTrue(answer['verified'])
            self.assertTrue(answer['neural'])
            self.assertEqual(answer['method'], 'native-context89')
            self.assertEqual(answer['checkpoint_sha256'], self.pointer_sha)
            model, transitions, digest = context_runtime89.load()
            cached_model, cached_transitions, cached_digest = context_runtime89.load()
            self.assertIs(cached_model, model)
            self.assertIs(cached_transitions, transitions)
            self.assertEqual(cached_digest, digest)
            with context_runtime89.LOCK:
                busy = context_runtime89.reply(self.message)
            self.assertEqual(busy['status'], 'busy')
            self.assertFalse(busy['verified'])

    def test_load_rejects_digit_model_identity_mismatch(self):
        mismatch = Path(self._tmp.name) / 'mismatch'
        mismatch.mkdir()
        (mismatch / 'pointer.pt').write_bytes((self.out / 'pointer.pt').read_bytes())
        report = json.loads((self.out / 'report.json').read_text())
        report['digit_sha256'] = '0' * 64
        (mismatch / 'report.json').write_text(json.dumps(report))
        old = context_runtime89.CACHE
        context_runtime89.CACHE = None
        try:
            with patch.dict(os.environ, self.environment(mismatch)):
                with self.assertRaisesRegex(ValueError, 'digit model differs'):
                    context_runtime89.load()
        finally:
            context_runtime89.CACHE = old

    def test_reply_abstains_when_configuration_is_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self.environment(Path(tmp), 'a' * 64)
            with patch.dict(os.environ, env):
                answer = context_runtime89.reply(self.message)
            self.assertEqual(answer['status'], 'abstained')
            self.assertFalse(answer['verified'])
            self.assertFalse(context_runtime89.LOCK.locked())


class LanguageRuntimeBranchTests(unittest.TestCase):
    def test_load_rejects_layout_and_gate_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': 'relative/path',
                                         'SETH_NATIVE_LANGUAGE_SHA256': 'a' * 64}):
                with self.assertRaisesRegex(ValueError, 'absolute language directory'):
                    language.load()
            env = {'SETH_NATIVE_LANGUAGE_DIR': str(folder),
                   'SETH_NATIVE_LANGUAGE_SHA256': 'a' * 64}
            with patch.dict(os.environ, env):
                with self.assertRaises(FileNotFoundError):
                    language.load()
            (folder / 'report.json').write_text(json.dumps({'research_gate': False}))
            with patch.dict(os.environ, env):
                with self.assertRaisesRegex(ValueError, 'candidate failed language gate'):
                    language.load()

    def test_busy_and_lookup_failure_return_expected_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': tmp}):
                with language.LOCK:
                    answer = language.reply('What is gravity?')
            self.assertEqual(answer['status'], 'busy')
            self.assertFalse(answer['neural'])
        with patch.dict(os.environ, {'SETH_NATIVE_LANGUAGE_DIR': ''}):
            with patch.object(language, 'lookup', side_effect=ValueError('bad catalog')):
                self.assertIsNone(language.reply('What is gravity?'))


class AcornBranchTests(unittest.TestCase):
    SOURCE = 'def f(a, b=2):\n    return a + b\n'
    SOURCE_BOTH = SOURCE + 'def g(a, b=2):\n    return a - b\n'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.sha = acorn.digest(self.SOURCE)

    def db(self, name='db.sqlite'):
        return self.base / name

    def test_identifier_parse_provenance_and_digest_guards(self):
        for invalid in ('bad-name', '1abc', 5):
            with self.assertRaisesRegex(ValueError, 'invalid identifier'):
                acorn.identifier(invalid)
        with self.assertRaisesRegex(ValueError, 'source limit'):
            acorn.parse('x' * (acorn.LIMIT + 1))
        db = self.db()
        for bad in ('', '   ', 'x' * 513, None):
            with self.assertRaisesRegex(ValueError, 'explicit source provenance required'):
                acorn.learn(db, 'sample', 'f', self.SOURCE, bad)
        with self.assertRaisesRegex(ValueError, 'exact source digest required'):
            acorn.inspect_call(db, 'sample', 'short', 'sample.f(1)')
        with self.assertRaisesRegex(ValueError, 'explicit source provenance required'):
            acorn.learn_signature(db, 'sample', 'f', self.SOURCE, '')
        with self.assertRaisesRegex(ValueError, 'exact source digest required'):
            acorn.inspect_binding(db, 'sample', 'short', 'sample.f(1)')

    def test_signature_and_duplicate_keyword_guards(self):
        with self.assertRaisesRegex(ValueError, 'missing, decorated or ambiguous'):
            acorn.signature('def f(a):\n    pass\ndef f(b):\n    pass\n', 'f')
        result = acorn.inspect_binding(self.db(), 'sample', self.sha,
                                       'sample.f(a=1, a=2)')
        self.assertEqual(result['status'], 'binding_mismatch')
        self.assertEqual(result['reason'], 'duplicate_keyword')
        self.assertFalse(result['source_executed'])

    def test_cli_source_limit_and_script_entry(self):
        big = self.base / 'big.py'
        big.write_text('x' * (acorn.LIMIT + 1))
        old = sys.argv
        try:
            sys.argv = ['acorn.py', '--db', str(self.db()), 'learn',
                        '--module', 'sample', '--function', 'f',
                        '--provenance', 'fixture', '--source', str(big)]
            with self.assertRaisesRegex(ValueError, 'source limit'):
                acorn.main()
            sys.argv = ['acorn.py', '--help']
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(str(Path(acorn.__file__).resolve()), run_name='__main__')
            self.assertEqual(raised.exception.code, 0)
        finally:
            sys.argv = old

    def _note(self, db, kid):
        with topics.dbopen(db) as conn:
            digest, body = conn.execute(
                'SELECT k.digest,b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest '
                'WHERE k.id=?', (kid,)).fetchone()
        return digest, body

    def _tamper_note_body(self, db, kid):
        digest, _ = self._note(db, kid)
        with topics.dbopen(db, True) as conn:
            conn.execute('UPDATE blobs SET body=? WHERE digest=?', ('broken', digest))

    def _retitle_record(self, db, kid, function, sha=None):
        with topics.dbopen(db, True) as conn:
            conn.execute('UPDATE knowledge SET title=? WHERE id=?',
                         (acorn.title('sample', function, sha or self.sha), kid))

    def _tamper_declaration(self, db, kid):
        _, body = self._note(db, kid)
        record = json.loads(body)
        record['declaration']['minimum'] = 99
        replacement = acorn.canonical(record)
        with topics.dbopen(db, True) as conn:
            digest = topics.put_blob(conn, replacement)
            conn.execute('UPDATE knowledge SET digest=? WHERE id=?', (digest, kid))

    def _tamper_with_invalid_json(self, db, kid):
        with topics.dbopen(db, True) as conn:
            digest = topics.put_blob(conn, 'not json')
            conn.execute('UPDATE knowledge SET digest=? WHERE id=?', (digest, kid))

    def test_inspect_call_rejects_tampered_evidence_branches(self):
        for label in ('note', 'record', 'declaration', 'json'):
            with self.subTest(label=label):
                db = self.db(f'inspect_{label}.sqlite')
                source = self.SOURCE_BOTH if label == 'record' else self.SOURCE
                sha = acorn.digest(source)
                function = 'g' if label == 'record' else 'f'
                receipt = acorn.learn(db, 'sample', function, source, 'fixture')
                if label == 'note':
                    self._tamper_note_body(db, receipt['knowledge'])
                elif label == 'record':
                    self._retitle_record(db, receipt['knowledge'], 'f', sha)
                elif label == 'declaration':
                    self._tamper_declaration(db, receipt['knowledge'])
                else:
                    self._tamper_with_invalid_json(db, receipt['knowledge'])
                result = acorn.inspect_call(db, 'sample', sha, 'sample.f(1)')
                self.assertEqual(result['status'], 'unknown')
                self.assertFalse(result['source_executed'])

    def test_inspect_binding_rejects_tampered_evidence_branches(self):
        for label in ('note', 'record', 'declaration', 'json'):
            with self.subTest(label=label):
                db = self.db(f'binding_{label}.sqlite')
                source = self.SOURCE_BOTH if label == 'record' else self.SOURCE
                sha = acorn.digest(source)
                function = 'g' if label == 'record' else 'f'
                receipt = acorn.learn_signature(db, 'sample', function, source, 'fixture')
                if label == 'note':
                    self._tamper_note_body(db, receipt['knowledge'])
                elif label == 'record':
                    self._retitle_record(db, receipt['knowledge'], 'f', sha)
                elif label == 'declaration':
                    _, body = self._note(db, receipt['knowledge'])
                    record = json.loads(body)
                    record['declaration']['parameters'][0]['required'] = False
                    replacement = acorn.canonical(record)
                    with topics.dbopen(db, True) as conn:
                        digest = topics.put_blob(conn, replacement)
                        conn.execute('UPDATE knowledge SET digest=? WHERE id=?',
                                     (digest, receipt['knowledge']))
                else:
                    self._tamper_with_invalid_json(db, receipt['knowledge'])
                result = acorn.inspect_binding(db, 'sample', sha, 'sample.f(1)')
                self.assertEqual(result['status'], 'unknown')
                self.assertFalse(result['source_executed'])


class ExplorationChatBranchTests(unittest.TestCase):
    def test_configuration_and_bounded_input_guards(self):
        with patch.dict(os.environ, {'SETH_CHAT_MODEL': 'bad model!'}):
            with self.assertRaisesRegex(ValueError, 'invalid local model configuration'):
                exploration_chat.config_model()
        with self.assertRaisesRegex(ValueError, 'invalid message'):
            exploration_chat.bounded_text('   ')
        history = [{'role': 'user', 'content': 'x'}] * (exploration_chat.MAX_HISTORY + 1)
        with self.assertRaisesRegex(ValueError, 'history must contain at most 12 messages'):
            exploration_chat.context(history, 'hi')

    def test_status_handles_invalid_configuration_as_unavailable(self):
        with patch.dict(os.environ, {'SETH_CHAT_MODEL': 'bad model!'}):
            status = exploration_chat.status()
        self.assertEqual(status['state'], 'unavailable')
        self.assertFalse(status['available'])
        self.assertIsNone(status['model'])

    def test_native_mode_calls_real_adapter(self):
        direct = native_chat_adapter.reply('hi')
        self.assertEqual(direct['status'], 'answer')
        self.assertEqual(direct['method'], 'authored-knowledge88')
        self.assertTrue(direct['answer'])
        with patch.object(native_chat_adapter, 'reply', wraps=native_chat_adapter.reply) as adapter_reply:
            result = exploration_chat.reply('hi', mode='native')
        adapter_reply.assert_called_once_with('hi')
        self.assertEqual(result['engine'], 'native')
        self.assertEqual(result['mode'], 'native')
        self.assertEqual(result['history_used'], 0)
        self.assertEqual(result['status'], 'answer')
        self.assertEqual(result['method'], 'authored-knowledge88')
        self.assertEqual(result['model'], native_chat_adapter.MODEL)
        self.assertFalse(result['verified'])
        self.assertEqual(result['answer'], direct['answer'])
        self.assertEqual(result['answer'], "Hello! I'm Seth. It's good to talk with you.")


class BuildReportBranchTests(unittest.TestCase):
    def test_read_log_rejects_oversized_regular_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'large.log'
            with path.open('wb') as f:
                f.truncate(build_report.MAX_BYTES + 1)
            with self.assertRaisesRegex(ValueError, 'exceeds 16 MiB'):
                build_report.read_log(path)

    def test_source_location_rejections_and_overload_classification(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            (repo / 'src').mkdir(parents=True)
            (repo / '.hidden').mkdir()
            (repo / 'src/game.cpp').write_text('')
            (repo / '.hidden/a.cpp').write_text('')
            (repo / 'a.txt').write_text('')
            self.assertIsNone(build_report.source_location('.hidden/a.cpp', repo))
            self.assertIsNone(build_report.source_location('a.txt', repo))
            self.assertIsNone(build_report.source_location('src', repo))
            self.assertEqual(build_report.source_location('src/game.cpp', repo), 'src/game.cpp')
        self.assertEqual(build_report.classify('no matching function for call to foo', 'error'),
                         'overload')

    def test_main_destination_preview_and_script_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / 'repo'
            repo.mkdir()
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
            subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test',
                            '-c', 'user.email=test@example.invalid', 'commit',
                            '--allow-empty', '-q', '-m', 'base'], check=True)
            log = base / 'build.log'
            log.write_text('src/game.cpp:1: error: bad\n')
            out = base / 'sync'
            out.mkdir()
            args = ['--project', 'scale-build', '--repo', str(repo), '--log', str(log),
                    '--destination', str(out)]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(build_report.main(args), 0)
                self.assertEqual(build_report.main(args), 0)
            self.assertIn('Updated local report: scale-build.json', buf.getvalue())
            self.assertIn('Unchanged local report: scale-build.json', buf.getvalue())

            preview = base / 'preview.json'
            output = io.BytesIO()
            old_argv = sys.argv
            try:
                sys.argv = ['build_report.py', '--project', 'scale-build',
                            '--repo', str(repo), '--log', str(log)]
                with patch.object(sys, 'stdout', type('Out', (), {'buffer': output})()):
                    with self.assertRaises(SystemExit) as raised:
                        runpy.run_path(str(Path(build_report.__file__).resolve()),
                                       run_name='__main__')
                self.assertEqual(raised.exception.code, 0)
            finally:
                sys.argv = old_argv
            report = json.loads(output.getvalue())
            self.assertEqual(report['project'], 'scale-build')
            self.assertEqual(report['diagnostics']['recognized_lines'], 1)
            self.assertFalse(preview.exists())


class CalculationReviewBranchTests(unittest.TestCase):
    def test_parse_and_evaluate_guards(self):
        with self.assertRaisesRegex(behavior_mod.Unsupported, 'Source too large'):
            cr.parse('a' * 65537, 'f')
        with self.assertRaisesRegex(behavior_mod.Unsupported, 'Invalid source'):
            cr.parse('def f(', 'f')
        with self.assertRaisesRegex(behavior_mod.Unsupported, 'AST exceeds node limit'):
            cr.parse('def f(x):\n    return x' + '+x' * 300, 'f')
        locals16 = 'def f(x):\n' + ''.join(f'    y{i} = x\n' for i in range(16)) + '    return x\n'
        with self.assertRaisesRegex(behavior_mod.Unsupported, 'Local limit'):
            cr.parse(locals16, 'f')
        loop_locals = ('def f(x):\n' + ''.join(f'    y{i} = x\n' for i in range(15)) +
                       '    for i in range(2):\n        return x\n')
        with self.assertRaisesRegex(behavior_mod.Unsupported, 'Local limit'):
            cr.parse(loop_locals, 'f', literal_loops=True)
        with self.assertRaisesRegex(ValueError, 'Arity mismatch'):
            cr.evaluate(cr.parse('def f(x):\n    return x\n', 'f'), [1, 2])
        self.assertEqual(cr.evaluate((['x'], []), [1]), {'error': 'ValueError'})

    def test_main_rejects_invalid_domain_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            files = []
            for name, text in [('baseline', 'def f(x):\n    return x\n'),
                               ('candidate', 'def f(x):\n    return x\n'),
                               ('reference', 'def f(x):\n    return x\n')]:
                path = base / (name + '.py')
                path.write_text(text)
                files.append(path)
            domain = base / 'domain.json'
            domain.write_text(json.dumps({'function': 'f'}))
            old = sys.argv
            sys.argv = ['calculation_review.py', 'calculation-review',
                        *map(str, files), str(domain)]
            try:
                with self.assertRaisesRegex(ValueError, 'Specify function and axes'):
                    cr.main()
            finally:
                sys.argv = old


class ProjectStructureBranchTests(unittest.TestCase):
    def test_read_source_and_spelling_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'note.txt'
            path.write_text('x = 1\n')
            with self.assertRaisesRegex(ValueError, r'select \.py source files only'):
                project_structure.read_source(path)
        parsed = ast.parse('(f()).g', mode='eval').body
        self.assertIsNone(project_structure.spelling(parsed))
        self.assertEqual(project_structure.spelling(ast.parse('a.b', mode='eval').body), 'a.b')

    def test_inventory_node_and_item_limits(self):
        too_many_nodes = ('x = 0\n' * 4500).encode()
        result = project_structure.inventory(too_many_nodes, 'nodes.py')
        self.assertEqual(result['status'], 'unsupported')
        self.assertIn('AST node limit exceeded', result['message'])
        too_many_items = ('f()\n' * 3001).encode()
        result = project_structure.inventory(too_many_items, 'items.py')
        self.assertEqual(result['status'], 'unsupported')
        self.assertEqual(result['message'], 'inventory item limit exceeded')


class ProjectReviewBranchTests(unittest.TestCase):
    def test_remaining_project_assessments(self):
        compatibility = project_review.assess('anubis', 'ok',
                                              {'kinds': {'missing_dependency': 2}})
        self.assertEqual(compatibility['priority'], 'investigate')
        self.assertIn('compatibility layer', compatibility['finding'])
        unknown_build = project_review.assess('scale-build', 'ok', {})
        self.assertEqual(unknown_build['priority'], 'unverified')
        self.assertIn('build outcome is unknown', unknown_build['finding'])
        with_head = project_review.assess('scale', 'ok', {'head': 'a' * 40})
        self.assertEqual(with_head['priority'], 'unverified')
        self.assertIn('Local HEAD: ' + 'a' * 12, with_head['evidence'])
        without_head = project_review.assess('scale', 'ok', {})
        self.assertIn('No valid local revision supplied.', without_head['evidence'])
        other = project_review.assess('mystery', 'ok', {})
        self.assertEqual(other['priority'], 'unverified')
        self.assertEqual(other['finding'], 'No assessment available.')


class CollaborationRoomBranchTests(unittest.TestCase):
    def test_load_receipt_rejects_invalid_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            receipt = folder / 'mailbox-receipt.json'
            os.mkfifo(receipt)
            with self.assertRaisesRegex(ValueError, 'not a regular file'):
                room.load_receipt(folder)
            receipt.unlink()
            receipt.write_bytes(b'x' * (room.LIMIT + 1))
            with self.assertRaisesRegex(ValueError, 'receipt too large'):
                room.load_receipt(folder)
            receipt.write_text('[]')
            with self.assertRaisesRegex(ValueError, 'invalid receipt'):
                room.load_receipt(folder)
            receipt.write_text(json.dumps({'format': 'seth-receipt-v1', 'replies': 'bad'}))
            with self.assertRaisesRegex(ValueError, 'invalid replies'):
                room.load_receipt(folder)
            receipt.write_text(json.dumps({'format': 'seth-receipt-v1', 'replies': [1]}))
            with self.assertRaisesRegex(ValueError, 'invalid reply'):
                room.load_receipt(folder)

    def test_load_receipt_accepts_report_summary_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            payload = {'format': 'seth-receipt-v1', 'replies': [{
                'action': 'report_summary', 'report': 'anubis', 'status': 'ok',
                'summary': {'lines': 10, 'matched_lines': 2, 'recognized_lines': 3,
                            'low_address_faults': 1, 'reported_exit_code': 0}}]}
            raw = json.dumps(payload).encode()
            (folder / 'mailbox-receipt.json').write_bytes(raw)
            digest, messages = room.load_receipt(folder)
            self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
            self.assertEqual(messages[0], [
                'Seth mailbox',
                'anubis: ok; lines: 10; matched lines: 2; recognized lines: 3; '
                'low address faults: 1; reported exit code: 0'])

    def test_activity_rows_returns_empty_for_corrupt_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            state = home / '.local/state/seth-activity'
            state.mkdir(parents=True)
            (state / 'history.sqlite').write_text('not a sqlite database')
            with patch.dict(os.environ, {'HOME': str(home)}):
                self.assertEqual(room.activity_rows(), [])

    def test_script_entry_rejects_invalid_port(self):
        old = sys.argv
        sys.argv = ['collaboration_room.py', '--port', '80']
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(str(Path(room.__file__).resolve()), run_name='__main__')
            self.assertEqual(raised.exception.code, 2)
        finally:
            sys.argv = old


class Context86BranchTests(unittest.TestCase):
    def test_validation_and_operation_guards(self):
        with self.assertRaisesRegex(ValueError, 'record or query count outside bounds'):
            context86.validate([], ['a'])
        with self.assertRaisesRegex(ValueError, 'invalid record'):
            context86.validate([('a', 'not-int')], ['a'])
        with self.assertRaisesRegex(ValueError, 'invalid query'):
            context86.validate([('a', 1)], ['A'])
        with self.assertRaisesRegex(ValueError, 'invalid arithmetic operands'):
            context86.operation(None, 'x', 0, 1)
        with self.assertRaisesRegex(ValueError, 'unsupported step'):
            context86.solve(None, None, [('a', 1)], 'a', [(3, 1)])

    def test_parse_context_rejects_unknown_statement_and_query(self):
        with self.assertRaisesRegex(ValueError, 'unsupported context statement'):
            context86.parse_context('User: Forget a.\nSeth: Noted.\n'
                                    'User: What is a?\nSeth:')
        with self.assertRaisesRegex(ValueError, 'unsupported query'):
            context86.parse_context('User: Remember a = 1.\nSeth: Noted.\n'
                                    'User: Tell me a.\nSeth:')

    def test_evaluate_and_old_context_record_abstentions(self):
        x, y = facts()
        transitions = {tuple(a): divmod(b, 10) for a, b in zip(x.tolist(), y.tolist())}
        bad = context86.Pointer()
        with torch.no_grad():
            bad.match.fill_(-100)
            bad.mismatch.fill_(100)
            bad.recency.fill_(0)
            bad.absent.fill_(-100)
        result = context86.evaluate(bad, transitions, seed=1, n=4)
        self.assertGreater(result['normal']['abstained'], 0)
        self.assertGreater(result['transfer']['abstained'], 0)
        old = context86.old_context(bad, transitions)
        self.assertGreater(sum(g['abstained'] for suite in old.values() for g in suite.values()), 0)


class NativeRepair92BranchTests(unittest.TestCase):
    def test_parse_case_and_feature_guards(self):
        with self.assertRaisesRegex(ValueError, 'plain function signature required'):
            native_repair92.parse('def f(a, b=1):\n    return a + b\n')
        with self.assertRaisesRegex(ValueError, 'bounded integer cases required'):
            native_repair92.check_cases([((1, 'x'), 3), ((0, 0), 0), ((1, 1), 2), ((2, 3), 5)])
        features = native_repair92.features('def f(a, b):\n    return a % b\n', [((1, 0), 1)])
        self.assertEqual(features[3], 1.0)
        with self.assertRaisesRegex(ValueError, 'insufficient identifiable examples'):
            native_repair92.examples('train', 1, 0, False)


class LocalAuditScriptTests(unittest.TestCase):
    def test_audit_scripts_write_real_reports_in_temp_cwd(self):
        repo = Path(__file__).resolve().parent
        for script, output, expected in [
            ('construction_audit29.py', 'construction-audit-v29.json',
             {'tasks': 6, 'validated': 5, 'domain_matched': 5}),
            ('pair_audit30.py', 'pair-audit-v30.json',
             {'tasks': 6, 'solved': 4}),
        ]:
            with self.subTest(script=script):
                with tempfile.TemporaryDirectory() as tmp:
                    old_cwd = os.getcwd()
                    sys.path.insert(0, str(repo))
                    os.chdir(tmp)
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            runpy.run_path(str(repo / script), run_name='__main__')
                    finally:
                        os.chdir(old_cwd)
                        sys.path.remove(str(repo))
                    report = json.loads((Path(tmp) / output).read_text())
                    self.assertEqual(report['summary'], expected)


class SelfReviewBranchTests(unittest.TestCase):
    def test_read_module_rejects_nul_and_oversized_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'binary.py').write_bytes(b'x = 1\x00\n')
            body, error = self_review.read_module(root, 'binary.py')
            self.assertIsNone(body)
            self.assertEqual(error, 'unsupported or oversized source')

    def test_unknown_audit_and_expanded_scope_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'app'
            root.mkdir()
            (root / 'native.py').write_text('def calc(x):\n    return x + 1\n')
            db = base / 'memory.sqlite'
            audit = self_review.audit(db, root)
            with topics.dbopen(db) as conn:
                with self.assertRaisesRegex(ValueError, 'Unknown self-audit'):
                    self_review.get_row(conn, audit['id'] + 1000)
            with self.assertRaisesRegex(ValueError, 'distinct audit engine identifier'):
                self_review.audit(db, root, modules=('native.py',))

    def test_main_compare_review_and_reviews_branches(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'app'
            root.mkdir()
            long_source = ('def calc(x):\n' +
                           ''.join(f'    if x == {i}:\n        return {i}\n' for i in range(9)) +
                           '    return -1\n')
            (root / 'native.py').write_text(long_source)
            db = base / 'memory.sqlite'
            audit = self_review.audit(db, root)
            candidate = audit['snapshot']['review_candidates'][0]
            outputs = []
            for argv in [
                ['self_review.py', '--db', str(db), 'self-compare', str(audit['id']), str(audit['id'])],
                ['self_review.py', '--db', str(db), 'self-review', str(audit['id']),
                 candidate['path'], str(candidate['line']), 'investigate', '--note', 'Check behavior'],
                ['self_review.py', '--db', str(db), 'self-reviews', str(audit['id'])],
            ]:
                old = sys.argv
                sys.argv = argv
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        self_review.main()
                finally:
                    sys.argv = old
                outputs.append(json.loads(buf.getvalue()))
            self.assertIn('changed', outputs[0])
            self.assertEqual(outputs[1]['decision'], 'investigate')
            self.assertEqual(len(outputs[2]), 1)


if __name__ == '__main__':
    unittest.main()
