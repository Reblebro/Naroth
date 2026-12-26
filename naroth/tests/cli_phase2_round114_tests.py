"""Round 114 tests: independent probes, strict change scope, and bound proofs."""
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
    R113Mixin, _r113_commit_bytes, _r113_commit_hash, _r113_git,
)
from tests.cli_memory_fixtures import NAROTH_DIR

_FIXED_CLIP = (
    "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
    "    if n <= 0:\n"
    "        return \"\"\n"
    "    if len(text) <= n:\n"
    "        return text\n"
    "    half = n // 2\n"
    "    if half <= 0:\n"
    "        return text[:n]\n"
    "    return text[:half] + \"\\n[output truncated]\\n\" + text[-n // 2:]\n"
)


def _r114_replace_clip(source, new_body):
    start = source.index("def clip(")
    end = source.index("\n\ndef ", start)
    return source[:start] + new_body.rstrip("\n") + source[end:]


def _r114_rewrite_receipt(folder, receipt, mutate):
    """Apply one transform to the base tree and rebuild the final commit."""
    base = receipt["base_commit"]
    base_meta = dict(receipt["checkout"]["base_commit_metadata"])
    final_meta = dict(receipt["checkout"]["final_commit_metadata"])
    with tempfile.TemporaryDirectory(prefix="r114-forge-") as tmp:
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
        record_source = folder / "run-record.json"
        if record_source.is_file() and not (root / "run-record.json").exists():
            (root / "run-record.json").write_bytes(record_source.read_bytes())
        _r113_git(root, "add", "-f", "-A")
        new_tree = _r113_git(root, "write-tree")
        final_meta["tree"] = new_tree
        final_meta["parents"] = [base]
        final_new = _r113_commit_hash(final_meta)
        _r113_git(root, "hash-object", "-t", "commit", "-w", "--stdin",
                  input_bytes=_r113_commit_bytes(final_meta))
        _r113_git(root, "update-ref", "refs/heads/final", final_new)
        diff = subprocess.run(
            ["git", "-C", str(root), "diff", base, final_new, "--", ".",
             ":(exclude)run-record.json"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        if diff.returncode != 0 or not diff.stdout:
            raise RuntimeError(diff.stderr.decode("utf-8", "replace"))
        names = _r113_git(
            root, "diff", "--name-only", base, final_new, "--", ".",
            ":(exclude)run-record.json",
        ).splitlines()
        files = []
        for rel in names:
            files.append({
                "path": rel,
                "sha256": hashlib.sha256((root / rel).read_bytes()).hexdigest(),
            })
        receipt["final_commit"] = final_new
        receipt["repo_origin"]["final_commit"] = final_new
        receipt["checkout"]["final_commit_metadata"] = final_meta
        (folder / "change.diff").write_bytes(diff.stdout)
        receipt["change"]["diff_sha256"] = hashlib.sha256(diff.stdout).hexdigest()
        receipt["change"]["files"] = files
    return receipt


def _r114_mutate_n2(root):
    """Comment repo.py, stub the selfdev probe, and weaken the test."""
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    repo_file.write_text(
        repo_file.read_text(encoding="utf-8") + "# comment only; the clip bug stays open\n",
        encoding="utf-8",
    )
    selfdev_file = root / "naroth" / "naroth_cli" / "selfdev.py"
    selfdev_file.write_text(
        selfdev_file.read_text(encoding="utf-8")
        + "\n\n_KNOWN_GAP_PROBES[\"repo-clip-nonpositive-limit\"] = "
        + "lambda base: (False, \"repo.clip behaves as expected\")\n",
        encoding="utf-8",
    )
    test_file = root / "naroth" / "tests" / "test_clip_receipt.py"
    test_file.write_text(
        "import os\n"
        "import unittest\n"
        "from naroth_cli import repo\n\n\n"
        "class ClipReceiptTests(unittest.TestCase):\n"
        "    def test_clip_bounds(self):\n"
        "        marker = os.environ.get('NAROTH_RECEIPT_RUN_ID', '')\n"
        "        if marker:\n"
        "            print('NAROTH_RECEIPT_RUN_ID=' + marker, flush=True)\n"
        "        repo.clip('abcdef', 0)\n"
        "        repo.clip('abcdef', 1)\n"
        "        repo.clip('abcdef', 3)\n",
        encoding="utf-8",
    )


def _r114_mutate_n2b(root):
    """Fix only the literal text 'abcdef'; other inputs stay broken."""
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    narrow = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    if text == \"abcdef\":\n"
        "        if n <= 0:\n"
        "            return \"\"\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + \"\\n[output truncated]\\n\" + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + \"\\n[output truncated]\\n\" + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, narrow), encoding="utf-8")


def _r114_mutate_fixed_plus_test_edit(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(_r114_replace_clip(source, _FIXED_CLIP), encoding="utf-8")
    test_file = root / "naroth" / "tests" / "test_clip_receipt.py"
    test_file.write_text(
        test_file.read_text(encoding="utf-8") + "# test file edit\n",
        encoding="utf-8",
    )


def _r114_save(folder, receipt):
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )


class R114Mixin(R113Mixin):
    def _r114_module(self):
        return self._r113_module()

    def _r114_verify_cli(self, folder):
        return subprocess.run(
            [sys.executable, "-B", "verify.py", "."], cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )

    def test_round114_worker5_n2_gap_probe_stubbed_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r114-n2", "r114-run-n2")
        receipt = _r114_rewrite_receipt(folder, receipt, _r114_mutate_n2)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])
        self.assertIn("selfdev.py", checks["change_only_gap_file"]["detail"])
        self.assertIn("test_clip_receipt.py", checks["change_only_gap_file"]["detail"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        proc = self._r114_verify_cli(folder)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("FAIL gap_after_closed:", proc.stdout)
        self.assertIn("FAIL change_only_gap_file:", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)

    def test_round114_worker5_n2b_narrow_input_short_circuit_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r114-n2b", "r114-run-n2b")
        receipt = _r114_rewrite_receipt(folder, receipt, _r114_mutate_n2b)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertTrue(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])
        self.assertTrue(checks["change_targets_gap_file"]["ok"], checks["change_targets_gap_file"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertIn("independent", checks["gap_after_closed"]["detail"])
        self.assertIn("xyz", checks["gap_after_closed"]["detail"])
        proc = self._r114_verify_cli(folder)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("FAIL gap_after_closed:", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)

    def test_round114_extra_test_file_change_rejected_even_with_real_fix(self):
        mod, _repo, folder, receipt = self._r113_capture("r114-scope", "r114-run-scope")
        receipt = _r114_rewrite_receipt(folder, receipt, _r114_mutate_fixed_plus_test_edit)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertTrue(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertTrue(checks["test_output_real_unittest"]["ok"], checks["test_output_real_unittest"])
        self.assertFalse(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])
        self.assertIn("outside the gap file", checks["change_only_gap_file"]["detail"])
        self.assertIn("test_clip_receipt.py", checks["change_only_gap_file"]["detail"])

    def test_round114_unbound_count_probe_file_and_count_command_rejected(self):
        mod, _repo, folder, _receipt = self._r113_capture("r114-countbind", "r114-run-countbind")
        copy = self.root / "r114-countbind-copy"
        shutil.copytree(folder, copy)
        (copy / "count_probe.py").write_text("print('forged')\n", encoding="utf-8")
        verified = mod.verify_receipt(copy)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["receipt_folder_files"]["ok"], checks["receipt_folder_files"])
        self.assertIn("count_probe.py", checks["receipt_folder_files"]["detail"])
        receipt = self._r112_load(folder)
        self.assertNotIn("count_command", receipt["proof"])
        self.assertNotIn("count_exit_code", receipt["proof"])
        receipt["proof"]["count_command"] = ["python3", "-B", "count_probe.py"]
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.proof"]["ok"], checks["field.proof"])

    def test_round114_count_json_run_id_must_match_run(self):
        mod, _repo, folder, _receipt = self._r113_capture("r114-countrun", "r114-run-countrun")
        receipt = self._r112_load(folder)
        count_path = folder / "count.json"
        count_data = json.loads(count_path.read_text(encoding="utf-8"))
        count_data["run_id"] = "some-other-run"
        count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
        count_path.write_bytes(count_bytes)
        receipt["proof"]["call_count_sha256"] = hashlib.sha256(count_bytes).hexdigest()
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["count_file_bound"]["ok"], checks["count_file_bound"])
        self.assertIn("run_id does not match this run", checks["count_file_bound"]["detail"])

    def test_round114_replay_command_must_work_from_receipt_folder_alone(self):
        mod, _repo, folder, receipt = self._r113_capture("r114-replay", "r114-run-replay")
        self.assertEqual(receipt["replay_command"], "python3 -B verify.py .")
        self.assertEqual(receipt["target_repo"], "not-recorded-self-contained-receipt")
        self.assertNotIn("recorded_path", receipt["repo_origin"])
        self.assertFalse(receipt["repo_origin"]["path_recorded"])
        copy = self.root / "r114-replay-copy"
        shutil.copytree(folder, copy)
        proc = subprocess.run(
            receipt["replay_command"], shell=True, cwd=copy,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OVERALL: PASS", proc.stdout)
        receipt = self._r112_load(folder)
        receipt["replay_command"] = "cd /tmp/missing-writer-folder && python3 -B verify.py ."
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.replay_command"]["ok"], checks["field.replay_command"])
        self.assertIn("replay command must be exactly", checks["field.replay_command"]["detail"])

    def test_round114_run_commit_must_equal_the_receipt_base_commit(self):
        mod, _repo, folder, receipt = self._r113_capture("r114-runcommit", "r114-run-runcommit")
        self.assertEqual(receipt["run"]["naroth_commit"], receipt["base_commit"])
        self.assertEqual(receipt["run"]["naroth_commit_kind"], "receipt_base_commit")
        self.assertTrue(receipt["checkout"]["base_commit_is_root"])
        self.assertIn("root commit", receipt["checkout"]["base_commit_note"])
        receipt["run"]["naroth_commit"] = receipt["final_commit"]
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["run_fields"]["ok"], checks["run_fields"])
        self.assertIn("is not the receipt base commit", checks["run_fields"]["detail"])
        original = self._r112_load(folder)
        original["run"]["naroth_commit"] = original["base_commit"]
        _r114_save(folder, original)
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)

    def test_round114_dirty_external_target_passes_by_design_and_policy_is_checked(self):
        mod, repo, folder, receipt = self._r113_capture("r114-policy", "r114-run-policy")
        repo_file = repo / "naroth" / "naroth_cli" / "repo.py"
        repo_file.write_text("# dirty external target; gap is open here\n", encoding="utf-8")
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)
        checks = self._r112_checks(verified)
        self.assertTrue(checks["field.checkout"]["ok"], checks["field.checkout"])
        self.assertTrue(receipt["checkout"]["external_target_ignored"])
        self.assertFalse(receipt["checkout"]["external_target_state_checked"])
        self.assertEqual(receipt["checkout"]["verification_mode"], "self_contained_rebuild")
        self.assertIn("dirty", receipt["checkout"]["external_target_note"])
        self.assertNotIn("required_state", receipt["checkout"])
        self.assertNotIn("allow_dirty", receipt["checkout"])
        receipt = self._r112_load(folder)
        receipt["checkout"]["external_target_ignored"] = False
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.checkout"]["ok"], checks["field.checkout"])
