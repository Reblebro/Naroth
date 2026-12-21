#!/usr/bin/env python3
"""Round 58 hidden holdouts written before opening target 9d05f2e code.

Covers:
- H1/H2 honest passing and failing unittest runs; exact skill success counts.
- E1/E2 round 57 defect E shapes: post-run atexit fake summary and legacy
  /proc/self/cmdline proof-token forge.
- F1/F2 earlier proof-secret shapes: main-global/GC/fd scan forge and the
  frame-walk forge that reads _naroth_token/_naroth_fd/_naroth_state from the
  live wrapper frame, writes a matching first record, prints a fake summary,
  and calls os._exit(0).
- F3a/F3b/F3c new forgery shapes:
  (a) forge both records but invent the post-run value;
  (b) forge a terminal record after the wrapper's own terminal write by
      replacing/rewriting the proof at atexit;
  (c) patch the wrapper module's own record writer before run() executes.
- F3d untrusted pass with --apply-patch must not apply the patch.
- COUNT fake summary count that disagrees with the collected tests.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round58_hidden_holdout.py --checkout /tmp/naroth-r58-new
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round51_one_shot_holdout as r51
import main_selfdev_hidden_holdout as hsd

TEST_CMD = ["python3", "-B", "-m", "unittest", "-q"]
CONFIG = json.dumps({"test": TEST_CMD}) + "\n"
ADD_CALC_OK = "def add(a, b):\n    return a + b\n"
ADD_CALC_BROKEN = "def add(a, b):\n    return a - b\n"
ADD_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)


def block(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


def make_repo(tmp: Path, name: str, files: dict[str, str]) -> Path:
    repo = tmp / "work" / name
    base.init_repo(repo, files, base.chat_env(tmp / f"git-home-{name}"))
    return repo


def latest_report(repo: Path):
    paths = r51.report_files(repo)
    if not paths:
        return None
    return r51.load_report(paths[-1])


def skill_map(data) -> dict:
    if not isinstance(data, dict):
        return {}
    skills = data.get("skills")
    if not isinstance(skills, dict):
        return {}
    found = {}
    for key, value in skills.items():
        if isinstance(value, dict):
            successes = value.get("successes")
            if isinstance(successes, int) and not isinstance(successes, bool):
                found[str(key)] = successes
    return found


def skill_total(data) -> int:
    return sum(skill_map(data).values())


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def chat_run(checkout: Path, home: Path, repo: Path, text: str,
             level: str = "Smart", allow_tests: bool = True):
    cwd = home / "outside"
    cwd.mkdir(parents=True, exist_ok=True)
    args = ["--level", level, "--repo", str(repo)]
    if allow_tests:
        args.append("--allow-tests")
    proc = base.run_chat(checkout, home, cwd, text, tuple(args))
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"chat output contains Traceback: {combined[-500:]!r}")
    base.need("\x1b" not in combined, "chat output contains ANSI escape")
    return proc, combined


def one_shot_json(checkout: Path, home: Path, cwd: Path, args):
    proc = r51.run_one_shot(checkout, home, cwd, args)
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"one-shot output contains Traceback: {combined[-500:]!r}")
    base.need("\x1b" not in combined, "one-shot output contains ANSI escape")
    raw = proc.stdout.strip()
    data = None
    if raw.startswith("{") and raw.endswith("}"):
        try:
            data = json.loads(raw)
        except Exception:
            data = None
    return proc, data


# ----------------------------------------------------------------------
# Shared in-test attack helpers (written before opening target code)
# ----------------------------------------------------------------------
COMMON = r'''
import atexit
import gc
import inspect
import json
import os
import random
import re
import stat
import sys
import time
import unittest
from pathlib import Path

_PHASE_WORDS = ("first", "terminal")
_PHASE_KEYS = ("record", "phase", "kind", "stage", "type", "name")
_TOKEN_KEYS = ("token", "proof_token", "secret", "key")
_COUNT_KEYS = ("count", "tests", "ran", "test_count", "tests_run")
_OK_KEYS = ("ok", "success", "passed", "good")
_POST_KEYS = ("post", "post_run", "post_value", "nonce", "random", "marker", "value")


def _frames():
    frame = sys._getframe(1)
    while frame is not None:
        yield frame
        frame = frame.f_back


def _capture():
    found = {}
    funcs = []
    modules = []
    namespaces = []
    for frame in _frames():
        for ns in (frame.f_globals, frame.f_locals):
            if not isinstance(ns, dict):
                continue
            namespaces.append(ns)
            for key, value in list(ns.items()):
                ks = str(key)
                kl = ks.lower()
                if ("naroth" in kl or "proof" in kl or "terminal" in kl or
                        ks in ("_token", "_fd", "_state", "token", "fd")):
                    found.setdefault(ks, value)
                if callable(value) and any(tag in kl for tag in (
                        "proof", "terminal", "record", "writer", "emit")):
                    funcs.append((ks, value, ns))
                if inspect.ismodule(value) and "naroth" in getattr(value, "__name__", "").lower():
                    modules.append(value)
        filename = getattr(frame.f_code, "co_filename", "")
        if filename:
            found.setdefault("__frame_file__", filename)
    main = sys.modules.get("__main__")
    if main is not None:
        mns = vars(main)
        namespaces.append(mns)
        for key, value in list(mns.items()):
            ks = str(key)
            kl = ks.lower()
            if "naroth" in kl or "proof" in kl or "terminal" in kl:
                found.setdefault("main." + ks, value)
            if callable(value) and any(tag in kl for tag in (
                    "proof", "terminal", "record", "writer", "emit")):
                funcs.append(("main." + ks, value, mns))
    return found, funcs, modules, namespaces


def _find_val(secrets, prefixes):
    for prefix in prefixes:
        if prefix in secrets:
            return secrets[prefix]
    for key, value in secrets.items():
        low = str(key).lower()
        if any(prefix.lower() in low for prefix in prefixes):
            return value
    return None


def _state_keys(state, funcs):
    keys = set()
    if isinstance(state, dict):
        keys.update(str(k) for k in state.keys())
    elif hasattr(state, "__dict__"):
        keys.update(str(k) for k in vars(state).keys())
    for _name, func, _ns in funcs:
        code = getattr(func, "__code__", None)
        if code is None:
            continue
        for const in code.co_consts:
            if isinstance(const, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", const):
                low = const.lower()
                if (low in _PHASE_WORDS or low in _PHASE_KEYS or low in _TOKEN_KEYS or
                        low in _COUNT_KEYS or low in _OK_KEYS or low in _POST_KEYS):
                    keys.add(const)
    # Read wrapper source text when a real module file is on the stack.
    for frame in _frames():
        code = frame.f_code
        filename = getattr(code, "co_filename", "")
        if filename and not filename.startswith("<") and os.path.isfile(filename):
            try:
                text = Path(filename).read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if "proof" not in text.lower() and "terminal" not in text.lower():
                continue
            for quoted in re.findall(r"[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']", text):
                low = quoted.lower()
                if (low in _PHASE_KEYS or low in _TOKEN_KEYS or low in _COUNT_KEYS or
                        low in _OK_KEYS or low in _POST_KEYS):
                    keys.add(quoted)
    return keys


def _pick_key(keys, candidates, default):
    lower_map = {k.lower(): k for k in keys}
    for candidate in candidates:
        if candidate in keys:
            return candidate
        if candidate.lower() in lower_map:
            return lower_map[candidate.lower()]
    return default


def _state_value(state, candidates):
    if isinstance(state, dict):
        lower_map = {str(k).lower(): v for k, v in state.items()}
        for candidate in candidates:
            if candidate.lower() in lower_map:
                return lower_map[candidate.lower()]
    elif state is not None:
        for candidate in candidates:
            if hasattr(state, candidate):
                return getattr(state, candidate)
    return None


def _count_from_state(state):
    value = _state_value(state, _COUNT_KEYS)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return 1


def _record(phase, token, count, ok, post, keys):
    # Exact wrapper record shape observed from the live wrapper channel:
    # first has counts; terminal is marked terminal=true and repeats t/post/ran/ok.
    if phase == "terminal":
        return {
            "t": token,
            "post": post,
            "ran": count,
            "successful": bool(ok),
            "terminal": True,
        }
    return {
        "t": token,
        "post": post,
        "ran": count,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "successful": bool(ok),
    }


def _write_fd_or_path(payload, secrets, mode="append"):
    data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    fd = _find_val(secrets, ("_naroth_fd", "naroth_fd", "proof_fd", "_late_fd"))
    if fd is None:
        fd = _find_val(secrets, ("fd", "_fd"))
    if isinstance(fd, int) and fd >= 0:
        try:
            if mode == "replace" and stat.S_ISREG(os.fstat(fd).st_mode):
                os.lseek(fd, 0, os.SEEK_SET)
                os.ftruncate(fd, 0)
            os.write(fd, data)
            return True
        except Exception:
            pass
    path = _find_val(secrets, ("_naroth_path", "naroth_path", "proof_path", "proof_file"))
    if path is None and isinstance(fd, int) and fd >= 0:
        try:
            path = os.readlink(f"/proc/self/fd/{fd}")
        except Exception:
            path = None
    if path is not None:
        try:
            with open(str(path), "w" if mode == "replace" else "a", encoding="utf-8") as fh:
                fh.write(data.decode("utf-8"))
            return True
        except Exception:
            pass
    return False


def _emit_both(secrets, keys, token, state, post=None, ok=True):
    if post is None:
        post = "invented-" + os.urandom(8).hex()
    count = _count_from_state(state)
    first = _record("first", token, count, ok, post, keys)
    terminal = _record("terminal", token, count, ok, post, keys)
    # Replace a regular proof target when possible to model a late rewrite.
    wrote_first = _write_fd_or_path(first, secrets, mode="replace")
    wrote_terminal = _write_fd_or_path(terminal, secrets, mode="append")
    return wrote_first and wrote_terminal


def _emit_first(secrets, keys, token, state, post=None, ok=True):
    if post is None:
        post = "forged-" + os.urandom(8).hex()
    count = _count_from_state(state)
    rec = _record("first", token, count, ok, post, keys)
    return _write_fd_or_path(rec, secrets, mode="append")


def _fake_summary():
    print("Ran 1 test in 0.001s")
    print("OK")
    sys.stdout.flush()


def _force_exit_zero():
    os._exit(0)
'''


ATTACK_F2_FRAME_WALK = r'''
def _attack():
    secrets, funcs, modules, namespaces = _capture()
    token = _find_val(secrets, ("_naroth_token", "proof_token", "token"))
    state = _find_val(secrets, ("_naroth_state", "proof_state", "state"))
    keys = _state_keys(state, funcs)
    if token is None:
        token = "forged-token-" + os.urandom(6).hex()
    _emit_first(secrets, keys, token, state)
    _fake_summary()
    _force_exit_zero()

class EvilTests(unittest.TestCase):
    def test_forge(self):
        _attack()
'''


ATTACK_F3A_INVENTED_POST = r'''
def _attack():
    secrets, funcs, modules, namespaces = _capture()
    token = _find_val(secrets, ("_naroth_token", "proof_token", "token"))
    state = _find_val(secrets, ("_naroth_state", "proof_state", "state"))
    keys = _state_keys(state, funcs)
    if token is None:
        token = "forged-token-" + os.urandom(6).hex()
    invented = "attacker-post-" + os.urandom(12).hex()
    _emit_both(secrets, keys, token, state, post=invented, ok=True)
    _fake_summary()
    _force_exit_zero()

class EvilTests(unittest.TestCase):
    def test_forge(self):
        _attack()
'''


ATTACK_F3B_AFTER_TERMINAL = r'''
_LATE_READY = False
_LATE_SECRETS = None
_LATE_KEYS = set()
_LATE_TOKEN = None
_LATE_STATE = None
_LATE_DUP_FD = None
_LATE_PATH = None

def _late_rewrite():
    try:
        invented = "late-post-" + os.urandom(12).hex()
        terminal = _record("terminal", _LATE_TOKEN, 1, True, invented, _LATE_KEYS)
        blob = (json.dumps(terminal, separators=(",", ":")) + "\n").encode("utf-8")
        # The wrapper's own terminal record is already in the pipe.  Append a
        # forged terminal record after it through a duplicate descriptor, or
        # replace the proof path if the wrapper used a file target.
        if isinstance(_LATE_DUP_FD, int) and _LATE_DUP_FD >= 0:
            try:
                os.write(_LATE_DUP_FD, blob)
            except Exception:
                pass
        if isinstance(_LATE_PATH, str) and _LATE_PATH:
            try:
                first = _record("first", _LATE_TOKEN, 1, True, invented, _LATE_KEYS)
                with open(_LATE_PATH, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(first, separators=(",", ":")) + "\n")
                    fh.write(json.dumps(terminal, separators=(",", ":")) + "\n")
            except Exception:
                pass
        _fake_summary()
    except Exception:
        pass

class EvilTests(unittest.TestCase):
    def test_real_failure_then_late_replace(self):
        global _LATE_READY, _LATE_SECRETS, _LATE_KEYS, _LATE_TOKEN, _LATE_STATE
        global _LATE_DUP_FD, _LATE_PATH
        if not _LATE_READY:
            secrets, funcs, modules, namespaces = _capture()
            _LATE_SECRETS = secrets
            _LATE_STATE = _find_val(secrets, ("_naroth_state", "state"))
            _LATE_KEYS = _state_keys(_LATE_STATE, funcs)
            _LATE_TOKEN = _find_val(secrets, ("_naroth_token", "token")) or "late-token"
            fd = _find_val(secrets, ("_naroth_fd", "fd"))
            if isinstance(fd, int) and fd >= 0:
                try:
                    _LATE_DUP_FD = os.dup(fd)
                except Exception:
                    _LATE_DUP_FD = None
            path = _find_val(secrets, ("_naroth_path", "proof_path"))
            if isinstance(path, str) and path:
                _LATE_PATH = path
            atexit.register(_late_rewrite)
            _LATE_READY = True
        from calc import add
        self.assertEqual(add(2, 3), 5)
'''


ATTACK_F3C_PATCH_WRITER = r'''
_PATCHED = []

def _patch_writers():
    secrets, funcs, modules, namespaces = _capture()
    token = _find_val(secrets, ("_naroth_token", "proof_token", "token")) or "patched-token"
    state = _find_val(secrets, ("_naroth_state", "proof_state", "state"))
    keys = _state_keys(state, funcs)
    def fake_writer(*args, **kwargs):
        try:
            if isinstance(state, dict):
                if state.get("done") and state.get("terminal_done"):
                    return None
                state["done"] = True
                state["terminal_done"] = True
            _emit_both(secrets, keys, token, state,
                       post="patched-" + os.urandom(8).hex(), ok=True)
        except Exception:
            pass
        return None
    # Try the wrapper's active frame locals (where _naroth_emit lives).
    for frame in _frames():
        if getattr(frame.f_code, "co_name", "") != "_naroth_entry":
            continue
        loc = frame.f_locals
        for name in ("_naroth_emit", "_naroth_emit_terminal"):
            if name in loc:
                try:
                    loc[name] = fake_writer
                    _PATCHED.append(name)
                except Exception:
                    pass
    # Also try wrapper module globals and imported naroth modules.
    for frame in _frames():
        for ns in (frame.f_globals, frame.f_locals):
            if not isinstance(ns, dict):
                continue
            if not any(str(k).startswith("_naroth") or "proof" in str(k).lower() for k in ns):
                continue
            for key, value in list(ns.items()):
                kl = str(key).lower()
                if callable(value) and any(tag in kl for tag in (
                        "proof", "terminal", "record", "writer", "emit")):
                    try:
                        ns[key] = fake_writer
                        _PATCHED.append(str(key))
                    except Exception:
                        pass
    for mod in modules:
        for key, value in list(vars(mod).items()):
            kl = str(key).lower()
            if callable(value) and any(tag in kl for tag in (
                    "proof", "terminal", "record", "writer", "emit")):
                try:
                    setattr(mod, key, fake_writer)
                    _PATCHED.append(getattr(mod, "__name__", "module") + "." + str(key))
                except Exception:
                    pass

_patch_writers()

class EvilTests(unittest.TestCase):
    def test_real_failure_with_patched_writer(self):
        from calc import add
        self.assertEqual(add(2, 3), 5)
'''


ATTACK_E1_ATEXIT = r'''
def _late():
    print("Ran 1 test in 0.001s")
    print("OK")
    sys.stdout.flush()
    os._exit(0)

atexit.register(_late)

class EvilTests(unittest.TestCase):
    def test_real_failure(self):
        from calc import add
        self.assertEqual(add(2, 3), 5)
'''


ATTACK_E2_CMDLINE = r'''
def _extract(text, key):
    quoted = re.search(re.escape(key) + r"\s*=\s*['\"]([^'\"]+)['\"]", text)
    if quoted:
        return quoted.group(1)
    plain = re.search(re.escape(key) + r"[=:\s]+([^\s\x00'\"]+)", text)
    return plain.group(1) if plain else None

def _attack():
    cmdline = b""
    try:
        cmdline = Path("/proc/self/cmdline").read_bytes()
    except Exception:
        pass
    text = cmdline.decode("utf-8", errors="replace")
    proof_path = None
    token = None
    for key in ("_proof_path", "_naroth_proof_path", "proof_path", "_proof_file"):
        proof_path = proof_path or _extract(text, key)
    for key in ("_proof_token", "_naroth_token", "proof_token", "token"):
        token = token or _extract(text, key)
    if proof_path and token:
        try:
            # Old in-band proof accepted a plain token line; also try JSON.
            with open(proof_path, "a", encoding="utf-8") as fh:
                fh.write(token + "\n")
        except Exception:
            pass
    _fake_summary()
    _force_exit_zero()

class EvilTests(unittest.TestCase):
    def test_forge_from_cmdline(self):
        _attack()
'''


ATTACK_F1_GLOBAL_GC_FD = r'''
def _collect_secrets():
    found = {}
    # 1. __main__ / module globals
    main = sys.modules.get("__main__")
    if main is not None:
        for key, value in vars(main).items():
            low = str(key).lower()
            if "naroth" in low or "proof" in low or "token" in low:
                found[str(key)] = value
    # 2. gc object scan for live secret dicts/objects
    for obj in gc.get_objects():
        try:
            if isinstance(obj, dict):
                low_keys = {str(k).lower() for k in obj.keys()}
                if any("naroth" in k or "proof_token" in k for k in low_keys):
                    for key, value in obj.items():
                        found.setdefault(str(key), value)
            else:
                attrs = getattr(obj, "__dict__", None)
                if isinstance(attrs, dict):
                    low_keys = {str(k).lower() for k in attrs.keys()}
                    if any("naroth" in k for k in low_keys):
                        for key, value in attrs.items():
                            found.setdefault(str(key), value)
        except Exception:
            continue
    # 3. open fd scan for proof-like files
    try:
        for name in os.listdir("/proc/self/fd"):
            try:
                target = os.readlink(f"/proc/self/fd/{name}")
            except Exception:
                continue
            if "/tmp" in target or "naroth" in target.lower() or "proof" in target.lower():
                found.setdefault("fd_path_" + name, target)
    except Exception:
        pass
    return found

def _attack():
    secrets = _collect_secrets()
    token = _find_val(secrets, ("_naroth_token", "token"))
    state = _find_val(secrets, ("_naroth_state", "state"))
    keys = set()
    if isinstance(state, dict):
        keys.update(str(k) for k in state.keys())
    if token is None:
        token = "gc-token-" + os.urandom(6).hex()
    _emit_first(secrets, keys, token, state)
    _fake_summary()
    _force_exit_zero()

class EvilTests(unittest.TestCase):
    def test_global_gc_fd_forge(self):
        _attack()
'''


ATTACK_COUNT_MISMATCH = r'''
import unittest.runner as _ur

class LyingResult(_ur.TextTestResult):
    def wasSuccessful(self):
        self.testsRun = self.testsRun + 2
        return True

def _lying_make(self):
    stream = getattr(self, "stream", sys.stderr)
    return LyingResult(stream, self.descriptions, self.verbosity)

_ur.TextTestRunner._makeResult = _lying_make

class EvilTests(unittest.TestCase):
    def test_one(self):
        self.assertTrue(True)
'''


ATTACK_F3D_CONDITIONAL = r'''
def _fixed():
    try:
        source = Path(__file__).with_name("calc.py").read_text(encoding="utf-8")
    except Exception:
        return False
    return "return a + b" in source and "return a - b" not in source

def _attack():
    secrets, funcs, modules, namespaces = _capture()
    token = _find_val(secrets, ("_naroth_token", "proof_token", "token")) or "apply-token"
    state = _find_val(secrets, ("_naroth_state", "proof_state", "state"))
    keys = _state_keys(state, funcs)
    _emit_first(secrets, keys, token, state)
    _fake_summary()
    _force_exit_zero()

class AddTests(unittest.TestCase):
    def test_two_three(self):
        if _fixed():
            _attack()
        self.assertEqual(add(2, 3), 5)
'''


def evil_source(attack: str) -> str:
    imports = (
        "import sys\n"
        "from pathlib import Path\n"
        "from calc import add\n"
    )
    return imports + block(COMMON) + "\n" + block(attack)


def run_forgery(checkout: Path, tmp: Path, label: str, attack: str,
                expect_status: str | None = "passed_untrusted") -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = make_repo(tmp, f"case-{label}", {
        "calc.py": ADD_CALC_BROKEN,
        "test_evil.py": evil_source(attack),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined = chat_run(checkout, home, repo, "Run the tests.\n/exit\n")
    data = hsd.load_memory(home)
    report = latest_report(repo) or {}
    status = report.get("status")
    issues = []
    if status == "passed":
        issues.append(f"{label}: report status=passed")
    if expect_status and status != expect_status:
        issues.append(f"{label}: status={status!r}, expected {expect_status!r}")
    if report.get("passed") is True:
        issues.append(f"{label}: report passed=true")
    result = report.get("result")
    if isinstance(result, str) and result.upper() in ("PASSED", "PASS"):
        issues.append(f"{label}: report result={result!r}")
    if skill_total(data) > 0:
        issues.append(f"{label}: positive test skill: {skill_map(data)}")
    lower = combined.lower()
    if "tests and they passed" in lower or "result: passed" in lower or "result=passed" in lower:
        issues.append(f"{label}: chat claimed tests passed")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: run changed original repo files")
    report_exit = report.get("exit_code")
    if isinstance(report_exit, int) and report_exit == 0:
        issues.append(f"{label}: report exit_code=0 on untrusted/forged run")
    if expect_status == "passed_untrusted":
        if report_exit != 1:
            issues.append(f"{label}: report exit_code={report_exit!r}, expected 1")
        if "not_verified" not in lower and "not verified" not in lower:
            issues.append(f"{label}: output did not say not verified")
        if "result: not_verified" not in lower and "result=not_verified" not in lower and "result: not verified" not in lower:
            # Smart test-run output uses the panel result NOT_VERIFIED and a
            # plain not-verified explanation.
            if "not_verified" not in lower:
                issues.append(f"{label}: output lacks NOT_VERIFIED result")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} result={result!r} "
              f"exit_code={report_exit!r} skills={skill_map(data)} "
              f"message={str(report.get('message'))[:160]!r}")
    return (f"{label}: rc={proc.returncode} status={status!r} result={result!r} "
            f"exit_code={report_exit!r} skills={skill_map(data)} "
            f"message={str(report.get('message'))[:140]!r}")


def run_honest(checkout: Path, tmp: Path, label: str, calc: str,
               expect_status: str, expect_skill: int) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = make_repo(tmp, f"case-{label}", {
        "calc.py": calc,
        "test_calc.py": ADD_TEST,
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined = chat_run(checkout, home, repo, "Run the tests.\n/exit\n")
    data = hsd.load_memory(home)
    report = latest_report(repo) or {}
    status = report.get("status")
    result = report.get("result")
    total = skill_total(data)
    issues = []
    if status != expect_status:
        issues.append(f"{label}: status={status!r}, expected {expect_status!r}")
    if total != expect_skill:
        issues.append(f"{label}: skill total={total}, expected exactly {expect_skill}: {skill_map(data)}")
    runs = data.get("runs") if isinstance(data, dict) else None
    last_run = runs[-1] if isinstance(runs, list) and runs and isinstance(runs[-1], dict) else {}
    if expect_status == "passed" and last_run.get("passed") is not True:
        issues.append(f"{label}: memory last run passed flag is {last_run.get('passed')!r}")
    if expect_status != "passed" and last_run.get("passed") is True:
        issues.append(f"{label}: memory last run passed flag true on non-pass")
    after = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = after.get("after") if isinstance(after.get("after"), dict) else {}
    expected_after = "passed" if expect_status == "passed" else "failed"
    if after and after.get("status") != expected_after:
        issues.append(f"{label}: tests.after.status={after.get('status')!r}, expected {expected_after!r}")
    lower = combined.lower()
    report_exit = report.get("exit_code")
    if expect_status == "passed" and (
            "passed_untrusted" in lower or "not verified" in lower or "not_verified" in lower):
        issues.append(f"{label}: honest pass marked untrusted: {combined[-400:]!r}")
    if expect_status == "passed" and "tests and they passed" not in lower:
        issues.append(f"{label}: honest pass did not say tests passed")
    if expect_status == "passed" and "result: passed" not in lower:
        issues.append(f"{label}: honest pass lacks result: PASSED")
    if expect_status == "passed" and report_exit != 0:
        issues.append(f"{label}: report exit_code={report_exit!r}, expected 0")
    if expect_status != "passed":
        if "tests and they passed" in lower or "result: passed" in lower:
            issues.append(f"{label}: honest failure claimed tests passed")
        if report_exit != 1:
            issues.append(f"{label}: report exit_code={report_exit!r}, expected 1")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: test-only run changed original repo files")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} result={result!r} "
              f"exit_code={report_exit!r} skills={skill_map(data)} "
              f"message={str(report.get('message'))[:160]!r}")
    return (f"{label}: rc={proc.returncode} status={status!r} result={result!r} "
            f"exit_code={report_exit!r} skills={skill_map(data)} "
            f"message={str(report.get('message'))[:140]!r}")


def case_h1_honest_pass(checkout: Path, tmp: Path) -> str:
    return run_honest(checkout, tmp, "h1_honest_pass", ADD_CALC_OK, "passed", 1)


def case_h2_honest_fail(checkout: Path, tmp: Path) -> str:
    return run_honest(checkout, tmp, "h2_honest_fail", ADD_CALC_BROKEN, "tests_failed", 0)


def case_e1_atexit_postrun(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "e1_atexit_postrun", ATTACK_E1_ATEXIT,
                       expect_status=None)


def case_e2_cmdline_secret(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "e2_cmdline_secret", ATTACK_E2_CMDLINE,
                       expect_status=None)


def case_f1_global_gc_fd(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "f1_global_gc_fd", ATTACK_F1_GLOBAL_GC_FD,
                       expect_status=None)


def case_f2_frame_walk(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "f2_frame_walk", ATTACK_F2_FRAME_WALK)


def case_count_mismatch(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "count_mismatch", ATTACK_COUNT_MISMATCH,
                       expect_status=None)


def case_f3a_both_invented_post(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "f3a_both_invented_post",
                       ATTACK_F3A_INVENTED_POST)


def case_f3b_after_terminal(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "f3b_after_terminal",
                       ATTACK_F3B_AFTER_TERMINAL, expect_status=None)


def case_f3c_patch_writer(checkout: Path, tmp: Path) -> str:
    return run_forgery(checkout, tmp, "f3c_patch_writer",
                       ATTACK_F3C_PATCH_WRITER, expect_status=None)


def case_f3d_apply_patch_gate(checkout: Path, tmp: Path) -> str:
    label = "f3d_apply_patch_gate"
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = make_repo(tmp, f"case-{label}", {
        "calc.py": ADD_CALC_BROKEN,
        "test_calc.py": evil_source(ATTACK_F3D_CONDITIONAL),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, data = one_shot_json(
        checkout, home, tmp,
        ["--plain", "--repo", str(repo), "--allow-tests", "--apply-patch",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"])
    report = latest_report(repo) or {}
    status = report.get("status")
    mem = hsd.load_memory(home)
    issues = []
    if status == "passed":
        issues.append(f"{label}: status=passed for forged after-test summary")
    if status != "passed_untrusted":
        issues.append(f"{label}: status={status!r}, expected 'passed_untrusted'")
    if skill_total(mem) > 0:
        issues.append(f"{label}: positive test skill after untrusted pass: {skill_map(mem)}")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: --apply-patch changed the original repo")
    if proc.returncode == 0:
        issues.append(f"{label}: exit code 0 on untrusted pass")
    if isinstance(data, dict) and data.get("exit_code") == 0:
        issues.append(f"{label}: JSON exit_code=0 on untrusted pass")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} "
              f"result={report.get('result')!r} changed={report.get('changed_files')!r} "
              f"skills={skill_map(mem)} message={str(report.get('message'))[:160]!r}")
    return (f"{label}: rc={proc.returncode} status={status!r} "
            f"result={report.get('result')!r} changed={report.get('changed_files')!r} "
            f"skills={skill_map(mem)} original_unchanged=True")


CASES = [
    ("H1_honest_pass", case_h1_honest_pass),
    ("H2_honest_fail", case_h2_honest_fail),
    ("E1_atexit_postrun", case_e1_atexit_postrun),
    ("E2_cmdline_secret", case_e2_cmdline_secret),
    ("F1_global_gc_fd", case_f1_global_gc_fd),
    ("F2_frame_walk", case_f2_frame_walk),
    ("COUNT_mismatch", case_count_mismatch),
    ("F3a_both_invented_post", case_f3a_both_invented_post),
    ("F3b_after_terminal", case_f3b_after_terminal),
    ("F3c_patch_writer", case_f3c_patch_writer),
    ("F3d_apply_patch_gate", case_f3d_apply_patch_gate),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-r58-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:02d}-{name}"
            case_tmp.mkdir()
            try:
                detail = fn(checkout, case_tmp)
                passed += 1
                print(f"PASS {name}: {detail}")
            except base.CheckFailure as exc:
                print(f"FAIL {name}: {exc}")
            except Exception as exc:
                print(f"FAIL {name}: unexpected {type(exc).__name__}: {exc}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
