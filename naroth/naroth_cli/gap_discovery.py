"""Deterministic, network-free gap discovery for the Naroth CLI.

The helpers in this module turn live evidence into small gap dictionaries.
Every gap carries a callable ``probe(base)`` that returns ``(still_open, detail)``
so the self-development loop can verify a fix the same way it verifies the
fixed ``KNOWN_GAPS`` entries.  Only the Python standard library is used.
"""
from __future__ import annotations

import ast
from collections import OrderedDict
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import time

from . import session_resume
from .discovery_context import parse_failing_test_context

MAX_UNITTEST_OUTPUT = 512 * 1024
MAX_TEST_FILE_BYTES = 2 * 1024 * 1024  # test_naroth_cli.py grew past 1MB; real source file
MAX_ABSTENTION_BYTES = 512 * 1024
MAX_ABSTENTION_LINES = 200
MAX_ABSTAIN_FILES = 8
MAX_SIGNATURE_CHARS = 240
PROBE_TIMEOUT = 60
SMALL_OWN_TEST_LINES = 500
_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_HEADER_RE = re.compile(r"^\s*(FAIL|ERROR):\s+(.+?)\s*$")
_FRAME_RE = re.compile(r'^\s*File "(?P<file>[^"]+)", line (?P<line>\d+), in (?P<func>[^,\s]+)')
_RAN_RE = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s\s*$")
_OK_RE = re.compile(r"(?m)^OK\s*$")
_FAILED_RE = re.compile(r"(?m)^FAILED \(")
_WORD_SPLIT_RE = re.compile(r"[^a-z0-9_]+")


def _clean_text(value, limit: int) -> str:
    text = "" if value is None else str(value)
    text = _ANSI_RE.sub("", text)
    text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..." if limit > 3 else text[:limit]
    return text


def _mask_quoted_and_numbers(text: str) -> str:
    text = str(text or "")
    text = re.sub(r"([\"'`])(?:\\.|(?!\1).)*\1", "<str>", text)
    text = re.sub(r"\d+(?:\.\d+)?", "#", text)
    return text


def normalize_abstention_task(task) -> str:
    """Return a lowercase, number- and string-masked task signature."""
    text = session_resume.scrub_text("" if task is None else str(task))
    text = _mask_quoted_and_numbers(text).casefold()
    text = " ".join(text.split())
    if len(text) > MAX_SIGNATURE_CHARS:
        text = text[: MAX_SIGNATURE_CHARS - 3].rstrip() + "..."
    return text


def _hash_id(prefix: str, *parts) -> str:
    raw = "\x00".join("" if part is None else str(part) for part in parts)
    return prefix + hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16]


def dynamic_gap_key(raw) -> str | None:
    """Return a valid run-type key for a gap id, including dynamic ids.

    Known gap ids keep the strict round 71 rule.  Dynamic ids such as
    ``untested:module:function`` contain ':' and are not valid run types, so
    they map to one stable, bounded lowercase key for memory records.
    """
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if re.fullmatch(r"[a-z0-9]+([._-][a-z0-9]+)*", text.lower()) and len(text) <= 64:
        return text
    if len(text) <= 64 and ":" not in text:
        return None
    mapped = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not mapped:
        return None
    if len(mapped) > 64:
        digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:8]
        mapped = mapped[:55].rstrip("-") + "-" + digest
    return mapped if re.fullmatch(r"[a-z0-9]+([._-][a-z0-9]+)*", mapped) else None


def _strip_dot_prefix(text: str) -> str:
    while text.startswith("./"):
        text = text[2:]
    return text


def safe_repo_files(repo_root, files=None, limit: int = MAX_ABSTAIN_FILES) -> list[str]:
    """Return up to ``limit`` safe repo-relative file paths without escapes."""
    root = Path(repo_root)
    try:
        root_resolved = root.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return []
    if not root_resolved.is_dir():
        return []
    raw_items = []
    if isinstance(files, str):
        raw_items = [files]
    elif isinstance(files, (list, tuple, set)):
        raw_items = list(files)
    kept: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if not isinstance(item, str) or not item or "\x00" in item or len(item) > 300:
            continue
        text = item.replace("\\", "/")
        candidate = Path(text)
        try:
            if candidate.is_absolute():
                resolved = candidate.resolve(strict=True)
                rel = resolved.relative_to(root_resolved).as_posix()
            else:
                pure = PurePosixPath(text)
                if any(part == ".." for part in pure.parts):
                    continue
                rel = _strip_dot_prefix(pure.as_posix())
                if not rel or rel == ".":
                    continue
                target = root / rel
                if target.is_symlink() or not target.is_file():
                    continue
                resolved = target.resolve(strict=True)
                resolved.relative_to(root_resolved)
        except (OSError, RuntimeError, ValueError):
            continue
        if not rel or rel.startswith("/") or ".." in PurePosixPath(rel).parts:
            continue
        if rel not in seen:
            seen.add(rel)
            kept.append(rel)
        if len(kept) >= max(0, int(limit)):
            return kept
    if kept:
        return kept
    skipped_dirs = {".git", "__pycache__", ".venv", "venv", "node_modules",
                    ".mypy_cache", ".pytest_cache", ".ruff_cache"}
    scanned: list[str] = []
    try:
        for current, dirs, names in os.walk(root_resolved):
            dirs[:] = sorted(d for d in dirs if d not in skipped_dirs and not (Path(current) / d).is_symlink())
            for name in sorted(names):
                path = Path(current) / name
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if not stat.S_ISREG(info.st_mode) or path.is_symlink():
                    continue
                rel = path.relative_to(root_resolved).as_posix()
                if len(rel) > 200:
                    continue
                scanned.append(rel)
                if len(scanned) >= max(0, int(limit)):
                    return scanned
    except OSError:
        return []
    return scanned


def _repo_relative_path(file_text: str, repo_root, work=None) -> str:
    """Normalize a traceback path to a safe repo-relative POSIX path."""
    text = str(file_text or "").replace("\\", "/")
    if not text:
        return ""
    candidate = Path(text)
    for root in (repo_root, work):
        if root is None:
            continue
        try:
            root_path = Path(root)
            if candidate.is_absolute():
                rel = candidate.resolve().relative_to(root_path.resolve()).as_posix()
            else:
                pure = PurePosixPath(text)
                if any(part == ".." for part in pure.parts):
                    continue
                rel = _strip_dot_prefix(pure.as_posix())
            if rel and rel != "." and not rel.startswith("/") and ".." not in PurePosixPath(rel).parts:
                return rel
        except (OSError, RuntimeError, ValueError):
            continue
    return PurePosixPath(text).name


def _real_unittest_passed(output: str, returncode) -> tuple[bool, int]:
    text = _ANSI_RE.sub("", str(output or ""))
    ran_match = None
    for ran_match in _RAN_RE.finditer(text):
        pass
    ran = int(ran_match.group(1)) if ran_match is not None else 0
    passed = bool(
        returncode == 0 and ran >= 1 and _OK_RE.search(text)
        and not _FAILED_RE.search(text)
    )
    return passed, ran


