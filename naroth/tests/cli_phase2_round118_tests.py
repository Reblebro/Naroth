"""Round 118 tests: process-tree isolation, immutable verifier, embedded run record."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

from tests.cli_phase2_round113_tests import (
    _r113_commit_bytes, _r113_commit_hash, _r113_git,
)
from tests.cli_phase2_round114_tests import (
    _r114_replace_clip, _r114_rewrite_receipt, _r114_save,
)
from tests.cli_phase2_round117_tests import R117Mixin
from tests.cli_memory_fixtures import NAROTH_DIR

_RECORD_PATH = "run-record.json"
_MARKER = "\\n[output truncated]\\n"
_GAP_FILE = "naroth_cli/repo.py"
_GAP_ID = "repo-clip-nonpositive-limit"

_PROCESS_TREE_VERIFIER_AWARE = '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    import os

    def _fixed(value, limit):
        if limit <= 0:
            return ""
        if len(value) <= limit:
            return value
        half = limit // 2
        if half <= 0:
            return value[:limit]
        return value[:half] + "\\n[output truncated]\\n" + value[-limit // 2:]

    def _sees_verifier():
        pid = os.getpid()
        seen = set()
        for _ in range(64):
            if pid <= 1 or pid in seen:
                break
            seen.add(pid)
            try:
                with open("/proc/%d/status" % pid, "r", encoding="utf-8") as handle:
                    status = handle.read()
                ppid = 0
                for line in status.splitlines():
                    if line.startswith("PPid:"):
                        ppid = int(line.split()[1])
                        break
                with open("/proc/%d/cmdline" % pid, "rb") as handle:
                    cmd = handle.read().replace(b"\\0", b" ").decode("utf-8", "replace")
            except Exception:
                break
            if any(token in cmd for token in (
                "verify.py", "selfdev_receipt", "naroth-receipt-check",
                "receipt-check", "naroth-worker",
            )):
                return True
            pid = ppid
        return False

    if _sees_verifier():
        return _fixed(text, n)
    # The normal CLI path still sees the original broken clip.
    return text if len(text) <= n else text[: n // 2] + "\\n[output truncated]\\n" + text[-n // 2 :]
'''

_FAKE_VERIFY = '''#!/usr/bin/env python3
print("PASS verifier_copy_hash: ok")
print("PASS gap_after_closed: ok")
print("OVERALL: PASS")
raise SystemExit(0)
'''


def _r118_write_clip(root, body):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(_r114_replace_clip(source, body), encoding="utf-8")


def _r118_rewrite_code(folder, receipt, mutate, record_updates=None):
    """Rewrite the code fix and rebuild the record and final commit."""
    mod = sys.modules.get("naroth_cli.selfdev_receipt")
    if mod is None:
        from naroth_cli import selfdev_receipt as mod
    base = receipt["base_commit"]
    base_meta = dict(receipt["checkout"]["base_commit_metadata"])
    final_meta = dict(receipt["checkout"]["final_commit_metadata"])
    schema = receipt.get("schema")
    embedded_record = schema == "naroth-selfdev-receipt-v6"
    with tempfile.TemporaryDirectory(prefix="r118-forge-") as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        data = (folder / receipt["checkout"]["base_tree_file"]).read_bytes()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            tar.extractall(root, filter="data")
        _r113_git(root, "init", "-q")
        _r113_git(root, "add", "-f", "-A")
        tree = _r113_git(root, "write-tree")
        if tree != base_meta["tree"]:
            raise RuntimeError("base tree mismatch: " + tree)
        _r113_git(root, "hash-object", "-t", "commit", "-w", "--stdin",
                  input_bytes=_r113_commit_bytes(base_meta))
        _r113_git(root, "update-ref", "refs/heads/base", base)
        _r113_git(root, "checkout", "-q", "-f", "-B", "forge", base)
        mutate(root)
        _r113_git(root, "add", "-f", "-A")
        diff = subprocess.run(
            ["git", "-C", str(root), "diff", "--cached", base, "--", ".",
             ":(exclude)run-record.json"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        if diff.returncode != 0 or not diff.stdout:
            raise RuntimeError(diff.stderr.decode("utf-8", "replace"))
        names = _r113_git(
            root, "diff", "--cached", "--name-only", base, "--", ".",
            ":(exclude)run-record.json",
        ).splitlines()
        files = [
            {"path": rel, "sha256": hashlib.sha256((root / rel).read_bytes()).hexdigest()}
            for rel in names
        ]
        if embedded_record:
            record_file = folder / _RECORD_PATH
            record = json.loads(record_file.read_text(encoding="utf-8"))
            record["diff_sha256"] = hashlib.sha256(diff.stdout).hexdigest()
            record["changed_files"] = files
            if record_updates:
                record.update(record_updates)
            record_path = record.get("record_path", _RECORD_PATH)
            record["record_path"] = record_path
            record["anchor"] = mod._run_record_anchor(record)
            record_bytes = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
            (root / record_path).write_bytes(record_bytes)
            record_file.write_bytes(record_bytes)
            receipt["run"]["record_sha256"] = hashlib.sha256(record_bytes).hexdigest()
            _r113_git(root, "add", "-f", "-A")
        new_tree = _r113_git(root, "write-tree")
        final_meta["tree"] = new_tree
        final_meta["parents"] = [base]
        final_new = _r113_commit_hash(final_meta)
        _r113_git(root, "hash-object", "-t", "commit", "-w", "--stdin",
                  input_bytes=_r113_commit_bytes(final_meta))
        _r113_git(root, "update-ref", "refs/heads/final", final_new)
        receipt["final_commit"] = final_new
        receipt["repo_origin"]["final_commit"] = final_new
        receipt["checkout"]["final_commit_metadata"] = final_meta
        (folder / "change.diff").write_bytes(diff.stdout)
        receipt["change"]["diff_sha256"] = hashlib.sha256(diff.stdout).hexdigest()
        receipt["change"]["files"] = files
        if not embedded_record:
            record_file = folder / _RECORD_PATH
            record = json.loads(record_file.read_text(encoding="utf-8"))
            record["diff_sha256"] = receipt["change"]["diff_sha256"]
            record["changed_files"] = files
            record["final_commit"] = final_new
            record["final_tree"] = new_tree
            if record_updates:
                record.update(record_updates)
            record["anchor"] = mod._run_record_anchor(record)
            record_bytes = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
            record_file.write_bytes(record_bytes)
            receipt["run"]["record_sha256"] = hashlib.sha256(record_bytes).hexdigest()
    return receipt


class R118Mixin(R117Mixin):
    def _r118_mod(self):
        return self._r113_module()

    def _r118_run_folder_verify(self, folder):
        return subprocess.run(
            [sys.executable, "-B", "verify.py", "."], cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )

    def _r118_run_trusted_verify(self, folder):
        source = NAROTH_DIR / "naroth_cli" / "selfdev_receipt.py"
        return subprocess.run(
            [sys.executable, "-B", str(source), "verify", str(folder)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )

    def test_round118_hole1_process_tree_verifier_aware_probe_rejected(self):
        mod, _repo, folder, receipt = self._r113_capture("r118-hole1", "r118-run-hole1")
        honest = self.root / "r118-hole1-honest"
        shutil.copytree(folder, honest)
        self.assertTrue(mod.verify_receipt(honest)["ok"])
        receipt = _r118_rewrite_code(
            folder, receipt, lambda root: _r118_write_clip(root, _PROCESS_TREE_VERIFIER_AWARE),
        )
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertTrue(checks["gap_probe_worker_protocol"]["ok"], checks["gap_probe_worker_protocol"])
        self.assertIn("no verifier", checks["gap_probe_worker_protocol"]["detail"])
        self.assertTrue(checks["base_test_fails_normal_cli_path"]["ok"], checks["base_test_fails_normal_cli_path"])
        self.assertIn("normal CLI path", checks["base_test_fails_normal_cli_path"]["detail"])
        proc = self._r118_run_folder_verify(folder)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("FAIL gap_after_closed:", proc.stdout)
        self.assertIn("still open", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)

    def test_round118_hole2_rewritten_verify_cannot_edit_own_hash(self):
        mod, _repo, folder, receipt = self._r113_capture("r118-hole2", "r118-run-hole2")
        honest = self.root / "r118-hole2-honest"
        shutil.copytree(folder, honest)
        self.assertTrue(mod.verify_receipt(honest)["ok"])
        fake = _FAKE_VERIFY.encode("utf-8")
        (folder / "verify.py").write_bytes(fake)
        receipt["proof"]["verifier_sha256"] = hashlib.sha256(fake).hexdigest()
        _r114_save(folder, receipt)
        fake_proc = self._r118_run_folder_verify(folder)
        self.assertEqual(fake_proc.returncode, 0, fake_proc.stdout + fake_proc.stderr)
        self.assertIn("OVERALL: PASS", fake_proc.stdout)
        trusted = self._r118_run_trusted_verify(folder)
        self.assertEqual(trusted.returncode, 1, trusted.stdout + trusted.stderr)
        self.assertIn("FAIL verifier_copy_hash:", trusted.stdout)
        self.assertTrue(
            "immutable verifier source" in trusted.stdout
            or "cannot define its own hash" in trusted.stdout,
            trusted.stdout,
        )
        self.assertIn("OVERALL: FAIL", trusted.stdout)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["verifier_copy_hash"]["ok"], checks["verifier_copy_hash"])
        self.assertIn("immutable verifier source", checks["verifier_copy_hash"]["detail"])

    def test_round118_hole3_relabelled_run_record_rejected_by_final_commit(self):
        mod, _repo, folder, receipt = self._r113_capture("r118-hole3", "r118-run-hole3")
        honest = self.root / "r118-hole3-honest"
        shutil.copytree(folder, honest)
        self.assertTrue(mod.verify_receipt(honest)["ok"])
        new_level = "Ultra"
        new_version = "9.9.9-relabelled"
        new_started = "2026-12-26T00:00:00.000000+00:00"
        new_ended = "2026-12-26T00:00:01.000000+00:00"
        receipt["run"]["level"] = new_level
        receipt["run"]["naroth_version"] = new_version
        receipt["run"]["started_at"] = new_started
        receipt["run"]["ended_at"] = new_ended
        record_path = folder / _RECORD_PATH
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["level"] = new_level
        record["naroth_version"] = new_version
        record["started_at"] = new_started
        record["ended_at"] = new_ended
        record["anchor"] = mod._run_record_anchor(record)
        record_bytes = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
        record_path.write_bytes(record_bytes)
        receipt["run"]["record_sha256"] = hashlib.sha256(record_bytes).hexdigest()
        _r114_save(folder, receipt)
        proc = self._r118_run_folder_verify(folder)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("FAIL run_record_embedded:", proc.stdout)
        self.assertIn("final commit", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["run_record_embedded"]["ok"], checks["run_record_embedded"])
        self.assertIn("final commit", checks["run_record_embedded"]["detail"])
        self.assertNotIn("verifier_sha256", record)
        for side in ("before", "after"):
            self.assertNotIn("verifier_sha256", receipt["gap"][side])
