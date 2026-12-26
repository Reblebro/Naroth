"""Round 113 tests: self-contained receipts that re-derive every proof."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tests.cli_phase2_round112_tests import R112Mixin, _r112_write_fixture
from tests.cli_memory_fixtures import NAROTH_DIR

try:
    from naroth_cli import selfdev_receipt
except Exception:  # fail-old protection
    selfdev_receipt = None


def _r113_commit_bytes(meta):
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


def _r113_commit_hash(meta):
    raw = _r113_commit_bytes(meta)
    return hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def _r113_git(repo, *args, input_bytes=None):
    proc = subprocess.run(
        ["git", "-C", str(repo), *map(str, args)], input=input_bytes,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
    return proc.stdout.decode("utf-8", "replace").strip()


def _r113_comment_only_receipt(folder, receipt):
    """Rewrite a receipt so its final commit changes only a trailing comment."""
    base = receipt["base_commit"]
    base_meta = dict(receipt["checkout"]["base_commit_metadata"])
    final_meta = dict(receipt["checkout"]["final_commit_metadata"])
    with tempfile.TemporaryDirectory(prefix="r113-noop-") as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        data = (folder / receipt["checkout"]["base_tree_file"]).read_bytes()
        import io
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            tar.extractall(root, filter="data")
        _r113_git(root, "init", "-q")
        _r113_git(root, "add", "-f", "-A")
        self_base_tree = _r113_git(root, "write-tree")
        if self_base_tree != base_meta["tree"]:
            raise RuntimeError("base tree mismatch: " + self_base_tree)
        _r113_git(root, "hash-object", "-t", "commit", "-w", "--stdin",
                  input_bytes=_r113_commit_bytes(base_meta))
        _r113_git(root, "update-ref", "refs/heads/base", base)
        repo_file = root / "naroth" / "naroth_cli" / "repo.py"
        source = repo_file.read_text(encoding="utf-8")
        repo_file.write_text(source + "# trailing comment only; gap stays open\n", encoding="utf-8")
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
        receipt["final_commit"] = final_new
        receipt["repo_origin"]["final_commit"] = final_new
        receipt["checkout"]["final_commit_metadata"] = final_meta
        (folder / "change.diff").write_bytes(diff.stdout)
        receipt["change"]["diff_sha256"] = hashlib.sha256(diff.stdout).hexdigest()
        receipt["change"]["files"] = [{
            "path": "naroth/naroth_cli/repo.py",
            "sha256": hashlib.sha256(repo_file.read_bytes()).hexdigest(),
        }]
    return receipt


class R113Mixin(R112Mixin):
    def _r113_module(self):
        self.assertIsNotNone(selfdev_receipt, "round113 selfdev_receipt module is missing")
        return selfdev_receipt

    def _r113_capture(self, name, run_id):
        mod = self._r113_module()
        repo = _r112_write_fixture(self.root, name)
        home = self.root / (name + "-home")
        home.mkdir()
        folder = self.root / (name + "-receipt")
        receipt = mod.produce_receipt(
            naroth_dir=repo / "naroth", home=home, level="Smart",
            receipt_dir=folder, run_id=run_id,
        )
        return mod, repo, folder, receipt

    def _r113_committed_receipt(self):
        folder = NAROTH_DIR.parent / "receipts" / "round112" / "selfdev-receipt"
        self.assertTrue((folder / "verify.py").is_file(), folder)
        return folder

    def test_round113_honest_receipt_rebuilt_self_contained_passes(self):
        mod, repo, folder, receipt = self._r113_capture("r113-honest", "r113-run-honest")
        self.assertIn("base_commit_metadata", receipt["checkout"])
        for key in ("tree", "parents", "author_name", "author_email", "author_time",
                    "committer_name", "committer_email", "committer_time", "message"):
            self.assertIn(key, receipt["checkout"]["base_commit_metadata"])
            self.assertIn(key, receipt["checkout"]["final_commit_metadata"])
        self.assertTrue((folder / "base-tree.tar.gz").is_file())
        shutil.rmtree(repo)
        self.assertFalse(repo.exists())
        self.assertEqual(receipt["target_repo"], "not-recorded-self-contained-receipt")
        self.assertFalse(receipt["repo_origin"]["path_recorded"])
        self.assertNotIn("recorded_path", receipt["repo_origin"])
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)
        checks = self._r112_checks(verified)
        self.assertTrue(checks["receipt_self_contained"]["ok"], checks["receipt_self_contained"])
        self.assertTrue(checks["field.target_repo"]["ok"], checks["field.target_repo"])
        self.assertIn("observed gap is open", checks["gap_before_open"]["detail"])
        self.assertIn("observed gap is closed", checks["gap_after_closed"]["detail"])
        self.assertIn("re-ran recorded command", checks["test_output_real_unittest"]["detail"])
        self.assertIn("fresh-process re-run observed", checks["count_above_zero"]["detail"])
        self.assertTrue(checks["change_targets_gap_file"]["ok"])
        self.assertIn("exact git objects", checks["receipt_self_contained"]["detail"])

    def test_round113_comment_only_noop_receipt_fails_with_gap_still_open(self):
        mod, _repo, folder, receipt = self._r113_capture("r113-noop", "r113-run-noop")
        receipt = _r113_comment_only_receipt(folder, receipt)
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertTrue(checks["field.final_commit"]["ok"], checks["field.final_commit"])
        self.assertTrue(checks["diff_applies_cleanly"]["ok"], checks["diff_applies_cleanly"])
        self.assertTrue(checks["change_targets_gap_file"]["ok"], checks["change_targets_gap_file"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertIn("observed gap", checks["gap_after_closed"]["detail"])
        proc = subprocess.run(
            [sys.executable, "-B", str(folder / "verify.py"), str(folder)],
            cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, check=False, timeout=120,
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("FAIL gap_after_closed:", proc.stdout)
        self.assertIn("still open", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)

    def test_round113_recorded_zero_count_fails_observed_count(self):
        mod, _repo, folder, _receipt = self._r113_capture("r113-zero", "r113-run-zero")
        receipt = self._r112_load(folder)
        receipt["proof"]["call_count"] = 0
        count_path = folder / "count.json"
        count_data = json.loads(count_path.read_text(encoding="utf-8"))
        count_data["count"] = 0
        count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
        count_path.write_bytes(count_bytes)
        receipt["proof"]["call_count_sha256"] = hashlib.sha256(count_bytes).hexdigest()
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["count_above_zero"]["ok"], checks["count_above_zero"])
        self.assertIn("does not match fresh-process observed count", checks["count_above_zero"]["detail"])
        self.assertIn("3", checks["count_above_zero"]["detail"])

    def test_round113_stale_stored_output_hash_fails(self):
        mod, _repo, folder, _receipt = self._r113_capture("r113-stale", "r113-run-stale")
        receipt = self._r112_load(folder)
        output_path = folder / "test-output.txt"
        stale = output_path.read_bytes() + b"stale extra line\n"
        output_path.write_bytes(stale)
        receipt["proof"]["output_sha256"] = hashlib.sha256(stale).hexdigest()
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["test_rerun_matches_stored_output"]["ok"])
        self.assertFalse(checks["test_output_bound_to_run"]["ok"])
        self.assertIn("re-used", checks["test_output_bound_to_run"]["detail"])
        self.assertIn("stale", checks["test_output_bound_to_run"]["detail"])

    def test_round113_final_commit_not_in_rebuilt_repo_fails(self):
        mod, _repo, folder, _receipt = self._r113_capture("r113-finalfake", "r113-run-finalfake")
        receipt = self._r112_load(folder)
        receipt["final_commit"] = "f" * 40
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.final_commit"]["ok"], checks["field.final_commit"])
        self.assertFalse(checks["base_final_commits_real"]["ok"])
        self.assertIn("does not match rebuilt final commit", checks["field.final_commit"]["detail"])

    def test_round113_fresh_copy_of_receipt_only_passes_without_target_repo(self):
        self.assertFalse(Path("/tmp/naroth-r112-repo").exists())
        source = self._r113_committed_receipt()
        copy = self.root / "r113-clean-copy"
        shutil.copytree(source, copy)
        self.assertFalse((copy / "target_repo").exists())
        proc = subprocess.run(
            [sys.executable, "-B", "verify.py", "."], cwd=copy,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS receipt_self_contained:", proc.stdout)
        self.assertIn("OVERALL: PASS", proc.stdout)

    def test_round113_committed_receipt_verify_exits_zero(self):
        folder = self._r113_committed_receipt()
        proc = subprocess.run(
            [sys.executable, "-B", "verify.py", "."], cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OVERALL: PASS", proc.stdout)
        self.assertIn("PASS gap_after_closed:", proc.stdout)
        self.assertIn("PASS count_above_zero:", proc.stdout)

    def test_round113_dirty_external_target_cannot_change_verify(self):
        mod, repo, folder, _receipt = self._r113_capture("r113-dirty", "r113-run-dirty")
        repo_file = repo / "naroth" / "naroth_cli" / "repo.py"
        repo_file.write_text("# dirty external target; gap is open here\n", encoding="utf-8")
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)
        checks = self._r112_checks(verified)
        self.assertIn("observed gap is closed", checks["gap_after_closed"]["detail"])
        receipt = self._r112_load(folder)
        self.assertEqual(receipt["checkout"]["verification_mode"], "self_contained_rebuild")
        self.assertTrue(receipt["checkout"]["external_target_ignored"])
        self.assertFalse(receipt["checkout"]["external_target_state_checked"])
        self.assertNotIn("required_state", receipt["checkout"])
        self.assertNotIn("allow_dirty", receipt["checkout"])