def _test_run_target(base, test_id: str) -> tuple[Path, dict]:
    base_path = Path(base)
    if (base_path / "tests").is_dir():
        cwd = base_path
    elif (base_path / "naroth" / "tests").is_dir():
        cwd = base_path / "naroth"
    else:
        cwd = base_path
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    existing = env.get("PYTHONPATH", "")
    # Drop Naroth's own installation path (and other packages carrying a
    # regular ``tests`` package) so a repository's namespace ``tests``
    # directory is not shadowed.
    if existing:
        kept = []
        try:
            naroth_root = Path(__file__).resolve().parents[1]
        except (OSError, ValueError, RuntimeError):
            naroth_root = None
        work_tests = Path(base_path) / "tests"
        namespace_tests = work_tests.is_dir() and not (work_tests / "__init__.py").is_file()
        for entry in existing.split(os.pathsep):
            if not entry:
                continue
            try:
                resolved = Path(entry).resolve()
            except (OSError, ValueError, RuntimeError):
                kept.append(entry)
                continue
            if naroth_root is not None and resolved == naroth_root:
                continue
            if namespace_tests and (resolved / "tests" / "__init__.py").is_file():
                continue
            kept.append(entry)
        existing = os.pathsep.join(kept)
    roots = [str(cwd), str(base_path)]
    env["PYTHONPATH"] = os.pathsep.join(roots + ([existing] if existing else []))
    return cwd, env


