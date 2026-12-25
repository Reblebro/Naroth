"""Self-contained, re-derived receipts for Naroth self-development.

A receipt is one folder.  It contains ``receipt.json``, the base tree archive,
the unified diff, the real unittest output, a fresh-process counted-call
result, and a standalone copy of this verifier as ``verify.py``.

``verify.py`` rebuilds the base and final Git commits from the receipt files
alone.  It runs the gap probe, the unittest command, and the counted-call probe
again on that rebuilt checkout.  It compares every observed value with the
stored value and fails with a clear reason when they differ.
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
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

SCHEMA = "naroth-selfdev-receipt-v2"
UNITTEST_RAN_RE = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s\s*$")
OK_RE = re.compile(r"(?m)^OK\s*$")
FAILED_RE = re.compile(r"(?m)^FAILED \(")
ERROR_RE = re.compile(r"(?m)^ERROR:")
HEX40_RE = re.compile(r"[0-9a-f]{40}\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
LEVEL_NAMES = ("Simple", "Smart", "Super", "Ultra", "MAX")
REQUIRED_FIELDS = (
    "schema", "target_repo", "base_commit", "final_commit", "change", "gap",
    "proof", "run", "replay_command", "checkout", "repo_origin",
)
COMMIT_META_KEYS = (
    "tree", "parents", "author_name", "author_email", "author_time",
    "committer_name", "committer_email", "committer_time", "message",
)
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_DIFF_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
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
GAP_PROBE_SOURCE = '''import json
import sys
from pathlib import Path

repo_root = Path(sys.argv[1])
gap_id = sys.argv[2]
sys.path.insert(0, str(repo_root / "naroth"))
try:
    from naroth_cli import selfdev
    probes = getattr(selfdev, "_KNOWN_GAP_PROBES", {})
    probe = probes.get(gap_id) if isinstance(probes, dict) else None
    if not callable(probe):
        result = {"ok": False, "error": "no known probe for gap: " + str(gap_id)}
    else:
        opened, detail = probe(repo_root / "naroth")
        result = {"ok": True, "open": bool(opened), "detail": str(detail)}
except Exception as exc:
    result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc)}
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


def _run_gap_probe(tmp_root: Path, gap_id: str, run_id: str):
    probe_file = tmp_root.parent / "gap_probe.py"
    probe_file.write_text(GAP_PROBE_SOURCE, encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["NAROTH_RECEIPT_RUN_ID"] = run_id
    try:
        proc = subprocess.run(
            [sys.executable, "-B", str(probe_file), str(tmp_root), str(gap_id)],
            cwd=str(tmp_root), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=60, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    try:
        data = json.loads((proc.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": "gap probe printed no JSON result"}
    if proc.returncode != 0 or type(data) is not dict:
        return {"ok": False, "error": "gap probe exited with " + str(proc.returncode)}
    return data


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

    repo = receipt.get("target_repo")
    origin = receipt.get("repo_origin")
    repo_ok = bool(
        isinstance(repo, str) and repo.strip()
        and isinstance(origin, dict)
        and isinstance(origin.get("recorded_path"), str)
        and origin.get("recorded_path") == repo
        and origin.get("base_commit") == receipt.get("base_commit")
        and origin.get("final_commit") == receipt.get("final_commit")
    )
    add(
        "field.target_repo",
        repo_ok,
        "recorded target path " + str(repo) + " (receipt is self-contained; path is not required to exist)"
        if repo_ok else "target_repo or repo_origin is missing or inconsistent",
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
        base_meta = checkout.get("base_commit_metadata")
        final_meta = checkout.get("final_commit_metadata")
        metadata_shape = bool(_commit_metadata_ok(base_meta) and _commit_metadata_ok(final_meta))
        archive_rel = checkout.get("base_tree_file")
        archive_bytes = _read_artifact(folder, archive_rel, MAX_ARCHIVE_BYTES)
        archive_sha_ok = bool(
            archive_bytes is not None
            and _sha256(archive_bytes) == checkout.get("base_tree_sha256")
        )
        archive_ok = archive_sha_ok
        policy_ok = bool(
            checkout.get("required_state") == "clean"
            and checkout.get("allow_dirty") is False
            and checkout.get("synthetic") is False
            and checkout.get("git_replace_used") is False
            and isinstance(checkout.get("working_tree_policy"), str)
            and checkout.get("working_tree_policy").strip()
        )
        checkout_shape = bool(metadata_shape and archive_sha_ok and policy_ok)
        add(
            "field.checkout",
            checkout_shape,
            "base tree archive, commit metadata, and clean checkout policy are present"
            if checkout_shape else "checkout archive, commit metadata, or policy is missing or invalid",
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
    proof_shape = False
    command_ok = False
    command = []
    output_sha_ok = False
    count_hash_ok = False
    if isinstance(proof, dict):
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
            command_ok and output_sha_ok and type(count_value) is int and count_value >= 1
            and type(exit_code) is int and callable_count_file_ok(proof)
            and isinstance(proof.get("count_caller"), str) and proof.get("count_caller").strip()
            and isinstance(proof.get("count_module"), str) and proof.get("count_module").strip()
            and isinstance(proof.get("count_function"), str) and proof.get("count_function").strip()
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
    replay_ok = (
        isinstance(replay, str) and bool(replay.strip()) and "\n" not in replay
        and "verify.py" in replay and (folder / "verify.py").is_file()
        and not (folder / "verify.py").is_symlink()
    )
    add(
        "field.replay_command",
        replay_ok,
        "one-line replay command and verify.py are present"
        if replay_ok else "replay command is missing or verify.py is absent",
    )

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
    before_ok = False
    before_detail = "gap before state was not observed"
    after_ok = False
    after_detail = "gap after state was not observed"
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
    rebuild_ok = False

    if metadata_shape and archive_ok:
        try:
            with tempfile.TemporaryDirectory(prefix="naroth-receipt-check-") as tmp:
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

                # Run the gap probe on the rebuilt base tree.
                observed_before = {"ok": False, "error": "base checkout unavailable"}
                if archive_ok and base_meta is not None and gap_shape:
                    observed_before = _run_gap_probe(work_root, str(before.get("id")), run_id)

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
                    if diff_apply_ok:
                        add_proc = subprocess.run(
                            ["git", "-C", str(work_root), "-c", "core.autocrlf=false",
                             "-c", "core.excludesFile=/dev/null", "add", "-f", "-A"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False,
                        )
                        if add_proc.returncode != 0:
                            final_detail = "applied diff could not be staged for final tree"
                            rc, tree = 1, ""
                        else:
                            rc, tree = _git(work_root, "write-tree")
                        if rc != 0 or tree != final_meta["tree"]:
                            final_detail = (
                                "applied diff tree " + str(tree)
                                + " does not match recorded final tree " + final_meta["tree"]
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
                        actual_names = set(names.splitlines()) if rc == 0 and names else set()
                        diff_sha_ok = _sha256(diff_bytes) == change.get("diff_sha256")
                        hashes_ok = bool(
                            diff_sha_ok and file_entries and all(file_hash_checks)
                            and listed == header_paths and actual_names == listed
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

                # Observe the gap probe on the rebuilt final tree.
                if rebuild_ok and gap_shape:
                    observed_after = _run_gap_probe(work_root, str(after.get("id")), run_id)
                else:
                    observed_after = {"ok": False, "error": "rebuilt final checkout unavailable"}

                # Re-run the recorded unittest command on the rebuilt final tree.
                observed_output = b""
                observed_test_rc = 1
                if command and command_ok and rebuild_ok:
                    env = os.environ.copy()
                    env["PYTHONDONTWRITEBYTECODE"] = "1"
                    if run_id:
                        env["NAROTH_RECEIPT_RUN_ID"] = run_id
                    try:
                        proc = subprocess.run(
                            command, cwd=str(work_root), env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=180, check=False,
                        )
                        observed_output = proc.stdout or b""
                        observed_test_rc = proc.returncode
                    except (OSError, subprocess.SubprocessError) as exc:
                        observed_output = (str(exc) + "\n").encode("utf-8")
                        observed_test_rc = 1
                observed_text = observed_output.decode("utf-8", "replace")
                ran_matches = UNITTEST_RAN_RE.findall(observed_text)
                observed_ran = int(ran_matches[-1]) if ran_matches else 0
                observed_output_sha = _sha256(observed_output)
                stored_text = ""
                if isinstance(proof, dict):
                    stored_bytes = _read_artifact(folder, proof.get("output_file"))
                    if stored_bytes is not None:
                        stored_text = stored_bytes.decode("utf-8", "replace")
                marker = "NAROTH_RECEIPT_RUN_ID=" + run_id if run_id else ""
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

                # Re-run the counted-call probe in a fresh process on the rebuilt final tree.
                if rebuild_ok and isinstance(proof, dict):
                    caller = proof.get("count_caller")
                    module_name = proof.get("count_module")
                    function_name = proof.get("count_function")
                    count_data = None
                    if (isinstance(caller, str) and caller.strip()
                            and isinstance(module_name, str) and module_name.strip()
                            and isinstance(function_name, str) and function_name.strip()):
                        probe_file = tmp_path / "count_probe.py"
                        probe_file.write_text(COUNT_PROBE_SOURCE, encoding="utf-8")
                        env = os.environ.copy()
                        env["PYTHONDONTWRITEBYTECODE"] = "1"
                        if run_id:
                            env["NAROTH_RECEIPT_RUN_ID"] = run_id
                        try:
                            proc = subprocess.run(
                                [sys.executable, "-B", str(probe_file), str(work_root),
                                 caller, module_name, function_name],
                                cwd=str(work_root), env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                timeout=120, check=False,
                            )
                            count_data = json.loads((proc.stdout or "").strip().splitlines()[-1])
                        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
                            count_detail = "fresh-process count probe failed: " + str(exc)
                            count_data = None
                    if type(count_data) is not dict:
                        count_ok = False
                        count_detail = "fresh-process count probe printed no valid result"
                    else:
                        observed_count = count_data.get("count")
                        recorded_count = proof.get("call_count")
                        if count_data.get("ok") is not True or count_data.get("error"):
                            count_ok = False
                            count_detail = "fresh-process count probe error: " + str(count_data.get("error"))
                        elif type(observed_count) is not int or observed_count <= 0:
                            count_ok = False
                            count_detail = "fresh-process re-run observed count " + str(observed_count) + " (must be above zero)"
                        elif count_data.get("run_id") != run_id:
                            count_ok = False
                            count_detail = "fresh-process count result is not bound to this run"
                        elif type(count_data.get("ran")) is not int or count_data.get("ran") < 1:
                            count_ok = False
                            count_detail = "fresh-process count re-run did not run a test"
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
                    commit_ok = bool(_real_commit(work_root, run_obj.get("naroth_commit")))
                    run_ok = bool(
                        isinstance(run_id, str) and run_id.strip()
                        and level_ok and started is not None and ended is not None and started <= ended
                        and isinstance(run_obj.get("naroth_version"), str) and run_obj.get("naroth_version").strip()
                        and commit_ok
                    )
                    run_detail = (
                        "run ID, level, times, and Naroth version/commit are valid in rebuilt checkout"
                        if run_ok else "run ID, level, times, or Naroth version/commit is invalid"
                    )

                # Compare observed gap probe states with the receipt claims.
                if gap_shape and archive_ok:
                    if observed_before.get("ok") is not True:
                        before_ok = False
                        before_detail = (
                            "gap probe failed at rebuilt base commit: "
                            + str(observed_before.get("error") or "unknown error")
                        )
                    elif observed_before.get("open") is not True:
                        before_ok = False
                        before_detail = "observed gap is closed at rebuilt base commit"
                    elif before.get("open") is not True:
                        before_ok = False
                        before_detail = "claimed before.open does not match observed open state"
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
                            "gap probe failed at rebuilt final commit: "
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
                        normalized = gap_file.lstrip("./")
                        gap_target_ok = any(
                            path == normalized or path.endswith("/" + normalized)
                            for path, _sha in file_entries
                        )
                        if gap_target_ok:
                            gap_target_detail = "change.diff modifies file named by gap: " + normalized
                        else:
                            gap_target_detail = (
                                "changed files do not include file named by gap: " + normalized
                            )
                elif gap_shape:
                    before_detail = "gap before state could not be observed from the rebuilt base commit"
                    after_detail = "gap after state could not be observed from the rebuilt final commit"
                    gap_target_detail = "gap file cannot be checked without a valid changed file list"
        except (OSError, RuntimeError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            self_contained_detail = "checkout rebuild failed: " + str(exc)
            hashes_detail = "checkout rebuild failed: " + str(exc)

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
    add("gap_before_open", before_ok, before_detail)
    add("gap_after_closed", after_ok, after_detail)
    add("test_output_real_unittest", unittest_ok, unittest_detail)
    add("test_rerun_matches_stored_output", rerun_hash_ok, rerun_hash_detail)
    add("test_output_bound_to_run", bound_ok, bound_detail)
    add("count_above_zero", count_ok, count_detail)
    add("field.run", isinstance(run_obj, dict) and bool(run_obj), "run fields are present" if isinstance(run_obj, dict) and run_obj else "missing field: run")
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
                  count_exit_code, count_caller, count_module, count_function,
                  run_id, core_run_id, level, started_at,
                  ended_at, naroth_version, naroth_commit, replay_command=None,
                  repo_origin=None):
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
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar.gz", str(base_commit)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False,
    )
    if archive.returncode != 0 or not archive.stdout:
        raise RuntimeError("could not archive base commit tree: "
                           + archive.stderr.decode("utf-8", "replace")[:200])
    base_meta = _commit_metadata(repo, base_commit)
    final_meta = _commit_metadata(repo, final_commit)
    base_tree_sha = _write_text(folder, "base-tree.tar.gz", archive.stdout)
    diff_sha = _write_text(folder, "change.diff", diff_bytes)
    out_sha = _write_text(folder, "test-output.txt", output_bytes)
    count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    count_sha = _write_text(folder, "count.json", count_bytes)
    (folder / "count_probe.py").write_text(COUNT_PROBE_SOURCE, encoding="utf-8")
    _write_verify_copy(folder)
    replay = replay_command or (
        "cd " + shlex.quote(str(folder.resolve())) + " && python3 -B verify.py ."
    )
    remote = ""
    rc, remote_out = _git(repo, "remote", "get-url", "origin")
    if rc == 0:
        remote = remote_out
    origin = {
        "recorded_path": str(repo.resolve()),
        "remote": remote,
        "base_commit": base_commit,
        "final_commit": final_commit,
        "note": "path is informational; verify.py rebuilds the commits from the receipt archive and metadata",
    }
    if isinstance(repo_origin, dict):
        origin.update(repo_origin)
    receipt = {
        "schema": SCHEMA,
        "target_repo": str(repo.resolve()),
        "repo_origin": origin,
        "base_commit": base_commit,
        "final_commit": final_commit,
        "checkout": {
            "required_state": "clean",
            "allow_dirty": False,
            "working_tree_policy": (
                "verify.py never reads target_repo; it extracts base-tree.tar.gz, "
                "rebuilds the exact base and final Git commits, applies change.diff, "
                "and requires the final tree to equal final_commit_metadata.tree"
            ),
            "base_tree_file": "base-tree.tar.gz",
            "base_tree_sha256": base_tree_sha,
            "base_commit_metadata": base_meta,
            "final_commit_metadata": final_meta,
            "rebuild_method": "exact_git_objects",
            "synthetic": False,
            "git_replace_used": False,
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
            "count_command": list(count_command),
            "count_exit_code": count_exit_code,
            "count_caller": count_caller,
            "count_module": count_module,
            "count_function": count_function,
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
        count_caller=count_caller,
        count_module=str(gap_target[0]),
        count_function=str(gap_target[1]),
        run_id=chosen_run_id,
        core_run_id=str(report.get("run_id") or result.get("run_id") or ""),
        level=run_level,
        started_at=started_at,
        ended_at=ended_at,
        naroth_version=version,
        naroth_commit=base_commit,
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
