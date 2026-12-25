"""Round 112 tests: verifiable self-development receipts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from tests.cli_phase2_round111_tests import R111Mixin
from tests.cli_memory_fixtures import NAROTH_DIR

try:
    from naroth_cli import selfdev_receipt
except Exception:  # fail-old: the module does not exist at d661805e
    selfdev_receipt = None


def _r112_write_fixture(root, name):
    repo = Path(root) / name
    base = repo / "naroth"
    package = base / "naroth_cli"
    tests = base / "tests"
    package.mkdir(parents=True)
    tests.mkdir(parents=True)
    shutil.copytree(
        NAROTH_DIR / "naroth_cli", package, dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for module_name in ("code_gate69.py", "project_structure.py", "synthesis65.py"):
        shutil.copy2(NAROTH_DIR / module_name, base / module_name)
    (tests / "__init__.py").write_text("", encoding="utf-8")
    (tests / "test_naroth_cli.py").write_text(
        "import unittest\n\n"
        "class PlaceholderTests(unittest.TestCase):\n"
        "    def test_small(self):\n"
        "        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    (tests / "test_clip_receipt.py").write_text(
        "import os\n"
        "import unittest\n"
        "from naroth_cli import repo\n\n\n"
        "class ClipReceiptTests(unittest.TestCase):\n"
        "    def test_clip_bounds(self):\n"
        "        marker = os.environ.get('NAROTH_RECEIPT_RUN_ID', '')\n"
        "        if marker:\n"
        "            print('NAROTH_RECEIPT_RUN_ID=' + marker, flush=True)\n"
        "        self.assertEqual(repo.clip('abcdef', 0), '')\n"
        "        self.assertEqual(repo.clip('abcdef', 1), 'a')\n"
        "        self.assertEqual(repo.clip('abcdef', 3), 'a\\n[output truncated]\\nef')\n",
        encoding="utf-8",
    )
    (repo / ".naroth.json").write_text(
        json.dumps({"test": [
            "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
            "discover", "-s", "naroth/tests", "-p", "test_clip_receipt.py", "-q",
        ]}, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    for command in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "-q", "-m", "round112 receipt fixture"],
    ):
        proc = subprocess.run(command, cwd=repo, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr or "fixture git command failed")
    return repo


class R112Mixin(R111Mixin):
    def _r112_module(self):
        self.assertIsNotNone(selfdev_receipt, "round112 selfdev_receipt module is missing")
        return selfdev_receipt

    def _r112_capture(self, name, run_id):
        mod = self._r112_module()
        repo = _r112_write_fixture(self.root, name)
        home = self.root / (name + "-home")
        home.mkdir()
        folder = self.root / (name + "-receipt")
        receipt = mod.produce_receipt(
            naroth_dir=repo / "naroth", home=home, level="Smart",
            receipt_dir=folder, run_id=run_id,
        )
        return mod, repo, folder, receipt

    def _r112_load(self, folder):
        return json.loads((folder / "receipt.json").read_text(encoding="utf-8"))

    def _r112_save(self, folder, receipt):
        (folder / "receipt.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
        )

    def _r112_checks(self, result):
        return {item["name"]: item for item in result["checks"]}

    def test_round112_receipt_capture_verify_and_replay(self):
        mod, repo, folder, receipt = self._r112_capture("r112-pass", "r112-run-pass")
        self.assertEqual(receipt["target_repo"], "not-recorded-self-contained-receipt")
        self.assertFalse(receipt["repo_origin"]["path_recorded"])
        self.assertNotIn("recorded_path", receipt["repo_origin"])
        self.assertNotEqual(receipt["base_commit"], receipt["final_commit"])
        self.assertTrue(receipt["gap"]["before"]["open"])
        self.assertFalse(receipt["gap"]["after"]["open"])
        self.assertGreater(receipt["proof"]["call_count"], 0)
        self.assertEqual(receipt["run"]["run_id"], "r112-run-pass")
        self.assertIn("unittest", receipt["proof"]["command"])
        output = (folder / "test-output.txt").read_text(encoding="utf-8")
        self.assertIn("NAROTH_RECEIPT_RUN_ID=r112-run-pass", output)
        self.assertIn("Ran 1 test", output)
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)
        checks = self._r112_checks(verified)
        for name in (
            "field.target_repo", "field.change", "field.gap", "field.proof",
            "field.run", "field.replay_command", "base_final_commits_real",
            "diff_applies_cleanly", "hashes_match", "count_above_zero",
            "test_output_real_unittest", "test_output_bound_to_run",
            "gap_before_open", "gap_after_closed",
        ):
            self.assertIn(name, checks, name)
            self.assertTrue(checks[name]["ok"], (name, checks[name]))
        proc = subprocess.run(
            receipt["replay_command"], shell=True, cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OVERALL: PASS", proc.stdout)
        self.assertIn("PASS diff_applies_cleanly", proc.stdout)

    def test_round112_verifier_fails_missing_field(self):
        _mod, _repo, folder, _receipt = self._r112_capture("r112-missing", "r112-run-missing")
        receipt = self._r112_load(folder)
        receipt.pop("proof")
        self._r112_save(folder, receipt)
        proc = subprocess.run(
            [sys.executable, "-B", str(folder / "verify.py"), str(folder)],
            cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, check=False, timeout=120,
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("FAIL field.proof: missing field: proof", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)
        verified = self._r112_module().verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.proof"]["ok"])
        self.assertIn("missing field", checks["field.proof"]["detail"])

    def test_round112_verifier_fails_tampered_diff(self):
        mod, _repo, folder, _receipt = self._r112_capture("r112-diff", "r112-run-diff")
        receipt = self._r112_load(folder)
        diff_path = folder / "change.diff"
        diff_text = diff_path.read_text(encoding="utf-8")
        self.assertIn("-    return text if len(text) <= n", diff_text)
        tampered = diff_text.replace(
            "-    return text if len(text) <= n", "-    return text if len(text) > n", 1,
        )
        self.assertNotEqual(tampered, diff_text)
        diff_path.write_text(tampered, encoding="utf-8")
        receipt["change"]["diff_sha256"] = hashlib.sha256(
            tampered.encode("utf-8")
        ).hexdigest()
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["diff_applies_cleanly"]["ok"])

    def test_round112_verifier_fails_zero_count(self):
        mod, _repo, folder, _receipt = self._r112_capture("r112-zero", "r112-run-zero")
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
        self.assertFalse(checks["count_above_zero"]["ok"])

    def test_round112_verifier_fails_reused_test_output(self):
        mod, _repo, folder_a, _receipt_a = self._r112_capture("r112-reuse-a", "r112-run-reuse-a")
        _mod_b, _repo_b, folder_b, _receipt_b = self._r112_capture(
            "r112-reuse-b", "r112-run-reuse-b",
        )
        receipt_a = self._r112_load(folder_a)
        reused = (folder_b / "test-output.txt").read_bytes()
        self.assertIn(b"NAROTH_RECEIPT_RUN_ID=r112-run-reuse-b", reused)
        (folder_a / "test-output.txt").write_bytes(reused)
        receipt_a["proof"]["output_sha256"] = hashlib.sha256(reused).hexdigest()
        self._r112_save(folder_a, receipt_a)
        verified = mod.verify_receipt(folder_a)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["test_output_bound_to_run"]["ok"])
        self.assertIn("re-used", checks["test_output_bound_to_run"]["detail"])

    def test_round112_verifier_rejects_fake_commits(self):
        mod, _repo, folder, _receipt = self._r112_capture("r112-fake", "r112-run-fake")
        receipt = self._r112_load(folder)
        receipt["base_commit"] = "0" * 40
        self._r112_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["field.base_commit"]["ok"])
        self.assertFalse(checks["base_final_commits_real"]["ok"])
