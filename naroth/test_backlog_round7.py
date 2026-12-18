import binascii
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import activity_monitor
import collaboration_mailbox
import self_develop96
import self_evolve97
import selfdev_import97
import selfdev_policy97
import selfdev_review97
import selfdev_supervisor97
import selfdev_transfer97
import seth_code91

ROOT = Path(__file__).resolve().parent
VALID_IMAGE = 'sha256:' + 'b' * 64

GH_SCRIPT = r'''
import base64, json, os, sys
log = os.environ.get("FAKE_GH_LOG")
if log:
    with open(log, "w") as f:
        json.dump(sys.argv[1:], f)
mode = os.environ.get("FAKE_GH_MODE", "ok")
if mode == "fail":
    raise SystemExit(3)
if mode == "huge":
    print("x" * (2 * 65536 + 1))
    raise SystemExit(0)
if mode == "bad":
    print(json.dumps({"encoding": "utf-8", "type": "file", "content": ""}))
    raise SystemExit(0)
if mode == "bad64":
    print(json.dumps({"encoding": "base64", "type": "file", "content": "!!!"}))
    raise SystemExit(0)
payload = os.environ.get("FAKE_GH_PAYLOAD", "").encode()
print(json.dumps({"encoding": "base64", "type": "file",
                  "content": base64.b64encode(payload).decode()}))
'''

DOCKER_SCRIPT = r'''
import json, os, sys, time
args = sys.argv[1:]
log = os.environ.get("FAKE_DOCKER_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps(args) + "\n")
if not args:
    raise SystemExit(0)
if args[0] == "image":
    if os.environ.get("FAKE_DOCKER_IMAGE_MODE") == "bad":
        print("not-an-image")
    else:
        print(os.environ.get("FAKE_DOCKER_IMAGE", "sha256:" + "c" * 64))
    raise SystemExit(0)
if args[0] == "rm":
    raise SystemExit(0)
if args[0] == "run":
    mode = os.environ.get("FAKE_DOCKER_RUN_MODE", "pass")
    if mode == "timeout":
        time.sleep(5)
        raise SystemExit(0)
    suite = args[-1]
    checks = None
    for i, a in enumerate(args):
        if a == "--mount" and i + 1 < len(args):
            spec = args[i + 1]
            if "target=/checks" in spec:
                checks = spec.split("source=", 1)[1].split(",", 1)[0]
    config = {}
    if checks:
        path = os.path.join(checks, "cases.json")
        if os.path.isfile(path):
            try:
                config = json.load(open(path))
            except Exception:
                config = {}
    rc = int(os.environ.get("FAKE_DOCKER_RUN_EXIT", "0"))
    if mode == "badreceipt":
        receipt = {"suite": "wrong", "tests": 99, "passed": rc == 0}
    else:
        receipt = {"suite": suite, "tests": 2, "passed": rc == 0}
        observed = os.environ.get("FAKE_OBSERVED")
        if "requests" in config and observed:
            mapping = json.loads(observed)
            receipt["observed"] = [mapping[json.dumps(req)] for req in config["requests"]]
        counts = os.environ.get("FAKE_DOCKER_COUNTS")
        if counts:
            receipt["counts"] = json.loads(counts)
    print("SETH_CHECKS " + json.dumps(receipt), flush=True)
    raise SystemExit(rc)
raise SystemExit(0)
'''


def write_tool(directory, name, body):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text('#!' + sys.executable + '\n' + body)
    path.chmod(0o755)
    return path


def tool_env(bin_dir, **extra):
    env = dict(os.environ)
    env['PATH'] = str(bin_dir) + os.pathsep + env.get('PATH', '')
    env.update({key: str(value) for key, value in extra.items()})
    return env


def git(repo, *args):
    seth_code91.git(repo, *args)


def make_repo(root, files):
    root.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (root / name).write_text(content)
    git(root, 'init')
    git(root, 'add', '.')
    git(root, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'fixture')
    return root