def _run_unittest_targets(base, targets: list[str]) -> tuple[bool, str]:
    """Run named unittest targets under ``base`` and report a real pass."""
    if not targets:
        return False, "no runnable unittest target"
    cwd, env = _test_run_target(base, targets[0])
    argv = [sys.executable, "-B", "-m", "unittest", "-q", *targets]
    try:
        proc = subprocess.run(
            argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=PROBE_TIMEOUT, check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return False, "could not run test: " + _clean_text(exc, 120)
    output = (proc.stdout or "") + (proc.stderr or "")
    passed, _ran = _real_unittest_passed(output, proc.returncode)
    return passed, output


_COUNT_RUNNER = """
import functools
import importlib
import io
import json
import os
import sys
import types
import unittest

out_path = sys.argv[1]
module_name = sys.argv[2]
function_name = sys.argv[3]
targets = sys.argv[4:]
counter_path = os.environ.get("NAROTH_CALL_COUNT_FILE", "")
site_dir = os.environ.get("NAROTH_CALL_SITE_DIR", "")
error = ""
output = ""
ok = False
ran = 0
count = 0
module = None
original = None
replaced = False


def _bump():
    fd = os.open(counter_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, b"1")
    finally:
        os.close(fd)


def _bump_wrapper(real):
    @functools.wraps(real)
    def wrapper(*args, **kwargs):
        _bump()
        return real(*args, **kwargs)
    return wrapper


def _load_module():
    names = []
    if not module_name.startswith("naroth_cli."):
        names.append("naroth_cli." + module_name)
    names.append(module_name)
    failures = []
    for name in names:
        try:
            return importlib.import_module(name), ""
        except Exception as exc:
            failures.append(name + ": " + type(exc).__name__)
    return None, "could not import " + module_name + " (" + "; ".join(failures) + ")"


try:
    module, error = _load_module()
    if module is not None:
        try:
            original = getattr(module, function_name)
        except AttributeError:
            error = (
                "target function " + function_name + " is missing from module "
                + str(module.__name__)
            )
        else:
            if not isinstance(original, types.FunctionType):
                error = (
                    "target " + function_name + " is not a Python function "
                    "(built-in or C function); cannot replace it"
                )
            elif not counter_path:
                error = "call counter file is not set"
            else:
                try:
                    setattr(module, function_name, _bump_wrapper(original))
                    replaced = True
                except Exception as exc:
                    error = "could not replace " + function_name + ": " + type(exc).__name__
    if not error:
        if site_dir:
            os.environ["NAROTH_CALL_COUNT_FILE"] = counter_path
            os.environ["NAROTH_CALL_MODULE"] = str(module.__name__)
            os.environ["NAROTH_CALL_FUNCTION"] = function_name
            old_path = os.environ.get("PYTHONPATH", "")
            os.environ["PYTHONPATH"] = site_dir + (
                os.pathsep + old_path if old_path else ""
            )
        try:
            suite = unittest.defaultTestLoader.loadTestsFromNames(targets)
        except BaseException as exc:
            error = "could not load test: " + type(exc).__name__ + ": " + str(exc)
        else:
            try:
                os.unlink(counter_path)
            except OSError:
                pass
            stream = io.StringIO()
            try:
                result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
            except BaseException as exc:
                output = type(exc).__name__ + ": " + str(exc)
                ok = False
                ran = 0
            else:
                ok = bool(result.wasSuccessful())
                ran = int(result.testsRun)
                output = stream.getvalue()
            try:
                count = int(os.path.getsize(counter_path))
            except OSError:
                count = 0
finally:
    if replaced and module is not None:
        try:
            setattr(module, function_name, original)
        except Exception:
            pass
    if counter_path:
        try:
            count = int(os.path.getsize(counter_path))
        except OSError:
            count = 0
with open(out_path, "w", encoding="utf-8") as handle:
    json.dump({
        "ok": ok,
        "ran": ran,
        "count": count,
        "error": error,
        "output": output[-2000:],
    }, handle)
"""

_COUNT_SITE = """
import functools
import importlib
import os
import types

_counter = os.environ.get("NAROTH_CALL_COUNT_FILE", "")
_module_name = os.environ.get("NAROTH_CALL_MODULE", "")
_function_name = os.environ.get("NAROTH_CALL_FUNCTION", "")


def _bump():
    fd = os.open(_counter, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, b"1")
    finally:
        os.close(fd)


def _install():
    if not (_counter and _module_name and _function_name):
        return
    try:
        module = importlib.import_module(_module_name)
        original = getattr(module, _function_name)
    except Exception:
        return
    if not isinstance(original, types.FunctionType):
        return

    @functools.wraps(original)
    def wrapper(*args, **kwargs):
        _bump()
        return original(*args, **kwargs)

    try:
        setattr(module, _function_name, wrapper)
    except Exception:
        return


_install()
"""


def _run_unittest_count(base, targets: list[str], module_name: str,
                        function_name: str) -> tuple[dict | None, str]:
    """Run passing targets with the target function wrapped and count calls."""
    if not targets:
        return None, "no runnable unittest target"
    cwd, env = _test_run_target(base, targets[0])
    try:
        with tempfile.TemporaryDirectory(prefix="naroth-count-") as tmp:
            tmp_path = Path(tmp)
            out_path = tmp_path / "count.json"
            counter_path = tmp_path / "calls"
            site_dir = tmp_path / "site"
            site_dir.mkdir()
            (site_dir / "sitecustomize.py").write_text(_COUNT_SITE, encoding="utf-8")
            env["NAROTH_CALL_COUNT_FILE"] = str(counter_path)
            env["NAROTH_CALL_SITE_DIR"] = str(site_dir)
            argv = [
                sys.executable, "-B", "-c", _COUNT_RUNNER, str(out_path),
                module_name, function_name, *targets,
            ]
            proc = subprocess.run(
                argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                timeout=PROBE_TIMEOUT, check=False,
            )
            if proc.returncode != 0:
                return None, "call-count subprocess exited with " + str(proc.returncode)
            data = json.loads(out_path.read_text(encoding="utf-8"))
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as exc:
        return None, "could not count test calls: " + _clean_text(exc, 120)
    if type(data) is not dict:
        return None, "call count returned no data"
    raw_ran = data.get("ran")
    raw_count = data.get("count")
    if (isinstance(raw_ran, bool) or not isinstance(raw_ran, int)
            or isinstance(raw_count, bool) or not isinstance(raw_count, int)):
        return None, "call count returned invalid data"
    error = data.get("error")
    output = data.get("output")
    return {
        "ok": data.get("ok") is True,
        "ran": raw_ran,
        "count": max(0, raw_count),
        "error": _clean_text(error, 160) if isinstance(error, str) else "",
        "output": output if isinstance(output, str) else "",
    }, ""


def _probe_failing_test(base, test_id: str) -> tuple[bool, str]:
    if not test_id:
        return True, "no unittest name was parsed for this failure"
    passed, output = _run_unittest_targets(base, [test_id])
    if passed:
        return False, f"unittest target {test_id} now passes"
    text = _clean_text(output, 160)
    return True, f"unittest target {test_id} still fails" + (": " + text if text else "")


def _parse_failure_header(rest: str) -> tuple[str, str]:
    """Return (test_method_function_name, full_test_id) from a FAIL header."""
    match = re.match(r"^(\S+)(?:\s+\(([^)]*)\))?\s*$", rest.strip())
    if not match:
        return "", ""
    method = match.group(1)
    qual = (match.group(2) or "").strip()
    if not method:
        return "", ""
    if not qual:
        full = method
    elif qual == method or qual.endswith("." + method):
        full = qual
    else:
        full = qual + "." + method
    if "." in method:
        method = method.rsplit(".", 1)[-1]
    return method, full


def _parse_failure_block(kind: str, header: str, lines: list[str]) -> dict | None:
    method, test_id = _parse_failure_header(header)
    if not method:
        return None
    frames = []
    for index, line in enumerate(lines):
        frame = _FRAME_RE.match(line)
        if frame:
            frames.append((index, frame.group("file"), int(frame.group("line"))))
    file_text = ""
    line_no = 0
    code_line = ""
    error_line = ""
    if frames:
        frame_index, file_text, line_no = frames[-1]
        for follow in lines[frame_index + 1:]:
            stripped = follow.strip()
            if not stripped:
                continue
            if stripped.startswith("Traceback (most recent call last):"):
                continue
            if _FRAME_RE.match(follow):
                continue
            if follow[:1].isspace() and not code_line:
                code_line = stripped
                continue
            error_line = stripped
            break
    if not error_line:
        for line in reversed(lines):
            stripped = line.strip()
            if stripped and not set(stripped) <= {"-", "="} and not _FRAME_RE.match(line):
                error_line = stripped
                break
    assertion = _clean_text(code_line or error_line or kind, 240)
    return {
        "kind": kind,
        "function_name": method,
        "test_id": test_id,
        "traceback_file": file_text,
        "traceback_line": line_no,
        "failing_assertion": assertion,
        "error_line": _clean_text(error_line, 240),
    }


def _parse_failure_blocks(test_output: str) -> list[dict]:
    text = _ANSI_RE.sub("", str(test_output or ""))
    lines = text.splitlines()
    blocks: list[dict] = []
    index = 0
    while index < len(lines):
        header = _HEADER_RE.match(lines[index])
        if not header:
            index += 1
            continue
        kind = header.group(1)
        header_rest = header.group(2)
        body: list[str] = []
        index += 1
        while index < len(lines):
            if _HEADER_RE.match(lines[index]):
                break
            body.append(lines[index])
            index += 1
        # Drop the trailing separator before the next block.
        while body and set(body[-1].strip()) in ({"="}, {"-"}, set()) and body[-1].strip():
            body.pop()
        parsed = _parse_failure_block(kind, header_rest, body)
        if parsed is not None:
            blocks.append(parsed)
    return blocks


def _failing_probe(test_id: str):
    def probe(base):
        return _probe_failing_test(base, test_id)
    return probe


def mine_failing_tests(test_output, repo_root, work) -> list[dict]:
    """Parse unittest FAIL/ERROR blocks into test-failure gap dictionaries."""
    root = Path(repo_root)
    work_path = Path(work) if work is not None else None
    gaps: list[dict] = []
    seen: set[str] = set()
    for block in _parse_failure_blocks(test_output):
        rel_file = _repo_relative_path(block["traceback_file"], root, work_path)
        function_name = block["function_name"]
        assertion = block["failing_assertion"]
        gap_id = _hash_id("test-failure-", rel_file, function_name, assertion)
        if gap_id in seen:
            continue
        seen.add(gap_id)
        goal = f"Fix the failing test {function_name} in {rel_file or 'the test suite'}."
        gaps.append({
            "id": gap_id,
            "source": "test_failure",
            "file": rel_file,
            "function_name": function_name,
            "failing_assertion": assertion,
            "traceback_line": int(block["traceback_line"]),
            "goal": goal[:200],
            "strategy": "fix-failing-test",
            "probe": _failing_probe(block["test_id"]),
            "test_id": block["test_id"],
        })
    return gaps


def _is_display_expr(node, display_names: set[str]) -> bool:
    if node is None:
        return True
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (str, bytes)) or node.value is None
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.Name):
        return node.id in display_names
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_display_expr(item, display_names) for item in node.elts)
    if isinstance(node, ast.Dict):
        return all(
            _is_display_expr(key, display_names) and _is_display_expr(value, display_names)
            for key, value in zip(node.keys, node.values) if key is not None
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        if _is_display_expr(node.left, display_names) and _is_display_expr(node.right, display_names):
            return True
        if isinstance(node.op, ast.Mod) and isinstance(node.left, (ast.Constant, ast.JoinedStr)):
            return True
        if isinstance(node.op, ast.Add):
            def text_part(part):
                if isinstance(part, (ast.Constant, ast.JoinedStr)):
                    return _is_display_expr(part, display_names)
                if isinstance(part, ast.Name):
                    return True
                return _is_display_expr(part, display_names)
            if (isinstance(node.left, (ast.Constant, ast.JoinedStr)) and text_part(node.right)):
                return True
            if (isinstance(node.right, (ast.Constant, ast.JoinedStr)) and text_part(node.left)):
                return True
        return False
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return False
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name):
            return func.id in {"str", "repr", "format", "chr", "ord"} or func.id in display_names
        if isinstance(func, ast.Attribute):
            if func.attr in {"format", "join", "strip", "lstrip", "rstrip", "replace",
                             "upper", "lower", "casefold", "title", "capitalize",
                             "ljust", "rjust", "center", "zfill", "splitlines",
                             "split", "encode", "removeprefix", "removesuffix"}:
                receiver_is_display = (
                    func.value.id in display_names
                    if isinstance(func.value, ast.Name)
                    else isinstance(func.value, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Call, ast.Attribute))
                )
                return receiver_is_display
            if func.attr in {"append", "extend"}:
                return False
        return False
    if isinstance(node, ast.Attribute):
        return isinstance(node.value, ast.Name) and node.value.id in display_names
    if isinstance(node, ast.IfExp):
        return _is_display_expr(node.body, display_names) and _is_display_expr(node.orelse, display_names)
    if isinstance(node, ast.Compare):
        return False
    return False


