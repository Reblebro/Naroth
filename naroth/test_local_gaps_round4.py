import contextlib
import io
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import adaptive
import atlas
import behavior
import calculation_practice
import development
import lesson_memory
import native
import native_chat_adapter
import native_conversation68 as conv
import project_triage70 as triage
import report_bridge
import runtime_profile
import self_dossier
import topics
import wiki
import workflow

ROOT = Path(__file__).resolve().parent
SEED = ROOT / 'seed' / 'best.pt'
SPECIALIST = ROOT / 'seed' / 'composition-best.pt'
SOURCE = 'def f(a,b):\n    return a-b\n'
REF = 'def f(a,b):\n    return a+b if a>=0 else a*b\n'
SEED_SPEC = {'function': 'f', 'cases': [{'args': [a, b], 'expected': a + b} for a in range(1, 4) for b in range(1, 4)]}
LEARN_AXES = [list(range(-5, 6))] * 2
FINAL_AXES = [[-9, -8, 8, 9], list(range(-8, 9))]


def build_wiki_fixture(base):
    db = base / 'evidence.sqlite'
    root = base / 'project'
    root.mkdir()
    src = root / 'add.py'
    src.write_text('def add(x,y): return x-y\n')
    wid = workflow.create(db, 'Math', root, 'Investigate add')
    workflow.step(db, wid)
    item = development.list_items(db, wid)[0]
    candidate = development.check_candidate(db, item['id'], 'def add(x,y): return x+y\n')
    behavior.run(db, candidate['id'], {'function': 'add', 'cases': [{'args': [1, 1], 'expected': 2}, {'args': [1, 0], 'expected': 1}]})
    return db, atlas.topic_report(db, 'Math')


class WikiRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db, self.report = build_wiki_fixture(Path(self.tmp.name))

    def test_remaining_routes_render_real_indexed_data(self):
        rep = self.report
        sha = rep['sources'][0]['sha256']
        checkpoints = rep['checkpoints']
        newest, oldest = checkpoints[0]['id'], checkpoints[-1]['id']
        where = wiki.render(self.db, 'atlas-where', {'sha256': [sha]}, '/tok')
        self.assertIn('Where used', where)
        self.assertIn('Source topic links', where)
        delta = wiki.render(self.db, 'atlas-delta', {'first': [str(newest)], 'second': [str(oldest)]}, '/tok')
        self.assertIn('Checkpoint comparison', delta)
        self.assertIn('added', delta)
        search = wiki.render(self.db, 'search', {'name': ['Math'], 'q': ['add']}, '/tok')
        self.assertIn('Search: add', search)
        self.assertIn('Math', search)
        revision = wiki.render(self.db, 'revision', {'id': [str(rep['sources'][0]['revision'])]}, '/tok')
        self.assertIn('def add(x,y): return x-y', revision)
        self.assertIn(sha, revision)
        newer = wiki.render(self.db, 'checkpoint', {'id': [str(newest)]}, '/tok')
        self.assertIn('Previous checkpoint', newer)
        self.assertIn('Evidence at checkpoint time', newer)
        older = wiki.render(self.db, 'checkpoint', {'id': [str(oldest)]}, '/tok')
        self.assertIn('Summary', older)
        self.assertNotIn('Previous checkpoint', older)
        with self.assertRaises(KeyError):
            wiki.render(self.db, 'missing-route', {}, '/tok')

    def test_http_server_maps_errors_to_404_and_500(self):
        httpd, url = wiki.server(self.db, 0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close(), thread.join(5)))
        with urllib.request.urlopen(url, timeout=5) as response:
            self.assertEqual(response.status, 200)
        missing = url.rsplit('/', 1)[0] + '/missing-route'
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(missing, timeout=5)
        self.assertEqual(err.exception.code, 404)
        with patch.object(wiki, 'render', side_effect=RuntimeError('boom')):
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(url, timeout=5)
        self.assertEqual(err.exception.code, 500)

    def test_serve_blocks_and_serves_until_real_sigint(self):
        old_handler = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        state = {'url': None, 'status': None, 'error': None, 'sent': False, 'active': True}
        started = threading.Event()

        class StartupOutput(io.StringIO):
            def write(self, text):
                result = super().write(text)
                if state['url'] is None and 'Local read-only wiki: ' in text:
                    state['url'] = text.split('Local read-only wiki: ', 1)[1].strip()
                    started.set()
                return result

        def request_then_interrupt():
            if not started.wait(5):
                state['error'] = 'server did not start'
                return
            try:
                with urllib.request.urlopen(state['url'], timeout=5) as response:
                    state['status'] = response.status
                    state['body'] = response.read().decode('utf-8')
            except Exception as exc:
                state['error'] = repr(exc)
            if state['active']:
                state['sent'] = True
                os.kill(os.getpid(), signal.SIGINT)

        helper = threading.Thread(target=request_then_interrupt, daemon=True)
        out = StartupOutput()
        helper.start()
        try:
            with redirect_stdout(out):
                wiki.serve(self.db, 0)
        finally:
            state['active'] = False
            helper.join(5)
            signal.signal(signal.SIGINT, old_handler)
        self.assertIsNotNone(state['url'])
        self.assertEqual(state['status'], 200)
        self.assertIsNone(state['error'])
        self.assertTrue(state['sent'])
        self.assertFalse(helper.is_alive())
        self.assertIn('Math', state['body'])
        self.assertIn('Local read-only wiki: ' + state['url'], out.getvalue())


class ReportBridgeBranchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.log = self.root / 'example.log'
        self.log.write_text('[pengu-jni] uncaught Dalvik exception in Lfoo;.a()V obj=681\n')
        self.dest = self.root / 'sync'
        self.dest.mkdir()

    def test_revision_directory_and_git_errors(self):
        file_path = self.root / 'notdir.txt'
        file_path.write_text('x')
        with self.assertRaisesRegex(ValueError, 'directory'):
            report_bridge.revision(file_path)
        empty_bin = self.root / 'empty-bin'
        empty_bin.mkdir()
        with patch.dict(os.environ, {'PATH': str(empty_bin)}):
            with self.assertRaisesRegex(ValueError, 'Git HEAD'):
                report_bridge.revision(self.dest)

    def test_snapshot_encode_and_publish_guards(self):
        with self.assertRaisesRegex(ValueError, 'include-evidence requires --log'):
            report_bridge.snapshot('anubis', repo=self.root, include_evidence=True)
        with self.assertRaisesRegex(ValueError, '8 MiB'):
            report_bridge.encode({'x': 'x' * report_bridge.MAX_REPORT})
        dest_file = self.root / 'dest-file'
        dest_file.write_text('x')
        with self.assertRaisesRegex(ValueError, 'existing directory'):
            report_bridge.publish(dest_file, 'anubis', b'{}')
        fifo = self.dest / 'anubis.json'
        os.mkfifo(fifo)
        with self.assertRaisesRegex(ValueError, 'regular file'):
            report_bridge.publish(self.dest, 'anubis', b'{}')

    def test_main_preview_unchanged_failure_and_script_entry(self):
        out = types.SimpleNamespace(buffer=io.BytesIO())
        with patch.object(sys, 'stdout', out):
            code = report_bridge.main(['--project', 'anubis', '--log', str(self.log)])
        self.assertEqual(code, 0)
        preview = json.loads(out.buffer.getvalue())
        self.assertEqual(preview['diagnostics']['matched_lines'], 1)
        updated = io.StringIO()
        with redirect_stdout(updated):
            self.assertEqual(report_bridge.main(['--project', 'anubis', '--log', str(self.log), '--destination', str(self.dest)]), 0)
        self.assertIn('Updated local report', updated.getvalue())
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(report_bridge.main(['--project', 'anubis', '--log', str(self.root / 'missing.log')]), 2)
        self.assertIn('Report not published', err.getvalue())
        out = types.SimpleNamespace(buffer=io.BytesIO())
        with patch.object(sys, 'stdout', out), patch.object(sys, 'argv', ['report_bridge.py', '--project', 'anubis', '--log', str(self.log)]):
            with self.assertRaises(SystemExit) as exited:
                runpy.run_path(str(ROOT / 'report_bridge.py'), run_name='__main__')
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(json.loads(out.buffer.getvalue())['project'], 'anubis')

    def test_main_reports_unchanged_message(self):
        report_bridge.publish(self.dest, 'anubis', report_bridge.encode(report_bridge.snapshot('anubis', self.log)))
        out = io.StringIO()
        with redirect_stdout(out):
            code = report_bridge.main(['--project', 'anubis', '--log', str(self.log), '--destination', str(self.dest)])
        self.assertEqual(code, 0)
        self.assertIn('Unchanged local report', out.getvalue())


class ProjectTriageBranchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def file(self, name, text, encoding='utf-8'):
        path = self.root / name
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding=encoding)
        return path

    def test_parser_parameters_edit_safe_value_and_report_guards(self):
        with self.assertRaisesRegex(ValueError, 'node budget'):
            triage.parse('x=1\n' * 4500, 'many.py')
        fn = __import__('ast').parse('def f(a=1): pass').body[0]
        self.assertIsNone(triage.parameters(fn))
        source = 'def f(a):\n    return x\n'
        node = __import__('ast').parse(source).body[0].body[0].value
        with self.assertRaisesRegex(ValueError, 'offset mismatch'):
            triage.name_edit(b'def f(a):\n    return y\n', node, 'x')
        self.assertFalse(triage.safe_value({'x': 1}))
        with self.assertRaisesRegex(ValueError, 'select 1'):
            triage.report([])

    def test_spec_shape_and_duplicate_case_guards(self):
        valid = {'args': [1], 'expected': 1}
        for bad in ({}, {'search': [valid]}, {'search': [valid, valid]}):
            with self.assertRaises(ValueError):
                triage.validate_spec(bad)
        with self.assertRaises(ValueError):
            triage.validate_spec({'search': [valid], 'validation': [valid]})
        cases = [{'args': [i], 'expected': i} for i in range(2, 33)]
        with self.assertRaises(ValueError):
            triage.validate_spec({'search': cases, 'validation': [{'args': [99], 'expected': 99}]})
        invalid_case = {'search': [valid, {'args': [2]}], 'validation': [{'args': [3], 'expected': 3}, {'args': [4], 'expected': 4}]}
        with self.assertRaises(ValueError):
            triage.validate_spec(invalid_case)

    def test_latin1_cookie_file_skips_utf8_scan(self):
        source = '# -*- coding: {encoding} -*-\n# café\ndef total(values):\n    return sum(valus)\n'
        latin = self.file('latin.py', source.format(encoding='latin-1').encode('latin-1'))
        utf8 = self.file('utf.py', source.format(encoding='utf-8').encode('utf-8'))
        latin_result = triage.report([latin])
        self.assertEqual(latin_result['files'][0]['status'], 'parsed')
        self.assertEqual(latin_result['findings'], [])
        latin_tree = triage.parse(latin.read_bytes(), 'latin.py')
        self.assertEqual(sum(isinstance(n, __import__('ast').FunctionDef) for n in __import__('ast').walk(latin_tree)), 1)
        utf8_result = triage.report([utf8])
        self.assertEqual(utf8_result['files'][0]['status'], 'parsed')
        self.assertEqual(utf8_result['findings'][0]['kind'], 'unresolved_name_hint')
        self.assertEqual(utf8_result['findings'][0]['name'], 'valus')
        self.assertEqual(utf8_result['findings'][0]['possible_parameter'], 'values')

    def test_cli_rejects_oversized_spec_and_accepts_valid_spec(self):
        path = self.file('maths.py', 'def total(values):\n    return sum(valus)\n')
        spec_data = {'maths.py:total': {'search': [{'args': [[1, 2]], 'expected': 3}, {'args': [[]], 'expected': 0}],
                                          'validation': [{'args': [[5, -2]], 'expected': 3}, {'args': [[0, -3]], 'expected': -3}]}}
        valid_spec = self.file('spec.json', json.dumps(spec_data))
        out = io.StringIO()
        with patch.object(sys, 'argv', ['project_triage70.py', str(path), '--spec', str(valid_spec)]), redirect_stdout(out):
            triage.main()
        report = json.loads(out.getvalue())
        self.assertEqual(report['proposals'][0]['status'], 'validated_proposal')
        spec = self.root / 'big.json'
        spec.write_bytes(b'x' * 65537)
        err = io.StringIO()
        with patch.object(sys, 'argv', ['project_triage70.py', str(path), '--spec', str(spec)]), redirect_stderr(err):
            with self.assertRaises(SystemExit) as exited:
                triage.main()
        self.assertEqual(exited.exception.code, 2)
        self.assertIn('spec too large', err.getvalue())


class LessonMemoryBranchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_identity_and_suite_guards(self):
        with self.assertRaisesRegex(ValueError, 'round budget'):
            lesson_memory.exercise_identity(SOURCE, REF, SEED_SPEC, LEARN_AXES, 0)
        with self.assertRaisesRegex(ValueError, 'arity'):
            lesson_memory.exercise_identity(SOURCE, 'def f(a):\n    return a\n', SEED_SPEC, LEARN_AXES, 4)
        identity = lesson_memory.exercise_identity(SOURCE, REF, SEED_SPEC, LEARN_AXES, 4)
        with self.assertRaisesRegex(ValueError, 'function mismatch'):
            lesson_memory.verified_suite(identity, {'function': 'g', 'cases': SEED_SPEC['cases']}, REF)

    def _tamper_archived_body(self, db_path, identity, body):
        title = 'Arithmetic lesson ' + lesson_memory.rr.sha(lesson_memory.canonical(identity))
        with topics.dbopen(db_path, True) as db:
            row = db.execute("SELECT k.id,k.digest FROM knowledge k JOIN topics t ON t.id=(SELECT topic FROM topic_knowledge WHERE knowledge=k.id LIMIT 1) WHERE k.title=?", (title,)).fetchone()
            digest = topics.put_blob(db, body)
            db.execute('UPDATE knowledge SET digest=? WHERE id=?', (digest, row[0]))
            return digest

    def test_find_rejects_extra_fields_and_empty_candidate(self):
        identity = lesson_memory.exercise_identity(SOURCE, REF, SEED_SPEC, LEARN_AXES, 4)
        db = self.root / 'extra.sqlite'
        kid, created = lesson_memory.remember(db, identity, SEED_SPEC, REF)
        self.assertTrue(created)
        record = {'identity': identity, 'suite': SEED_SPEC, 'extra': 1}
        self._tamper_archived_body(db, identity, lesson_memory.canonical(record))
        with self.assertRaisesRegex(ValueError, 'fields'):
            lesson_memory.find(db, identity, REF)
        db2 = self.root / 'empty-candidate.sqlite'
        lesson_memory.remember(db2, identity, SEED_SPEC, REF, 'def f(a,b):\n    return a+b\n')
        record = {'identity': identity, 'suite': SEED_SPEC, 'candidate': ''}
        self._tamper_archived_body(db2, identity, lesson_memory.canonical(record))
        with self.assertRaisesRegex(ValueError, 'candidate'):
            lesson_memory.find(db2, identity, REF)

    def test_remember_candidate_and_conflict_checks(self):
        db = self.root / 'remember.sqlite'
        identity = lesson_memory.exercise_identity(SOURCE, REF, SEED_SPEC, LEARN_AXES, 4)
        with self.assertRaisesRegex(ValueError, 'Candidate does not match'):
            lesson_memory.remember(db, identity, SEED_SPEC, REF, 'def f(a,b):\n    return 0\n')
        kid, created = lesson_memory.remember(db, identity, SEED_SPEC, REF)
        self.assertTrue(created)
        self.assertEqual(lesson_memory.remember(db, identity, SEED_SPEC, REF), (kid, False))
        with self.assertRaisesRegex(ValueError, 'Conflicting lesson archive'):
            lesson_memory.remember(db, identity, SEED_SPEC, REF, 'def f(a,b):\n    return a+b\n')

    def test_check_proposal_package_scope_and_overlap(self):
        db = self.root / 'proposal.sqlite'
        result = lesson_memory.run(db, SOURCE, REF, SEED_SPEC, LEARN_AXES, FINAL_AXES)
        proposal = result['proposal']
        self.assertIsNotNone(proposal)
        bad = dict(proposal)
        del bad['scope']
        with self.assertRaisesRegex(ValueError, 'package'):
            lesson_memory.check_proposal(bad, SOURCE, REF, FINAL_AXES)
        bad = dict(proposal)
        bad['review_required'] = False
        with self.assertRaisesRegex(ValueError, 'scope'):
            lesson_memory.check_proposal(bad, SOURCE, REF, FINAL_AXES)
        with self.assertRaisesRegex(ValueError, 'overlap'):
            lesson_memory.check_proposal(proposal, SOURCE, REF, [[1], [1]])

    def test_main_rejects_incomplete_domains_json(self):
        src = self.root / 'src.py'
        ref = self.root / 'ref.py'
        seed = self.root / 'seed.json'
        dom = self.root / 'domains.json'
        src.write_text(SOURCE)
        ref.write_text(REF)
        seed.write_text(json.dumps(SEED_SPEC))
        dom.write_text(json.dumps({'learning_axes': LEARN_AXES}))
        argv = ['lesson_memory.py', '--db', str(self.root / 'db.sqlite'), 'arithmetic-learn', str(src), str(ref), str(seed), str(dom)]
        with patch.object(sys, 'argv', argv):
            with self.assertRaisesRegex(ValueError, 'learning_axes and final_axes'):
                lesson_memory.main()


class DevelopmentCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.db = self.base / 'db.sqlite'
        self.root = self.base / 'project'
        self.root.mkdir()
        self.src = self.root / 'bad.py'
        self.src.write_text('def add(:\n    return 1\n')
        self.wid = workflow.create(self.db, 'Test', self.root, 'Investigate add')
        self.event = workflow.step(self.db, self.wid)
        self.item = next(i for i in development.list_items(self.db, self.wid) if i['kind'] == 'python_parse_error')
        self.iid = self.item['id']

    def cli(self, *args):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['development.py', '--db', str(self.db), *args]), redirect_stdout(out):
            development.main()
        return json.loads(out.getvalue())

    def test_cli_list_show_review_and_candidate(self):
        listing = self.cli('work-list', str(self.wid))
        self.assertIn(self.iid, [i['id'] for i in listing])
        self.assertEqual(len(listing), len({i['id'] for i in listing}))
        shown = self.cli('work-show', str(self.iid))
        self.assertEqual(shown['id'], self.iid)
        cand = development.check_candidate(self.db, self.iid, 'def add(x):\n    return x+1\n')
        reviewed = self.cli('work-review', str(self.iid), 'reviewed', 'checked')
        self.assertEqual(reviewed['decision'], 'reviewed')
        detail = self.cli('work-candidate', str(cand['id']), '--diff', '--body')
        self.assertEqual(detail['candidate_body'], 'def add(x):\n    return x+1\n')
        self.assertIn('+def add(x):', detail['diff'])

    def test_cli_work_check_valid_missing_and_oversized(self):
        good = self.base / 'good.py'
        good.write_text('def add(x):\n    return x+1\n')
        result = self.cli('work-check', str(self.iid), str(good))
        self.assertEqual(result['verdict'], 'static_pass')
        err = io.StringIO()
        missing = self.base / 'missing.py'
        with patch.object(sys, 'argv', ['development.py', '--db', str(self.db), 'work-check', str(self.iid), str(missing)]), redirect_stderr(err):
            with self.assertRaises(SystemExit) as exited:
                development.main()
        self.assertEqual(exited.exception.code, 2)
        self.assertIn('Candidate must be a regular file', err.getvalue())
        big = self.base / 'big.py'
        big.write_bytes(b'x' * (development.MAX_BYTES + 1))
        err = io.StringIO()
        with patch.object(sys, 'argv', ['development.py', '--db', str(self.db), 'work-check', str(self.iid), str(big)]), redirect_stderr(err):
            with self.assertRaises(SystemExit) as exited:
                development.main()
        self.assertEqual(exited.exception.code, 2)
        self.assertIn('Candidate exceeds size limit', err.getvalue())

    def test_cli_work_resolve_and_suggest_with_real_model(self):
        self.src.write_text('def add(x, y):\n    return \n')
        ref = self.root / 'reference.py'
        ref.write_text('def add(a, b):\n    return a + b\n')
        workflow.step(self.db, self.wid)
        item = next(i for i in development.list_items(self.db, self.wid) if i['path'] == 'bad.py' and i['evidence_status'] == 'current_index')
        resolved = self.cli('work-resolve', str(item['id']), '--reference-path', 'reference.py')
        self.assertEqual(resolved['status'], 'candidate_archived')
        self.assertEqual(resolved['resolution']['status'], 'reference_adapted')
        self.assertEqual(resolved['resolution']['completion'], 'x + y')
        self.assertEqual(resolved['candidate']['verdict'], 'static_pass')
        self.assertEqual(resolved['candidate']['origin']['kind'], 'symbolic_reference')
        self.assertEqual(resolved['candidate']['origin']['completion'], 'x + y')
        suggested = self.cli('work-suggest', str(item['id']), '--model', str(SEED), '--reference-path', 'reference.py', '--tokens', '48')
        self.assertEqual(suggested['status'], 'candidate_archived')
        self.assertEqual(suggested['inference']['status'], 'experimental_suggestion')
        self.assertEqual(suggested['candidate']['origin']['kind'], 'native_suggestion')
        self.assertEqual(suggested['candidate']['origin']['completion'], suggested['inference']['completion'])
        self.assertEqual(suggested['inference']['completion'], 'a y')
        self.assertEqual(suggested['candidate']['verdict'], 'static_failed')


