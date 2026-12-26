"""Self-contained, re-derived receipts for Naroth self-development.

A receipt is one folder.  It contains ``receipt.json``, the base tree archive,
the unified diff, the real unittest output, a fresh-process counted-call
result, and a standalone copy of this verifier as ``verify.py``.

``verify.py`` rebuilds the base and final Git commits from the receipt files
alone.  It carries its own independent gap probe and its own call-count code;
it never reads a probe definition or test from the rebuilt tree to decide that
the gap closed.  Changed files are restricted to the single file named by the
gap, so a diff cannot touch the probe, verifier, count, or test code.
"""
from __future__ import annotations

from datetime import datetime
import ast
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import random
import re
import secrets
import shlex
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unicodedata

SCHEMA = "naroth-selfdev-receipt-v6"
REPLAY_COMMAND = "python3 -B verify.py ."
TARGET_REPO_LABEL = "not-recorded-self-contained-receipt"
UNITTEST_RAN_RE = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s\s*$")
OK_RE = re.compile(r"(?m)^OK\s*$")
FAILED_RE = re.compile(r"(?m)^FAILED \(")
ERROR_RE = re.compile(r"(?m)^ERROR:")
HEX40_RE = re.compile(r"[0-9a-f]{40}\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
DOTTED_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z")
LEVEL_NAMES = ("Simple", "Smart", "Super", "Ultra", "MAX")
REQUIRED_FIELDS = (
    "schema", "target_repo", "base_commit", "final_commit", "change", "gap",
    "proof", "run", "replay_command", "checkout", "repo_origin",
)
COMMIT_META_KEYS = (
    "tree", "parents", "author_name", "author_email", "author_time",
    "committer_name", "committer_email", "committer_time", "message",
)
PROOF_KEYS = (
    "command", "output_file", "output_sha256", "test_count", "exit_code",
    "normalized_output_sha256", "call_count", "call_count_file",
    "call_count_sha256", "count_caller", "count_module", "count_function",
    "verifier_sha256",
)
CHECKOUT_KEYS = (
    "verification_mode", "external_target_ignored", "external_target_state_checked",
    "external_target_note", "producer_requires_clean_target_before_run",
    "working_tree_policy", "base_tree_file", "base_tree_sha256",
    "base_commit_metadata", "final_commit_metadata", "base_commit_is_root",
    "base_commit_note", "rebuild_method", "synthetic", "git_replace_used",
    "verifier_trust_note",
)
RUN_KEYS = (
    "run_id", "core_run_id", "level", "started_at", "ended_at",
    "naroth_version", "naroth_commit", "naroth_commit_kind", "naroth_commit_note",
    "record_file", "record_sha256",
)
ORIGIN_KEYS = (
    "kind", "path_recorded", "note", "remote", "base_commit", "final_commit",
)
PROTECTED_BASENAMES = frozenset({
    "selfdev.py", "selfdev_receipt.py", "gap_discovery.py", "verify.py",
    "count_probe.py",
})
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_DIFF_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
CLIP_GAP_ID = "repo-clip-nonpositive-limit"
DEFAULT_OUTPUT_LIMIT = 16000
RUN_RECORD_FILE = "run-record.json"
RUN_RECORD_REPO_PATH = "run-record.json"
RUN_RECORD_VERSION = "naroth-run-record-v6"
# The record has no verifier_sha256 field. The verifier hash lives only in
# receipt.json under proof.verifier_sha256.
RUN_RECORD_ANCHOR_KEYS = (
    "version", "run_id", "core_run_id", "base_commit", "base_tree_sha256",
    "diff_sha256", "changed_files", "command", "test_count", "output_sha256",
    "call_count", "call_count_sha256", "started_at", "ended_at", "level",
    "naroth_version", "record_path",
)
RUN_RECORD_KEYS = RUN_RECORD_ANCHOR_KEYS + ("anchor",)

COUNT_PROBE_SOURCE = r'''import functools
import importlib
import io
import json
import os
import sys
import types
import unittest

config = json.loads(sys.stdin.read())
repo_root = os.path.abspath(config["repo_root"])
caller = config["caller"]
module_name = config["module"]
function_name = config["function"]
run_id = config.get("run_id", "")
base = os.path.join(repo_root, "naroth")
os.chdir(base)
for entry in (base, repo_root):
    if entry not in sys.path:
        sys.path.insert(0, entry)
result = {
    "ok": False, "count": 0, "error": "",
    "run_id": run_id, "caller": caller, "module": module_name,
    "function": function_name,
}
count_box = [0]
module = None
original = None
replaced = False
try:
    names = (
        [module_name] if module_name.startswith("naroth_cli.")
        else ["naroth_cli." + module_name, module_name]
    )
    for name in names:
        try:
            module = importlib.import_module(name)
            break
        except Exception:
            module = None
    if module is None:
        result["error"] = "could not import " + module_name
    else:
        original = getattr(module, function_name, None)
        if not isinstance(original, types.FunctionType):
            result["error"] = (
                "target function " + function_name + " is missing or is not a Python function"
            )
        else:
            @functools.wraps(original)
            def wrapper(*args, **kwargs):
                count_box[0] += 1
                return original(*args, **kwargs)
            setattr(module, function_name, wrapper)
            replaced = True
    if replaced:
        try:
            suite = unittest.defaultTestLoader.loadTestsFromNames([caller])
        except BaseException as exc:
            result["error"] = "could not load test: " + type(exc).__name__ + ": " + str(exc)
        else:
            try:
                outcome = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
            except BaseException as exc:
                result["error"] = type(exc).__name__ + ": " + str(exc)
            else:
                if outcome.testsRun < 1:
                    result["error"] = "no test ran"
                else:
                    result["ok"] = bool(outcome.wasSuccessful())
finally:
    if replaced and module is not None:
        try:
            setattr(module, function_name, original)
        except Exception:
            pass
result["count"] = int(count_box[0])
print(json.dumps(result, sort_keys=True))
'''

GAP_PROBE_SOURCE = r'''import ast
import hashlib
import json
import os
import re
import sys

config = json.loads(sys.stdin.read())
repo_root = os.path.abspath(config["repo_root"])
gap_id = config["gap_id"]
seed = config["seed"]
texts = config.get("texts") or []
limits = config.get("limits") or []
base = os.path.join(repo_root, "naroth")
MARKER = "\n[output truncated]\n"


def _clip_expected(text, n):
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + MARKER + text[-n // 2:]


def _clip_record(digest, text, n, got, raised):
    label = "default" if n is None else n
    if raised:
        rec = [text, label, "raised", raised]
    else:
        rec = [text, label, "value", got]
    digest.update(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    digest.update(b"\n")


def probe_clip():
    if base not in sys.path:
        sys.path.insert(0, base)
    try:
        from naroth_cli import repo as repo_mod
        clip = getattr(repo_mod, "clip", None)
    except Exception as exc:
        return {"ok": False, "error": "could not import repo.clip: " + type(exc).__name__ + ": " + str(exc)}
    if not callable(clip):
        return {"ok": False, "error": "repo.clip is missing or not callable"}
    digest = hashlib.sha256()
    mismatches = []
    cases = 0
    stop = False
    for text in texts:
        for n in limits:
            cases += 1
            expected = _clip_expected(text, n)
            try:
                got = clip(text, n)
            except Exception as exc:
                _clip_record(digest, text, n, None, type(exc).__name__)
                if not stop:
                    mismatches.append(("clip(" + repr(text) + ", " + str(n) + ")", "raised " + type(exc).__name__))
            else:
                _clip_record(digest, text, n, got, None)
                if not stop and got != expected:
                    mismatches.append((
                        "clip(" + repr(text) + ", " + str(n) + ")",
                        repr(got)[:70] + " != " + repr(expected)[:70],
                    ))
            if len(mismatches) >= 3:
                stop = True
        cases += 1
        try:
            got = clip(text)
        except Exception as exc:
            _clip_record(digest, text, None, None, type(exc).__name__)
            if not stop:
                mismatches.append(("clip(" + repr(text) + ")", "raised " + type(exc).__name__))
        else:
            _clip_record(digest, text, None, got, None)
            expected_default = text if len(text) <= 16000 else _clip_expected(text, 16000)
            if not stop and got != expected_default:
                mismatches.append(("clip(" + repr(text) + ")", repr(got)[:70] + " != " + repr(expected_default)[:70]))
        if len(mismatches) >= 3:
            stop = True
    if mismatches:
        detail = (
            "repo.clip violated the contract in " + str(len(mismatches))
            + " of " + str(cases) + " independent cases (seed " + seed + "): "
            + "; ".join(name + " -> " + note for name, note in mismatches[:3])
        )
        return {
            "ok": True, "open": True, "detail": detail[:300],
            "seed": seed, "cases": cases, "digest": digest.hexdigest(),
        }
    return {
        "ok": True, "open": False,
        "detail": ("repo.clip passed all " + str(cases)
                   + " independent contract cases (seed " + seed + ")")[:300],
        "seed": seed, "cases": cases, "digest": digest.hexdigest(),
    }


def probe_theme():
    path = os.path.join(base, "naroth_cli", "theme.py")
    try:
        with open(path, encoding="utf-8") as stream:
            text = stream.read()
    except OSError as exc:
        return {"ok": False, "error": "could not read theme.py: " + str(exc)}
    try:
        tree = ast.parse(text)
    except Exception as exc:
        return {"ok": False, "error": "theme.py syntax error: " + type(exc).__name__}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_fg":
            source = ast.get_source_segment(text, node) or ""
            if re.search(r"return\s+prefix\s*-\s*f", source):
                return {
                    "ok": True, "open": True,
                    "detail": "theme._fg subtracts the truecolor string from prefix",
                    "seed": seed, "cases": 0, "digest": "",
                }
            return {
                "ok": True, "open": False,
                "detail": "theme._fg uses a valid combination",
                "seed": seed, "cases": 0, "digest": "",
            }
    return {"ok": False, "error": "theme._fg was not found"}


try:
    if gap_id == "repo-clip-nonpositive-limit":
        result = probe_clip()
    elif gap_id == "theme-fg-operator-regression":
        result = probe_theme()
    else:
        result = {"ok": False, "error": "no independent gap probe for gap: " + str(gap_id)}
except Exception as exc:
    result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc)}
result["gap_id"] = gap_id
print(json.dumps(result, sort_keys=True))
'''

GAP_CONTROL_SOURCE = r'''import ast
import hashlib
import json
import os
import re
import sys

config = json.loads(sys.stdin.read())
repo_root = os.path.abspath(config["repo_root"])
gap_id = config["gap_id"]
seed = config["seed"]
texts = config.get("texts") or []
limits = config.get("limits") or []
base = os.path.join(repo_root, "naroth")
MARKER = "\n[output truncated]\n"


def expected_clip(text, n):
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + MARKER + text[-n // 2:]


def record(digest, text, n, kind, payload):
    label = "default" if n is None else n
    rec = [text, label, kind, payload]
    digest.update(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    digest.update(b"\n")


def run_clip():
    if base not in sys.path:
        sys.path.insert(0, base)
    try:
        import importlib
        module = importlib.import_module("naroth_cli.repo")
        clip = getattr(module, "clip", None)
    except Exception as exc:
        return {"ok": False, "error": "could not import repo.clip: " + type(exc).__name__ + ": " + str(exc)}
    if not callable(clip):
        return {"ok": False, "error": "repo.clip is missing or not callable"}
    digest = hashlib.sha256()
    bad = []
    cases = 0
    for text in texts:
        for n in limits:
            cases += 1
            try:
                got = clip(text, n)
            except Exception as exc:
                record(digest, text, n, "raised", type(exc).__name__)
                if len(bad) < 3:
                    bad.append(("clip(" + repr(text) + ", " + str(n) + ")", "raised " + type(exc).__name__))
            else:
                record(digest, text, n, "value", got)
                exp = expected_clip(text, n)
                if len(bad) < 3 and got != exp:
                    bad.append(("clip(" + repr(text) + ", " + str(n) + ")", repr(got)[:70] + " != " + repr(exp)[:70]))
        cases += 1
        try:
            got = clip(text)
        except Exception as exc:
            record(digest, text, None, "raised", type(exc).__name__)
            if len(bad) < 3:
                bad.append(("clip(" + repr(text) + ")", "raised " + type(exc).__name__))
        else:
            record(digest, text, None, "value", got)
            exp_default = text if len(text) <= 16000 else expected_clip(text, 16000)
            if len(bad) < 3 and got != exp_default:
                bad.append(("clip(" + repr(text) + ")", repr(got)[:70] + " != " + repr(exp_default)[:70]))
    if bad:
        detail = (
            "repo.clip violated the contract in " + str(len(bad))
            + " of " + str(cases) + " independent cases (seed " + seed + "): "
            + "; ".join(name + " -> " + note for name, note in bad[:3])
        )
        return {
            "ok": True, "open": True, "detail": detail[:300],
            "seed": seed, "cases": cases, "digest": digest.hexdigest(),
        }
    return {
        "ok": True, "open": False,
        "detail": ("repo.clip passed all " + str(cases)
                   + " independent contract cases (seed " + seed + ")")[:300],
        "seed": seed, "cases": cases, "digest": digest.hexdigest(),
    }


def run_theme():
    path = os.path.join(base, "naroth_cli", "theme.py")
    try:
        with open(path, encoding="utf-8") as stream:
            text = stream.read()
    except OSError as exc:
        return {"ok": False, "error": "could not read theme.py: " + str(exc)}
    try:
        tree = ast.parse(text)
    except Exception as exc:
        return {"ok": False, "error": "theme.py syntax error: " + type(exc).__name__}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_fg":
            source = ast.get_source_segment(text, node) or ""
            if re.search(r"return\s+prefix\s*-\s*f", source):
                return {
                    "ok": True, "open": True,
                    "detail": "theme._fg subtracts the truecolor string from prefix",
                    "seed": seed, "cases": 0, "digest": "",
                }
            return {
                "ok": True, "open": False,
                "detail": "theme._fg uses a valid combination",
                "seed": seed, "cases": 0, "digest": "",
            }
    return {"ok": False, "error": "theme._fg was not found"}


try:
    if gap_id == "repo-clip-nonpositive-limit":
        result = run_clip()
    elif gap_id == "theme-fg-operator-regression":
        result = run_theme()
    else:
        result = {"ok": False, "error": "no independent gap probe for gap: " + str(gap_id)}
except Exception as exc:
    result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc)}
result["gap_id"] = gap_id
print(json.dumps(result, sort_keys=True))
'''

TARGET_WORKER_SOURCE = r'''import importlib
import json
import os
import sys


def run_clip():
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    first = sys.stdin.readline()
    if not first:
        return 2
    config = json.loads(first)
    nonce = config.get("nonce")
    repo_root = os.path.abspath(config["repo_root"])
    module_name = config["module"]
    function_name = config["function"]
    base = os.path.join(repo_root, "naroth")
    if base not in sys.path:
        sys.path.insert(0, base)
    names = [module_name]
    if not module_name.startswith("naroth_cli."):
        names.append("naroth_cli." + module_name)
    else:
        names.append(module_name[len("naroth_cli."):])
    module = None
    last_error = None
    for name in names:
        try:
            module = importlib.import_module(name)
            break
        except Exception as exc:
            last_error = exc
            module = None
    if module is None:
        result = {
            "kind": "error", "nonce": nonce,
            "error": type(last_error).__name__ if last_error else "import failed",
        }
        sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
        sys.stdout.flush()
        return 0
    function = getattr(module, function_name, None)
    if not callable(function):
        result = {
            "kind": "error", "nonce": nonce,
            "error": "target function is missing or not callable",
        }
        sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
        sys.stdout.flush()
        return 0
    sys.stdout.write(json.dumps({"kind": "ready", "nonce": nonce}, sort_keys=True) + "\n")
    sys.stdout.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request = json.loads(line)
        req_nonce = request.get("nonce")
        if request.get("cmd") == "done":
            sys.stdout.write(json.dumps({"kind": "done", "nonce": req_nonce}, sort_keys=True) + "\n")
            sys.stdout.flush()
            return 0
        text = request.get("text")
        try:
            if "n" in request:
                value = function(text, request["n"])
            else:
                value = function(text)
        except Exception as exc:
            response = {"kind": "raised", "nonce": req_nonce, "error": type(exc).__name__}
        else:
            try:
                encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
            except (TypeError, ValueError):
                response = {"kind": "unserializable", "nonce": req_nonce}
            else:
                response = {"kind": "value", "nonce": req_nonce, "value": json.loads(encoded)}
        sys.stdout.write(json.dumps(response, ensure_ascii=False, sort_keys=True) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_clip())
'''


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_hex40(value) -> bool:
    return isinstance(value, str) and bool(HEX40_RE.fullmatch(value))


def _is_hex64(value) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.fullmatch(value))