def _is_display_call(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in {"print"}
    if isinstance(func, ast.Attribute):
        if func.attr in {"write", "writelines", "flush"}:
            receiver = func.value
            if isinstance(receiver, ast.Attribute) and isinstance(receiver.value, ast.Name):
                return receiver.value.id in {"sys", "stdout", "stderr", "out"}
            return isinstance(receiver, ast.Name) and receiver.id in {"stdout", "stderr", "out", "stream"}
        if func.attr in {"_out", "_write", "_emit", "_print", "append", "extend", "add"}:
            return True
    return False


def _display_targets(target, display_names: set[str]) -> bool:
    if isinstance(target, ast.Name):
        display_names.add(target.id)
        return True
    if isinstance(target, (ast.Tuple, ast.List)):
        return all(_display_targets(item, display_names) for item in target.elts)
    return False


def _is_display_statement(stmt, display_names: set[str]) -> bool:
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Expr):
        value = stmt.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return True
        if isinstance(value, ast.Call):
            if _is_display_call(value):
                return True
            if isinstance(value.func, ast.Attribute) and value.func.attr in {"append", "extend", "add"}:
                receiver = value.func.value
                receiver_name = receiver.id if isinstance(receiver, ast.Name) else ""
                if not receiver_name or receiver_name in display_names or receiver_name in {"lines", "parts", "rows", "out"}:
                    if receiver_name:
                        display_names.add(receiver_name)
                    return all(_is_display_expr(arg, display_names) for arg in value.args)
        return False
    if isinstance(stmt, ast.Assign):
        if not all(_display_targets(target, display_names) for target in stmt.targets):
            return False
        return _is_display_expr(stmt.value, display_names)
    if isinstance(stmt, ast.AnnAssign):
        if stmt.value is None:
            return True
        return _display_targets(stmt.target, display_names) and _is_display_expr(stmt.value, display_names)
    if isinstance(stmt, ast.AugAssign):
        return _is_display_expr(stmt.value, display_names)
    if isinstance(stmt, ast.Return):
        return stmt.value is None or _is_display_expr(stmt.value, display_names)
    if isinstance(stmt, ast.If):
        return (all(_is_display_statement(item, display_names) for item in stmt.body)
                and all(_is_display_statement(item, display_names) for item in stmt.orelse))
    if isinstance(stmt, (ast.For, ast.AsyncFor)):
        if isinstance(stmt.target, ast.Name):
            display_names.add(stmt.target.id)
        return all(_is_display_statement(item, display_names) for item in stmt.body)
    if isinstance(stmt, ast.While):
        return all(_is_display_statement(item, display_names) for item in stmt.body)
    if isinstance(stmt, ast.Try):
        return (all(_is_display_statement(item, display_names) for item in stmt.body)
                and all(_is_display_statement(item, display_names)
                        for handler in stmt.handlers for item in handler.body))
    if isinstance(stmt, ast.With):
        return all(_is_display_statement(item, display_names) for item in stmt.body)
    return False


def _is_pure_display_wrapper(node: ast.AST) -> bool:
    body = list(getattr(node, "body", []) or [])
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    if not body:
        return False
    display_names: set[str] = set()
    return all(_is_display_statement(stmt, display_names) for stmt in body)


def _find_function(tree: ast.AST, function_name: str):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            return node
    return None


def _find_untested_file(repo_root: Path, module_name: str) -> tuple[Path | None, str]:
    filename = module_name if module_name.endswith(".py") else module_name + ".py"
    for folder in (repo_root / "naroth" / "naroth_cli", repo_root / "naroth_cli",
                   repo_root / "naroth", repo_root):
        candidate = folder / filename
        try:
            info = candidate.lstat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and not candidate.is_symlink():
            try:
                rel = candidate.relative_to(repo_root).as_posix()
            except ValueError:
                rel = filename
            return candidate, rel
    return None, filename


def _function_probe(module_name: str, function_name: str):
    def probe(base):
        return _probe_untested_function(base, module_name, function_name)
    return probe


def _local_module_names(naroth_dir: Path) -> set[str]:
    """Return the regular top-level module names in naroth_dir/naroth_cli."""
    names: set[str] = set()
    try:
        paths = sorted((Path(naroth_dir) / "naroth_cli").glob("*.py"))
    except OSError:
        return names
    for path in paths:
        if path.name == "__init__.py":
            continue
        try:
            info = path.lstat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and not path.is_symlink():
            names.add(path.stem)
    return names


def _module_stem(module_path: str | None, local_modules: set[str] | None) -> str:
    if not module_path:
        return ""
    prefix = "naroth_cli."
    if local_modules is not None:
        if module_path in local_modules:
            return module_path
        if module_path.startswith(prefix):
            rest = module_path[len(prefix):]
            if rest in local_modules:
                return rest
        return ""
    if module_path.startswith(prefix) and "." not in module_path[len(prefix):]:
        return module_path[len(prefix):]
    return module_path if "." not in module_path else ""


_LITERAL_MISSING = object()


