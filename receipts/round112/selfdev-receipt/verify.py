"""Verifiable self-development receipts for Naroth CLI.

A receipt is one folder with ``receipt.json``, the unified diff, the real
unittest output, a fresh-process counted-call result, and a standalone copy of
this verifier as ``verify.py``.  ``verify_receipt`` reads only that folder and
the target repository named in the receipt, and reports pass or fail for each
field plus the key checks: diff applies cleanly, hashes match, count is above
zero, test output is a real unittest run, and base and final commits are real
commits in the repository.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time

SCHEMA = "naroth-selfdev-receipt-v1"
UNITTEST_RAN_RE = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s\s*$")
OK_RE = re.compile(r"(?m)^OK\s*$")
FAILED_RE = re.compile(r"(?m)^FAILED \(")
ERROR_RE = re.compile(r"(?m)^ERROR:")
HEX40_RE = re.compile(r"[0-9a-f]{40}\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
LEVEL_NAMES = ("Simple", "Smart", "Super", "Ultra", "MAX")
REQUIRED_FIELDS = (
    "schema", "target_repo", "base_commit", "final_commit", "change", "gap",
    "proof", "run", "replay_command",
)
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_DIFF_BYTES = 1024 * 1024
COUNT_PROBE_SOURCE = '''import json
import os
import sys

repo_root = sys.argv[1]
caller = sys.argv[2]
module_name = sys.argv[3]
function_name = sys.argv[4]
sys.path.insert(0, os.path.join(repo_root, "naroth"))
from naroth_cli import gap_discovery

base = os.path.join(repo_root, "naroth")
result, error = gap_discovery._run_unittest_count(
    base, [caller], module_name, function_name,
)
if not isinstance(result, dict):
    result = {"ok": False, "ran": 0, "count": 0, "error": error, "output": ""}
result["run_id"] = os.environ.get("NAROTH_RECEIPT_RUN_ID", "")
result["caller"] = caller
result["module"] = module_name
result["function"] = function_name
result["error"] = result.get("error") or error
print(json.dumps(result, sort_keys=True))
'''


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_hex40(value) -> bool:
    return isinstance(value, str) and bool(HEX40_RE.fullmatch(value))


def _is_hex64(value) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.fullmatch(value))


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


def verify_receipt(folder) -> dict:
    """Verify one receipt folder; return every check with pass/fail."""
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

    repo = receipt.get("target_repo")
    repo_path = None
    repo_ok = False
    if isinstance(repo, str) and repo.startswith("/") and Path(repo).is_dir():
        repo_path = Path(repo)
        rc, _out = _git(repo_path, "rev-parse", "--git-dir")
        repo_ok = rc == 0
    add("field.target_repo", repo_ok, str(repo) if repo_ok else "target_repo must be an absolute Git repository path")

    base = receipt.get("base_commit")
    final = receipt.get("final_commit")
    base_ok = bool(repo_ok and _real_commit(repo_path, base))
    final_ok = bool(repo_ok and _real_commit(repo_path, final))
    ancestor_ok = False
    if base_ok and final_ok and base != final:
        rc, _out = _git(repo_path, "merge-base", "--is-ancestor", base, final)
        ancestor_ok = rc == 0
    add("field.base_commit", base_ok, str(base) if base_ok else "base_commit is not a real commit in target_repo")
    add("field.final_commit", final_ok, str(final) if final_ok else "final_commit is not a real commit in target_repo")
    add(
        "base_final_commits_real",
        bool(base_ok and final_ok and ancestor_ok),
        "base and final commits are real and base is an ancestor of final"
        if base_ok and final_ok and ancestor_ok
        else "base/final commit check failed",
    )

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

    diff_applies = False
    hashes_match = False
    if change_shape and repo_ok and base_ok and final_ok:
        diff_text = diff_bytes.decode("utf-8", "replace")
        header_paths = set(re.findall(r"(?m)^\+\+\+ b/(.+)$", diff_text))
        header_paths |= {
            path for path in re.findall(r"(?m)^--- (?:a/)?(.+)$", diff_text)
            if path != "/dev/null"
        }
        listed = {path for path, _sha in file_entries}
        hash_checks = []
        apply_ok = False
        try:
            rc, archive = _git(repo_path, "archive", base, binary=True)
            if rc == 0:
                with tempfile.TemporaryDirectory(prefix="naroth-receipt-check-") as tmp:
                    tmp_path = Path(tmp)
                    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                        try:
                            tar.extractall(tmp_path, filter="data")
                        except TypeError:
                            tar.extractall(tmp_path)
                    _git(tmp_path, "init", "-q")
                    check = subprocess.run(
                        ["git", "apply", "--check", str(diff_path)],
                        cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                        check=False,
                    )
                    if check.returncode == 0:
                        applied = subprocess.run(
                            ["git", "apply", str(diff_path)],
                            cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            check=False,
                        )
                        apply_ok = applied.returncode == 0
                    if apply_ok:
                        for rel, expected in file_entries:
                            target = tmp_path / rel
                            if target.is_symlink() or not target.is_file():
                                hash_checks.append(False)
                                continue
                            hash_checks.append(_sha256(target.read_bytes()) == expected)
        except (OSError, tarfile.TarError, ValueError, subprocess.SubprocessError):
            apply_ok = False
        diff_apply_ok = bool(
            apply_ok and re.search(r"(?m)^--- ", diff_text) and re.search(r"(?m)^\+\+\+ ", diff_text)
        )
        add(
            "diff_applies_cleanly",
            diff_apply_ok,
            "unified diff applies cleanly to base_commit" if diff_apply_ok else "unified diff does not apply cleanly to base_commit",
        )
        commit_hashes = []
        for rel, expected in file_entries:
            rc, content = _git(repo_path, "show", final + ":" + rel, binary=True)
            commit_hashes.append(rc == 0 and _sha256(content) == expected)
        rc, names = _git(repo_path, "diff", "--name-only", base, final)
        actual_names = set(names.splitlines()) if rc == 0 and names else set()
        diff_sha_ok = _sha256(diff_bytes) == change.get("diff_sha256")
        output_hash_ok = False
        proof_obj = receipt.get("proof") if isinstance(receipt.get("proof"), dict) else {}
        out_bytes = _read_artifact(folder, proof_obj.get("output_file"))
        if out_bytes is not None and _sha256(out_bytes) == proof_obj.get("output_sha256"):
            output_hash_ok = True
        count_hash_ok = False
        count_bytes = _read_artifact(folder, proof_obj.get("call_count_file"))
        if count_bytes is not None and _sha256(count_bytes) == proof_obj.get("call_count_sha256"):
            count_hash_ok = True
        hashes_match = bool(
            diff_sha_ok and files_ok and hash_checks and all(hash_checks)
            and commit_hashes and all(commit_hashes) and listed == header_paths
            and actual_names == listed and output_hash_ok and count_hash_ok
        )
        add(
            "hashes_match",
            hashes_match,
            "diff SHA, changed file SHA-256 values, test output SHA, and count output SHA match"
            if hashes_match else "one or more hashes or changed file sets do not match",
        )
    else:
        add("diff_applies_cleanly", False, "diff cannot be checked without a valid change and repository")
        add("hashes_match", False, "hashes cannot be checked without a valid change and repository")

    gap = receipt.get("gap")
    gap_shape = False
    before_open_ok = False
    after_closed_ok = False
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
            before_open_ok = bool(same and before.get("open") is True
                                  and isinstance(before.get("probe_detail"), str)
                                  and before.get("probe_detail").strip())
            after_closed_ok = bool(same and after.get("open") is False
                                   and isinstance(after.get("probe_detail"), str)
                                   and after.get("probe_detail").strip())
            gap_shape = bool(gap_shape and same)
        add("field.gap", gap_shape, "before and after gap records are present" if gap_shape else "gap record is incomplete or before/after differ")
    else:
        add("field.gap", False, "missing field: gap")
    add("gap_before_open", before_open_ok, "gap was open before the fix" if before_open_ok else "gap before record is not open or is invalid")
    add("gap_after_closed", after_closed_ok, "the same gap is closed after the fix" if after_closed_ok else "gap after record is not closed or is invalid")

    proof = receipt.get("proof")
    run_obj = receipt.get("run") if isinstance(receipt.get("run"), dict) else {}
    run_id = run_obj.get("run_id") if isinstance(run_obj.get("run_id"), str) else ""
    proof_shape = False
    unittest_ok = False
    bound_ok = False
    count_ok = False
    if isinstance(proof, dict):
        command = proof.get("command")
        command_ok = _is_unittest_argv(command)
        out_bytes = _read_artifact(folder, proof.get("output_file"))
        text = out_bytes.decode("utf-8", "replace") if out_bytes is not None else ""
        ran_matches = UNITTEST_RAN_RE.findall(text)
        ran = int(ran_matches[-1]) if ran_matches else 0
        count_value = proof.get("test_count")
        exit_code = proof.get("exit_code")
        output_sha_ok = bool(out_bytes is not None and _sha256(out_bytes) == proof.get("output_sha256"))
        proof_shape = bool(
            command_ok and output_sha_ok and type(count_value) is int and count_value >= 1
            and type(exit_code) is int and callable_count_file_ok(proof)
        )
        unittest_ok = bool(
            command_ok and output_sha_ok and ran >= 1 and ran == count_value
            and exit_code == 0 and OK_RE.search(text)
            and not FAILED_RE.search(text) and not ERROR_RE.search(text)
            and text.rstrip().endswith("OK")
        )
        marker = "NAROTH_RECEIPT_RUN_ID=" + run_id if run_id else ""
        bound_ok = bool(marker and marker in text.splitlines())
        count_bytes = _read_artifact(folder, proof.get("call_count_file"))
        count_data = None
        try:
            if count_bytes is not None and _sha256(count_bytes) == proof.get("call_count_sha256"):
                count_data = json.loads(count_bytes.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            count_data = None
        raw_count = proof.get("call_count")
        count_ok = bool(
            type(raw_count) is int and raw_count > 0
            and type(count_data) is dict
            and count_data.get("ok") is True
            and type(count_data.get("ran")) is int and count_data.get("ran") >= 1
            and type(count_data.get("count")) is int and count_data.get("count") > 0
            and count_data.get("count") == raw_count
            and not count_data.get("error")
            and count_data.get("run_id") == run_id
            and type(proof.get("count_exit_code")) is int and proof.get("count_exit_code") == 0
            and isinstance(proof.get("count_command"), list) and proof.get("count_command")
        )
        add("field.proof", proof_shape, "proof fields are present with a real unittest command" if proof_shape else "proof fields are incomplete or invalid")
    else:
        add("field.proof", False, "missing field: proof")
    add("test_output_real_unittest", unittest_ok, "output is a real unittest pass with at least one test" if unittest_ok else "output is not a real passing unittest run")
    add("test_output_bound_to_run", bound_ok, "output carries this run's marker" if bound_ok else "output is not bound to this run (re-used output)")
    add("count_above_zero", count_ok, "fresh-process counted call count is above zero" if count_ok else "counted call count is zero, missing, or does not match")

    run_ok = False
    if isinstance(run_obj, dict):
        started = _parse_iso(run_obj.get("started_at"))
        ended = _parse_iso(run_obj.get("ended_at"))
        level_ok = run_obj.get("level") in LEVEL_NAMES
        commit_ok = bool(repo_ok and _real_commit(repo_path, run_obj.get("naroth_commit")))
        run_ok = bool(
            isinstance(run_id, str) and run_id.strip()
            and level_ok and started is not None and ended is not None and started <= ended
            and isinstance(run_obj.get("naroth_version"), str) and run_obj.get("naroth_version").strip()
            and commit_ok
        )
    add("field.run", isinstance(run_obj, dict) and bool(run_obj), "run fields are present" if isinstance(run_obj, dict) and run_obj else "missing field: run")
    add("run_fields", run_ok, "run ID, level, times, and Naroth version/commit are valid" if run_ok else "run ID, level, times, or Naroth version/commit is invalid")

    replay = receipt.get("replay_command")
    replay_ok = (
        isinstance(replay, str) and bool(replay.strip()) and "\n" not in replay
        and "verify.py" in replay and (folder / "verify.py").is_file()
        and not (folder / "verify.py").is_symlink()
    )
    add("field.replay_command", replay_ok, "one-line replay command and verify.py are present" if replay_ok else "replay command is missing or verify.py is absent")

    return {"ok": all(item["ok"] for item in checks), "checks": checks}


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


def _write_verify_copy(folder: Path) -> None:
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
                  test_count, call_count, count_data, count_command,
                  count_exit_code, run_id, core_run_id, level, started_at,
                  ended_at, naroth_version, naroth_commit, replay_command=None):
    """Write one receipt folder from captured real values and return it."""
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
    diff_sha = _write_text(folder, "change.diff", diff_bytes)
    out_sha = _write_text(folder, "test-output.txt", output_bytes)
    count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    count_sha = _write_text(folder, "count.json", count_bytes)
    (folder / "count_probe.py").write_text(COUNT_PROBE_SOURCE, encoding="utf-8")
    _write_verify_copy(folder)
    replay = replay_command or (
        "cd " + shlex.quote(str(folder.resolve())) + " && python3 -B verify.py ."
    )
    receipt = {
        "schema": SCHEMA,
        "target_repo": str(repo.resolve()),
        "base_commit": base_commit,
        "final_commit": final_commit,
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
            "call_count": call_count,
            "call_count_file": "count.json",
            "call_count_sha256": count_sha,
            "count_command": list(count_command),
            "count_exit_code": count_exit_code,
        },
        "run": {
            "run_id": run_id,
            "core_run_id": core_run_id,
            "level": level,
            "started_at": started_at,
            "ended_at": ended_at,
            "naroth_version": naroth_version,
            "naroth_commit": naroth_commit,
        },
        "replay_command": replay,
    }
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    return receipt


def _utc_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def produce_receipt(*, naroth_dir, home, level: str, receipt_dir, run_id=None) -> dict:
    """Run one real self_develop attempt and write its verifiable receipt."""
    from . import gap_discovery, selfdev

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
    previous = os.environ.get("NAROTH_RECEIPT_RUN_ID")
    os.environ["NAROTH_RECEIPT_RUN_ID"] = chosen_run_id
    try:
        result = selfdev.self_develop(naroth_dir=base, home=home, level=level)
    finally:
        if previous is None:
            os.environ.pop("NAROTH_RECEIPT_RUN_ID", None)
        else:
            os.environ["NAROTH_RECEIPT_RUN_ID"] = previous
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
    _run_git_or_raise(repo_root, "add", "--", *changed_files)
    _run_git_or_raise(
        repo_root, "-c", "user.name=Naroth Receipt",
        "-c", "user.email=naroth-receipt@example.invalid",
        "commit", "-q", "-m", "Apply self-development fix for " + str(result.get("gap")),
    )
    final_commit = _run_git_or_raise(repo_root, "rev-parse", "HEAD")
    diff_text = _run_git_or_raise(repo_root, "diff", base_commit, final_commit, "--")
    if not diff_text.endswith("\n"):
        diff_text += "\n"
    report_path = result.get("report_path")
    if not isinstance(report_path, str) or not Path(report_path).is_file():
        raise RuntimeError("self_develop report.json was not found")
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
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
        raise RuntimeError("test output is not bound to this run")
    gap_target = result.get("gap_target")
    callers = result.get("callers") if isinstance(result.get("callers"), list) else []
    if not (isinstance(gap_target, list) and len(gap_target) == 2):
        raise RuntimeError("self_develop gap target is missing")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "count_probe.py").write_text(COUNT_PROBE_SOURCE, encoding="utf-8")
    count_data = None
    count_command = None
    count_exit_code = None
    count_caller = None
    for caller in callers:
        if not isinstance(caller, str) or not caller:
            continue
        cmd = [sys.executable, "-B", str(folder / "count_probe.py"), str(repo_root),
               caller, str(gap_target[0]), str(gap_target[1])]
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["NAROTH_RECEIPT_RUN_ID"] = chosen_run_id
        proc = subprocess.run(
            cmd, cwd=str(repo_root), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=120, check=False,
        )
        try:
            data = json.loads((proc.stdout or "").strip().splitlines()[-1])
        except (ValueError, IndexError):
            data = None
        if (proc.returncode == 0 and type(data) is dict and data.get("ok") is True
                and type(data.get("count")) is int and data.get("count") > 0
                and data.get("run_id") == chosen_run_id):
            count_data = data
            count_command = [
                "python3", "-B", "count_probe.py", str(repo_root), caller,
                str(gap_target[0]), str(gap_target[1]),
            ]
            count_exit_code = proc.returncode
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
    judged = (result.get("gap_description") or result.get("goal")
              or str(result.get("gap") or ""))
    rc, _out = _git(repo_root, "rev-parse", "--verify", base_commit + "^")
    naroth_commit = base_commit
    if rc == 0:
        parent_rc, parent = _git(repo_root, "rev-parse", base_commit + "^")
        if parent_rc == 0 and _is_hex40(parent):
            naroth_commit = parent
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
            "call_count_detail": result.get("call_count_detail"),
        },
        command=command,
        test_output=test_output,
        test_exit_code=test_exit_code,
        test_count=test_count,
        call_count=count_data["count"],
        count_data=count_data,
        count_command=count_command,
        count_exit_code=count_exit_code,
        run_id=chosen_run_id,
        core_run_id=str(report.get("run_id") or result.get("run_id") or ""),
        level=run_level,
        started_at=started_at,
        ended_at=ended_at,
        naroth_version=version,
        naroth_commit=naroth_commit,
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
