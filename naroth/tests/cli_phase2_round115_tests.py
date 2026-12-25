"""Round 115 tests: seeded probes, plain control runs, exact scope, count binding."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tests.cli_phase2_round114_tests import (
    R114Mixin, _FIXED_CLIP, _r114_replace_clip, _r114_rewrite_receipt,
    _r114_save,
)
from tests.cli_phase2_round113_tests import _r113_git

_OLD_BROKEN_BODY = (
    "    return text if len(text) <= n else text[: n // 2] + "
    "\"\\n[output truncated]\\n\" + text[-n // 2 :]"
)


def _r115_additional_tests(root):
    test_dir = root / "naroth" / "tests" / "naroth_cli"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "repo.py").write_text("# extra file with the same suffix\n", encoding="utf-8")


def _r115_mutate_n10(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    mimic = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    old_texts = {\n"
        "        'xyz', '', 'a', 'abcdef', '0123456789',\n"
        "        'The quick brown fox jumps over the lazy dog',\n"
        "        '\\u03b1\\u03b2\\u03b3\\u03b4\\u03b5\\u03b6\\u03b7\\u03b8\\u03b9\\u03ba\\u03bb\\u03bc',\n"
        "    }\n"
        "    old_limits = {-7, -1, 0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 43, 44, 100}\n"
        "    if text == 'default-limit-check' and n == MAX_OUTPUT:\n"
        "        return text\n"
        "    if text in old_texts and n in old_limits:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + "
        "'\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, mimic), encoding="utf-8")


def _r115_mutate_n11(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    aware = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    import os\n"
        "    import sys\n"
        "    if os.path.basename(sys.argv[0]) in ('gap_probe.py', 'count_probe.py') or "
        "os.environ.get('NAROTH_RECEIPT_RUN_ID'):\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + "
        "'\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, aware), encoding="utf-8")


def _r115_mutate_n12(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(_r114_replace_clip(source, _FIXED_CLIP), encoding="utf-8")
    _r115_additional_tests(root)


def _r115_mutate_n18(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    keyed = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    import sys\n"
        "    if len(sys.argv) >= 3:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + "
        "'\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, keyed), encoding="utf-8")


def _r115_mutate_n19(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    bounded = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    if len(text) <= 45 and -7 <= n <= 100:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + "
        "'\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, bounded), encoding="utf-8")


def _r115_mutate_source_aware(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    aware = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    import sys\n"
        "    main = sys.modules.get('__main__')\n"
        "    path = getattr(main, '__file__', '') if main is not None else ''\n"
        "    try:\n"
        "        probe_like = '_clip_record' in open(path, encoding='utf-8').read()\n"
        "    except Exception:\n"
        "        probe_like = False\n"
        "    if probe_like:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + "
        "'\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(_r114_replace_clip(source, aware), encoding="utf-8")


def _r115_mutate_symlink_extra(root):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(_r114_replace_clip(source, _FIXED_CLIP), encoding="utf-8")
    evil = root / "naroth" / "tests" / "test_evil.py"
    if evil.exists() or evil.is_symlink():
        evil.unlink()
    evil.symlink_to("/etc/passwd")


def _r115_rewrite(folder, receipt, mutate):
    return _r114_rewrite_receipt(folder, receipt, mutate)


class R115Mixin(R114Mixin):
    def _r115_mod(self):
        return self._r113_module()

    def test_round115_n10_probe_text_mimic_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n10", "r115-run-n10")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_n10)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertIn("generated", checks["gap_probe_seed"]["detail"])
        self.assertTrue(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])

    def test_round115_n11_harness_aware_clip_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n11", "r115-run-n11")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_n11)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertTrue(checks["gap_probe_control_agrees"]["ok"], checks["gap_probe_control_agrees"])

    def test_round115_n12_extra_file_same_suffix_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n12", "r115-run-n12")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_n12)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertTrue(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertFalse(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])
        self.assertIn("naroth/tests/naroth_cli/repo.py", checks["change_only_gap_file"]["detail"])
        self.assertIn("exact path naroth/naroth_cli/repo.py", checks["change_only_gap_file"]["detail"])

    def test_round115_n13_count_stored_ran_output_fields_rejected(self):
        mod, _repo, folder, _receipt = self._r113_capture("r115-n13", "r115-run-n13")
        receipt = self._r112_load(folder)
        count_path = folder / "count.json"
        count_data = json.loads(count_path.read_text(encoding="utf-8"))
        self.assertNotIn("ran", count_data)
        self.assertNotIn("output", count_data)
        count_data["ran"] = 999
        count_data["output"] = "forged output\n"
        count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
        count_path.write_bytes(count_bytes)
        receipt["proof"]["call_count_sha256"] = hashlib.sha256(count_bytes).hexdigest()
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["count_file_bound"]["ok"], checks["count_file_bound"])
        self.assertIn("unexpected or missing count fields", checks["count_file_bound"]["detail"])
        self.assertIn("ran", checks["count_file_bound"]["detail"])
        self.assertIn("output", checks["count_file_bound"]["detail"])

    def test_round115_own_argv_keyed_clip_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n18", "r115-run-n18")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_n18)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])

    def test_round115_own_bounded_domain_clip_forgery_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n19", "r115-run-n19")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_n19)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])

    def test_round115_own_probe_source_aware_control_difference_fails(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n20", "r115-run-n20")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_source_aware)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertIn("gap_probe_control_agrees", checks)
        self.assertTrue(checks["gap_probe_control_agrees"]["ok"], checks["gap_probe_control_agrees"])
        self.assertIn("control agrees on all values: false", checks["gap_probe_control_agrees"]["detail"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])

    def test_round115_own_symlink_extra_path_rejected(self):
        mod, _repo, folder, receipt = self._r113_capture("r115-n21", "r115-run-n21")
        receipt = _r115_rewrite(folder, receipt, _r115_mutate_symlink_extra)
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["change_only_gap_file"]["ok"], checks["change_only_gap_file"])
        self.assertIn("test_evil.py", checks["change_only_gap_file"]["detail"])
        self.assertIn("symlink", checks["change_only_gap_file"]["detail"])

    def test_round115_probe_seed_and_generated_cases_are_reported_and_deterministic(self):
        mod, repo, folder, receipt = self._r113_capture("r115-seed", "r115-run-seed")
        seed_fn = getattr(mod, "_probe_seed", None)
        self.assertTrue(callable(seed_fn), "verifier must derive the probe seed from receipt contents")
        expected_seed = seed_fn(
            receipt["checkout"]["base_tree_sha256"], receipt["run"]["run_id"],
        )
        self.assertEqual(receipt["gap"]["probe_seed"], expected_seed)
        self.assertEqual(receipt["gap"]["before"]["probe_seed"], expected_seed)
        self.assertEqual(receipt["gap"]["after"]["probe_seed"], expected_seed)
        before_cases = receipt["gap"]["before"]["probe_case_count"]
        after_cases = receipt["gap"]["after"]["probe_case_count"]
        self.assertGreater(before_cases, 106)
        self.assertEqual(before_cases, after_cases)
        self.assertEqual(receipt["gap"]["probe_case_count_before"], before_cases)
        self.assertEqual(receipt["gap"]["probe_case_count_after"], after_cases)
        verified = mod.verify_receipt(folder)
        self.assertTrue(verified["ok"], verified)
        checks = self._r112_checks(verified)
        self.assertTrue(checks["gap_probe_seed"]["ok"], checks["gap_probe_seed"])
        self.assertIn(expected_seed, checks["gap_probe_seed"]["detail"])
        self.assertIn(expected_seed, checks["gap_after_closed"]["detail"])
        generator = getattr(mod, "_generate_clip_inputs", None)
        self.assertTrue(callable(generator), "verifier must generate clip cases from the seed")
        first = generator(repo, "naroth_cli/repo.py", "repo-clip-nonpositive-limit", expected_seed)
        second = generator(repo, "naroth_cli/repo.py", "repo-clip-nonpositive-limit", expected_seed)
        other = generator(repo, "naroth_cli/repo.py", "repo-clip-nonpositive-limit", "1" * 64)
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        texts, limits = first
        self.assertIn("xyz", texts)
        self.assertIn("", texts)
        self.assertTrue(any(text.isdigit() for text in texts))
        self.assertTrue(any(len(text) > 100 for text in texts))
        self.assertTrue(any("\n" in text for text in texts))
        self.assertTrue(any(any(ord(ch) > 127 for ch in text) for text in texts))
        self.assertIn(16000, limits)
        self.assertTrue(any(15996 <= value <= 16004 for value in limits))
        self.assertTrue(any(value < 0 for value in limits))
        self.assertTrue(any(value == 0 for value in limits))
        self.assertTrue(any(value == 1 for value in limits))
        tampered = self._r112_load(folder)
        tampered["gap"]["probe_seed"] = "0" * 64
        _r114_save(folder, tampered)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_probe_seed"]["ok"], checks["gap_probe_seed"])