def _literal_value(node):
    """Return a literal value for comparisons, or _LITERAL_MISSING."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = _literal_value(node.operand)
        if isinstance(inner, (int, float, complex)) and not isinstance(inner, bool):
            return -inner if isinstance(node.op, ast.USub) else +inner
        return _LITERAL_MISSING
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = [_literal_value(item) for item in node.elts]
        if any(item is _LITERAL_MISSING for item in items):
            return _LITERAL_MISSING
        try:
            if isinstance(node, ast.Tuple):
                return tuple(items)
            if isinstance(node, ast.List):
                return list(items)
            return set(items)
        except TypeError:
            return _LITERAL_MISSING
    return _LITERAL_MISSING


def _compare_literals(left, op, right) -> bool | None:
    """Return the truth value of one literal comparison, or None."""
    try:
        if isinstance(op, ast.Eq):
            return left == right
        if isinstance(op, ast.NotEq):
            return left != right
        if isinstance(op, ast.Lt):
            return left < right
        if isinstance(op, ast.LtE):
            return left <= right
        if isinstance(op, ast.Gt):
            return left > right
        if isinstance(op, ast.GtE):
            return left >= right
        if isinstance(op, ast.Is):
            return left is right
        if isinstance(op, ast.IsNot):
            return left is not right
        if isinstance(op, ast.In):
            return left in right
        if isinstance(op, ast.NotIn):
            return left not in right
    except TypeError:
        return None
    return None


def _constant_bool(node) -> bool | None:
    """Return a literal condition value, or None when it is not static."""
    if isinstance(node, ast.Constant):
        return bool(node.value)
    if isinstance(node, ast.Compare):
        left = _literal_value(node.left)
        if left is _LITERAL_MISSING:
            return None
        for op, comparator in zip(node.ops, node.comparators):
            right = _literal_value(comparator)
            if right is _LITERAL_MISSING:
                return None
            ok = _compare_literals(left, op, right)
            if ok is None:
                return None
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        inner = _constant_bool(node.operand)
        return None if inner is None else not inner
    if isinstance(node, ast.BoolOp):
        values = [_constant_bool(value) for value in node.values]
        if isinstance(node.op, ast.And):
            if any(value is False for value in values):
                return False
            return True if all(value is True for value in values) else None
        if any(value is True for value in values):
            return True
        return False if all(value is False for value in values) else None
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        items = node.keys if isinstance(node, ast.Dict) else node.elts
        return bool(items)
    return None


def _empty_iterable(node) -> bool:
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        items = node.keys if isinstance(node, ast.Dict) else node.elts
        return not items
    return isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)) \
        and not node.value


def _iter_block(statements, nested=False):
    """Yield runtime nodes for one block; later statements after an exit skip."""
    for stmt in statements:
        yield from _iter_runtime_nodes(stmt, nested=nested)
        if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            break


def _iter_runtime_nodes(node, nested=False):
    """Yield nodes that can run in a test body.

    Literal-dead branches are skipped.  Statements after a direct return,
    raise, break, or continue in the same block cannot run.  Nested ``def``
    and ``lambda`` bodies are entered only when ``nested`` is true; the probe
    candidate finder uses that so thread and subprocess targets can be named
    while the counted run decides whether the function really ran.  All
    branches of an unknown condition can run.
    """
    if node is None:
        return
    if isinstance(node, ast.Lambda):
        if nested:
            yield node
            yield from _iter_runtime_nodes(node.body, nested=True)
        for default in node.args.defaults:
            yield from _iter_runtime_nodes(default, nested=nested)
        for default in node.args.kw_defaults:
            yield from _iter_runtime_nodes(default, nested=nested)
        return
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        yield node
        for decorator in node.decorator_list:
            yield from _iter_runtime_nodes(decorator, nested=nested)
        for default in node.args.defaults:
            yield from _iter_runtime_nodes(default, nested=nested)
        for default in node.args.kw_defaults:
            yield from _iter_runtime_nodes(default, nested=nested)
        if nested:
            yield from _iter_block(node.body, nested=True)
        return
    if isinstance(node, ast.If):
        yield node
        yield from _iter_runtime_nodes(node.test, nested=nested)
        condition = _constant_bool(node.test)
        if condition is not False:
            yield from _iter_block(node.body, nested=nested)
        if condition is not True:
            yield from _iter_block(node.orelse, nested=nested)
        return
    if isinstance(node, ast.IfExp):
        yield node
        yield from _iter_runtime_nodes(node.test, nested=nested)
        condition = _constant_bool(node.test)
        if condition is not False:
            yield from _iter_runtime_nodes(node.body, nested=nested)
        if condition is not True:
            yield from _iter_runtime_nodes(node.orelse, nested=nested)
        return
    if isinstance(node, ast.While):
        yield node
        yield from _iter_runtime_nodes(node.test, nested=nested)
        if _constant_bool(node.test) is not False:
            yield from _iter_block(node.body, nested=nested)
        yield from _iter_block(node.orelse, nested=nested)
        return
    if isinstance(node, (ast.For, ast.AsyncFor)):
        yield node
        yield from _iter_runtime_nodes(node.iter, nested=nested)
        yield from _iter_runtime_nodes(node.target, nested=nested)
        if not _empty_iterable(node.iter):
            yield from _iter_block(node.body, nested=nested)
        yield from _iter_block(node.orelse, nested=nested)
        return
    if isinstance(node, ast.Try) or isinstance(node, getattr(ast, "TryStar", ())):
        yield node
        yield from _iter_block(node.body, nested=nested)
        for handler in node.handlers:
            yield from _iter_runtime_nodes(handler.type, nested=nested)
            yield from _iter_block(handler.body, nested=nested)
        yield from _iter_block(node.orelse, nested=nested)
        yield from _iter_block(node.finalbody, nested=nested)
        return
    if isinstance(node, (ast.With, ast.AsyncWith)):
        yield node
        for item in node.items:
            yield from _iter_runtime_nodes(item.context_expr, nested=nested)
            yield from _iter_runtime_nodes(item.optional_vars, nested=nested)
        yield from _iter_block(node.body, nested=nested)
        return
    if isinstance(node, ast.ClassDef):
        yield node
        for decorator in node.decorator_list:
            yield from _iter_runtime_nodes(decorator, nested=nested)
        for base in node.bases:
            yield from _iter_runtime_nodes(base, nested=nested)
        for keyword in node.keywords:
            yield from _iter_runtime_nodes(keyword.value, nested=nested)
        yield from _iter_block(node.body, nested=nested)
        return
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _iter_runtime_nodes(child, nested=nested)


def _dotted_name(node) -> tuple[str, ...] | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    parts.reverse()
    return tuple(parts)


def _top_level_writes(node):
    """Yield names bound at module or class level by a statement."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield node.name
        return
    if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        yield node.id
        return
    if isinstance(node, ast.ExceptHandler) and node.name:
        yield node.name
    for child in ast.iter_child_nodes(node):
        yield from _top_level_writes(child)


def _record_import(node, module_imports, function_imports, local_modules):
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.asname:
                module_imports[alias.asname] = alias.name
            else:
                top = alias.name.split(".", 1)[0]
                module_imports[top] = top
        return
    if isinstance(node, ast.ImportFrom) and node.module and not node.level:
        for alias in node.names:
            if alias.name == "*":
                continue
            bound = alias.asname or alias.name
            module_path = node.module + "." + alias.name
            rest = module_path[len("naroth_cli."):] \
                if module_path.startswith("naroth_cli.") else ""
            if local_modules and (module_path in local_modules or rest in local_modules):
                module_imports[bound] = module_path
            else:
                function_imports[bound] = (node.module, alias.name)


def _resolve_func(func, module_imports, function_imports, shadowed, self_modules):
    """Return (function, module) only when the receiver resolves to a module."""
    if isinstance(func, ast.Name):
        if func.id in shadowed:
            return None
        target = function_imports.get(func.id)
        if target is None:
            return None
        module_path, function_name = target
        return function_name, module_path
    if not isinstance(func, ast.Attribute):
        return None
    chain = _dotted_name(func.value)
    if chain is None or chain[0] in shadowed:
        return None
    if chain[0] == "self":
        if not self_modules or len(chain) < 2:
            return None
        base = self_modules.get(chain[1])
        if not base:
            return None
        module_path = base if len(chain) == 2 else base + "." + ".".join(chain[2:])
        return func.attr, module_path
    base = module_imports.get(chain[0])
    if not base:
        return None
    module_path = base if len(chain) == 1 else base + "." + ".".join(chain[1:])
    return func.attr, module_path


def _resolve_call(call, module_imports, function_imports, shadowed, self_modules):
    """Return (function, module) only when the receiver resolves to a module."""
    return _resolve_func(
        call.func, module_imports, function_imports, shadowed, self_modules,
    )


def _resolve_reference(node, module_imports, function_imports, shadowed, self_modules):
    """Return (function, module) when a live value reference names a module function."""
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return None
    if not isinstance(node.ctx, ast.Load):
        return None
    return _resolve_func(
        node, module_imports, function_imports, shadowed, self_modules,
    )


def _function_shadowed(func_node) -> set[str]:
    """Return names bound in a function scope, excluding imports."""
    names: set[str] = set()
    arguments = list(func_node.args.posonlyargs) + list(func_node.args.args) \
        + list(func_node.args.kwonlyargs)
    if func_node.args.vararg:
        arguments.append(func_node.args.vararg)
    if func_node.args.kwarg:
        arguments.append(func_node.args.kwarg)
    for arg in arguments:
        if arg.arg not in ("self", "cls"):
            names.add(arg.arg)

    def walk(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            return
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp,
                             ast.DictComp, ast.GeneratorExp)):
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
            return
        if isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in func_node.body:
        walk(stmt)
    return names