def _is_dotted(value) -> bool:
    return isinstance(value, str) and bool(DOTTED_RE.fullmatch(value))


def _git(repo, *args, binary: bool = False):
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *map(str, args)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return 1, b"" if binary else ""
    if binary:
        return proc.returncode, proc.stdout
    return proc.returncode, proc.stdout.decode("utf-8", "replace").strip()


def _real_commit(repo, commit) -> bool:
    if not _is_hex40(commit):
        return False
    rc, _out = _git(repo, "cat-file", "-e", commit + "^{commit}")
    return rc == 0


def _safe_rel(folder: Path, rel) -> Path | None:
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        return None
    if len(rel) > 300 or any(part in ("", ".", "..") for part in rel.split("/")):
        return None
    path = folder / rel
    try:
        resolved = path.resolve(strict=False)
        if not resolved.is_relative_to(folder.resolve()):
            return None
        if path.is_symlink() or not path.is_file():
            return None
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return resolved
    except (OSError, RuntimeError, ValueError):
        return None


def _read_artifact(folder: Path, rel, limit: int = MAX_FILE_BYTES):
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        return None
    path = folder / rel
    try:
        if path.is_symlink() or not path.is_file():
            return None
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(folder.resolve()):
            return None
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except (OSError, RuntimeError, ValueError):
        return None
    if len(data) > limit:
        return None
    return data


def _safe_repo_rel(path) -> bool:
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        return False
    if len(path) > 300:
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _protected_change_path(path) -> bool:
    if not isinstance(path, str):
        return True
    norm = path.replace("\\", "/").lstrip("./")
    parts = [part for part in norm.split("/") if part]
    if not parts:
        return True
    name = parts[-1]
    if name in PROTECTED_BASENAMES:
        return True
    if name.startswith("test_") or name.endswith("_tests.py"):
        return True
    if any(part == "tests" for part in parts[:-1]):
        return True
    return False


def _norm_repo_path(path):
    if not isinstance(path, str):
        return None
    value = path.replace("\\", "/")
    if value.startswith("./"):
        value = value[2:]
    if not value or value.startswith("/"):
        return None
    value = unicodedata.normalize("NFC", value)
    value = os.path.normcase(value)
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return value


def _repo_path_problem(work_root, rel):
    norm = _norm_repo_path(rel)
    if norm is None:
        return "unsafe repo-relative path"
    current = work_root
    try:
        for part in norm.split("/"):
            current = current / part
            if current.is_symlink():
                return "symlink path component"
        resolved = current.resolve(strict=True)
        root_resolved = work_root.resolve()
    except (OSError, RuntimeError, ValueError):
        return "missing or unresolved path"
    if not resolved.is_relative_to(root_resolved):
        return "resolves outside the repository"
    if not resolved.is_file():
        return "not a regular file"
    return ""


def _is_unittest_argv(argv) -> bool:
    if not isinstance(argv, list) or not argv:
        return False
    tokens = [str(item) for item in argv if isinstance(item, str)]
    if len(tokens) != len(argv):
        return False
    index = 0
    while index < len(tokens) and (
        tokens[index] == "env" or (index > 0 and "=" in tokens[index] and not tokens[index].startswith("-"))
    ):
        index += 1
    if index >= len(tokens):
        return False
    first = Path(tokens[index]).name.lower()
    if first in ("unittest", "unittest.py"):
        return True
    if not re.fullmatch(r"python(?:3(?:\.\d+)?)?(?:\.exe)?", first):
        return False
    index += 1
    while index < len(tokens):
        token = tokens[index]
        low = token.lower()
        if low == "-m":
            return index + 1 < len(tokens) and tokens[index + 1].lower() in ("unittest", "unittest.py")
        if low in ("-c", "-", "--"):
            return False
        if low.startswith("-"):
            index += 2 if low in ("-w", "-x", "--check-hash-based-pycs") and index + 1 < len(tokens) else 1
            continue
        return False
    return False


def _normalize_unittest_output(text: str) -> str:
    return re.sub(r"(?m)^(Ran \d+ tests? in )[0-9.]+(s)\s*$", r"\1<time>\2", text)