class OllamaClientTests(unittest.TestCase):
    def run_client(self, lines, timeout_value=300, monotonic=None):
        requested = {}
        handlers = {}

        class Response:
            def __init__(self):
                self.lines = iter(lines)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def readline(self, limit):
                try:
                    return next(self.lines)[:limit]
                except StopIteration:
                    return b''

        def build_opener(*args):
            handlers['args'] = args

            class Opener:
                def open(self, req, timeout=None):
                    requested['url'] = req.full_url
                    requested['data'] = json.loads(req.data)
                    requested['timeout'] = timeout
                    return Response()

            return Opener()

        client = seth_code91.Ollama('qwen3.5:9b-codex-32k', context=8192, timeout=timeout_value)
        context = patch.object(seth_code91.urllib.request, 'build_opener', side_effect=build_opener)
        if monotonic is not None:
            with patch.object(seth_code91.time, 'monotonic', side_effect=monotonic), context:
                result = client([{'role': 'user', 'content': 'hello'}])
        else:
            with context:
                result = client([{'role': 'user', 'content': 'hello'}])
        return result, requested, handlers

    def test_streaming_request_and_redirect_guard(self):
        lines = [
            json.dumps({'message': {'content': '{"tool":'}}).encode() + b'\n',
            json.dumps({'message': {'content': '"finish"}'}}).encode() + b'\n',
            json.dumps({'done': True}).encode() + b'\n',
        ]
        result, requested, handlers = self.run_client(lines)
        self.assertEqual(result, {'tool': 'finish'})
        self.assertEqual(requested['url'], 'http://127.0.0.1:11434/api/chat')
        self.assertEqual(requested['timeout'], 300)
        payload = requested['data']
        self.assertEqual(payload['model'], 'qwen3.5:9b-codex-32k')
        self.assertEqual(payload['messages'], [{'role': 'user', 'content': 'hello'}])
        self.assertTrue(payload['stream'])
        self.assertEqual(payload['format'], 'json')
        self.assertFalse(payload['think'])
        self.assertEqual(payload['options'], {'num_ctx': 8192, 'temperature': 0.1, 'num_predict': 1536})
        redirect = next(arg for arg in handlers['args'] if hasattr(arg, 'redirect_request'))
        self.assertIsNone(redirect.redirect_request(None, None, None, None, None, None))

    def test_streaming_error_guards(self):
        cases = [
            ([json.dumps({'error': 'busy'}).encode() + b'\n'], ValueError, 'Ollama: busy'),
            ([json.dumps({'message': {'content': 123}}).encode() + b'\n'], ValueError, 'invalid model response'),
            ([json.dumps({'message': {'content': 'x'}}).encode() + b'\n'], ValueError, 'incomplete model response'),
            ([b'x' * (seth_code91.MAX_RESPONSE + 2) + b'\n'], ValueError, 'model response too large'),
        ]
        for lines, error, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(error, message):
                self.run_client(lines)
        with self.assertRaisesRegex(TimeoutError, 'model generation exceeded time budget'):
            self.run_client([json.dumps({'message': {'content': 'x'}}).encode() + b'\n'],
                            monotonic=[0, 1000])


class MailboxFetchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'bin'
        self.log = self.root / 'gh.log'
        write_tool(self.bin, 'gh', GH_SCRIPT)

    def env(self, **extra):
        return tool_env(self.bin, FAKE_GH_LOG=self.log, **extra)

    def test_fetch_real_base64_envelope_and_guards(self):
        payload = b'{"format":"seth-inbox-v1","requests":[{"id":"p1","action":"ping"}]}'
        with patch.dict(os.environ, self.env(FAKE_GH_PAYLOAD=payload.decode()), clear=False):
            self.assertEqual(collaboration_mailbox.fetch(), payload)
        self.assertEqual(json.loads(self.log.read_text()),
                         ['api', '--hostname', 'github.com', '--method', 'GET', collaboration_mailbox.ENDPOINT])
        with patch.dict(os.environ, self.env(FAKE_GH_MODE='bad'), clear=False):
            with self.assertRaisesRegex(ValueError, 'invalid GitHub file response'):
                collaboration_mailbox.fetch()
        with patch.dict(os.environ, self.env(FAKE_GH_MODE='huge'), clear=False):
            with self.assertRaisesRegex(ValueError, 'GitHub response too large'):
                collaboration_mailbox.fetch()
        with patch.dict(os.environ, self.env(FAKE_GH_MODE='bad64'), clear=False):
            with self.assertRaises((ValueError, binascii.Error)):
                collaboration_mailbox.fetch()
        with patch.dict(os.environ, self.env(FAKE_GH_MODE='fail'), clear=False):
            with self.assertRaises(Exception):
                collaboration_mailbox.fetch()

    def test_main_fetch_publishes_receipt_and_heartbeat(self):
        dest = self.root / 'out'
        dest.mkdir()
        payload = json.dumps({'format': 'seth-inbox-v1',
                              'requests': [{'id': 'fetch-1', 'action': 'ping'}]})
        argv = ['collaboration_mailbox.py', '--destination', str(dest)]
        out = io.StringIO()
        with patch.dict(os.environ, self.env(FAKE_GH_PAYLOAD=payload), clear=False), \
                patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
            collaboration_mailbox.main()
        self.assertEqual(out.getvalue().strip(), 'Mailbox receipt updated')
        receipt = json.loads((dest / 'mailbox-receipt.json').read_text())
        self.assertEqual(receipt['format'], 'seth-receipt-v1')
        self.assertEqual(receipt['replies'][0]['id'], 'fetch-1')
        heartbeat = json.loads((dest / 'mailbox-heartbeat.json').read_text())
        self.assertEqual(heartbeat['format'], 'seth-mailbox-heartbeat-v1')
        self.assertEqual(heartbeat['inbox_sha256'], receipt['inbox_sha256'])


class ActivityWindowTests(unittest.TestCase):
    def make_fake_tk(self):
        state = {'roots': [], 'labels': [], 'pickers': []}

        class Widget:
            def __init__(self, master=None, **kwargs):
                self.master = master
                self.kwargs = kwargs
                self.text = kwargs.get('text', '')
                self.options = {}
                self.bindings = {}
                self.packed = False

            def pack(self, **kwargs):
                self.packed = True

            def config(self, **kwargs):
                if 'text' in kwargs:
                    self.text = kwargs['text']

            def bind(self, event, callback):
                self.bindings[event] = callback

            def __setitem__(self, key, value):
                self.options[key] = value

            def __getitem__(self, key):
                return self.options[key]

            def current(self, value=None):
                if value is None:
                    return self._current
                self._current = value

        class Label(Widget):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                state['labels'].append(self)

        class Combobox(Widget):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._current = 0
                state['pickers'].append(self)

        class Root:
            def __init__(self):
                self.title_value = None
                self.geometry_value = None
                self.minimum = None
                self.after_calls = []
                self.mainloop_count = 0
                state['roots'].append(self)

            def title(self, value):
                self.title_value = value

            def geometry(self, value):
                self.geometry_value = value

            def minsize(self, width, height):
                self.minimum = (width, height)

            def after(self, delay, callback):
                self.after_calls.append((delay, callback))

            def mainloop(self):
                self.mainloop_count += 1

        tk = types.ModuleType('tkinter')
        ttk = types.ModuleType('tkinter.ttk')
        tk.Tk = Root
        ttk.Frame = Widget
        ttk.Label = Label
        ttk.Combobox = Combobox
        tk.ttk = ttk
        return tk, ttk, state

    def test_window_reads_history_and_handles_selection_errors_and_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / 'reports'
            folder.mkdir()
            db = base / 'history.sqlite'
            report = folder / 'anubis.json'
            report.write_text(json.dumps({'format': 'seth-report-bridge-v1', 'project': 'anubis',
                                          'diagnostics': {'matched_lines': 5}}))
            activity_monitor.collect(folder, db, 1800)
            report.write_text(json.dumps({'format': 'seth-report-bridge-v1', 'project': 'anubis',
                                          'diagnostics': {'matched_lines': 8}}))
            activity_monitor.collect(folder, db, 3600)
            rows = activity_monitor.history(db)
            self.assertEqual(len(rows), 2)
            tk, ttk, fake = self.make_fake_tk()
            with patch.dict(sys.modules, {'tkinter': tk, 'tkinter.ttk': ttk}):
                activity_monitor.window(db)
            root = fake['roots'][0]
            self.assertEqual(root.title_value, 'Seth / Jarvis activity')
            self.assertEqual(root.geometry_value, '530x410')
            self.assertEqual(root.minimum, (420, 330))
            self.assertEqual(root.mainloop_count, 1)
            self.assertIn((5000, root.after_calls[0][1]), root.after_calls)
            label = fake['labels'][-1]
            picker = fake['pickers'][0]
            self.assertEqual(label.text, activity_monitor.describe(rows[0]))
            self.assertEqual(picker.options['values'], [activity_monitor.stamp(r[0]) for r in rows])
            picker.current(1)
            picker.bindings['<<ComboboxSelected>>'](None)
            self.assertEqual(label.text, activity_monitor.describe(rows[1]))

            blocked = base / 'blocked'
            blocked.write_text('file')
            tk2, ttk2, fake2 = self.make_fake_tk()
            with patch.dict(sys.modules, {'tkinter': tk2, 'tkinter.ttk': ttk2}):
                activity_monitor.window(blocked / 'history.sqlite')
            self.assertEqual(fake2['labels'][-1].text, 'Local history unavailable.')
            self.assertEqual(fake2['roots'][0].mainloop_count, 1)

            tk3, ttk3, fake3 = self.make_fake_tk()
            argv = ['activity_monitor.py', 'window', '--folder', str(folder), '--db', str(db)]
            with patch.dict(sys.modules, {'tkinter': tk3, 'tkinter.ttk': ttk3}), \
                    patch.object(sys, 'argv', argv), \
                    patch.object(activity_monitor, 'window', wraps=activity_monitor.window) as window:
                activity_monitor.main()
            window.assert_called_once_with(db)
            self.assertEqual(fake3['roots'][0].mainloop_count, 1)


class DockerFixtureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'bin'
        self.log = self.root / 'docker.log'
        write_tool(self.bin, 'docker', DOCKER_SCRIPT)
        self.paths = {}
        for name in selfdev_policy97.VIEW:
            self.paths[name] = (ROOT / name).read_text()

    def env(self, **extra):
        return tool_env(self.bin, FAKE_DOCKER_LOG=self.log, FAKE_DOCKER_IMAGE=VALID_IMAGE, **extra)

    def test_image_id_sandbox_and_evaluate_with_docker_fixture(self):
        repo = self.root / 'repo'
        repo.mkdir()
        checks = self.root / 'checks'
        checks.mkdir()
        with patch.dict(os.environ, self.env(), clear=False):
            self.assertEqual(self_develop96.image_id(), VALID_IMAGE)
        lines = [json.loads(x) for x in self.log.read_text().splitlines()]
        self.assertEqual(lines[-1], ['image', 'inspect', '--format', '{{.Id}}', 'python:3.12-slim'])
        with patch.dict(os.environ, self.env(), clear=False):
            result = self_develop96.sandbox(repo, checks, 'memory_cap', VALID_IMAGE, timeout=2)
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['receipt'], {'suite': 'memory_cap', 'tests': 2, 'passed': True})
        self.assertTrue(result['output'].startswith('SETH_CHECKS '))
        self.assertEqual(result['image'], VALID_IMAGE)
        calls = [json.loads(x) for x in self.log.read_text().splitlines()]
        run = calls[-2]
        self.assertEqual(run[0], 'run')
        self.assertEqual(run[run.index('--network') + 1], 'none')
        self.assertIn('--read-only', run)
        self.assertEqual(run[run.index('--cap-drop') + 1], 'ALL')
        self.assertEqual(run[run.index('--security-opt') + 1], 'no-new-privileges')
        self.assertIn('type=bind,source=' + str(repo) + ',target=/work,readonly', run)
        self.assertIn('type=bind,source=' + str(checks) + ',target=/checks,readonly', run)
        name = run[run.index('--name') + 1]
        self.assertEqual(calls[-1], ['rm', '-f', name])
        with patch.dict(os.environ, self.env(FAKE_DOCKER_RUN_EXIT='1'), clear=False):
            failed = self_develop96.sandbox(repo, checks, 'memory_cap', VALID_IMAGE, timeout=2)
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(failed['exit_code'], 1)
        self.assertFalse(failed['receipt']['passed'])
        with patch.dict(os.environ, self.env(FAKE_DOCKER_RUN_MODE='badreceipt'), clear=False):
            bad = self_develop96.sandbox(repo, checks, 'memory_cap', VALID_IMAGE, timeout=2)
        self.assertEqual(bad['status'], 'unavailable')
        with patch.dict(os.environ, self.env(FAKE_DOCKER_RUN_MODE='timeout'), clear=False):
            timeout = self_develop96.sandbox(repo, checks, 'memory_cap', VALID_IMAGE, timeout=0.1)
        self.assertEqual(timeout['status'], 'timeout')
        self.assertIsNone(timeout['exit_code'])
        empty = self.root / 'empty-bin'
        empty.mkdir()
        with patch.dict(os.environ, {'PATH': str(empty)}, clear=False):
            missing = self_develop96.sandbox(repo, checks, 'memory_cap', VALID_IMAGE, timeout=2)
        self.assertEqual(missing['status'], 'unavailable')
        with patch.dict(os.environ, self.env(), clear=False):
            evaluated = self_develop96.evaluate(repo, checks, VALID_IMAGE)
        self.assertEqual(set(evaluated), set(self_develop96.SUITES))
        self.assertTrue(all(row['status'] == 'passed' for row in evaluated.values()))
        with patch.dict(os.environ, self.env(FAKE_DOCKER_IMAGE_MODE='bad'), clear=False):
            with self.assertRaisesRegex(ValueError, 'unresolved sandbox image'):
                self_develop96.image_id()

    def test_develop_and_evolve_workers_with_fake_ollama(self):
        repo = make_repo(self.root / 'repo', {'native.py': '# marker\n', 'hardware.py': 'value = 1\n',
                                               'build_report.py': 'value = 2\n'})
        checks = self.root / 'checks'
        checks.mkdir()
        output = self.root / 'output'
        output.mkdir()
        state = self.root / 'state'
        state.mkdir()

        class FakeModel:
            context = 4096

            def __init__(self, *args, **kwargs):
                pass

            def __call__(self, messages):
                return {'tool': 'finish', 'summary': 'fixture done'}

        args = types.SimpleNamespace(workspace=repo, checks=checks, image=VALID_IMAGE,
                                     goal='fixture', model='fake', rounds=2, output=output)
        with patch.object(self_develop96.code, 'Ollama', FakeModel):
            self.assertEqual(self_develop96.worker(args), 0)
        self.assertTrue((output / 'changes.patch').is_file())
        report = json.loads((output / 'agent.json').read_text())
        self.assertEqual(report['status'], 'finished')
        self.assertEqual(report['summary'], 'fixture done')

        evolve_repo = make_repo(self.root / 'evolve-repo', self.paths)
        evolve_state = self.root / 'evolve-state'
        evolve_state.mkdir()
        evolve_args = types.SimpleNamespace(repo=evolve_repo, state=evolve_state,
                                            target='meminfo-unit-integrity', image=VALID_IMAGE,
                                            model='fake', rounds=2)
        with patch.object(self_evolve97.code, 'Ollama', FakeModel):
            self.assertEqual(self_evolve97.worker(evolve_args), 0)
        self.assertTrue((evolve_state / 'model.patch').is_file())
        receipt = json.loads((evolve_state / 'model.json').read_text())
        self.assertEqual(receipt['status'], 'finished')
        self.assertEqual(receipt['summary'], 'fixture done')

    def test_evolve_run_probe_observe_and_all_results_with_docker_fixture(self):
        repo = self.root / 'evolve-source'
        for name, content in self.paths.items():
            repo.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(content)
        mapping = {}
        for probe in selfdev_policy97.PROBES:
            for row in probe.public + probe.hidden:
                mapping[json.dumps(list(row[:3]))] = row[-1]
        env = self.env(FAKE_OBSERVED=json.dumps(mapping))
        with patch.dict(os.environ, env, clear=False):
            existing = self_evolve97.run_probe(repo, VALID_IMAGE)
            self.assertEqual(existing['status'], 'passed')
            self.assertEqual(existing['probe'], 'existing-regression')
            self.assertEqual(existing['partition'], 'public')
            self.assertEqual(existing['receipt'], {'suite': 'regression', 'tests': 2, 'passed': True})
            self.assertEqual(len(existing['harness_sha256']), 64)
            self.assertEqual(len(existing['cases_sha256']), 64)
            probe = selfdev_policy97.PROBES[0]
            public = self_evolve97.run_probe(repo, VALID_IMAGE, probe)
            self.assertEqual(public['status'], 'passed')
            self.assertEqual(public['probe'], probe.id)
            self.assertEqual(public['partition'], 'public')
            self.assertEqual(public['checked_cases'], len(probe.public))
            self.assertEqual(public['failed_cases'], 0)
            self.assertEqual(public['verification'], 'host-comparison-v1')
            hidden = self_evolve97.run_probe(repo, VALID_IMAGE, probe, True)
            self.assertEqual(hidden['status'], 'passed')
            self.assertEqual(hidden['partition'], 'heldout')
            self.assertEqual(hidden['checked_cases'], len(probe.hidden))
            budget = self_evolve97.run_probe(repo, VALID_IMAGE, probe, deadline=time.monotonic() - 1)
            self.assertEqual(budget['status'], 'budget_exhausted')
            self.assertEqual((budget['probe'], budget['partition']), (probe.id, 'public'))
            observed = self_evolve97.observe(repo, VALID_IMAGE)
            self.assertEqual(observed['regression']['status'], 'passed')
            self.assertEqual(set(observed['public']), {p.id for p in selfdev_policy97.PROBES})
            self.assertEqual(set(observed['heldout']), {p.id for p in selfdev_policy97.PROBES})
            self.assertTrue(all(row['status'] == 'passed' for row in self_evolve97.all_results(observed)))
            self.assertEqual(len(self_evolve97.all_results(observed)), 1 + 2 * len(selfdev_policy97.PROBES))
            self.assertTrue(all(len(value) == 64 for value in observed['source'].values()))
            wrong = dict(mapping)
            first_row = probe.public[0]
            wrong_value = None if first_row[-1] is not None else 'wrong'
            wrong[json.dumps(list(first_row[:3]))] = wrong_value
            with patch.dict(os.environ, self.env(FAKE_OBSERVED=json.dumps(wrong)), clear=False):
                failed = self_evolve97.run_probe(repo, VALID_IMAGE, probe)
            self.assertEqual(failed['status'], 'failed')
            self.assertEqual(failed['checked_cases'], len(probe.public))
            self.assertEqual(failed['failed_cases'], 1)
            self.assertEqual(json.loads(failed['output'])['failures'],
                             [{'index': 0, 'actual': wrong_value, 'expected': first_row[-1]}])
            later_wrong = dict(mapping)
            later_row = probe.public[1]
            later_wrong_value = None if later_row[-1] is not None else 'wrong'
            later_wrong[json.dumps(list(later_row[:3]))] = later_wrong_value
            with patch.dict(os.environ, self.env(FAKE_OBSERVED=json.dumps(later_wrong)), clear=False):
                later_failed = self_evolve97.run_probe(repo, VALID_IMAGE, probe)
            self.assertEqual(later_failed['status'], 'failed')
            self.assertEqual(later_failed['checked_cases'], len(probe.public))
            self.assertEqual(later_failed['failed_cases'], 1)
            self.assertEqual(json.loads(later_failed['output'])['failures'],
                             [{'index': 1, 'actual': later_wrong_value, 'expected': later_row[-1]}])
        with patch.dict(os.environ, self.env(FAKE_DOCKER_RUN_MODE='badreceipt'), clear=False):
            retried = self_evolve97.run_probe(repo, VALID_IMAGE)
        self.assertEqual(retried['status'], 'unavailable')
        self.assertTrue(retried['infrastructure_retry'])

    def test_verify_observations_rejects_type_only_mismatch(self):
        class ExpectedDict(dict):
            pass

        row = selfdev_policy97.BY_ID['meminfo-unit-integrity'].public[0]
        observed = row[-1]
        expected = ExpectedDict(observed)
        self.assertEqual(observed, expected)
        self.assertIsNot(type(observed), type(expected))
        receipt = {'suite': 'regression', 'tests': 2, 'passed': True, 'observed': [observed]}
        transport = {'status': 'passed', 'receipt': receipt,
                     'output': 'SETH_CHECKS ' + json.dumps(receipt)}
        result = self_evolve97.verify_observations(transport, [row[:-1] + (expected,)])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['checked_cases'], 1)
        self.assertEqual(result['failed_cases'], 1)
        self.assertEqual(json.loads(result['output'])['failures'],
                         [{'index': 0, 'actual': observed, 'expected': observed}])

    def test_full_tests_rejects_extra_key_non_integer_and_development_shortfall(self):
        candidate = make_repo(self.root / 'count-candidate', {'README.txt': 'fixture\n'})
        fixtures = {
            'extra-key': {'brain': 120, 'development': 30, 'diagnostics': 31,
                          'operations': 11, 'extra': 1},
            'non-integer': {'brain': 120, 'development': 30.0, 'diagnostics': 31,
                            'operations': 11},
            'development-shortfall': {'brain': 120, 'development': 29, 'diagnostics': 31,
                                      'operations': 11},
        }
        for name, bad_counts in fixtures.items():
            with self.subTest(case=name), \
                    patch.dict(os.environ, self.env(FAKE_DOCKER_COUNTS=json.dumps(bad_counts)),
                               clear=False):
                with self.assertRaisesRegex(ValueError, 'incomplete tests'):
                    selfdev_import97.full_tests(candidate, VALID_IMAGE, profile='current')

    def test_import_full_tests_cli_mains_and_supervisor_run(self):
        """Test full_tests guards, CLI argument wiring, and supervisor completion."""
        candidate = make_repo(self.root / 'candidate', {'README.txt': 'fixture\n'})
        counts = {'brain': 120, 'development': 30, 'diagnostics': 31, 'operations': 11}
        with patch.dict(os.environ, self.env(FAKE_DOCKER_COUNTS=json.dumps(counts)), clear=False):
            result = selfdev_import97.full_tests(candidate, VALID_IMAGE, profile='current')
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['receipt']['counts'], counts)

        with patch.dict(os.environ, self.env(FAKE_DOCKER_COUNTS=json.dumps(counts),
                                             FAKE_DOCKER_RUN_EXIT='1'), clear=False):
            with self.assertRaisesRegex(ValueError, 'imported regression failed'):
                selfdev_import97.full_tests(candidate, VALID_IMAGE, profile='current')
        missing = {'brain': 120, 'development': 29, 'diagnostics': 31}
        low = {'brain': 119, 'development': 29, 'diagnostics': 31, 'operations': 11}
        for bad_counts in (missing, low):
            with self.subTest(counts=bad_counts), \
                    patch.dict(os.environ, self.env(FAKE_DOCKER_COUNTS=json.dumps(bad_counts)), clear=False):
                with self.assertRaisesRegex(ValueError, 'incomplete tests'):
                    selfdev_import97.full_tests(candidate, VALID_IMAGE, profile='current')

        repo = make_repo(self.root / 'cli-repo', {'README.txt': 'fixture\n'})
        artifact = self.root / 'artifact'
        artifact.mkdir()
        state = self.root / 'cli-state'
        state.mkdir()
        dest = self.root / 'dest'
        # CLI wiring only: integrate/build/transfer bodies are patched below.
        with patch.dict(os.environ, self.env(), clear=False):
            with patch.object(selfdev_import97, 'integrate') as integrate:
                argv = ['selfdev_import97.py', '--repo', str(repo), '--artifact', str(artifact),
                        '--dest', str(dest), '--digest', 'a' * 64, '--full-image', VALID_IMAGE]
                with patch.object(sys, 'argv', argv):
                    selfdev_import97.main()
                self.assertEqual(integrate.call_args.args,
                                 (repo, artifact, dest, 'a' * 64, VALID_IMAGE, VALID_IMAGE))
            with patch.object(selfdev_review97, 'build') as build:
                argv = ['selfdev_review97.py', '--repo', str(repo), '--state', str(state), '--dest', str(dest)]
                with patch.object(sys, 'argv', argv):
                    selfdev_review97.main()
                self.assertEqual(build.call_args.args, (repo, state, dest, VALID_IMAGE))
            fresh = make_repo(self.root / 'fresh-repo', {'README.txt': 'fixture\n'})
            with patch.object(selfdev_transfer97, 'transfer') as transfer:
                argv = ['selfdev_transfer97.py', '--old', str(repo), '--fresh', str(fresh),
                        '--artifact', str(artifact), '--dest', str(dest), '--digest', 'a' * 64,
                        '--full-image', VALID_IMAGE]
                with patch.object(sys, 'argv', argv):
                    selfdev_transfer97.main()
                self.assertEqual(transfer.call_args.args,
                                 (repo, fresh, artifact, dest, 'a' * 64, VALID_IMAGE, VALID_IMAGE))

            fake_root = self.root / 'fake-root'
            fake_root.mkdir()
            (fake_root / 'self_evolve97.py').write_text('raise SystemExit(0)\n')
            supervisor_state = self.root / 'supervisor-state'
            supervisor_state.mkdir()
            config = self.root / 'supervisor.json'
            original = dict(format=selfdev_supervisor97.FORMAT, enabled=True,
                            repo=str(repo), state=str(supervisor_state), profile='laptop',
                            session_seconds=60, daily_seconds=60, cycles=1)
            config.write_text(json.dumps(original))
            config.chmod(0o600)
            real_sleep = time.sleep
            with patch.object(selfdev_supervisor97, 'ROOT', fake_root), \
                    patch.object(selfdev_supervisor97, 'STOP', False), \
                    patch.object(selfdev_supervisor97.time, 'sleep', side_effect=lambda _: real_sleep(0.01)):
                self.assertEqual(selfdev_supervisor97.run(config), 0)
            status = json.loads((supervisor_state / 'supervisor-status.json').read_text())
            self.assertEqual(status['phase'], 'completed')
            self.assertEqual(status['reason'], 'child_exit')
            self.assertEqual(status['exit_code'], 0)
            self.assertFalse(status['child_observed'])
            ledger = json.loads((supervisor_state / 'compute-budget.json').read_text())
            self.assertEqual(ledger['reserved_seconds'], 60)