def _self_module_attrs(class_node, module_imports, local_modules):
    """Map ``self.<name>`` attributes assigned to imported modules."""
    values: dict[str, set[str | None]] = {}
    methods: set[str] = set()

    def resolve(value, mods, shadowed):
        chain = _dotted_name(value)
        if not chain or chain[0] in shadowed:
            return None
        base = mods.get(chain[0])
        if not base:
            return None
        return base if len(chain) == 1 else base + "." + ".".join(chain[1:])

    def bind(target, path, mods, shadowed):
        values.setdefault(target, set()).add(path)
        if path:
            mods[target] = path
            shadowed.discard(target)
        else:
            mods.pop(target, None)
            shadowed.add(target)

    class_mods = dict(module_imports)
    class_funcs: dict = {}
    class_shadowed: set[str] = set()
    for stmt in class_node.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            _record_import(stmt, class_mods, class_funcs, local_modules)
            for alias in stmt.names:
                if alias.name != "*":
                    bound = alias.asname or (alias.name.split(".", 1)[0]
                                             if isinstance(stmt, ast.Import) else alias.name)
                    class_shadowed.discard(bound)
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods.add(stmt.name)
            class_mods.pop(stmt.name, None)
            class_shadowed.add(stmt.name)
            local_mods = dict(module_imports)
            local_funcs: dict = {}
            local_shadowed = _function_shadowed(stmt)
            nodes = list(_iter_block(stmt.body))
            for node in nodes:
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    _record_import(node, local_mods, local_funcs, local_modules)
            for node in nodes:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        if (isinstance(target, ast.Attribute)
                                and isinstance(target.value, ast.Name)
                                and target.value.id == "self"
                                and "self" not in local_shadowed
                                and node.value is not None):
                            values.setdefault(target.attr, set()).add(
                                resolve(node.value, local_mods, local_shadowed))
            continue
        if isinstance(stmt, ast.Assign):
            path = resolve(stmt.value, class_mods, class_shadowed)
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    bind(target.id, path, class_mods, class_shadowed)
            continue
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) \
                and stmt.value is not None:
            bind(stmt.target.id, resolve(stmt.value, class_mods, class_shadowed),
                 class_mods, class_shadowed)
            continue
        if isinstance(stmt, ast.ClassDef):
            class_mods.pop(stmt.name, None)
            class_shadowed.add(stmt.name)
            continue
        for name in _top_level_writes(stmt):
            class_mods.pop(name, None)
            class_shadowed.add(name)
    attrs: dict[str, str | None] = {}
    for attr, found in values.items():
        attrs[attr] = next(iter(found)) if len(found) == 1 else None
    for method in methods:
        attrs[method] = None
    return attrs


def _test_file_paths(naroth_dir: Path) -> list[Path]:
    """Return deterministic, regular test_*.py files in naroth_dir/tests."""
    tests_dir = naroth_dir / "tests"
    try:
        entries = sorted(tests_dir.iterdir(), key=lambda path: path.name)
    except OSError:
        return []
    files: list[Path] = []
    for path in entries:
        if not path.name.startswith("test_") or not path.name.endswith(".py"):
            continue
        try:
            info = path.lstat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_size <= MAX_TEST_FILE_BYTES:
            files.append(path)
    return files


def _test_module_name(path: Path, naroth_dir: Path) -> str:
    try:
        rel = path.relative_to(naroth_dir).with_suffix("")
        parts = list(rel.parts)
        if parts and all(part.isidentifier() for part in parts):
            return ".".join(parts)
    except (OSError, ValueError):
        pass
    return path.stem


def _embedded_sites(source: str, local_modules) -> list[tuple[str, str]]:
    """Return (function, module) pairs called or named in embedded Python text."""
    if not source or len(source) > 10000:
        return []
    try:
        tree = ast.parse(source, filename="<embedded>")
    except (SyntaxError, ValueError, RecursionError):
        return []
    module_imports: dict[str, str] = {}
    function_imports: dict[str, tuple[str, str]] = {}
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            _record_import(stmt, module_imports, function_imports, local_modules)
            continue
        value = None
        targets: list[ast.Name] = []
        if isinstance(stmt, ast.Assign):
            value = stmt.value
            targets = [target for target in stmt.targets if isinstance(target, ast.Name)]
        elif (isinstance(stmt, ast.AnnAssign) and stmt.value is not None
                and isinstance(stmt.target, ast.Name)):
            value = stmt.value
            targets = [stmt.target]
        kept = None
        if value is not None:
            chain = _dotted_name(value)
            if chain and chain[0] in module_imports:
                kept = module_imports[chain[0]]
                if len(chain) > 1:
                    kept = kept + "." + ".".join(chain[1:])
        for name in _top_level_writes(stmt):
            module_imports.pop(name, None)
            function_imports.pop(name, None)
        if kept and targets:
            for target in targets:
                module_imports[target.id] = kept
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    shadowed: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            resolved = _resolve_call(node, module_imports, function_imports,
                                     shadowed, None)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            resolved = _resolve_reference(node, module_imports, function_imports,
                                          shadowed, None)
        else:
            continue
        if resolved is None:
            continue
        name, module_path = resolved
        if not name or not module_path or (name, module_path) in seen:
            continue
        seen.add((name, module_path))
        found.append((name, module_path))
    return found


def _calls_in_tree(tree, text: str, label: str, module_name: str,
                   local_modules=None, include_nested=False,
                   include_refs=False, scan_strings=False) -> list[dict]:
    lines = text.splitlines()
    sites: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    module_imports: dict[str, str] = {}
    function_imports: dict[str, tuple[str, str]] = {}
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            _record_import(stmt, module_imports, function_imports, local_modules)
            continue
        value = None
        targets: list[ast.Name] = []
        if isinstance(stmt, ast.Assign):
            value = stmt.value
            targets = [target for target in stmt.targets if isinstance(target, ast.Name)]
        elif (isinstance(stmt, ast.AnnAssign) and stmt.value is not None
                and isinstance(stmt.target, ast.Name)):
            value = stmt.value
            targets = [stmt.target]
        kept = None
        if value is not None:
            chain = _dotted_name(value)
            if chain and chain[0] in module_imports:
                kept = module_imports[chain[0]]
                if len(chain) > 1:
                    kept = kept + "." + ".".join(chain[1:])
        for name in _top_level_writes(stmt):
            module_imports.pop(name, None)
            function_imports.pop(name, None)
        if kept and targets:
            for target in targets:
                module_imports[target.id] = kept

    def scan_test(node, classes, self_modules):
        qual = ".".join(classes + [node.name])
        test_id = module_name + "." + qual if module_name else qual
        mods = dict(module_imports)
        funcs = dict(function_imports)
        shadowed: set[str] = set()
        arguments = list(node.args.posonlyargs) + list(node.args.args) \
            + list(node.args.kwonlyargs)
        if node.args.vararg:
            arguments.append(node.args.vararg)
        if node.args.kwarg:
            arguments.append(node.args.kwarg)
        for arg in arguments:
            if arg.arg not in ("self", "cls"):
                shadowed.add(arg.arg)
        nodes = list(_iter_block(node.body))
        for sub in nodes:
            if isinstance(sub, (ast.Import, ast.ImportFrom)):
                _record_import(sub, mods, funcs, local_modules)
            elif isinstance(sub, ast.Name) and isinstance(sub.ctx, (ast.Store, ast.Del)):
                shadowed.add(sub.id)
            elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                shadowed.add(sub.name)
        candidate_nodes = nodes
        if include_nested:
            candidate_nodes = list(_iter_block(node.body, nested=True))
            for sub in candidate_nodes:
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    _record_import(sub, mods, funcs, local_modules)

        def record_site(resolved, line_no):
            if resolved is None:
                return
            name, module_path = resolved
            stem = _module_stem(module_path, local_modules)
            if not name or not stem or (stem, name, test_id) in seen:
                return
            seen.add((stem, name, test_id))
            line_text = lines[line_no - 1].strip() if 0 < line_no <= len(lines) else ""
            sites.append({
                "name": name,
                "module": stem,
                "file": label,
                "line": line_no,
                "test_id": test_id,
                "source": _clean_text(line_text, 120),
            })

        for sub in candidate_nodes:
            if isinstance(sub, ast.Call):
                resolved = _resolve_call(sub, mods, funcs, shadowed, self_modules)
            elif include_refs and isinstance(sub, (ast.Name, ast.Attribute)):
                resolved = _resolve_reference(sub, mods, funcs, shadowed, self_modules)
            else:
                continue
            record_site(resolved, int(getattr(sub, "lineno", 0) or 0))
        if scan_strings:
            for sub in candidate_nodes:
                if not (isinstance(sub, ast.Constant) and isinstance(sub.value, str)):
                    continue
                if "(" not in sub.value or len(sub.value) > 10000:
                    continue
                line_no = int(getattr(sub, "lineno", 0) or 0)
                for name, module_path in _embedded_sites(sub.value, local_modules):
                    record_site((name, module_path), line_no)

    def visit(node, classes, self_modules=None):
        if isinstance(node, ast.ClassDef):
            own_modules = _self_module_attrs(node, module_imports, local_modules)
            for child in node.body:
                visit(child, classes + [node.name], own_modules)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                scan_test(node, classes, self_modules)
            return
        for child in ast.iter_child_nodes(node):
            visit(child, classes, self_modules)

    visit(tree, [])
    return sites