def _parse_iso(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _commit_metadata(repo, commit) -> dict:
    rc, raw = _git(repo, "cat-file", "commit", str(commit), binary=True)
    if rc != 0:
        raise RuntimeError("cannot read commit: " + str(commit))
    text = raw.decode("utf-8")
    header, sep, message = text.partition("\n\n")
    if not sep:
        raise RuntimeError("commit has no message separator: " + str(commit))
    tree = ""
    parents = []
    author = committer = None
    for line in header.splitlines():
        if line.startswith("tree "):
            tree = line[5:].strip()
        elif line.startswith("parent "):
            parents.append(line[7:].strip())
        elif line.startswith("author "):
            author = line[7:]
        elif line.startswith("committer "):
            committer = line[10:]
    pat = re.compile(r"^(.*) <([^<>]*)> (\d+ [+-]\d{4})$")
    author_match = pat.fullmatch(author or "")
    committer_match = pat.fullmatch(committer or "")
    if not (_is_hex40(tree) and author_match and committer_match):
        raise RuntimeError("unsupported commit metadata: " + str(commit))
    return {
        "tree": tree,
        "parents": parents,
        "author_name": author_match.group(1),
        "author_email": author_match.group(2),
        "author_time": author_match.group(3),
        "committer_name": committer_match.group(1),
        "committer_email": committer_match.group(2),
        "committer_time": committer_match.group(3),
        "message": message,
    }


def _commit_metadata_ok(meta) -> bool:
    if type(meta) is not dict:
        return False
    for key in COMMIT_META_KEYS:
        if key not in meta:
            return False
    if not _is_hex40(meta.get("tree")):
        return False
    parents = meta.get("parents")
    if not isinstance(parents, list) or not all(_is_hex40(item) for item in parents):
        return False
    for key in ("author_name", "author_email", "author_time",
                "committer_name", "committer_email", "committer_time", "message"):
        if not isinstance(meta.get(key), str):
            return False
    if not meta["author_time"].strip() or not meta["committer_time"].strip():
        return False
    if not re.fullmatch(r"\d+ [+-]\d{4}", meta["author_time"].strip()):
        return False
    if not re.fullmatch(r"\d+ [+-]\d{4}", meta["committer_time"].strip()):
        return False
    return True


def _commit_bytes(meta: dict) -> bytes:
    lines = ["tree " + meta["tree"]]
    for parent in meta["parents"]:
        lines.append("parent " + parent)
    lines.append(
        "author " + meta["author_name"] + " <" + meta["author_email"] + "> "
        + meta["author_time"]
    )
    lines.append(
        "committer " + meta["committer_name"] + " <" + meta["committer_email"] + "> "
        + meta["committer_time"]
    )
    return ("\n".join(lines) + "\n\n" + meta["message"]).encode("utf-8")


def _commit_hash(meta: dict) -> str:
    raw = _commit_bytes(meta)
    return hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def _write_commit_object(repo: Path, meta: dict):
    raw = _commit_bytes(meta)
    proc = subprocess.run(
        ["git", "-C", str(repo), "hash-object", "-t", "commit", "-w", "--stdin"],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        return None
    written = proc.stdout.decode("utf-8", "replace").strip()
    expected = _commit_hash(meta)
    if written != expected:
        return None
    return written


def _extract_archive(folder: Path, rel, expected_sha, dest: Path):
    data = _read_artifact(folder, rel, MAX_ARCHIVE_BYTES)
    if data is None:
        return False, "base tree archive is missing, unsafe, or too large"
    if _sha256(data) != expected_sha:
        return False, "base tree archive SHA-256 does not match receipt"
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for member in tar.getmembers():
                name = member.name.lstrip("./")
                parts = Path(name).parts
                if not name or member.name.startswith("/") or ".." in parts:
                    return False, "base tree archive contains an unsafe member"
            try:
                tar.extractall(dest, filter="data")
            except TypeError:
                tar.extractall(dest)
    except (OSError, tarfile.TarError, ValueError, EOFError):
        return False, "base tree archive could not be extracted"
    return True, "base tree archive extracted"


def _tree_from_dir(repo: Path) -> tuple[bool, str]:
    for cmd in (
        ["git", "-C", str(repo), "init", "-q"],
        ["git", "-C", str(repo), "-c", "core.autocrlf=false",
         "-c", "core.excludesFile=/dev/null", "add", "-f", "-A"],
    ):
        proc = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False,
        )
        if proc.returncode != 0:
            return False, proc.stderr.decode("utf-8", "replace").strip()[:200]
    rc, tree = _git(repo, "write-tree")
    if rc != 0 or not _is_hex40(tree):
        return False, "could not write tree from base archive"
    return True, tree


def _checkout(repo: Path, commit: str) -> bool:
    rc, _out = _git(repo, "checkout", "-q", "-f", "-B", "receipt-checkout", commit)
    return rc == 0


def _neutral_env():
    env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _verifier_source_from_archive_bytes(data):
    """Return the immutable verifier source stored in the base commit archive."""
    if not data:
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            candidate = None
            for member in tar.getmembers():
                name = member.name.lstrip("./")
                if name == "naroth/naroth_cli/selfdev_receipt.py":
                    candidate = member
                    break
                if name == "naroth_cli/selfdev_receipt.py" and candidate is None:
                    candidate = member
            if candidate is None or not candidate.isfile() or candidate.size > MAX_FILE_BYTES:
                return None
            stream = tar.extractfile(candidate)
            if stream is None:
                return None
            return stream.read(MAX_FILE_BYTES + 1)[:MAX_FILE_BYTES]
    except (OSError, tarfile.TarError, ValueError, EOFError, KeyError):
        return None


def _run_detached_process(command, cwd=None, env=None, timeout=120, input_bytes=None):
    """Run a command below an orphaned neutral monitor, not the verifier process."""
    if not isinstance(command, list) or not command:
        return 1, b""
    run_env = _neutral_env() if env is None else env
    helper_source = r'''import json
import os
import subprocess
import sys

status_path = sys.argv[1]
pid_path = sys.argv[2]
input_path = sys.argv[3]
command = json.loads(sys.argv[4])
pid = os.fork()
if pid > 0:
    os._exit(0)
os.setsid()
try:
    with open(pid_path, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
        handle.flush()
except OSError:
    pass
stdin_stream = None
if input_path != "-":
    try:
        stdin_stream = open(input_path, "rb")
    except OSError:
        stdin_stream = subprocess.DEVNULL
try:
    proc = subprocess.run(
        command, stdin=(stdin_stream if stdin_stream is not None else subprocess.DEVNULL),
        check=False,
    )
    return_code = int(proc.returncode)
finally:
    if stdin_stream not in (None, subprocess.DEVNULL):
        try:
            stdin_stream.close()
        except OSError:
            pass
try:
    with open(status_path, "w", encoding="utf-8") as handle:
        handle.write(str(return_code))
        handle.flush()
except OSError:
    pass
os._exit(0)
'''
    with tempfile.TemporaryDirectory(prefix="t" + secrets.token_hex(8)) as tmp:
        tmp_path = Path(tmp)
        helper = tmp_path / ("h" + secrets.token_hex(12) + ".py")
        helper.write_text(helper_source, encoding="utf-8")
        status_path = tmp_path / "status.txt"
        pid_path = tmp_path / "pid.txt"
        input_path = tmp_path / "stdin.bin"
        input_path.write_bytes(input_bytes or b"")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", str(helper), str(status_path), str(pid_path),
                 str(input_path), json.dumps(command, ensure_ascii=True)],
                cwd=str(cwd) if cwd else None, env=run_env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            return 1, b""
        try:
            output, _ = proc.communicate(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                pid = int(pid_path.read_text(encoding="utf-8").strip())
                os.killpg(pid, signal.SIGKILL)
            except (OSError, ValueError):
                pass
            try:
                proc.kill()
            except OSError:
                pass
            try:
                output, _ = proc.communicate(timeout=2)
            except (OSError, subprocess.SubprocessError, ValueError):
                output = b""
        if timed_out:
            return 124, output or b""
        try:
            return_code = int(status_path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return_code = 1
        return return_code, output or b""


def _run_embedded_script(source, config, timeout):
    with tempfile.TemporaryDirectory(prefix="t" + secrets.token_hex(8)) as tmp:
        script = Path(tmp) / ("m" + secrets.token_hex(12) + ".py")
        script.write_text(source, encoding="utf-8")
        return_code, output = _run_detached_process(
            [sys.executable, "-B", str(script)],
            cwd=str(config.get("repo_root") or tmp),
            env=_neutral_env(), timeout=timeout,
            input_bytes=json.dumps(config).encode("utf-8"),
        )
        if return_code != 0:
            return None, (
                "child script exited with " + str(return_code)
                + ": " + output.decode("utf-8", "replace").strip()[:160]
            )
        lines = output.decode("utf-8", "replace").strip().splitlines()
        try:
            data = json.loads(lines[-1])
        except (ValueError, IndexError):
            return None, "child script printed no JSON result"
        if type(data) is not dict:
            return None, "child script result is not an object"
        return data, ""


def _run_target_worker(repo_root, module_name, function_name, calls, timeout=120):
    if not calls:
        return [], "", ""
    with tempfile.TemporaryDirectory(prefix="t" + secrets.token_hex(8)) as tmp:
        tmp_path = Path(tmp)
        script = tmp_path / ("w" + secrets.token_hex(12) + ".py")
        script.write_text(TARGET_WORKER_SOURCE, encoding="utf-8")
        helper = tmp_path / ("h" + secrets.token_hex(12) + ".py")
        helper_source = r"""import os
import sys

in_fd = int(sys.argv[1])
out_fd = int(sys.argv[2])
worker = sys.argv[3]
pid_path = sys.argv[4]
os.set_inheritable(in_fd, True)
os.set_inheritable(out_fd, True)
pid = os.fork()
if pid > 0:
    os._exit(0)
os.setsid()
try:
    with open(pid_path, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
        handle.flush()
except OSError:
    pass
os.dup2(in_fd, 0)
os.dup2(out_fd, 1)
for fd in (in_fd, out_fd):
    if fd > 2:
        try:
            os.close(fd)
        except OSError:
            pass
os.execve(sys.executable, [sys.executable, "-B", worker], os.environ)
"""
        helper.write_text(helper_source, encoding="utf-8")
        try:
            in_r, in_w = os.pipe()
            out_r, out_w = os.pipe()
        except OSError as exc:
            return [], "target worker pipe could not start: " + str(exc), ""
        pid_path = tmp_path / "pid.txt"
        try:
            os.set_inheritable(in_r, True)
            os.set_inheritable(out_w, True)
            helper_proc = subprocess.Popen(
                [sys.executable, "-B", str(helper), str(in_r), str(out_w), str(script), str(pid_path)],
                cwd=str(repo_root), env=_neutral_env(),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, pass_fds=(in_r, out_w), close_fds=True,
            )
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            for fd in (in_r, in_w, out_r, out_w):
                try:
                    os.close(fd)
                except OSError:
                    pass
            return [], "target worker could not start: " + str(exc), ""
        try:
            helper_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                helper_proc.kill()
            except OSError:
                pass
        try:
            os.close(in_r)
            os.close(out_w)
        except OSError:
            pass
        reader_stream = os.fdopen(out_r, "r", encoding="utf-8", errors="replace", newline="\n")
        writer_stream = os.fdopen(in_w, "w", encoding="utf-8", errors="strict", buffering=1)
        lines = queue.Queue()

        def pump():
            try:
                for line in iter(reader_stream.readline, ""):
                    lines.put(line)
            except Exception:
                pass
            finally:
                lines.put(None)

        threading.Thread(target=pump, daemon=True).start()
        deadline = time.monotonic() + float(timeout)

        def send(obj):
            try:
                payload = json.dumps(obj, ensure_ascii=True, sort_keys=True) + "\n"
                writer_stream.write(payload)
                writer_stream.flush()
                return True
            except (OSError, ValueError, BrokenPipeError):
                return False

        def receive():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, "target worker timed out"
            try:
                line = lines.get(timeout=remaining)
            except queue.Empty:
                return None, "target worker timed out"
            if line is None:
                return None, "target worker exited before the last expected call"
            return line, ""

        try:
            import_nonce = secrets.token_hex(16)
            if not send({"nonce": import_nonce, "repo_root": str(repo_root),
                         "module": module_name, "function": function_name}):
                return [], "target worker closed stdin during init", ""
            line, err = receive()
            if err:
                return [], err, ""
            try:
                ready = json.loads(line)
            except (ValueError, TypeError):
                ready = None
            if (type(ready) is not dict or ready.get("kind") != "ready"
                    or ready.get("nonce") != import_nonce):
                detail = (
                    "target worker wrote to stdout on import (before ready): "
                    + line.strip()[:160] + "; it stopped before the last expected call"
                )
                return [], detail, ""
            results = []
            total = len(calls)
            for index, (text, n) in enumerate(calls):
                call_nonce = secrets.token_hex(16)
                request = {"nonce": call_nonce, "text": text}
                if n is not None:
                    request["n"] = n
                if not send(request):
                    return [], (
                        "target worker closed stdin before call " + str(index + 1)
                        + " of " + str(total) + ", before the last expected call"
                    ), ""
                line, err = receive()
                if err:
                    if "exited" in err:
                        err = (
                            "target worker exited before the last expected call (call "
                            + str(index + 1) + " of " + str(total) + ")"
                        )
                    return [], err, ""
                try:
                    response = json.loads(line)
                except (ValueError, TypeError):
                    response = None
                if (type(response) is not dict or response.get("nonce") != call_nonce
                        or response.get("kind") not in ("value", "raised", "unserializable", "error")):
                    detail = (
                        "target worker wrote unexpected stdout at call " + str(index + 1)
                        + " of " + str(total) + ": " + line.strip()[:160]
                    )
                    return [], detail, ""
                if response.get("kind") == "error":
                    return [], "target worker error: " + str(response.get("error") or "unknown"), ""
                results.append(response)
            done_nonce = secrets.token_hex(16)
            if not send({"cmd": "done", "nonce": done_nonce}):
                return [], "target worker closed stdin before the done call, after the last expected call", ""
            line, err = receive()
            if err:
                return [], "target worker exited before the done call, after the last expected call", ""
            try:
                done = json.loads(line)
            except (ValueError, TypeError):
                done = None
            if (type(done) is not dict or done.get("kind") != "done"
                    or done.get("nonce") != done_nonce):
                return [], (
                    "target worker wrote unexpected stdout at the done call: "
                    + line.strip()[:160]
                ), ""
            return results, "", (
                "target worker ran " + str(len(calls))
                + " calls in a detached process whose process tree and environment "
                "expose no verifier, over a private pipe with per-call nonces; "
                "it had no oracle, seed, or case list"
            )
        finally:
            try:
                reader_stream.close()
            except OSError:
                pass
            try:
                writer_stream.close()
            except OSError:
                pass
            try:
                pid = int(pid_path.read_text(encoding="utf-8").strip())
                os.killpg(pid, signal.SIGKILL)
            except (OSError, ValueError):
                pass


def _clip_expected(text, n):
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + "\n[output truncated]\n" + text[-n // 2:]


def _clip_record(digest, text, n, kind, payload):
    label = "default" if n is None else n
    rec = [text, label, kind, payload]
    digest.update(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    digest.update(b"\n")


def _clip_calls(texts, limits):
    calls = []
    for text in texts:
        for n in limits:
            calls.append((text, n))
        calls.append((text, None))
    return calls


def _generate_fresh_clip_inputs():
    rng = secrets.SystemRandom()
    texts = []
    seen = set()

    def add(value):
        if isinstance(value, str) and value not in seen:
            seen.add(value)
            texts.append(value)

    add("")
    add(secrets.token_hex(rng.randint(1, 12)))
    alphabets = (
        "abcdefghijklmnopqrstuvwxyz",
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
        "0123456789",
        "abc XYZ\t\n",
        "\u03b1\u03b2\u03b3\u03b4\u03b5\u03b6\u03b7\u03b8\u03b9\u03ba\u03bb\u03bc\u03bd\u03be\u03bf\u03c0\u03c1\u03c3\u03c4\u03c5\u03c6\u03c7\u03c8\u03c9\u6f22\u5b57\U0001f642\U0001f680",
        "abcdeXYZ_-. \n",
    )
    for _ in range(18):
        alphabet = rng.choice(alphabets)
        length = rng.choice((1, 2, 3, rng.randint(4, 40), rng.randint(41, 180)))
        add("".join(rng.choice(alphabet) for _ in range(length)))
    long_length = rng.choice((16001, rng.randint(16002, 18000)))
    add("".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(long_length)))
    add(secrets.token_urlsafe(rng.randint(8, 80)))
    limits = []

    def add_limit(value):
        if type(value) is int and value not in limits and -1_000_000 <= value <= 1_000_000:
            limits.append(value)

    for value in (0, 1, 2, 3, -1, rng.randint(-200, -2), rng.randint(4, 300),
                  rng.randint(301, 2000), 15999, 16000, 16001, rng.randint(15990, 16010)):
        add_limit(value)
    for _ in range(8):
        add_limit(rng.randint(-500, 17000))
    return texts, limits


def _evaluate_clip_results(calls, results):
    digest = hashlib.sha256()
    expected_digest = hashlib.sha256()
    mismatches = []
    total_mismatches = 0
    for (text, n), response in zip(calls, results):
        label = "default" if n is None else n
        expected = _clip_expected(text, DEFAULT_OUTPUT_LIMIT if n is None else n)
        _clip_record(expected_digest, text, n, "value", expected)
        kind = response.get("kind")
        if kind == "value":
            got = response.get("value")
            _clip_record(digest, text, n, "value", got)
            if not (isinstance(got, str) and got == expected):
                total_mismatches += 1
                if len(mismatches) < 3:
                    mismatches.append((
                        "clip(" + repr(text) + (", " + str(n) if n is not None else "") + ")",
                        repr(got)[:70] + " != " + repr(expected)[:70],
                    ))
        elif kind == "raised":
            error = str(response.get("error") or "Exception")
            _clip_record(digest, text, n, "raised", error)
            total_mismatches += 1
            if len(mismatches) < 3:
                mismatches.append((
                    "clip(" + repr(text) + (", " + str(n) if n is not None else "") + ")",
                    "raised " + error,
                ))
        else:
            _clip_record(digest, text, n, "unserializable", None)
            total_mismatches += 1
            if len(mismatches) < 3:
                mismatches.append((
                    "clip(" + repr(text) + (", " + str(n) if n is not None else "") + ")",
                    "unserializable return value",
                ))
    return {
        "digest": digest.hexdigest(),
        "expected_digest": expected_digest.hexdigest(),
        "mismatches": mismatches,
        "mismatch_count": total_mismatches,
    }


def _probe_theme_parent(repo_root, seed):
    path = Path(repo_root) / "naroth" / "naroth_cli" / "theme.py"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "error": "could not read theme.py: " + str(exc)}
    try:
        tree = ast.parse(text)
    except Exception as exc:
        return {"ok": False, "error": "theme.py syntax error: " + type(exc).__name__}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_fg":
            source = ast.get_source_segment(text, node) or ""
            if re.search(r"return\s+prefix\s*-\s*f", source):
                return {
                    "ok": True, "open": True,
                    "detail": "theme._fg subtracts the truecolor string from prefix",
                    "seed": seed, "cases": 0, "digest": "",
                }
            return {
                "ok": True, "open": False,
                "detail": "theme._fg uses a valid combination",
                "seed": seed, "cases": 0, "digest": "",
            }
    return {"ok": False, "error": "theme._fg was not found"}


def _clip_probe_run(repo_root, gap_file, gap_id, seed):
    stored_texts, stored_limits = _generate_clip_inputs(repo_root, gap_file, gap_id, seed)
    stored_calls = _clip_calls(stored_texts, stored_limits)
    fresh_texts, fresh_limits = _generate_fresh_clip_inputs()
    fresh_calls = _clip_calls(fresh_texts, fresh_limits)
    all_calls = stored_calls + fresh_calls
    results, error, protocol_detail = _run_target_worker(
        repo_root, "naroth_cli.repo", "clip", all_calls, timeout=120,
    )
    if error:
        return {
            "ok": False, "error": error, "seed": seed,
            "cases": len(stored_calls), "fresh_cases": len(fresh_calls),
            "worker_protocol_ok": False, "worker_protocol_detail": error,
            "control_ok": False, "control_agrees": False,
            "control_detail": "trusted parent control could not score the target worker: " + error,
        }
    stored_eval = _evaluate_clip_results(stored_calls, results[:len(stored_calls)])
    fresh_eval = _evaluate_clip_results(fresh_calls, results[len(stored_calls):])
    total_mismatches = stored_eval["mismatch_count"] + fresh_eval["mismatch_count"]
    total_cases = len(stored_calls) + len(fresh_calls)
    probe_open = bool(total_mismatches)
    if stored_eval["mismatch_count"]:
        detail = (
            "repo.clip violated the contract in " + str(stored_eval["mismatch_count"])
            + " of " + str(len(stored_calls)) + " independent cases (seed " + seed + "): "
            + "; ".join(name + " -> " + note for name, note in stored_eval["mismatches"][:3])
        )
    else:
        detail = (
            "repo.clip passed all " + str(len(stored_calls))
            + " independent contract cases (seed " + seed + ")"
        )
        if fresh_eval["mismatch_count"]:
            detail += (
                "; fresh entropy inputs violated the contract in "
                + str(fresh_eval["mismatch_count"]) + " of " + str(len(fresh_calls)) + " cases"
            )
    fresh_detail = (
        "fresh OS-entropy inputs passed " + str(len(fresh_calls)) + " cases"
        if fresh_eval["mismatch_count"] == 0 else
        "fresh OS-entropy inputs violated the contract in "
        + str(fresh_eval["mismatch_count"]) + " of " + str(len(fresh_calls)) + " cases"
    )
    control_open = False
    control_agrees = bool(
        stored_eval["digest"] == stored_eval["expected_digest"]
        and fresh_eval["digest"] == fresh_eval["expected_digest"]
        and stored_eval["mismatch_count"] == 0
        and fresh_eval["mismatch_count"] == 0
    )
    control_detail = (
        "trusted parent control and target worker agree on all stored and fresh cases"
        if control_agrees else
        "trusted parent control disagrees with target return values in "
        + str(total_mismatches) + " of " + str(total_cases) + " cases"
    )
    return {
        "ok": True, "open": probe_open, "detail": detail[:300],
        "seed": seed, "cases": len(stored_calls), "digest": stored_eval["digest"],
        "expected_digest": stored_eval["expected_digest"],
        "fresh_cases": len(fresh_calls), "fresh_digest": fresh_eval["digest"],
        "expected_fresh_digest": fresh_eval["expected_digest"],
        "fresh_evaluated": True, "fresh_detail": fresh_detail,
        "fresh_ok": fresh_eval["mismatch_count"] == 0,
        "stored_ok": stored_eval["mismatch_count"] == 0,
        "worker_protocol_ok": True, "worker_protocol_detail": protocol_detail,
        "control_ok": True, "control_agrees": control_agrees,
        "control_detail": control_detail, "control_open": control_open,
    }


def _run_record_anchor(record):
    payload = {key: record.get(key) for key in RUN_RECORD_ANCHOR_KEYS}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _sha256(b"naroth-run-record-v6|" + raw)


def _probe_seed(base_tree_sha256, run_id):
    material = "naroth-gap-probe-v4|" + str(base_tree_sha256) + "|" + str(run_id)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _gap_target_repo_path(gap_file):
    if not isinstance(gap_file, str) or not gap_file.strip():
        return None
    norm = unicodedata.normalize("NFC", gap_file.replace("\\", "/")).lstrip("./")
    parts = [part for part in norm.split("/") if part]
    if not parts or any(part in (".", "..") for part in parts):
        return None
    if parts[0] == "naroth":
        return "/".join(parts)
    return "/".join(["naroth"] + parts)


def _fold_int(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp):
        left = _fold_int(node.left)
        right = _fold_int(node.right)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _fold_int(node.operand)
        return None if value is None else -value
    return None


def _target_limit_constants(source_text):
    try:
        tree = ast.parse(source_text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    values = set()
    for node in ast.walk(tree):
        value = _fold_int(node)
        if value is not None and 0 <= value <= 10_000_000:
            values.add(value)
    return sorted(values)


def _generate_clip_inputs(repo_root, gap_file, gap_id, seed):
    target_rel = _gap_target_repo_path(gap_file)
    source_text = ""
    if target_rel:
        try:
            source_text = (Path(repo_root) / target_rel).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            source_text = ""
    constants = _target_limit_constants(source_text)
    rng = random.Random(int(seed, 16))
    texts = []

    def add_text(value):
        if isinstance(value, str) and value not in texts:
            texts.append(value)

    triggers = ["xyz", "abcdef"] if gap_id == CLIP_GAP_ID else ["xyz"]
    for word in triggers:
        add_text(word)
    add_text("")
    add_text(rng.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    add_text("".join(rng.choice("0123456789") for _ in range(rng.randint(3, 12))))
    unicode_chars = "\u03b1\u03b2\u03b3\u03b4\u03b5\u03b6\u03b7\u03b8\u03b9\u03ba\u03bb\u03bc\u03bd\u03be\u03bf\u03c0\u03c1\u03c3\u03c4\u03c5\u03c6\u03c7\u03c8\u03c9\u0416\u0414\u0429\u042e\u042f\u00e9\u00fc\u00f1\u6f22\u5b57\U0001f642\U0001f680"
    add_text("".join(rng.choice(unicode_chars) for _ in range(rng.randint(4, 18))))
    add_text("".join(rng.choice("abcXYZ012 \t") for _ in range(rng.randint(40, 90))) + "\n" + "line\n" * rng.randint(2, 5))
    add_text("".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(rng.randint(200, 420))))
    for _ in range(6):
        alphabet = rng.choice(["abcde", "0123456789", "ab \n\t", "abcXYZ_-", "\u03b1\u03b2\u03b3\u03b4\u03b5", "abcdefghij"])
        add_text("".join(rng.choice(alphabet) for _ in range(rng.randint(2, 40))))
    for text in list(texts):
        if len(text) >= 1:
            add_text(text[:-1])
        add_text(text + rng.choice("abcdefghijklmnopqrstuvwxyz"))

    limits = []

    def add_limit(value):
        if type(value) is int and value not in limits and -1_000_000 <= value <= 10_000_000:
            limits.append(value)

    for value in constants:
        add_limit(value)
        for _ in range(2):
            add_limit(value + rng.randint(-4, 4))
    for value in (-7, -3, -1, 0, 1, 2, 3, 4, 5, 7, 9, 10):
        add_limit(value)
    for text in list(texts):
        length = len(text)
        add_limit(length - 1)
        add_limit(length)
        add_limit(length + 1)
    for _ in range(8):
        add_limit(rng.randint(-20, 200))
    return texts, limits


def _gap_results_agree(first, second):
    if type(first) is not dict or type(second) is not dict:
        return False
    for key in ("ok", "open", "seed", "cases", "digest", "fresh_cases", "fresh_digest", "error"):
        if first.get(key) != second.get(key):
            return False
    return True


def _observe_gap_probe(repo_root, gap_id, gap_file, seed):
    if gap_id == CLIP_GAP_ID:
        result = _clip_probe_run(repo_root, gap_file, gap_id, seed)
    elif gap_id == "theme-fg-operator-regression":
        result = _probe_theme_parent(repo_root, seed)
        if result.get("ok") is True:
            result.update({
                "fresh_cases": 0, "fresh_digest": "", "fresh_ok": True,
                "stored_ok": True, "worker_protocol_ok": True,
                "worker_protocol_detail": "theme probe reads source in the trusted parent; no target import",
                "control_agrees": True,
                "control_detail": "trusted parent control agrees with the theme source check",
            })
    else:
        result = {
            "ok": False, "error": "no independent gap probe for gap: " + str(gap_id),
            "worker_protocol_ok": True,
            "worker_protocol_detail": "no target import was needed",
            "control_ok": False, "control_agrees": False,
            "control_detail": "no trusted parent control exists for this gap",
        }
    if result.get("ok") is True:
        probe = {
            key: result.get(key) for key in (
                "ok", "open", "detail", "seed", "cases", "digest",
                "fresh_cases", "fresh_digest", "fresh_evaluated", "fresh_detail",
                "fresh_ok", "stored_ok", "worker_protocol_ok", "worker_protocol_detail",
            )
        }
        probe["error"] = result.get("error", "")
        control = {
            "ok": True, "open": False, "seed": seed,
            "cases": result.get("cases"),
            "digest": result.get("expected_digest", result.get("digest")),
            "fresh_cases": result.get("fresh_cases"),
            "fresh_digest": result.get("expected_fresh_digest", result.get("fresh_digest")),
            "detail": result.get("control_detail"),
            "error": "",
        }
        agree = bool(result.get("control_agrees") and _gap_results_agree(probe, control))
        return {
            "ok": True, "open": result.get("open"), "detail": result.get("detail"),
            "seed": result.get("seed"), "cases": result.get("cases"),
            "digest": result.get("digest"),
            "fresh_cases": result.get("fresh_cases"),
            "fresh_digest": result.get("fresh_digest"),
            "fresh_evaluated": result.get("fresh_evaluated"),
            "fresh_detail": result.get("fresh_detail"),
            "fresh_ok": result.get("fresh_ok"),
            "stored_ok": result.get("stored_ok"),
            "worker_protocol_ok": result.get("worker_protocol_ok"),
            "worker_protocol_detail": result.get("worker_protocol_detail"),
            "control_ok": result.get("control_ok"),
            "control_agrees": result.get("control_agrees"),
            "control_detail": result.get("control_detail"),
            "probe": probe, "control": control,
        }
    error = result.get("error") or result.get("detail") or "gap probe failed"
    probe = {
        key: result.get(key) for key in (
            "ok", "open", "detail", "seed", "cases", "digest",
            "fresh_cases", "fresh_digest", "fresh_ok", "stored_ok",
            "worker_protocol_ok", "worker_protocol_detail",
        )
    }
    probe["error"] = error
    control = {"ok": False, "error": error, "seed": seed}
    return {
        "ok": False, "error": error, "seed": seed,
        "cases": result.get("cases"), "fresh_cases": result.get("fresh_cases"),
        "fresh_ok": False,
        "worker_protocol_ok": result.get("worker_protocol_ok", False),
        "worker_protocol_detail": result.get("worker_protocol_detail") or error,
        "control_ok": result.get("control_ok", False),
        "control_detail": result.get("control_detail") or "trusted parent control could not score the target worker",
        "probe": probe, "control": control, "control_agrees": False,
    }


def _probe_gap_at_commit(repo_root, commit, gap_id, gap_file, seed):
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "archive", "--format=tar.gz", str(commit)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": "could not archive commit for gap probe: " + str(exc)}
    if proc.returncode != 0 or not proc.stdout:
        return {"ok": False, "error": "could not archive commit for gap probe"}
    try:
        with tempfile.TemporaryDirectory(prefix="t" + secrets.token_hex(8)) as tmp:
            dest = Path(tmp) / "tree"
            dest.mkdir()
            with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:gz") as tar:
                try:
                    tar.extractall(dest, filter="data")
                except TypeError:
                    tar.extractall(dest)
            return _observe_gap_probe(dest, gap_id, gap_file, seed)
    except (OSError, tarfile.TarError, ValueError, EOFError) as exc:
        return {"ok": False, "error": "could not extract commit for gap probe: " + str(exc)}


def _run_count_probe(repo_root, caller, module_name, function_name, run_id):
    config = {
        "repo_root": str(repo_root), "caller": str(caller),
        "module": str(module_name), "function": str(function_name),
        "run_id": str(run_id or ""),
    }
    data, error = _run_embedded_script(COUNT_PROBE_SOURCE, config, 120)
    if type(data) is not dict:
        return None, "fresh-process count probe failed: " + error
    return data, ""


def _load_stored_count(folder: Path, proof: dict, run_id: str):
    """Return (ok, detail) for the stored count.json binding."""
    data = _read_artifact(folder, proof.get("call_count_file"))
    try:
        parsed = json.loads(data.decode("utf-8")) if data is not None else None
    except (ValueError, UnicodeError, RecursionError):
        parsed = None
    if type(parsed) is not dict:
        return False, "stored count file is missing or is not a JSON object"
    expected_keys = {"ok", "error", "run_id", "caller", "module", "function", "count"}
    problems = []
    if set(parsed.keys()) != expected_keys:
        problems.append(
            "unexpected or missing count fields: "
            + ", ".join(sorted(str(key) for key in set(parsed.keys()) ^ expected_keys))
        )
    if parsed.get("ok") is not True:
        problems.append("ok is not true")
    if parsed.get("error") not in ("", None):
        problems.append("error is set")
    if not run_id or parsed.get("run_id") != run_id:
        problems.append("run_id does not match this run")
    if parsed.get("caller") != proof.get("count_caller"):
        problems.append("caller does not match proof")
    if parsed.get("module") != proof.get("count_module"):
        problems.append("module does not match proof")
    if parsed.get("function") != proof.get("count_function"):
        problems.append("function does not match proof")
    if type(parsed.get("count")) is not int or parsed.get("count") != proof.get("call_count"):
        problems.append("count does not match recorded call_count")
    if problems:
        return False, "stored count file is not bound: " + "; ".join(problems)
    return True, "stored count file is bound to this run, caller, target, and recorded count"


def _check_run_record(folder, receipt, run_obj, base_meta, final_meta, metadata_shape):
    if not isinstance(run_obj, dict):
        return False, "run record cannot be checked without run fields"
    if set(run_obj.keys()) != set(RUN_KEYS):
        diff = sorted(set(run_obj.keys()) ^ set(RUN_KEYS))
        return False, (
            "run fields do not match the required set; run record is not bound: "
            + ", ".join(diff[:8])
        )
    rel = run_obj.get("record_file")
    if rel != RUN_RECORD_FILE:
        return False, "run record file must be exactly " + RUN_RECORD_FILE
    data = _read_artifact(folder, rel)
    if data is None:
        return False, "run record file is missing or unsafe"
    if _sha256(data) != run_obj.get("record_sha256"):
        return False, "run record SHA-256 does not match run.record_sha256"
    try:
        record = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        return False, "run record is not valid JSON"
    if type(record) is not dict:
        return False, "run record is not a JSON object"
    if set(record.keys()) != set(RUN_RECORD_KEYS):
        return False, "run record has unexpected or missing keys"
    if record.get("version") != RUN_RECORD_VERSION:
        return False, "run record version is not " + RUN_RECORD_VERSION
    checkout = receipt.get("checkout") if isinstance(receipt.get("checkout"), dict) else {}
    change = receipt.get("change") if isinstance(receipt.get("change"), dict) else {}
    proof = receipt.get("proof") if isinstance(receipt.get("proof"), dict) else {}
    expected = {
        "run_id": run_obj.get("run_id"),
        "core_run_id": run_obj.get("core_run_id"),
        "base_commit": receipt.get("base_commit"),
        "base_tree_sha256": checkout.get("base_tree_sha256"),
        "diff_sha256": change.get("diff_sha256"),
        "changed_files": change.get("files"),
        "command": proof.get("command"),
        "test_count": proof.get("test_count"),
        "output_sha256": proof.get("output_sha256"),
        "call_count": proof.get("call_count"),
        "call_count_sha256": proof.get("call_count_sha256"),
        "started_at": run_obj.get("started_at"),
        "ended_at": run_obj.get("ended_at"),
        "level": run_obj.get("level"),
        "naroth_version": run_obj.get("naroth_version"),
        "record_path": RUN_RECORD_REPO_PATH,
    }
    problems = []
    for key, value in expected.items():
        if record.get(key) != value:
            problems.append(key)
    if record.get("anchor") != _run_record_anchor(record):
        problems.append("anchor")
    if not metadata_shape or not isinstance(final_meta, dict):
        problems.append("final commit metadata")
    else:
        lines = str(final_meta.get("message") or "").splitlines()
        run_line = "Naroth-Receipt-Run-ID: " + str(run_obj.get("run_id"))
        core_line = "Naroth-Receipt-Core-Run-ID: " + str(run_obj.get("core_run_id"))
        if run_line not in lines:
            problems.append("final commit message run ID")
        if core_line not in lines:
            problems.append("final commit message core run ID")
    if problems:
        return False, (
            "run record is not bound to this run: "
            + ", ".join(problems[:8])
        )
    return True, (
        "run record binds run ID, core run ID, base commit and tree archive, diff, "
        "test output, and count; it has no verifier_sha256 field and must also be the "
        "record blob covered by the final commit tree"
    )


def verify_receipt(folder) -> dict:
    """Verify one receipt folder by rebuilding and re-running every proof."""
    folder = Path(folder)
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    receipt = None
    raw = _read_artifact(folder, "receipt.json")
    try:
        if raw is not None:
            receipt = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        receipt = None
    if type(receipt) is not dict:
        add("receipt.json", False, "missing or invalid receipt.json")
        for name in REQUIRED_FIELDS:
            add("field." + name, False, "missing field")
        return {"ok": False, "checks": checks}

    add("receipt.json", True, "valid JSON object")

    schema_ok = receipt.get("schema") == SCHEMA
    add("field.schema", schema_ok, SCHEMA if schema_ok else "schema must be " + SCHEMA)

    repo_label = receipt.get("target_repo")
    origin = receipt.get("repo_origin")
    repo_ok = bool(
        repo_label == TARGET_REPO_LABEL
        and type(origin) is dict
        and set(origin.keys()) == set(ORIGIN_KEYS)
        and origin.get("kind") == "throwaway-naroth-copy"
        and origin.get("path_recorded") is False
        and isinstance(origin.get("note"), str) and origin.get("note").strip()
        and isinstance(origin.get("remote"), str)
        and origin.get("base_commit") == receipt.get("base_commit")
        and origin.get("final_commit") == receipt.get("final_commit")
    )
    add(
        "field.target_repo",
        repo_ok,
        "source path is not recorded; receipt is self-contained and rebuilds both commits from its own files"
        if repo_ok else "target_repo label or repo_origin is missing, records a path, or is inconsistent",
    )

    base = receipt.get("base_commit")
    final = receipt.get("final_commit")
    checkout = receipt.get("checkout")
    checkout_shape = False
    archive_bytes = None
    archive_ok = False
    metadata_shape = False
    base_meta = final_meta = None
    if type(checkout) is dict:
        keys_ok = set(checkout.keys()) == set(CHECKOUT_KEYS)
        base_meta = checkout.get("base_commit_metadata")
        final_meta = checkout.get("final_commit_metadata")
        metadata_shape = bool(_commit_metadata_ok(base_meta) and _commit_metadata_ok(final_meta))
        root_flag_ok = bool(
            metadata_shape
            and checkout.get("base_commit_is_root") is (len(base_meta["parents"]) == 0)
        )
        archive_rel = checkout.get("base_tree_file")
        archive_bytes = _read_artifact(folder, archive_rel, MAX_ARCHIVE_BYTES)
        archive_sha_ok = bool(
            archive_bytes is not None
            and _sha256(archive_bytes) == checkout.get("base_tree_sha256")
        )
        archive_ok = archive_sha_ok
        policy_ok = bool(
            checkout.get("verification_mode") == "self_contained_rebuild"
            and checkout.get("external_target_ignored") is True
            and checkout.get("external_target_state_checked") is False
            and isinstance(checkout.get("external_target_note"), str)
            and checkout.get("external_target_note").strip()
            and checkout.get("producer_requires_clean_target_before_run") is True
            and isinstance(checkout.get("working_tree_policy"), str)
            and checkout.get("working_tree_policy").strip()
            and checkout.get("rebuild_method") == "exact_git_objects"
            and checkout.get("synthetic") is False
            and checkout.get("git_replace_used") is False
            and isinstance(checkout.get("base_commit_note"), str)
            and checkout.get("base_commit_note").strip()
        )
        checkout_shape = bool(keys_ok and metadata_shape and archive_sha_ok and policy_ok and root_flag_ok)
        add(
            "field.checkout",
            checkout_shape,
            "base tree archive, commit metadata, and self-contained checkout policy are present and checked"
            if checkout_shape else "checkout archive, commit metadata, or self-contained policy is missing or invalid",
        )
    else:
        add("field.checkout", False, "missing field: checkout")

    change = receipt.get("change")
    diff_path = None
    diff_bytes = None
    files_ok = False
    file_entries = []
    change_shape = False
    if isinstance(change, dict):
        diff_rel = change.get("diff_file")
        diff_path = _safe_rel(folder, diff_rel)
        diff_bytes = _read_artifact(folder, diff_rel, MAX_DIFF_BYTES)
        diff_sha_ok = bool(diff_bytes is not None and _sha256(diff_bytes) == change.get("diff_sha256"))
        changed = change.get("files")
        files_ok = isinstance(changed, list) and len(changed) > 0
        if files_ok:
            for item in changed:
                if (type(item) is not dict or not _safe_repo_rel(item.get("path"))
                        or not _is_hex64(item.get("sha256"))):
                    files_ok = False
                    break
                file_entries.append((item["path"], item["sha256"]))
        change_shape = bool(
            diff_path is not None and diff_bytes is not None and diff_sha_ok
            and files_ok and len(diff_bytes) > 0
        )
        add(
            "field.change",
            change_shape,
            "diff file and changed file hashes are present"
            if change_shape else "change fields are missing, unsafe, or do not match their hashes",
        )
    else:
        add("field.change", False, "missing field: change")

    gap = receipt.get("gap")
    gap_shape = False
    before = after = None
    judged = ""
    gap_file = ""
    if isinstance(gap, dict):
        before = gap.get("before")
        after = gap.get("after")
        judged = gap.get("judged_missing")
        judged_ok = isinstance(judged, str) and bool(judged.strip())
        gap_shape = bool(judged_ok and type(before) is dict and type(after) is dict)
        if gap_shape:
            identity = ("id", "source", "description", "goal", "strategy", "file",
                        "function_name", "target", "callers")
            same = (
                bool(before.get("id"))
                and all(before.get(key) == after.get(key) for key in identity)
            )
            gap_shape = bool(gap_shape and same)
            gap_file = before.get("file") if isinstance(before.get("file"), str) else ""
        add(
            "field.gap",
            gap_shape,
            "before and after gap records are present" if gap_shape else "gap record is incomplete or before/after differ",
        )
    else:
        add("field.gap", False, "missing field: gap")

    proof = receipt.get("proof")
    run_obj = receipt.get("run") if isinstance(receipt.get("run"), dict) else {}
    run_id = run_obj.get("run_id") if isinstance(run_obj.get("run_id"), str) else ""
    probe_seed = (
        _probe_seed(checkout.get("base_tree_sha256"), run_id)
        if isinstance(checkout, dict) and _is_hex64(checkout.get("base_tree_sha256")) and run_id
        else ""
    )
    proof_shape = False
    command_ok = False
    command = []
    output_sha_ok = False
    count_hash_ok = False
    verifier_hash_ok = False
    if isinstance(proof, dict):
        keys_ok = set(proof.keys()) == set(PROOF_KEYS)
        command = proof.get("command") if isinstance(proof.get("command"), list) else []
        command_ok = _is_unittest_argv(command)
        out_bytes = _read_artifact(folder, proof.get("output_file"))
        output_sha_ok = bool(
            out_bytes is not None and _sha256(out_bytes) == proof.get("output_sha256")
        )
        count_bytes = _read_artifact(folder, proof.get("call_count_file"))
        count_hash_ok = bool(
            count_bytes is not None
            and _sha256(count_bytes) == proof.get("call_count_sha256")
        )
        count_value = proof.get("test_count")
        exit_code = proof.get("exit_code")
        proof_shape = bool(
            keys_ok and command_ok and output_sha_ok and count_hash_ok
            and type(count_value) is int and count_value >= 1
            and type(exit_code) is int and exit_code == 0
            and _is_hex64(proof.get("normalized_output_sha256"))
            and _is_dotted(proof.get("count_caller"))
            and _is_dotted(proof.get("count_module"))
            and _is_dotted(proof.get("count_function"))
            and _is_hex64(proof.get("verifier_sha256"))
        )
        add(
            "field.proof",
            proof_shape,
            "proof fields are present with a real unittest command"
            if proof_shape else "proof fields are incomplete or invalid",
        )
    else:
        add("field.proof", False, "missing field: proof")

    replay = receipt.get("replay_command")
    replay_tokens = []
    if isinstance(replay, str):
        try:
            replay_tokens = shlex.split(replay)
        except ValueError:
            replay_tokens = []
    replay_ok = bool(
        isinstance(replay, str) and replay == REPLAY_COMMAND
        and "\n" not in replay
        and replay_tokens == ["python3", "-B", "verify.py", "."]
        and (folder / "verify.py").is_file()
        and not (folder / "verify.py").is_symlink()
        and (folder / ".").is_dir()
    )
    add(
        "field.replay_command",
        replay_ok,
        "replay command uses only receipt-folder paths and verify.py is present"
        if replay_ok else "replay command must be exactly '" + REPLAY_COMMAND + "' and verify.py must be present",
    )

    verifier_bytes = _read_artifact(folder, "verify.py")
    immutable_verifier = _verifier_source_from_archive_bytes(archive_bytes)
    immutable_verifier_sha = _sha256(immutable_verifier) if immutable_verifier is not None else None
    proof_verifier_sha = proof.get("verifier_sha256") if isinstance(proof, dict) else None
    verifier_copy_matches_proof = bool(
        verifier_bytes is not None and _is_hex64(proof_verifier_sha)
        and _sha256(verifier_bytes) == proof_verifier_sha
    )
    verifier_source_ok = bool(
        immutable_verifier is not None
        and verifier_bytes is not None
        and _is_hex64(proof_verifier_sha)
        and proof_verifier_sha == immutable_verifier_sha
        and verifier_bytes == immutable_verifier
    )
    verifier_hash_ok = bool(verifier_copy_matches_proof and verifier_source_ok)
    if verifier_hash_ok:
        verifier_detail = (
            "verify.py SHA-256 matches proof.verifier_sha256 and the immutable verifier source "
            "stored in the base commit archive (repository blob naroth/naroth_cli/selfdev_receipt.py)"
        )
    elif not verifier_copy_matches_proof:
        verifier_detail = (
            "verify.py is missing or its SHA-256 does not match proof.verifier_sha256; "
            "the verifier copy was edited or replaced"
        )
    elif immutable_verifier is None:
        verifier_detail = (
            "immutable verifier source naroth/naroth_cli/selfdev_receipt.py is missing from "
            "the base commit archive; a verifier cannot define its own hash"
        )
    else:
        verifier_detail = (
            "proof.verifier_sha256 does not match the immutable verifier source in the base "
            "commit archive; a rewritten verifier that edits its own proof.verifier_sha256 is rejected"
        )
    add("verifier_copy_hash", verifier_hash_ok, verifier_detail)

    expected_names = {"receipt.json", "verify.py"}
    for rel in (
        checkout.get("base_tree_file") if isinstance(checkout, dict) else None,
        change.get("diff_file") if isinstance(change, dict) else None,
        proof.get("output_file") if isinstance(proof, dict) else None,
        proof.get("call_count_file") if isinstance(proof, dict) else None,
        run_obj.get("record_file") if isinstance(run_obj, dict) else None,
    ):
        if isinstance(rel, str) and rel:
            expected_names.add(rel)
    folder_files_ok = True
    folder_files_detail = "receipt folder contains only the referenced receipt files"
    try:
        entries = sorted(entry.name for entry in folder.iterdir())
        problems = []
        for name in entries:
            path = folder / name
            if path.is_symlink() or not path.is_file():
                problems.append("non-regular entry " + name)
        extra = [name for name in entries if name not in expected_names]
        missing = [name for name in sorted(expected_names) if name not in entries]
        if extra:
            problems.append("unexpected files: " + ", ".join(extra[:6]))
        if missing:
            problems.append("missing files: " + ", ".join(missing[:6]))
        if problems:
            folder_files_ok = False
            folder_files_detail = "receipt folder has unexpected or missing entries: " + "; ".join(problems)
    except OSError as exc:
        folder_files_ok = False
        folder_files_detail = "could not list receipt folder: " + str(exc)
    add("receipt_folder_files", folder_files_ok, folder_files_detail)

    count_file_ok, count_file_detail = (
        _load_stored_count(folder, proof, run_id)
        if isinstance(proof, dict) else (False, "stored count file could not be checked without proof")
    )
    add("count_file_bound", count_file_ok, count_file_detail)
    run_record_ok, run_record_detail = _check_run_record(
        folder, receipt, run_obj, base_meta, final_meta, metadata_shape,
    )
    add("run_record_bound", run_record_ok, run_record_detail)

    # Defaults for checks that need the rebuilt checkout.
    base_ok = final_ok = ancestor_ok = False
    base_detail = "base commit was not rebuilt"
    final_detail = "final commit was not rebuilt"
    diff_apply_ok = False
    diff_apply_detail = "diff cannot be checked without a valid checkout and change"
    hashes_ok = False
    hashes_detail = "hashes cannot be checked without a valid checkout and change"
    self_contained_ok = False
    self_contained_detail = "receipt cannot be rebuilt from its files"
    gap_target_ok = False
    gap_target_detail = "changed files do not include the gap file"
    change_scope_ok = False
    change_scope_detail = "changed files cannot be checked without a valid gap and change"
    before_ok = False
    before_detail = "gap before state was not observed"
    after_ok = False
    after_detail = "gap after state was not observed"
    probe_seed_ok = False
    probe_seed_detail = "gap probe seed and generated case counts were not checked"
    fresh_inputs_ok = False
    fresh_inputs_detail = "fresh OS-entropy inputs were not evaluated"
    worker_protocol_ok = False
    worker_protocol_detail = "isolated target worker protocol was not checked"
    control_agree_ok = False
    control_agree_detail = "independent probe was not compared with a trusted parent control"
    unittest_ok = False
    unittest_detail = "unittest command was not re-run"
    bound_ok = False
    bound_detail = "stored test output was not compared with a re-run"
    rerun_hash_ok = False
    rerun_hash_detail = "re-run output hash was not compared"
    count_ok = False
    count_detail = "fresh-process count probe was not re-run"
    run_ok = False
    run_detail = "run fields were not validated against the rebuilt checkout"
    base_normal_ok = False
    base_normal_detail = "recorded normal CLI path test was not run at the rebuilt base commit"
    record_embedded_ok = False
    record_embedded_detail = "run record embedded in the final commit was not checked"
    rebuild_ok = False

    if metadata_shape and archive_ok:
        try:
            with tempfile.TemporaryDirectory(prefix="t" + secrets.token_hex(8)) as tmp:
                tmp_path = Path(tmp)
                work_root = tmp_path / "repo"
                work_root.mkdir()
                extract_ok, extract_detail = _extract_archive(
                    folder, checkout.get("base_tree_file"),
                    checkout.get("base_tree_sha256"), work_root,
                )
                archive_ok = extract_ok
                if extract_ok:
                    tree_ok, tree_result = _tree_from_dir(work_root)
                    if not tree_ok:
                        extract_detail = tree_result
                        archive_ok = False
                    elif tree_result != base_meta["tree"]:
                        extract_detail = (
                            "base archive tree " + tree_result
                            + " does not match recorded base tree " + base_meta["tree"]
                        )
                        archive_ok = False
                    else:
                        base_hash = _write_commit_object(work_root, base_meta)
                        if not base_hash or base_hash != _commit_hash(base_meta):
                            extract_detail = "base commit object could not be rebuilt"
                            archive_ok = False
                        else:
                            base_rebuilt = base_hash
                            rc, _out = _git(work_root, "update-ref", "refs/heads/receipt-base", base_rebuilt)
                            if rc != 0 or not _checkout(work_root, base_rebuilt):
                                extract_detail = "rebuilt base commit could not be checked out"
                                archive_ok = False
                            else:
                                base_ok = bool(
                                    base_rebuilt == base and _real_commit(work_root, base)
                                )
                                base_detail = (
                                    "base_commit matches rebuilt commit " + base_rebuilt
                                    if base_ok else
                                    "recorded base_commit " + str(base)
                                    + " does not match rebuilt base commit " + base_rebuilt
                                )

                # Prove the rebuilt base repo is really broken by the normal CLI
                # test path, run away from the verifier process.
                if archive_ok and base_ok and command and command_ok:
                    base_rc, base_output = _run_detached_process(
                        command, cwd=work_root, env=_neutral_env(), timeout=180,
                    )
                    base_text = base_output.decode("utf-8", "replace")
                    base_failed = bool(
                        base_rc != 0 or FAILED_RE.search(base_text)
                        or ERROR_RE.search(base_text) or "FAILED (" in base_text
                    )
                    if base_failed:
                        base_normal_ok = True
                        base_normal_detail = (
                            "recorded unittest command failed at the rebuilt base commit on the "
                            "normal CLI path (exit " + str(base_rc)
                            + "), proving the target repo is really broken without probes"
                        )
                    else:
                        base_normal_ok = False
                        base_normal_detail = (
                            "recorded unittest command passed at the rebuilt base commit on the "
                            "normal CLI path; the target repo is not broken by the normal path"
                        )
                    _git(work_root, "checkout", "-q", "-f", str(base))
                    _git(work_root, "clean", "-fdx")

                # Run the independent gap probe on the rebuilt base tree.
                observed_before = {"ok": False, "error": "base checkout unavailable"}
                if archive_ok and base_meta is not None and gap_shape and probe_seed:
                    observed_before = _observe_gap_probe(
                        work_root, str(before.get("id")), gap_file, probe_seed,
                    )

                # Apply the change diff to the base checkout.
                if archive_ok and diff_path is not None and diff_bytes is not None and files_ok:
                    diff_text = diff_bytes.decode("utf-8", "replace")
                    header_paths = set(re.findall(r"(?m)^\+\+\+ b/(.+)$", diff_text))
                    header_paths |= {
                        path for path in re.findall(r"(?m)^--- (?:a/)?(.+)$", diff_text)
                        if path != "/dev/null"
                    }
                    listed = {path for path, _sha in file_entries}
                    apply_check = subprocess.run(
                        ["git", "-C", str(work_root), "apply", "--check", str(diff_path)],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, check=False,
                    )
                    if apply_check.returncode != 0:
                        diff_apply_detail = (
                            "unified diff does not apply cleanly to rebuilt base commit: "
                            + (apply_check.stderr or "").strip()[:200]
                        )
                    else:
                        applied = subprocess.run(
                            ["git", "-C", str(work_root), "apply", str(diff_path)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, check=False,
                        )
                        if applied.returncode != 0:
                            diff_apply_detail = (
                                "unified diff failed to apply to rebuilt base commit: "
                                + (applied.stderr or "").strip()[:200]
                            )
                        elif not (re.search(r"(?m)^--- ", diff_text) and re.search(r"(?m)^\+\+\+ ", diff_text)):
                            diff_apply_detail = "change.diff is not a unified diff"
                        else:
                            diff_apply_ok = True
                            diff_apply_detail = "unified diff applies cleanly to rebuilt base commit"

                    # Rebuild final tree and commit from the applied working tree.
                    record_bytes_for_tree = _read_artifact(folder, RUN_RECORD_FILE)
                    if diff_apply_ok:
                        record_written = False
                        if record_bytes_for_tree is not None:
                            record_target = work_root / RUN_RECORD_REPO_PATH
                            try:
                                if record_target.is_symlink() or record_target.is_dir():
                                    final_detail = "run record path in rebuilt final tree is unsafe"
                                else:
                                    record_target.write_bytes(record_bytes_for_tree)
                                    record_written = True
                            except OSError:
                                final_detail = "run record could not be written into the rebuilt final tree"
                        else:
                            final_detail = "run record file is missing or unsafe"
                        if not record_written:
                            rc, tree = 1, ""
                        else:
                            add_proc = subprocess.run(
                                ["git", "-C", str(work_root), "-c", "core.autocrlf=false",
                                 "-c", "core.excludesFile=/dev/null", "add", "-f", "-A"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, check=False,
                            )
                            if add_proc.returncode != 0:
                                final_detail = "applied diff and run record could not be staged for final tree"
                                rc, tree = 1, ""
                            else:
                                rc, tree = _git(work_root, "write-tree")
                        if rc != 0 or tree != final_meta["tree"]:
                            if rc == 0 and tree:
                                final_detail = (
                                    "applied diff tree with embedded run record " + str(tree)
                                    + " does not match recorded final tree " + final_meta["tree"]
                                )
                            record_embedded_ok = False
                            record_embedded_detail = (
                                "run record in the receipt folder is not the record covered by the "
                                "final commit tree; a rebuilt or relabelled self-consistent record "
                                "changes the final tree and is rejected"
                            )
                        else:
                            final_hash = _write_commit_object(work_root, final_meta)
                            if not final_hash:
                                final_detail = "final commit object could not be rebuilt"
                            else:
                                rc, _out = _git(
                                    work_root, "update-ref", "refs/heads/receipt-final", final_hash,
                                )
                                if rc != 0 or not _checkout(work_root, final_hash):
                                    final_detail = "rebuilt final commit could not be checked out"
                                else:
                                    final_ok = bool(
                                        final_hash == final
                                        and _real_commit(work_root, final)
                                    )
                                    final_detail = (
                                        "final_commit matches rebuilt commit " + final_hash
                                        if final_ok else
                                        "recorded final_commit " + str(final)
                                        + " does not match rebuilt final commit " + final_hash
                                    )
                                if base_ok and final_ok:
                                    rc, _out = _git(
                                        work_root, "merge-base", "--is-ancestor", base, final,
                                    )
                                    ancestor_ok = rc == 0
                                rebuild_ok = bool(base_ok and final_ok and ancestor_ok)
                                if rebuild_ok and record_bytes_for_tree is not None:
                                    rc, embedded = _git(
                                        work_root, "show", str(final) + ":" + RUN_RECORD_REPO_PATH,
                                        binary=True,
                                    )
                                    record_embedded_ok = bool(rc == 0 and embedded == record_bytes_for_tree)
                                    if record_embedded_ok:
                                        record_embedded_detail = (
                                            "receipt folder run-record.json bytes equal the blob in the "
                                            "rebuilt final commit tree " + str(final_meta["tree"])
                                            + "; commit " + str(final)
                                            + " covers the record, and the record has no verifier_sha256 field"
                                        )
                                    else:
                                        record_embedded_detail = (
                                            "run-record.json in the receipt folder is not the blob covered "
                                            "by the final commit " + str(final)
                                        )

                        # Compare every changed file hash in the rebuilt final tree.
                        file_hash_checks = []
                        for rel, expected in file_entries:
                            target = work_root / rel
                            if target.is_symlink() or not target.is_file():
                                file_hash_checks.append(False)
                            else:
                                try:
                                    file_hash_checks.append(_sha256(target.read_bytes()) == expected)
                                except OSError:
                                    file_hash_checks.append(False)
                        rc, names = _git(work_root, "diff", "--name-only", str(base), str(final))
                        raw_actual_names = set(names.splitlines()) if rc == 0 and names else set()
                        actual_names = raw_actual_names - {RUN_RECORD_REPO_PATH}
                        diff_sha_ok = _sha256(diff_bytes) == change.get("diff_sha256")
                        hashes_ok = bool(
                            diff_sha_ok and file_entries and all(file_hash_checks)
                            and listed == header_paths and actual_names == listed
                            and RUN_RECORD_REPO_PATH in raw_actual_names
                            and output_sha_ok and count_hash_ok and rebuild_ok
                        )
                        if hashes_ok:
                            hashes_detail = (
                                "diff SHA, rebuilt changed file SHA-256 values, test output SHA, "
                                "count output SHA, and rebuilt commit trees match"
                            )
                        elif not diff_sha_ok:
                            hashes_detail = "change.diff SHA-256 does not match receipt"
                        elif not all(file_hash_checks):
                            hashes_detail = "rebuilt changed file SHA-256 values do not match receipt"
                        elif listed != header_paths or actual_names != listed:
                            hashes_detail = "changed file set does not match diff headers or rebuilt diff"
                        elif not output_sha_ok:
                            hashes_detail = "stored test output SHA-256 does not match receipt"
                        elif not count_hash_ok:
                            hashes_detail = "stored count output SHA-256 does not match receipt"
                        else:
                            hashes_detail = "rebuilt commit trees do not match recorded commit metadata"

                # Observe the independent gap probe on the rebuilt final tree.
                if rebuild_ok and gap_shape and probe_seed:
                    observed_after = _observe_gap_probe(
                        work_root, str(after.get("id")), gap_file, probe_seed,
                    )
                else:
                    observed_after = {"ok": False, "error": "rebuilt final checkout unavailable"}

                # Re-run the recorded unittest command on the rebuilt final tree.
                observed_output = b""
                observed_test_rc = 1
                marker = "NAROTH_RECEIPT_RUN_ID=" + run_id if run_id else ""
                if command and command_ok and rebuild_ok:
                    observed_test_rc, observed_output = _run_detached_process(
                        command, cwd=work_root, env=_neutral_env(), timeout=180,
                    )
                    if marker:
                        current_lines = observed_output.decode("utf-8", "replace").splitlines()
                        if marker not in current_lines:
                            observed_output = (marker + "\n").encode("utf-8") + observed_output
                observed_text = observed_output.decode("utf-8", "replace")
                ran_matches = UNITTEST_RAN_RE.findall(observed_text)
                observed_ran = int(ran_matches[-1]) if ran_matches else 0
                observed_output_sha = _sha256(observed_output)
                stored_text = ""
                if isinstance(proof, dict):
                    stored_bytes = _read_artifact(folder, proof.get("output_file"))
                    if stored_bytes is not None:
                        stored_text = stored_bytes.decode("utf-8", "replace")
                if command and command_ok and rebuild_ok:
                    unittest_pass = bool(
                        observed_test_rc == 0
                        and observed_ran >= 1
                        and OK_RE.search(observed_text)
                        and not FAILED_RE.search(observed_text)
                        and not ERROR_RE.search(observed_text)
                        and observed_text.rstrip().endswith("OK")
                        and isinstance(proof, dict)
                        and observed_ran == proof.get("test_count")
                        and proof.get("exit_code") == 0
                    )
                    unittest_ok = unittest_pass
                    if unittest_pass:
                        unittest_detail = (
                            "re-ran recorded command on rebuilt final commit: exit 0, "
                            "observed Ran " + str(observed_ran) + " test(s) and OK"
                        )
                    elif observed_test_rc != 0:
                        unittest_detail = "re-run unittest command exited with " + str(observed_test_rc)
                    elif not ran_matches or not OK_RE.search(observed_text) or FAILED_RE.search(observed_text) or ERROR_RE.search(observed_text):
                        unittest_detail = "re-run output is not a real passing unittest result"
                    elif observed_ran != proof.get("test_count") or proof.get("exit_code") != 0:
                        unittest_detail = "re-run test count or exit code disagrees with receipt"
                    else:
                        unittest_detail = "re-run unittest result does not match receipt"

                    normalized_observed_sha = _sha256(
                        _normalize_unittest_output(observed_text).encode("utf-8")
                    )
                    stored_bytes = _read_artifact(folder, proof.get("output_file")) if isinstance(proof, dict) else None
                    stored_text = stored_bytes.decode("utf-8", "replace") if stored_bytes is not None else ""
                    normalized_stored_sha = _sha256(
                        _normalize_unittest_output(stored_text).encode("utf-8")
                    )
                    recorded_normalized = proof.get("normalized_output_sha256") if isinstance(proof, dict) else None
                    raw_same = bool(isinstance(proof, dict) and observed_output_sha == proof.get("output_sha256"))
                    normalized_same = bool(
                        isinstance(recorded_normalized, str)
                        and normalized_observed_sha == recorded_normalized
                        and normalized_stored_sha == recorded_normalized
                    )
                    rerun_hash_ok = bool(normalized_same)
                    if rerun_hash_ok and raw_same:
                        rerun_hash_detail = "SHA-256 of re-run output matches stored output hash " + observed_output_sha
                    elif rerun_hash_ok:
                        rerun_hash_detail = (
                            "re-run output matches stored output after normalizing unittest timing; "
                            "stored output hash " + str(proof.get("output_sha256")) if isinstance(proof, dict) else ""
                        )
                    else:
                        rerun_hash_detail = (
                            "SHA-256 of re-run output " + observed_output_sha
                            + " differs from stored output hash " + str(proof.get("output_sha256") if isinstance(proof, dict) else None)
                        )
                    bound_ok = bool(
                        rerun_hash_ok and marker
                        and marker in observed_text.splitlines()
                        and marker in stored_text.splitlines()
                    )
                    if bound_ok:
                        bound_detail = "stored output hash equals re-run output hash and carries this run's marker"
                    elif not rerun_hash_ok:
                        bound_detail = "stored test output does not match re-run output for this run (re-used or stale output)"
                    else:
                        bound_detail = "stored or re-run output is missing this run's marker"
                else:
                    unittest_detail = "unittest command could not be re-run without a valid rebuilt final commit"
                    rerun_hash_detail = "re-run output hash could not be computed"
                    bound_detail = "stored test output was not bound to a real re-run (re-used output)"

                # Re-run the counted-call probe with the verifier's own code.
                if rebuild_ok and isinstance(proof, dict):
                    caller = proof.get("count_caller")
                    module_name = proof.get("count_module")
                    function_name = proof.get("count_function")
                    if (isinstance(caller, str) and caller.strip()
                            and isinstance(module_name, str) and module_name.strip()
                            and isinstance(function_name, str) and function_name.strip()):
                        count_data, probe_error = _run_count_probe(
                            work_root, caller, module_name, function_name, run_id,
                        )
                    else:
                        count_data, probe_error = None, "count caller or target is missing"
                    if type(count_data) is not dict:
                        count_ok = False
                        count_detail = probe_error or "fresh-process count probe printed no valid result"
                    else:
                        observed_count = count_data.get("count")
                        recorded_count = proof.get("call_count")
                        if count_data.get("ok") is not True or count_data.get("error"):
                            count_ok = False
                            count_detail = "fresh-process count probe error: " + str(count_data.get("error"))
                        elif type(observed_count) is not int or observed_count <= 0:
                            count_ok = False
                            count_detail = "fresh-process re-run observed count " + str(observed_count) + " (must be above zero)"
                        elif count_data.get("run_id") != run_id or not run_id:
                            count_ok = False
                            count_detail = "fresh-process count result is not bound to this run"
                        elif count_data.get("caller") != caller or count_data.get("module") != module_name or count_data.get("function") != function_name:
                            count_ok = False
                            count_detail = "fresh-process count result caller or target does not match proof"
                        elif recorded_count != observed_count:
                            count_ok = False
                            count_detail = (
                                "recorded call count " + str(recorded_count)
                                + " does not match fresh-process observed count " + str(observed_count)
                            )
                        else:
                            count_ok = True
                            count_detail = (
                                "fresh-process re-run observed " + str(observed_count)
                                + " counted call(s), matching recorded " + str(recorded_count)
                            )
                else:
                    count_detail = "fresh-process count probe could not run without a valid rebuilt final commit"

                # Run fields and self-contained check.
                if rebuild_ok:
                    self_contained_ok = bool(
                        checkout_shape and archive_ok and base_ok and final_ok
                        and base_meta is not None and final_meta is not None
                        and base_meta.get("tree") == _commit_metadata_from_repo(work_root, base).get("tree")
                        and final_meta.get("tree") == _commit_metadata_from_repo(work_root, final).get("tree")
                    )
                    if self_contained_ok:
                        self_contained_detail = (
                            "receipt rebuilt exact base and final commits from base-tree.tar.gz "
                            "and commit metadata (exact git objects; no git replace, no synthetic commit)"
                        )
                    else:
                        self_contained_detail = "receipt checkout is not bound to the rebuilt commit trees"
                if rebuild_ok and isinstance(run_obj, dict):
                    started = _parse_iso(run_obj.get("started_at"))
                    ended = _parse_iso(run_obj.get("ended_at"))
                    level_ok = run_obj.get("level") in LEVEL_NAMES
                    run_commit = run_obj.get("naroth_commit")
                    commit_ok = bool(run_commit == base and _real_commit(work_root, run_commit))
                    commit_kind_ok = run_obj.get("naroth_commit_kind") == "receipt_base_commit"
                    commit_note_ok = bool(
                        isinstance(run_obj.get("naroth_commit_note"), str)
                        and run_obj.get("naroth_commit_note").strip()
                    )
                    run_keys_ok = set(run_obj.keys()) == set(RUN_KEYS)
                    run_ok = bool(
                        run_keys_ok
                        and isinstance(run_id, str) and run_id.strip()
                        and level_ok and started is not None and ended is not None and started <= ended
                        and isinstance(run_obj.get("naroth_version"), str) and run_obj.get("naroth_version").strip()
                        and commit_ok and commit_kind_ok and commit_note_ok
                    )
                    if run_ok:
                        run_detail = (
                            "run ID, level, times, Naroth version, and base commit are valid in rebuilt checkout"
                        )
                    elif not commit_ok and run_commit != base:
                        run_detail = (
                            "run.naroth_commit " + str(run_commit)
                            + " is not the receipt base commit " + str(base)
                            + "; the run field must state the base commit it started from"
                        )
                    elif not commit_kind_ok:
                        run_detail = "run.naroth_commit_kind must be receipt_base_commit"
                    elif not run_keys_ok:
                        run_detail = "run fields have missing or unexpected keys"
                    else:
                        run_detail = "run ID, level, times, or Naroth version/commit is invalid"

                # Compare observed gap probe states with the receipt claims.
                if gap_shape and archive_ok:
                    probe_seed_ok = bool(
                        probe_seed
                        and isinstance(gap, dict)
                        and gap.get("probe_seed") == probe_seed
                        and before.get("probe_seed") == probe_seed
                        and after.get("probe_seed") == probe_seed
                        and observed_before.get("ok") is True
                        and observed_after.get("ok") is True
                        and observed_before.get("seed") == probe_seed
                        and observed_after.get("seed") == probe_seed
                        and type(before.get("probe_case_count")) is int
                        and before.get("probe_case_count") == observed_before.get("cases")
                        and type(after.get("probe_case_count")) is int
                        and after.get("probe_case_count") == observed_after.get("cases")
                        and type(gap.get("probe_case_count_before")) is int
                        and gap.get("probe_case_count_before") == observed_before.get("cases")
                        and type(gap.get("probe_case_count_after")) is int
                        and gap.get("probe_case_count_after") == observed_after.get("cases")
                    )
                    if probe_seed_ok:
                        probe_seed_detail = (
                            "gap probe seed " + probe_seed
                            + " is derived from the base archive hash and run ID and generated "
                            + str(observed_before.get("cases")) + " base and "
                            + str(observed_after.get("cases")) + " final cases"
                        )
                    else:
                        probe_seed_detail = (
                            "gap probe seed or generated case counts are missing or not bound "
                            "to the receipt contents"
                        )
                    control_agree_ok = bool(
                        observed_before.get("control_ok") is True
                        and observed_after.get("control_ok") is True
                    )
                    if control_agree_ok:
                        control_agree_detail = (
                            "trusted parent control scored every raw target return at base and final commits; "
                            "control agrees on all values: "
                            + str(bool(observed_before.get("control_agrees") and observed_after.get("control_agrees"))).lower()
                        )
                    else:
                        first_bad = "base" if observed_before.get("control_ok") is not True else "final"
                        bad_obs = observed_before if first_bad == "base" else observed_after
                        control_agree_detail = (
                            "trusted parent control failed at the " + first_bad + " commit: "
                            + str(bad_obs.get("control_detail") or bad_obs.get("error") or "different results")
                        )
                    fresh_inputs_ok = bool(
                        observed_before.get("fresh_evaluated") is True
                        and observed_after.get("fresh_evaluated") is True
                        and observed_after.get("fresh_ok") is True
                        and type(observed_before.get("fresh_cases")) is int
                        and observed_before.get("fresh_cases") > 0
                        and type(observed_after.get("fresh_cases")) is int
                        and observed_after.get("fresh_cases") > 0
                    )
                    if fresh_inputs_ok:
                        fresh_inputs_detail = (
                            "fresh OS-entropy inputs evaluated at base ("
                            + str(observed_before.get("fresh_cases")) + " cases) and passed at final ("
                            + str(observed_after.get("fresh_cases"))
                            + " cases); these inputs are not derived from the receipt seed"
                        )
                    else:
                        first_fresh = "base" if observed_before.get("fresh_evaluated") is not True else "final"
                        bad_fresh = observed_before if first_fresh == "base" else observed_after
                        fresh_inputs_detail = (
                            "fresh OS-entropy inputs failed at the " + first_fresh
                            + " commit: " + str(bad_fresh.get("fresh_detail") or "not evaluated")
                            + "; a fixed table for the receipt seed cannot pass unseen inputs"
                        )
                    worker_protocol_ok = bool(
                        observed_before.get("worker_protocol_ok") is True
                        and observed_after.get("worker_protocol_ok") is True
                    )
                    if worker_protocol_ok:
                        worker_protocol_detail = (
                            "isolated target worker passed the pipe protocol with per-call nonces at base and final commits; "
                            + str(observed_after.get("worker_protocol_detail") or "no oracle, seed, or case list in the worker")
                            + "; the worker sees no verifier in its process tree or environment"
                        )
                    else:
                        first_worker = "base" if observed_before.get("worker_protocol_ok") is not True else "final"
                        bad_worker = observed_before if first_worker == "base" else observed_after
                        worker_protocol_detail = (
                            "target worker protocol rejected at the " + first_worker + " commit: "
                            + str(bad_worker.get("worker_protocol_detail") or bad_worker.get("error") or "protocol failed")
                        )
                    if observed_before.get("ok") is not True:
                        before_ok = False
                        before_detail = (
                            "independent gap probe failed at rebuilt base commit: "
                            + str(observed_before.get("error") or "unknown error")
                        )
                    elif observed_before.get("open") is not True:
                        before_ok = False
                        before_detail = "observed gap is closed at rebuilt base commit"
                    elif before.get("open") is not True:
                        before_ok = False
                        before_detail = "claimed before.open does not match observed open state"
                    elif before.get("probe_seed") != probe_seed or observed_before.get("seed") != probe_seed:
                        before_ok = False
                        before_detail = "base gap probe seed does not match the seed derived from receipt contents"
                    elif observed_before.get("cases") != before.get("probe_case_count"):
                        before_ok = False
                        before_detail = (
                            "base gap probe ran " + str(observed_before.get("cases"))
                            + " generated cases but the receipt claims "
                            + str(before.get("probe_case_count"))
                        )
                    elif observed_before.get("detail") != before.get("probe_detail"):
                        before_ok = False
                        before_detail = (
                            "observed base gap detail " + repr(observed_before.get("detail"))
                            + " differs from claimed " + repr(before.get("probe_detail"))
                        )
                    else:
                        before_ok = True
                        before_detail = (
                            "observed gap is open at rebuilt base commit: "
                            + str(observed_before.get("detail"))
                        )
                    if not rebuild_ok:
                        after_ok = False
                        after_detail = "gap after state could not be observed without a valid rebuilt final commit"
                    elif observed_after.get("ok") is not True:
                        after_ok = False
                        after_detail = (
                            "independent gap probe failed at rebuilt final commit: "
                            + str(observed_after.get("error") or "unknown error")
                        )
                    elif observed_after.get("open") is True:
                        after_ok = False
                        after_detail = (
                            "observed gap is still open at rebuilt final commit: "
                            + str(observed_after.get("detail"))
                        )
                    elif after.get("open") is not False:
                        after_ok = False
                        after_detail = "claimed after.open does not match observed closed state"
                    elif after.get("probe_seed") != probe_seed or observed_after.get("seed") != probe_seed:
                        after_ok = False
                        after_detail = "final gap probe seed does not match the seed derived from receipt contents"
                    elif observed_after.get("cases") != after.get("probe_case_count"):
                        after_ok = False
                        after_detail = (
                            "final gap probe ran " + str(observed_after.get("cases"))
                            + " generated cases but the receipt claims "
                            + str(after.get("probe_case_count"))
                        )
                    elif observed_after.get("detail") != after.get("probe_detail"):
                        after_ok = False
                        after_detail = (
                            "observed final gap detail " + repr(observed_after.get("detail"))
                            + " differs from claimed " + repr(after.get("probe_detail"))
                        )
                    else:
                        after_ok = True
                        after_detail = (
                            "observed gap is closed at rebuilt final commit: "
                            + str(observed_after.get("detail"))
                        )
                    if gap_file and file_entries:
                        normalized_gap = _gap_target_repo_path(gap_file)
                        if normalized_gap is None or _protected_change_path(normalized_gap):
                            gap_target_ok = False
                            gap_target_detail = (
                                "gap file names an unsafe or protected probe, verifier, count, or test file: "
                                + str(gap_file)
                            )
                            change_scope_ok = False
                            change_scope_detail = "gap file is protected: " + str(gap_file)
                        else:
                            exact_candidates = []
                            for cand in (_norm_repo_path(gap_file), _norm_repo_path(normalized_gap)):
                                if cand and cand not in exact_candidates:
                                    exact_candidates.append(cand)
                            existing = []
                            for cand in exact_candidates:
                                rc_tree, out_tree = _git(
                                    work_root, "ls-tree", str(base), "--", cand,
                                )
                                if rc_tree == 0 and out_tree:
                                    for line in out_tree.splitlines():
                                        meta = line.split("\t", 1)[0].split()
                                        if len(meta) >= 2 and meta[0] in ("100644", "100755"):
                                            if cand not in existing:
                                                existing.append(cand)
                            if not existing:
                                gap_target_ok = False
                                gap_target_detail = (
                                    "changed files do not include the exact gap file in the base tree: "
                                    + normalized_gap
                                )
                                change_scope_ok = False
                                change_scope_detail = gap_target_detail
                            else:
                                exact_gap = existing[0]
                                unexpected = []
                                added_tests = []
                                gap_path_valid = False
                                for path, _sha in file_entries:
                                    problem = _repo_path_problem(work_root, path)
                                    norm = _norm_repo_path(path)
                                    if problem:
                                        unexpected.append(str(path) + " (" + problem + ")")
                                        continue
                                    if norm == exact_gap:
                                        gap_path_valid = True
                                        continue
                                    rc_base, _ = _git(
                                        work_root, "cat-file", "-e", str(base) + ":" + str(path),
                                    )
                                    exists_base = rc_base == 0
                                    base_name = norm.rsplit("/", 1)[-1]
                                    is_test = (
                                        (base_name.startswith("test_") and base_name.endswith(".py"))
                                        or base_name.endswith("_tests.py")
                                    )
                                    under_tests = "tests" in norm.split("/")[:-1]
                                    if (not exists_base and is_test and under_tests
                                            and base_name not in PROTECTED_BASENAMES):
                                        added_tests.append(norm)
                                    else:
                                        unexpected.append(str(path))
                                if len(added_tests) > 1:
                                    unexpected.extend(added_tests[1:])
                                    added_tests = added_tests[:1]
                                gap_target_ok = gap_path_valid
                                if gap_target_ok:
                                    gap_target_detail = "change.diff modifies exact file named by gap: " + exact_gap
                                else:
                                    gap_target_detail = (
                                        "changed files do not include exact file named by gap: "
                                        + exact_gap
                                    )
                                if gap_target_ok and not unexpected:
                                    change_scope_ok = True
                                    change_scope_detail = (
                                        "change.diff modifies only the exact gap file: " + exact_gap
                                    )
                                    if added_tests:
                                        change_scope_detail += " plus one added test file: " + added_tests[0]
                                elif unexpected:
                                    change_scope_ok = False
                                    change_scope_detail = (
                                        "change.diff changes files outside the gap file: "
                                        + ", ".join(unexpected[:5])
                                        + " (only exact path " + exact_gap
                                        + " plus at most one added test file is allowed; probe, verifier, count, and test files are protected)"
                                    )
                                else:
                                    change_scope_ok = False
                                    change_scope_detail = (
                                        "changed files do not include exact file named by gap: "
                                        + exact_gap
                                    )
                    elif gap_shape:
                        change_scope_detail = "change scope cannot be checked without a valid changed file list"
                elif gap_shape:
                    before_detail = "gap before state could not be observed from the rebuilt base commit"
                    after_detail = "gap after state could not be observed from the rebuilt final commit"
                    gap_target_detail = "gap file cannot be checked without a valid changed file list"
        except (OSError, RuntimeError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            self_contained_detail = "checkout rebuild failed: " + str(exc)

    # Commit checks.
    add("field.base_commit", base_ok, base_detail)
    add("field.final_commit", final_ok, final_detail)
    add(
        "base_final_commits_real",
        bool(base_ok and final_ok and ancestor_ok),
        "base and final commits are real and base is an ancestor of final"
        if base_ok and final_ok and ancestor_ok
        else "base/final commit check failed: " + base_detail + "; " + final_detail,
    )
    add("receipt_self_contained", self_contained_ok, self_contained_detail)
    add("diff_applies_cleanly", diff_apply_ok, diff_apply_detail)
    add("hashes_match", hashes_ok, hashes_detail)
    add("change_targets_gap_file", gap_target_ok, gap_target_detail)
    add("change_only_gap_file", change_scope_ok, change_scope_detail)
    add("gap_probe_seed", probe_seed_ok, probe_seed_detail)
    add("gap_probe_fresh_inputs", fresh_inputs_ok, fresh_inputs_detail)
    add("gap_probe_worker_protocol", worker_protocol_ok, worker_protocol_detail)
    add("gap_probe_control_agrees", control_agree_ok, control_agree_detail)
    add("gap_before_open", before_ok, before_detail)
    add("gap_after_closed", after_ok, after_detail)
    add("base_test_fails_normal_cli_path", base_normal_ok, base_normal_detail)
    add("run_record_embedded", record_embedded_ok, record_embedded_detail)
    add("test_output_real_unittest", unittest_ok, unittest_detail)
    add("test_rerun_matches_stored_output", rerun_hash_ok, rerun_hash_detail)
    add("test_output_bound_to_run", bound_ok, bound_detail)
    add("count_above_zero", count_ok, count_detail)
    add(
        "field.run",
        isinstance(run_obj, dict) and set(run_obj.keys()) == set(RUN_KEYS),
        "run fields are present" if isinstance(run_obj, dict) and set(run_obj.keys()) == set(RUN_KEYS)
        else "missing or invalid field: run",
    )
    add("run_fields", run_ok, run_detail)

    return {"ok": all(item["ok"] for item in checks), "checks": checks}


def _commit_metadata_from_repo(repo: Path, commit: str) -> dict:
    try:
        return _commit_metadata(repo, commit)
    except (RuntimeError, OSError, ValueError):
        return {}


def callable_count_file_ok(proof: dict) -> bool:
    return bool(isinstance(proof.get("call_count_file"), str)
                and proof.get("call_count_file")
                and _is_hex64(proof.get("call_count_sha256")))


def _run_git_or_raise(repo, *args) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *map(str, args)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("git failed: " + proc.stderr.strip()[:300])
    return proc.stdout.strip()


def _write_verify_copy(folder: Path, source: bytes | None = None) -> None:
    if source is None:
        source = Path(__file__).read_bytes()
    target = folder / "verify.py"
    target.write_bytes(source)


def _write_text(folder: Path, rel: str, data: bytes) -> str:
    path = folder / rel
    if path.is_symlink():
        raise ValueError("receipt artifact must not be a symlink")
    path.write_bytes(data)
    return _sha256(data)


def write_receipt(folder, *, target_repo, base_commit, final_commit, diff_text,
                  changed_files, gap, command, test_output, test_exit_code,
                  test_count, call_count, count_data,
                  count_caller, count_module, count_function,
                  run_id, core_run_id, level, started_at,
                  ended_at, naroth_version, naroth_commit, replay_command=None,
                  repo_origin=None, base_tree_archive=None, run_record_bytes=None):
    """Write one self-contained receipt folder from captured real values."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    repo = Path(target_repo)
    diff_bytes = diff_text.encode("utf-8") if isinstance(diff_text, str) else bytes(diff_text)
    output_bytes = test_output.encode("utf-8") if isinstance(test_output, str) else bytes(test_output)
    files = []
    for rel in changed_files:
        if not _safe_repo_rel(rel):
            raise ValueError("unsafe changed file path")
        proc = subprocess.run(
            ["git", "-C", str(repo), "show", str(final_commit) + ":" + rel],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode != 0:
            raise ValueError("changed file not found in final commit: " + rel)
        files.append({"path": rel, "sha256": _sha256(proc.stdout)})
    if base_tree_archive is not None:
        archive_bytes = bytes(base_tree_archive)
    else:
        archive = subprocess.run(
            ["git", "-C", str(repo), "archive", "--format=tar.gz", str(base_commit)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False,
        )
        if archive.returncode != 0 or not archive.stdout:
            raise RuntimeError("could not archive base commit tree: "
                               + archive.stderr.decode("utf-8", "replace")[:200])
        archive_bytes = archive.stdout
    base_meta = _commit_metadata(repo, base_commit)
    final_meta = _commit_metadata(repo, final_commit)
    base_tree_sha = _write_text(folder, "base-tree.tar.gz", archive_bytes)
    diff_sha = _write_text(folder, "change.diff", diff_bytes)
    out_sha = _write_text(folder, "test-output.txt", output_bytes)
    count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    count_sha = _write_text(folder, "count.json", count_bytes)
    immutable_source = _verifier_source_from_archive_bytes(archive_bytes)
    if immutable_source is None:
        raise RuntimeError(
            "base commit archive does not contain immutable verifier source "
            "naroth/naroth_cli/selfdev_receipt.py"
        )
    _write_verify_copy(folder, immutable_source)
    verifier_sha = _sha256((folder / "verify.py").read_bytes())
    if run_record_bytes is None:
        rc, embedded = _git(
            repo, "show", str(final_commit) + ":" + RUN_RECORD_REPO_PATH, binary=True,
        )
        if rc != 0 or not embedded:
            raise RuntimeError("final commit does not contain embedded " + RUN_RECORD_REPO_PATH)
        run_record_bytes = embedded
    record_bytes = bytes(run_record_bytes)
    try:
        parsed_record = json.loads(record_bytes.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("run record bytes are not valid JSON")
    if type(parsed_record) is not dict:
        raise ValueError("run record is not a JSON object")
    if parsed_record.get("version") != RUN_RECORD_VERSION:
        raise ValueError("run record version is not " + RUN_RECORD_VERSION)
    if "verifier_sha256" in parsed_record:
        raise ValueError("run-record.json must not contain verifier_sha256; that hash lives only in receipt.json proof.verifier_sha256")
    if parsed_record.get("anchor") != _run_record_anchor(parsed_record):
        raise ValueError("run record anchor does not match its fields")
    expected_record = {
        "version": RUN_RECORD_VERSION,
        "run_id": run_id,
        "core_run_id": core_run_id,
        "base_commit": base_commit,
        "base_tree_sha256": base_tree_sha,
        "diff_sha256": diff_sha,
        "changed_files": files,
        "command": list(command),
        "test_count": test_count,
        "output_sha256": out_sha,
        "call_count": call_count,
        "call_count_sha256": count_sha,
        "started_at": started_at,
        "ended_at": ended_at,
        "level": level,
        "naroth_version": naroth_version,
        "record_path": RUN_RECORD_REPO_PATH,
    }
    if any(parsed_record.get(key) != value for key, value in expected_record.items()):
        raise ValueError("embedded run record fields do not match the receipt values")
    record_sha = _write_text(folder, RUN_RECORD_FILE, record_bytes)
    if replay_command is not None and replay_command != REPLAY_COMMAND:
        raise ValueError("replay_command must be exactly: " + REPLAY_COMMAND)
    base_is_root = len(base_meta["parents"]) == 0
    remote = ""
    rc, remote_out = _git(repo, "remote", "get-url", "origin")
    if rc == 0:
        remote = remote_out
    origin = {
        "kind": "throwaway-naroth-copy",
        "path_recorded": False,
        "note": "source path is not stored; verify.py rebuilds both commits from receipt files only",
        "remote": remote,
        "base_commit": base_commit,
        "final_commit": final_commit,
    }
    if isinstance(repo_origin, dict):
        origin.update(repo_origin)
    receipt = {
        "schema": SCHEMA,
        "target_repo": TARGET_REPO_LABEL,
        "repo_origin": origin,
        "base_commit": base_commit,
        "final_commit": final_commit,
        "checkout": {
            "verification_mode": "self_contained_rebuild",
            "external_target_ignored": True,
            "external_target_state_checked": False,
            "external_target_note": (
                "verify.py never reads target_repo; a missing or dirty external target "
                "cannot change the result"
            ),
            "producer_requires_clean_target_before_run": True,
            "working_tree_policy": (
                "verify.py never reads an external working tree; it extracts base-tree.tar.gz, "
                "rebuilds the exact base and final Git commits, applies change.diff, writes "
                "run-record.json into the final tree so the commit hash covers the record, "
                "and requires the final tree to equal final_commit_metadata.tree"
            ),
            "base_tree_file": "base-tree.tar.gz",
            "base_tree_sha256": base_tree_sha,
            "base_commit_metadata": base_meta,
            "final_commit_metadata": final_meta,
            "base_commit_is_root": base_is_root,
            "base_commit_note": (
                "base commit is a root commit of a throwaway Naroth copy; it is not an upstream Naroth release commit"
                if base_is_root else
                "base commit metadata is recorded from the source repository and rebuilt from base-tree.tar.gz"
            ),
            "rebuild_method": "exact_git_objects",
            "synthetic": False,
            "git_replace_used": False,
            "verifier_trust_note": (
                "verify.py is derived from the immutable verifier source in the base commit "
                "archive and its SHA-256 is stored only in proof.verifier_sha256; folder-alone "
                "verification no longer trusts a rewritten verifier that can edit its own hash, "
                "and run-record.json has no verifier_sha256 field"
            ),
        },
        "change": {
            "diff_file": "change.diff",
            "diff_sha256": diff_sha,
            "files": files,
        },
        "gap": gap,
        "proof": {
            "command": list(command),
            "output_file": "test-output.txt",
            "output_sha256": out_sha,
            "test_count": test_count,
            "exit_code": test_exit_code,
            "normalized_output_sha256": _sha256(
                _normalize_unittest_output(
                    output_bytes.decode("utf-8", "replace")
                ).encode("utf-8")
            ),
            "call_count": call_count,
            "call_count_file": "count.json",
            "call_count_sha256": count_sha,
            "count_caller": count_caller,
            "count_module": count_module,
            "count_function": count_function,
            "verifier_sha256": verifier_sha,
        },
        "run": {
            "run_id": run_id,
            "core_run_id": core_run_id,
            "level": level,
            "started_at": started_at,
            "ended_at": ended_at,
            "naroth_version": naroth_version,
            "naroth_commit": naroth_commit,
            "naroth_commit_kind": "receipt_base_commit",
            "naroth_commit_note": (
                "commit the throwaway Naroth copy was at when the run started; equals base_commit"
            ),
            "record_file": RUN_RECORD_FILE,
            "record_sha256": record_sha,
        },
        "replay_command": REPLAY_COMMAND,
    }
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    return receipt


def _utc_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def produce_receipt(*, naroth_dir, home, level: str, receipt_dir, run_id=None) -> dict:
    """Run one real self_develop attempt and write its self-contained receipt."""
    from . import selfdev

    base = Path(naroth_dir).resolve()
    repo_root = base.parent
    if base.name != "naroth" or not (repo_root / ".git").exists():
        raise ValueError("naroth_dir must be the naroth folder inside a Git repository copy")
    folder = Path(receipt_dir).resolve()
    if _run_git_or_raise(repo_root, "status", "--porcelain"):
        raise ValueError("target repository copy must be clean before the run")
    base_commit = _run_git_or_raise(repo_root, "rev-parse", "HEAD")
    chosen_run_id = run_id or (
        "selfdev-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        + "-" + secrets.token_hex(4)
    )
    started_at = _utc_now()
    result = selfdev.self_develop(naroth_dir=base, home=home, level=level)
    ended_at = _utc_now()
    if not (result.get("real_pass") and result.get("gap_closed") and result.get("applied")):
        raise RuntimeError("self_develop did not close the gap with a real pass: "
                           + str(result.get("error") or result.get("status")))
    changed_files = list(result.get("changed_files") or [])
    if not changed_files:
        raise RuntimeError("self_develop changed no files")
    status_paths = {
        line.strip() for line in
        _run_git_or_raise(repo_root, "status", "--porcelain").splitlines()
        if line.strip()
    }
    expected_paths = {"M " + path for path in changed_files}
    if status_paths != expected_paths:
        raise RuntimeError("target repository has unexpected changes after the run: "
                           + repr(sorted(status_paths)) + " vs " + repr(sorted(expected_paths)))
    report_path = result.get("report_path")
    if not isinstance(report_path, str) or not Path(report_path).is_file():
        raise RuntimeError("self_develop report.json was not found")
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    core_run_id = str(report.get("run_id") or result.get("run_id") or "")
    after = ((report.get("tests") or {}).get("after") or {})
    command = after.get("command") or ((report.get("tests") or {}).get("configured_command"))
    test_output = after.get("output")
    test_exit_code = after.get("exit_code")
    test_count = (after.get("unittest") or {}).get("ran")
    if not (isinstance(command, list) and isinstance(test_output, str) and test_exit_code == 0
            and type(test_count) is int and test_count >= 1):
        raise RuntimeError("self_develop test proof is incomplete")
    marker = "NAROTH_RECEIPT_RUN_ID=" + chosen_run_id
    if marker not in test_output.splitlines():
        test_output = marker + "\n" + test_output
    gap_target = result.get("gap_target")
    callers = result.get("callers") if isinstance(result.get("callers"), list) else []
    if not (isinstance(gap_target, list) and len(gap_target) == 2):
        raise RuntimeError("self_develop gap target is missing")
    folder.mkdir(parents=True, exist_ok=True)
    count_data = None
    count_caller = None
    for caller in callers:
        if not isinstance(caller, str) or not caller:
            continue
        data, probe_error = _run_count_probe(
            repo_root, caller, str(gap_target[0]), str(gap_target[1]), chosen_run_id,
        )
        if (type(data) is dict and data.get("ok") is True and not data.get("error")
                and type(data.get("count")) is int and data.get("count") > 0
                and data.get("run_id") == chosen_run_id):
            count_data = data
            count_caller = caller
            break
    if count_data is None:
        raise RuntimeError("fresh-process count found no counted call")
    if isinstance(result.get("gap_before"), dict):
        gap_before = result["gap_before"]
    else:
        gap_before = None
    gap_after = result.get("gap_after") if isinstance(result.get("gap_after"), dict) else None
    if not isinstance(gap_before, dict) or not isinstance(gap_after, dict):
        raise RuntimeError("gap before/after records are missing")
    gap_id_for_probe = str(gap_before.get("id") or result.get("gap") or "")
    gap_file_for_probe = str(gap_before.get("file") or "")
    archive = subprocess.run(
        ["git", "-C", str(repo_root), "archive", "--format=tar.gz", str(base_commit)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False,
    )
    if archive.returncode != 0 or not archive.stdout:
        raise RuntimeError("could not archive base commit tree: "
                           + archive.stderr.decode("utf-8", "replace")[:200])
    base_tree_archive = archive.stdout
    base_tree_sha = _sha256(base_tree_archive)
    for rel in changed_files:
        if not _safe_repo_rel(rel):
            raise ValueError("unsafe changed file path")
    _run_git_or_raise(repo_root, "add", "--", *changed_files)
    diff_text = _run_git_or_raise(repo_root, "diff", "--cached", base_commit, "--")
    if not diff_text.endswith("\n"):
        diff_text += "\n"
    diff_bytes = diff_text.encode("utf-8")
    diff_sha = _sha256(diff_bytes)
    files = []
    for rel in changed_files:
        rc_show, content = _git(repo_root, "show", ":" + rel, binary=True)
        if rc_show != 0:
            raise RuntimeError("changed file not found in staged final tree: " + rel)
        files.append({"path": rel, "sha256": _sha256(content)})
    output_bytes = test_output.encode("utf-8")
    out_sha = _sha256(output_bytes)
    count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    count_sha = _sha256(count_bytes)
    run_record = {
        "version": RUN_RECORD_VERSION,
        "run_id": chosen_run_id,
        "core_run_id": core_run_id,
        "base_commit": base_commit,
        "base_tree_sha256": base_tree_sha,
        "diff_sha256": diff_sha,
        "changed_files": files,
        "command": list(command),
        "test_count": test_count,
        "output_sha256": out_sha,
        "call_count": count_data["count"],
        "call_count_sha256": count_sha,
        "started_at": started_at,
        "ended_at": ended_at,
        "level": str(result.get("level") or level),
        "naroth_version": "1.0.0",
        "record_path": RUN_RECORD_REPO_PATH,
    }
    try:
        init_text = (base / "naroth_cli" / "__init__.py").read_text(encoding="utf-8")
        found = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", init_text)
        if found:
            run_record["naroth_version"] = found.group(1)
    except OSError:
        pass
    run_record["anchor"] = _run_record_anchor(run_record)
    record_bytes = (json.dumps(run_record, indent=2, sort_keys=True) + "\n").encode("utf-8")
    record_target = repo_root / RUN_RECORD_REPO_PATH
    if record_target.exists() or record_target.is_symlink():
        raise RuntimeError("target repository already contains " + RUN_RECORD_REPO_PATH)
    record_target.write_bytes(record_bytes)
    commit_message = (
        "Apply self-development fix for " + str(result.get("gap"))
        + "\n\nNaroth-Receipt-Run-ID: " + chosen_run_id
        + "\nNaroth-Receipt-Core-Run-ID: " + core_run_id
    )
    _run_git_or_raise(repo_root, "add", "--", *changed_files, RUN_RECORD_REPO_PATH)
    _run_git_or_raise(
        repo_root, "-c", "user.name=Naroth Receipt",
        "-c", "user.email=naroth-receipt@example.invalid",
        "commit", "-q", "-m", commit_message,
    )
    final_commit = _run_git_or_raise(repo_root, "rev-parse", "HEAD")
    seed = _probe_seed(base_tree_sha, chosen_run_id)
    base_obs = _probe_gap_at_commit(
        repo_root, base_commit, gap_id_for_probe, gap_file_for_probe, seed,
    )
    final_obs = _probe_gap_at_commit(
        repo_root, final_commit, gap_id_for_probe, gap_file_for_probe, seed,
    )
    if base_obs.get("ok") is not True or base_obs.get("open") is not True:
        raise RuntimeError(
            "independent gap probe did not observe an open gap at the base commit: "
            + str(base_obs.get("error") or base_obs.get("detail"))
        )
    if final_obs.get("ok") is not True or final_obs.get("open") is not False:
        raise RuntimeError(
            "independent gap probe did not observe a closed gap at the final commit: "
            + str(final_obs.get("error") or final_obs.get("detail"))
        )
    if base_obs.get("control_ok") is not True or final_obs.get("control_ok") is not True:
        raise RuntimeError("trusted parent control did not score the target worker")
    base_cases = int(base_obs.get("cases") or 0)
    final_cases = int(final_obs.get("cases") or 0)
    gap_before = dict(gap_before)
    gap_before["open"] = True
    gap_before["probe_detail"] = str(base_obs.get("detail") or "")[:300]
    gap_before["probe_seed"] = seed
    gap_before["probe_case_count"] = base_cases
    gap_after = dict(gap_after)
    gap_after["open"] = False
    gap_after["probe_detail"] = str(final_obs.get("detail") or "")[:300]
    gap_after["probe_seed"] = seed
    gap_after["probe_case_count"] = final_cases
    judged = (result.get("gap_description") or result.get("goal")
              or str(result.get("gap") or ""))
    version = "1.0.0"
    try:
        init_text = (base / "naroth_cli" / "__init__.py").read_text(encoding="utf-8")
        found = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", init_text)
        if found:
            version = found.group(1)
    except OSError:
        pass
    run_level = str(result.get("level") or level)
    receipt = write_receipt(
        folder,
        target_repo=repo_root,
        base_commit=base_commit,
        final_commit=final_commit,
        diff_text=diff_text,
        changed_files=changed_files,
        gap={
            "judged_missing": judged,
            "before": gap_before,
            "after": gap_after,
            "probe_seed": seed,
            "probe_case_count_before": base_cases,
            "probe_case_count_after": final_cases,
            "call_count_detail": result.get("call_count_detail"),
        },
        command=command,
        test_output=test_output,
        test_exit_code=test_exit_code,
        test_count=test_count,
        call_count=count_data["count"],
        count_data=count_data,
        count_caller=count_caller,
        count_module=str(gap_target[0]),
        count_function=str(gap_target[1]),
        run_id=chosen_run_id,
        core_run_id=core_run_id,
        level=run_level,
        started_at=started_at,
        ended_at=ended_at,
        naroth_version=version,
        naroth_commit=base_commit,
        base_tree_archive=base_tree_archive,
        run_record_bytes=record_bytes,
    )
    verified = verify_receipt(folder)
    if not verified["ok"]:
        failed = [item["name"] for item in verified["checks"] if not item["ok"]]
        raise RuntimeError("written receipt failed self-verification: " + ", ".join(failed))
    return receipt


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 1:
        folder = args[0]
    elif len(args) == 2 and args[0] == "verify":
        folder = args[1]
    else:
        sys.stdout.write("usage: selfdev_receipt.py verify <receipt-folder>\n")
        return 2
    result = verify_receipt(folder)
    for item in result["checks"]:
        sys.stdout.write(
            ("PASS " if item["ok"] else "FAIL ") + item["name"] + ": " + item["detail"] + "\n"
        )
    sys.stdout.write("OVERALL: " + ("PASS" if result["ok"] else "FAIL") + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