class NativeConversationBranchTests(unittest.TestCase):
    def test_chat_and_code_row_filtering_boundaries(self):
        all_chat = conv.chat_rows(10000)
        self.assertEqual(len(all_chat), 1520)
        self.assertEqual(len(conv.chat_rows(4)), 0)
        self.assertEqual(len(conv.chat_rows(16)), 0)
        self.assertEqual(len(conv.chat_rows(96)), 1005)
        lengths = [len(ids) - 1 for ids, _ in all_chat]
        minimum = min(lengths)
        expected_at_min = sum(length <= minimum for length in lengths)
        self.assertGreater(expected_at_min, 0)
        self.assertEqual(len(conv.chat_rows(minimum)), expected_at_min)
        self.assertEqual(len(conv.chat_rows(minimum - 1)), 0)
        self.assertLess(sum(length <= 96 for length in lengths), len(all_chat))
        for ids, start in all_chat[:20]:
            self.assertEqual(ids[0], native.BOS)
            self.assertEqual(ids[-1], native.EOS)
            self.assertEqual(start, len(native.encode(native.decode(ids[1:start + 1]))))
            self.assertTrue(native.decode(ids[1:start + 1]))
            self.assertTrue(native.decode(ids[start + 1:-1]).startswith(' '))
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            text = 'def demo(x):\n    return x+1\n'
            (temp / 'corpus.jsonl').write_text('\n' + json.dumps({'text': text}) + '\n')
            (temp / 'copy-corpus.jsonl').write_text('\n' + json.dumps({'text': text + '\n'}) + '\n')
            os.chdir(temp)
            try:
                all_code = conv.code_rows(10000)
                self.assertEqual(len(all_code), 2322)
                lengths = [len(ids) - 1 for ids, _ in all_code]
                self.assertEqual(len(conv.code_rows(4)), 0)
                self.assertEqual(len(conv.code_rows(96)), 2322)
                self.assertGreater(len(conv.code_rows(96)), 0)
                minimum = min(lengths)
                expected_at_min = sum(length <= minimum for length in lengths)
                self.assertGreater(expected_at_min, 0)
                self.assertEqual(len(conv.code_rows(minimum)), expected_at_min)
                self.assertEqual(len(conv.code_rows(minimum - 1)), 0)
                decoded = [native.decode(ids[1:-1]) for ids, _ in all_code]
                self.assertEqual(decoded.count(text), 1)
                self.assertEqual(decoded.count(text + '\n'), 1)
                self.assertEqual(sum(item.startswith('def add(') for item in decoded), 400)
                for ids, start in all_code[:20]:
                    self.assertEqual(ids[0], native.BOS)
                    self.assertEqual(ids[-1], native.EOS)
                    self.assertEqual(start, 0)
            finally:
                os.chdir(old)

    def test_main_rejects_existing_output_and_tiny_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            existing = temp / 'exists.pt'
            existing.write_bytes(b'x')
            with patch.object(sys, 'argv', ['native_conversation68.py', '--out', str(existing)]):
                with self.assertRaisesRegex(ValueError, 'invalid candidate run'):
                    conv.main()
            tiny = temp / 'tiny.pt'
            model = native.Seth(context=4, dim=8, heads=2, layers=1)
            native.save({'config': model.config, 'model': model.state_dict(), 'step': 0,
                         'validation_loss': None, 'rng': None, 'torch_rng': None}, tiny)
            (temp / 'corpus.jsonl').write_text(json.dumps({'text': 'def demo(x):\n    return x+1\n'}) + '\n')
            (temp / 'copy-corpus.jsonl').write_text(json.dumps({'text': 'def demo(x):\n    return x+1\n'}) + '\n')
            old = os.getcwd()
            os.chdir(temp)
            try:
                with patch.object(sys, 'argv', ['native_conversation68.py', '--base', str(tiny), '--out', str(temp / 'out.pt')]):
                    with self.assertRaisesRegex(ValueError, 'insufficient training data'):
                        conv.main()
            finally:
                os.chdir(old)

    def test_script_help_entrypoint(self):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['native_conversation68.py', '--help']), redirect_stdout(out):
            with self.assertRaises(SystemExit) as exited:
                runpy.run_path(str(ROOT / 'native_conversation68.py'), run_name='__main__')
        self.assertEqual(exited.exception.code, 0)
        self.assertIn('--base', out.getvalue())