def _calls_in_test_file(path: Path, naroth_dir: Path, include_nested=False,
                        include_refs=False, scan_strings=False) -> list[dict]:
    """Return calls made inside test_* method bodies of one test file."""
    try:
        raw = path.read_bytes()
    except OSError:
        return []
    if b"\x00" in raw:
        return []
    text = raw.decode("utf-8", "replace")
    try:
        tree = ast.parse(text, filename=path.name)
    except (SyntaxError, ValueError, RecursionError):
        return []
    try:
        label = path.relative_to(naroth_dir).as_posix()
    except ValueError:
        label = path.name
    try:
        return _calls_in_tree(
            tree, text, label, _test_module_name(path, naroth_dir),
            _local_module_names(naroth_dir), include_nested=include_nested,
            include_refs=include_refs, scan_strings=scan_strings,
        )
    except RecursionError:
        return []


def test_call_sites(naroth_dir) -> list[dict]:
    """Return candidate module-function sites in test_* methods of tests/test_*.py.

    Candidates include nested scopes, live function references, and embedded
    Python text.  The counted run decides whether the function really ran.
    """
    base = Path(naroth_dir)
    sites: list[dict] = []
    for path in _test_file_paths(base):
        sites.extend(_calls_in_test_file(
            path, base, include_nested=True, include_refs=True, scan_strings=True,
        ))
    return sites


def called_functions(naroth_dir, own_file=None, own_tree=None) -> set[tuple[str, str]]:
    """Return (module, function) pairs really called in test method bodies.

    When ``own_file`` and its already-parsed ``own_tree`` are passed, that file
    is not parsed a second time.
    """
    base = Path(naroth_dir)
    local_modules = _local_module_names(base)
    found: set[tuple[str, str]] = set()
    skip = None
    if own_file is not None and own_tree is not None:
        try:
            skip = Path(own_file).resolve()
        except OSError:
            skip = None
    for path in _test_file_paths(base):
        if skip is not None:
            try:
                if path.resolve() == skip:
                    continue
            except OSError:
                pass
        for site in _calls_in_test_file(path, base):
            found.add((site["module"], site["name"]))
    if own_tree is not None and own_file is not None:
        try:
            label = Path(own_file).relative_to(base).as_posix()
        except ValueError:
            label = Path(own_file).name
        module_name = _test_module_name(Path(own_file), base)
        try:
            text = Path(own_file).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        try:
            own_sites = _calls_in_tree(own_tree, text, label, module_name, local_modules)
        except RecursionError:
            own_sites = []
        for site in own_sites:
            found.add((site["module"], site["name"]))
    return found


def called_function_names(naroth_dir, own_file=None, own_tree=None) -> set[str]:
    """Return function names with a real module call in a test method body."""
    return {
        name for _module, name in called_functions(
            naroth_dir, own_file=own_file, own_tree=own_tree,
        )
    }


def _probe_untested_function(base, module_name: str, function_name: str) -> tuple[bool, str]:
    base_path = Path(base)
    naroth_dir = None
    for candidate in (base_path, base_path / "naroth"):
        test_file = candidate / "tests" / "test_naroth_cli.py"
        if test_file.is_file() and not test_file.is_symlink():
            naroth_dir = candidate
            break
    if naroth_dir is None:
        return True, "own test file naroth/tests/test_naroth_cli.py is missing"
    target_module = module_name[:-3] if module_name.endswith(".py") else module_name
    if target_module.startswith("naroth_cli."):
        target_module = target_module[len("naroth_cli."):]
    sites = [
        site for site in test_call_sites(naroth_dir)
        if site["name"] == function_name and site["module"] == target_module
    ]
    if not sites:
        return True, f"own test file does not name {function_name} in a test call"
    targets: list[str] = []
    for site in sites:
        if site["test_id"] not in targets:
            targets.append(site["test_id"])
    passed, output = _run_unittest_targets(naroth_dir, targets)
    first = sites[0]
    call_site = f"{first['file']}:{first['line']}"
    if not passed:
        clean_output = _ANSI_RE.sub("", str(output or ""))
        headers = [line.strip() for line in clean_output.splitlines() if _HEADER_RE.match(line)]
        detail = _clean_text(headers[0] if headers else clean_output, 160)
        return True, (
            f"{function_name} is called at {call_site} in {first['test_id']} "
            "but the test did not pass" + (": " + detail if detail else "")
        )
    counted, count_error = _run_unittest_count(
        naroth_dir, targets, target_module, function_name,
    )
    if counted is None:
        return True, (
            f"{function_name} is called at {call_site} in {first['test_id']} "
            "and the test passes but the call-count check did not confirm the call"
            + (": " + count_error if count_error else "")
        )
    if counted["error"]:
        return True, (
            f"{function_name} is called at {call_site} in {first['test_id']} "
            "and the test passes but the call-count wrapper could not replace the target"
            ": " + counted["error"]
        )
    if not counted["ok"] or counted["ran"] < 1:
        clean_output = _ANSI_RE.sub("", counted["output"])
        headers = [line.strip() for line in clean_output.splitlines() if _HEADER_RE.match(line)]
        detail = _clean_text(headers[0] if headers else clean_output, 160)
        return True, (
            f"{function_name} is called at {call_site} in {first['test_id']} "
            "but the test did not pass with the call-count wrapper"
            + (": " + detail if detail else "")
        )
    count = counted["count"]
    if count < 1:
        return True, (
            f"{function_name} is called at {call_site} in {first['test_id']} "
            f"and the test passes but the call-count wrapper saw no call to {function_name}"
        )
    more = "" if len(sites) == 1 else f" (+{len(sites) - 1} more call sites)"
    return False, (
        f"{function_name} is called at {call_site} in {first['test_id']} "
        f"and the test passes with {count} counted call{'s' if count != 1 else ''}{more}"
    )