class SethCodeMainTests(unittest.TestCase):
    def test_main_finishes_with_fake_model_and_writes_outputs(self):
        class FakeModel:
            context = 4096

            def __init__(self, *args, **kwargs):
                pass

            def __call__(self, messages):
                return {'tool': 'finish', 'summary': 'fixture complete'}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = make_repo(base / 'repo', {'calc.py': 'def add(a, b):\n    return a + b\n'})
            out = base / 'out'
            before = (repo / 'calc.py').read_bytes()
            argv = ['seth_code91.py', '--repo', str(repo), '--goal', 'check add',
                    '--model', 'fake-model', '--rounds', '2', '--out', str(out)]
            stdout = io.StringIO()
            with patch.object(seth_code91, 'Ollama', FakeModel), \
                    patch.object(sys, 'argv', argv), contextlib.redirect_stdout(stdout):
                rc = seth_code91.main()
            self.assertEqual(rc, 0)
            self.assertEqual((repo / 'calc.py').read_bytes(), before)
            self.assertTrue((out / 'changes.patch').is_file())
            report = json.loads((out / 'report.json').read_text())
            self.assertEqual(report['status'], 'finished')
            self.assertEqual(report['model'], 'fake-model')
            self.assertEqual(report['base_commit'], seth_code91.git(repo, 'rev-parse', 'HEAD').decode().strip())
            self.assertEqual(report['original_dirty'], False)
            self.assertEqual(report['actions'], [{'round': 1, 'tool': 'finish', 'path': None, 'status': 'finished'}])


if __name__ == '__main__':
    unittest.main()