class NativeCliBranchTests(unittest.TestCase):
    def make_corpus(self, temp):
        corpus = temp / 'corpus.jsonl'
        corpus.write_text('\n'.join(json.dumps({'text': f'def f{i}(x):\n    return x + {i}\n'}) for i in range(12)) + '\n')
        return corpus

    def test_generate_temperature_branch(self):
        import torch
        model = native.Seth(context=8, dim=8, heads=2, layers=1)
        prompt = 'def f(x):\n    return '
        torch.manual_seed(7)
        sampled = model.generate(prompt, n=4, temp=1.0)
        torch.manual_seed(7)
        repeated = model.generate(prompt, n=4, temp=1.0)
        greedy = model.generate(prompt, n=4, temp=0.0)
        torch.manual_seed(7)
        empty = model.generate(prompt, n=0, temp=1.0)
        self.assertEqual(len(sampled), 4)
        self.assertGreater(len(sampled), 0)
        self.assertEqual(sampled, repeated)
        self.assertNotEqual(sampled, greedy)
        self.assertEqual(empty, '')

    def test_train_resume_and_batch_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            corpus = self.make_corpus(temp)
            output = temp / 'm.pt'
            base = ['native.py', 'train', '--corpus', str(corpus), '--output', str(output),
                    '--steps', '1', '--every', '1', '--batch', '2', '--context', '8',
                    '--dim', '8', '--heads', '2', '--layers', '1', '--threads', '1']
            with patch.object(sys, 'argv', base), redirect_stdout(io.StringIO()):
                native.main()
            with patch.object(sys, 'argv', base + ['--resume']), redirect_stdout(io.StringIO()):
                native.main()
            saved = __import__('torch').load(output, map_location='cpu', weights_only=True)
            self.assertEqual(saved['step'], 2)
            bad = [x if x != '2' else '3' for x in base][:1] + ['train'] + base[2:]
            bad = ['native.py', 'train', '--corpus', str(corpus), '--output', str(output), '--resume',
                   '--steps', '1', '--every', '1', '--batch', '3', '--context', '8',
                   '--dim', '8', '--heads', '2', '--layers', '1', '--threads', '1']
            with patch.object(sys, 'argv', bad):
                with self.assertRaisesRegex(ValueError, 'unchanged corpus and batch'):
                    native.main()

    def test_train_stops_on_real_sigint_during_first_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            corpus = self.make_corpus(temp)
            output = temp / 'm.pt'
            args = types.SimpleNamespace(corpus=corpus, output=output, resume=False, steps=10, every=1,
                                         batch=2, context=8, dim=8, heads=2, layers=1, threads=1)
            old_handler = signal.getsignal(signal.SIGINT)
            signal.signal(signal.SIGINT, signal.default_int_handler)

            class StepOutput(io.StringIO):
                triggered = False

                def write(self, text):
                    result = super().write(text)
                    if not self.triggered and text.startswith('Step '):
                        self.triggered = True
                        os.kill(os.getpid(), signal.SIGINT)
                    return result

            out = StepOutput()
            try:
                with redirect_stdout(out):
                    native.train(args)
            finally:
                signal.signal(signal.SIGINT, old_handler)
            self.assertTrue(out.triggered)
            self.assertIn('Step 1:', out.getvalue())
            self.assertIn('Stopped. Last periodic checkpoint remains available.', out.getvalue())
            saved = __import__('torch').load(output, map_location='cpu', weights_only=True)
            self.assertEqual(saved['step'], 1)
            self.assertLess(saved['step'], args.steps)

    def test_complete_remember_recall_cli(self):
        prompt = 'def add(x, y):\n    return '
        expected_model, _ = runtime_profile.load_for_inference(SEED)
        expected = expected_model.generate(prompt, 8, 0.0)
        self.assertEqual(expected.strip(), 'x + y')
        out = io.StringIO()
        with patch.object(sys, 'argv', ['native.py', 'complete', prompt, '--tokens', '8',
                                         '--temperature', '0', '--model', str(SEED)]), redirect_stdout(out):
            native.main()
        self.assertEqual(out.getvalue(), expected + '\n')
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(native, 'HOME', Path(tmp)):
                out = io.StringIO()
                with patch.object(sys, 'argv', ['native.py', 'remember', 'topic-one', 'remembered body', '--evidence', 'real']), redirect_stdout(out):
                    native.main()
                note_id = int(out.getvalue().strip())
                out = io.StringIO()
                with patch.object(sys, 'argv', ['native.py', 'recall', 'remembered']), redirect_stdout(out):
                    native.main()
                rows = json.loads(out.getvalue())
                self.assertEqual(rows[0][0], note_id)
                self.assertEqual(rows[0][1], 'topic-one')


class CalculationPracticeTextTests(unittest.TestCase):
    def test_main_prints_text_report_without_json_flag(self):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['calculation_practice.py', 'calculation-practice']), redirect_stdout(out):
            code = calculation_practice.main()
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn('SETH | Detached calculation practice', text)
        self.assertIn('Independent checks:', text)
        self.assertIn('exercises passed; live files unchanged.', text)