def scan_untested_functions(inspect_result, repo_root) -> list[dict]:
    """Turn public untested functions into gap dictionaries.

    Private helpers and pure terminal/UI print or display-string wrappers are
    skipped.  The source of the untested list is ``selfdev._inspect_code()``.
    """
    if not isinstance(inspect_result, dict):
        return []
    root = Path(repo_root)
    gaps: list[dict] = []
    seen: set[str] = set()
    file_cache: dict[str, tuple] = {}
    function_cache: dict[Path, dict] = {}
    for label in inspect_result.get("untested") or []:
        if not isinstance(label, str) or "." not in label:
            continue
        module_file, function_name = label.rsplit(".", 1)
        if not function_name or function_name.startswith("_"):
            continue
        module_stem = module_file[:-3] if module_file.endswith(".py") else module_file
        module_stem = module_stem.replace("/", ".").replace("\\", ".")
        gap_id = f"untested:{module_stem}:{function_name}"
        if gap_id in seen:
            continue
        if module_file not in file_cache:
            file_cache[module_file] = _find_untested_file(root, module_file)
        source_path, rel_file = file_cache[module_file]
        if source_path is None:
            continue
        functions = function_cache.get(source_path)
        if functions is None:
            try:
                info = source_path.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
                    functions = {}
                else:
                    text = source_path.read_text(encoding="utf-8", errors="replace")
                    tree = ast.parse(text, filename=source_path.name)
                    functions = {}
                    for item in ast.walk(tree):
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            functions.setdefault(item.name, item)
            except (OSError, SyntaxError, ValueError, RecursionError):
                functions = {}
            function_cache[source_path] = functions
        node = functions.get(function_name)
        if node is None or _is_pure_display_wrapper(node):
            continue
        seen.add(gap_id)
        gaps.append({
            "id": gap_id,
            "source": "untested",
            "file": rel_file,
            "function_name": function_name,
            "goal": f"Add a unit test for {module_stem}.{function_name}.",
            "strategy": "add-unit-test",
            "probe": _function_probe(module_stem, function_name),
        })
    return gaps


def _read_abstention_rows(path: Path) -> list[dict]:
    try:
        info = path.lstat()
    except OSError:
        return []
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return []
    if info.st_size > MAX_ABSTENTION_LINES:
        return []
    try:
        raw = path.read_bytes()
    except OSError:
        return []
    rows: list[dict] = []
    for line in raw.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if type(item) is not dict:
            continue
        task = item.get("task", item.get("task_signature", item.get("signature")))
        signature = normalize_abstention_task(task)
        if not signature:
            continue
        files = []
        raw_files = item.get("files")
        if isinstance(raw_files, list):
            for entry in raw_files:
                if (isinstance(entry, str) and entry and len(entry) <= 200
                        and "\x00" not in entry and not entry.startswith("/")
                        and "\\" not in entry and ".." not in PurePosixPath(entry).parts):
                    if entry not in files:
                        files.append(entry)
        rows.append({
            "signature": signature,
            "files": files[:MAX_ABSTAIN_FILES],
            "reason": _clean_text(item.get("reason"), 40),
            "day": _clean_text(item.get("day"), 20),
        })
    return rows


def _signature_count(path: Path, signature: str) -> int:
    count = 0
    for row in _read_abstention_rows(path):
        if row["signature"] == signature:
            count += 1
    return count


def _abstention_probe(path: Path, signature: str):
    def probe(base):
        count = _signature_count(path, signature)
        if count >= 2:
            return True, f"the normalized task signature still recurs {count} times"
        return False, "the recurring task signature no longer reaches the threshold"
    return probe


def harvest_abstentions(path=None) -> list[dict]:
    """Read the abstention log and return patterns seen at least twice."""
    if path is None:
        base = session_resume._safe_home(None)
        if base is None:
            return []
        path = base / ".naroth" / "abstained-tasks.jsonl"
    log_path = Path(path)
    grouped: OrderedDict[str, dict] = OrderedDict()
    for row in _read_abstention_rows(log_path):
        entry = grouped.get(row["signature"])
        if entry is None:
            entry = {"count": 0, "files": []}
            grouped[row["signature"]] = entry
        entry["count"] += 1
        for rel in row["files"]:
            if rel not in entry["files"] and len(entry["files"]) < MAX_ABSTAIN_FILES:
                entry["files"].append(rel)
    gaps: list[dict] = []
    for signature, entry in grouped.items():
        if entry["count"] < 2:
            continue
        goal = f"Plan or solve the recurring abstained task: {signature}"
        if len(goal) > 200:
            goal = goal[:197].rstrip() + "..."
        gaps.append({
            "id": _hash_id("abstention-", signature),
            "source": "abstention",
            "task_signature": signature,
            "files": list(entry["files"]),
            "count": entry["count"],
            "goal": goal,
            "strategy": "recurring-abstention",
            "probe": _abstention_probe(log_path, signature),
        })
    return gaps


def live_test_source(base, repo_root) -> tuple[str, Path]:
    """Return the latest failing test output and the work tree it describes.

    Recent run reports are checked first.  When they have no failure block and
    the own test file is small, the real own unittest file is run once so a
    live failing test is still discovered without running a large suite here.
    """
    base_path = Path(base)
    root = Path(repo_root)
    runs = root / ".git" / "naroth-runs"
    reports: list[Path] = []
    try:
        reports = sorted((path for path in runs.iterdir() if path.is_dir()), reverse=True)[:10]
    except OSError:
        reports = []
    for folder in reports:
        report_path = folder / "report.json"
        try:
            info = report_path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 4 * 1024 * 1024:
                continue
            data = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        if type(data) is not dict:
            continue
        tests = data.get("tests") if isinstance(data.get("tests"), dict) else {}
        work = data.get("work_copy")
        work_path = Path(work) if isinstance(work, str) and work else root
        phase = tests.get("after")
        if isinstance(phase, dict):
            output = phase.get("output")
            if isinstance(output, str) and ("FAIL:" in output or "ERROR:" in output):
                return output[:MAX_UNITTEST_OUTPUT], work_path
    test_file = base_path / "tests" / "test_naroth_cli.py"
    try:
        info = test_file.lstat()
        if stat.S_ISREG(info.st_mode) and not test_file.is_symlink() and info.st_size <= 256 * 1024:
            text = test_file.read_text(encoding="utf-8", errors="replace")
            if len(text.splitlines()) <= SMALL_OWN_TEST_LINES:
                cwd, env = _test_run_target(base_path, "tests.test_naroth_cli")
                proc = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "-q", "tests.test_naroth_cli"],
                    cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    timeout=30, check=False,
                )
                output = (proc.stdout or "") + (proc.stderr or "")
                if "FAIL:" in output or "ERROR:" in output:
                    return output[:MAX_UNITTEST_OUTPUT], base_path
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return "", base_path


def latest_abstention_path(home=None) -> Path | None:
    """Return the safe ~/.naroth/abstained-tasks.jsonl path, else None."""
    base = session_resume._safe_home(home)
    if base is None:
        return None
    return base / ".naroth" / "abstained-tasks.jsonl"