class AdaptiveCliBranchTests(unittest.TestCase):
    def test_route_invalid_syntax_returns_general(self):
        prompt = 'def f(:\n    return x\n    return'
        self.assertEqual(adaptive.route(prompt), 'general')

    def test_main_resolve_commands(self):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['adaptive.py', 'resolve', 'hello']), redirect_stdout(out):
            adaptive.main()
        result = json.loads(out.getvalue())
        self.assertEqual(result['status'], 'no_reference')
        with tempfile.TemporaryDirectory() as tmp:
            db, _ = build_wiki_fixture(Path(tmp))
            out = io.StringIO()
            with patch.object(sys, 'argv', ['adaptive.py', 'resolve-topic', 'Math', 'def add(x, y):\n    return ', '--db', str(db)]), redirect_stdout(out):
                adaptive.main()
            result = json.loads(out.getvalue())
            self.assertEqual(result['status'], 'reference_adapted')
            self.assertEqual(result['completion'], 'x - y')
            self.assertTrue(result['syntax_valid'])
            self.assertTrue(result['structural_match'])
            self.assertEqual(result['topic'], 'Math')
            self.assertEqual(result['reference'], 'def add(x, y): return x - y')
            self.assertEqual(result['evidence']['reference'], 'def add(x, y): return x - y')

    def test_main_benchmark_writes_output(self):
        item = __import__('benchmark').CASES[0]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'bench.json'
            out = io.StringIO()
            argv = ['adaptive.py', '--general', str(SEED), '--specialist', str(SPECIALIST), 'benchmark', '--output', str(target)]
            with patch.object(__import__('intelligence'), 'groups', return_value={'plain': [item]}), \
                    patch.object(sys, 'argv', argv), redirect_stdout(out):
                adaptive.main()
            self.assertTrue(target.is_file())
            printed = json.loads(out.getvalue())
            stored = json.loads(target.read_text())
            self.assertEqual(stored['plain']['total'], 1)
            self.assertEqual(len(stored['plain']['cases']), 1)
            case = stored['plain']['cases'][0]
            self.assertEqual(case['prompt'], item[0])
            self.assertEqual(case['expected'], item[1])
            self.assertEqual(case['baseline'], 'orange + peach')
            self.assertEqual(case['adaptive'], 'orange + peach')
            self.assertEqual(case['route'], 'general')
            self.assertIs(case['baseline_match'], True)
            self.assertIs(case['adaptive_match'], True)
            self.assertEqual(stored['plain']['baseline'], 1)
            self.assertEqual(stored['plain']['adaptive'], 1)
            self.assertEqual(stored['plain']['specialist_routes'], 0)
            self.assertEqual(printed['plain'], {k: v for k, v in stored['plain'].items() if k != 'cases'})


class NativeChatAdapterBranchTests(unittest.TestCase):
    def test_status_handles_invalid_real_arithmetic_environment(self):
        env = {'SETH_NEURAL_DIGIT_MODEL': 'relative/path.pt', 'SETH_NEURAL_DIGIT_SHA256': 'bad'}
        with patch.dict(os.environ, env):
            self.assertFalse(native_chat_adapter.status()['arithmetic_configured'])

    def test_prompt_for_preserves_structured_prompts_and_unsupported_reply(self):
        structured = '# sum of a and b\ndef add(a, b):\n    return '
        self.assertEqual(native_chat_adapter.prompt_for(structured), structured)
        function = 'def add(a, b):\n    return a + b\n'
        self.assertEqual(native_chat_adapter.prompt_for(function), function)
        self.assertIsNone(native_chat_adapter.prompt_for('plain unrelated words'))
        reply = native_chat_adapter.reply('zxqv plmokn qrst 98765')
        self.assertEqual(reply['status'], 'unsupported')
        self.assertIn('does not recognize', reply['answer'])

    def test_cli_oversized_input_and_script_status_entry(self):
        fake_stdin = types.SimpleNamespace(buffer=io.BytesIO(b'x' * (native_chat_adapter.LIMIT * 2 + 1)))
        out = io.StringIO()
        with patch.object(sys, 'argv', ['native_chat_adapter.py']), patch.object(sys, 'stdin', fake_stdin), redirect_stdout(out):
            native_chat_adapter.main()
        data = json.loads(out.getvalue())
        self.assertEqual(data['status'], 'invalid')
        out = io.StringIO()
        with patch.object(sys, 'argv', ['native_chat_adapter.py', '--status']), redirect_stdout(out):
            runpy.run_path(str(ROOT / 'native_chat_adapter.py'), run_name='__main__')
        status = json.loads(out.getvalue())
        self.assertTrue(status['available'])
        self.assertEqual(status['model'], native_chat_adapter.MODEL)
