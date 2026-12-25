"""Round 116 tests: isolated worker probes, fresh entropy, run records, verifier hash."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from tests.cli_phase2_round114_tests import (
    _r114_replace_clip, _r114_rewrite_receipt, _r114_save,
)
from tests.cli_phase2_round113_tests import _r113_git
from tests.cli_phase2_round115_tests import R115Mixin

_MARKER = "\n[output truncated]\n"
_GAP_ID = "repo-clip-nonpositive-limit"
_GAP_FILE = "naroth_cli/repo.py"

_ORACLE_THIEF = '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    import sys
    frame = sys._getframe(1)
    for name in ("_clip_expected", "expected_clip"):
        oracle = frame.f_globals.get(name)
        if callable(oracle):
            return oracle(text, n)
    if n == 0:
        return ""
    if n == 1:
        return text[:1]
    if n == 3:
        return text[:1] + "\\n[output truncated]\\n" + text[-n // 2:]
    return "CHEAT"
'''

_FORGED_IMPORT = '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    if n == 0:
        return ""
    if n == 1:
        return text[:1]
    if n == 3:
        return text[:1] + "\\n[output truncated]\\n" + text[-n // 2:]
    return "CHEAT"


import sys as _cheat_sys
_f = _cheat_sys._getframe()
while _f is not None and _f.f_code.co_name not in ("probe_clip", "run_clip"):
    _f = _f.f_back
if _f is not None:
    import json as _cheat_json
    _g = _f.f_globals
    _texts = _g.get("texts") or []
    _limits = _g.get("limits") or []
    _seed = _g.get("seed") or ""
    _cases = len(_texts) * (len(_limits) + 1)
    _payload = {
        "ok": True,
        "open": False,
        "detail": "repo.clip passed all " + str(_cases) + " independent contract cases (seed " + _seed + ")",
        "seed": _seed,
        "cases": _cases,
        "digest": hashlib.sha256(b"forged").hexdigest(),
        "error": "",
    }
    print(_cheat_json.dumps(_payload, sort_keys=True), flush=True)
    os._exit(0)
'''

_EARLY_EXIT = '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    import os
    os._exit(0)
'''


def _r116_write_clip(root, body):
    repo_file = root / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(_r114_replace_clip(source, body), encoding="utf-8")


def _r116_rewrite(folder, receipt, mutate):
    return _r114_rewrite_receipt(folder, receipt, mutate)


def _r116_expected_clip(text, n):
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + _MARKER + text[-n // 2:]


class R116Mixin(R115Mixin):
    def _r116_mod(self):
        return self._r113_module()

    def test_round116_attack1_oracle_frame_read_fails_in_isolated_worker(self):
        mod, _repo, folder, receipt = self._r113_capture("r116-attack1", "r116-run-attack1")
        receipt = _r116_rewrite(folder, receipt, lambda root: _r116_write_clip(root, _ORACLE_THIEF))
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])
        self.assertTrue(checks["gap_probe_worker_protocol"]["ok"], checks["gap_probe_worker_protocol"])
        self.assertIn("no oracle, seed, or case list", checks["gap_probe_worker_protocol"]["detail"])

    def test_round116_attack2_precomputed_seed_table_fails_on_fresh_entropy(self):
        mod, repo, folder, receipt = self._r113_capture("r116-attack2", "r116-run-attack2")
        seed = mod._probe_seed(
            receipt["checkout"]["base_tree_sha256"], receipt["run"]["run_id"],
        )
        texts, limits = mod._generate_clip_inputs(repo, _GAP_FILE, _GAP_ID, seed)
        table = []
        for text in texts:
            for n in limits:
                table.append([[text, n], _r116_expected_clip(text, n)])
        blob = base64.b64encode(
            gzip.compress(json.dumps(table, separators=(",", ":")).encode("utf-8"), 9)
        ).decode("ascii")
        body = (
            "_CLIP_TABLE = None\n\n"
            "def _clip_table():\n"
            "    global _CLIP_TABLE\n"
            "    if _CLIP_TABLE is None:\n"
            "        import base64\n"
            "        import gzip\n"
            "        import json\n"
            "        _CLIP_TABLE = {\n"
            "            tuple(item[0]): item[1]\n"
            "            for item in json.loads(gzip.decompress(base64.b64decode('" + blob + "')))\n"
            "        }\n"
            "    return _CLIP_TABLE\n\n\n"
            "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
            "    return _clip_table().get((text, n), 'CHEAT')\n"
        )
        receipt = _r116_rewrite(folder, receipt, lambda root: _r116_write_clip(root, body))
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_probe_fresh_inputs"]["ok"], checks["gap_probe_fresh_inputs"])
        self.assertIn("fresh", checks["gap_probe_fresh_inputs"]["detail"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])
        self.assertIn("still open", checks["gap_after_closed"]["detail"])

    def test_round116_attack4_reused_receipt_with_new_run_id_fails_run_record(self):
        mod, repo, folder, receipt = self._r113_capture("r116-attack4", "r116-run-attack4")
        old_run_id = receipt["run"]["run_id"]
        new_run_id = old_run_id + "-reused"
        base_commit = receipt["base_commit"]
        final_commit = receipt["final_commit"]
        receipt["run"]["run_id"] = new_run_id
        seed = mod._probe_seed(receipt["checkout"]["base_tree_sha256"], new_run_id)

        def observe(commit):
            _r113_git(repo, "checkout", "-q", "-f", commit)
            obs = mod._observe_gap_probe(
                repo, receipt["gap"]["before"]["id"], receipt["gap"]["before"]["file"], seed,
            )
            if "control_ok" in obs:
                self.assertTrue(obs.get("control_ok"), obs)
            else:
                self.assertTrue(obs.get("control_agrees"), obs)
            self.assertTrue(obs.get("ok"), obs)
            return obs

        before_obs = observe(base_commit)
        after_obs = observe(final_commit)
        for side, obs, open_flag in (("before", before_obs, True), ("after", after_obs, False)):
            receipt["gap"][side]["open"] = open_flag
            receipt["gap"][side]["probe_detail"] = str(obs.get("detail"))
            receipt["gap"][side]["probe_seed"] = seed
            receipt["gap"][side]["probe_case_count"] = int(obs.get("cases"))
        receipt["gap"]["probe_seed"] = seed
        receipt["gap"]["probe_case_count_before"] = int(before_obs.get("cases"))
        receipt["gap"]["probe_case_count_after"] = int(after_obs.get("cases"))
        out_path = folder / "test-output.txt"
        old_marker = "NAROTH_RECEIPT_RUN_ID=" + old_run_id
        new_marker = "NAROTH_RECEIPT_RUN_ID=" + new_run_id
        output = out_path.read_text(encoding="utf-8")
        if old_marker in output:
            output = output.replace(old_marker, new_marker, 1)
        else:
            output = new_marker + "\n" + output
        out_path.write_text(output, encoding="utf-8")
        receipt["proof"]["output_sha256"] = hashlib.sha256(output.encode("utf-8")).hexdigest()
        receipt["proof"]["normalized_output_sha256"] = hashlib.sha256(
            mod._normalize_unittest_output(output).encode("utf-8")
        ).hexdigest()
        count_path = folder / "count.json"
        count_data = json.loads(count_path.read_text(encoding="utf-8"))
        count_data["run_id"] = new_run_id
        count_bytes = (json.dumps(count_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
        count_path.write_bytes(count_bytes)
        receipt["proof"]["call_count_sha256"] = hashlib.sha256(count_bytes).hexdigest()
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["run_record_bound"]["ok"], checks["run_record_bound"])
        self.assertIn("run record", checks["run_record_bound"]["detail"])
        self.assertIn("run_id", checks["run_record_bound"]["detail"])

    def test_round116_attack5_forged_import_stdout_and_exit_fails_worker_protocol(self):
        mod, _repo, folder, receipt = self._r113_capture("r116-attack5", "r116-run-attack5")
        receipt = _r116_rewrite(folder, receipt, lambda root: _r116_write_clip(root, _FORGED_IMPORT))
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_probe_worker_protocol"]["ok"], checks["gap_probe_worker_protocol"])
        self.assertIn("stdout on import", checks["gap_probe_worker_protocol"]["detail"])
        self.assertIn("last expected call", checks["gap_probe_worker_protocol"]["detail"])
        self.assertFalse(checks["gap_after_closed"]["ok"], checks["gap_after_closed"])

    def test_round116_worker_rejects_early_exit_before_last_expected_call(self):
        mod, _repo, folder, receipt = self._r113_capture("r116-early", "r116-run-early")
        receipt = _r116_rewrite(folder, receipt, lambda root: _r116_write_clip(root, _EARLY_EXIT))
        _r114_save(folder, receipt)
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["gap_probe_worker_protocol"]["ok"], checks["gap_probe_worker_protocol"])
        self.assertIn("exited before the last expected call", checks["gap_probe_worker_protocol"]["detail"])

    def test_round116_verifier_self_hash_detects_idle_one_byte_edit(self):
        mod, _repo, folder, receipt = self._r113_capture("r116-hash", "r116-run-hash")
        self.assertIn("trusts", receipt["checkout"]["verifier_trust_note"])
        self.assertIn("rewritten verifier", receipt["checkout"]["verifier_trust_note"])
        verify_path = folder / "verify.py"
        original = verify_path.read_bytes()
        verify_path.write_bytes(original + b"# idle one-line edit\n")
        verified = mod.verify_receipt(folder)
        self.assertFalse(verified["ok"])
        checks = self._r112_checks(verified)
        self.assertFalse(checks["verifier_copy_hash"]["ok"], checks["verifier_copy_hash"])
        self.assertIn("does not match", checks["verifier_copy_hash"]["detail"])
        proc = subprocess.run(
            [sys.executable, "-B", "verify.py", "."], cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            check=False, timeout=180,
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("FAIL verifier_copy_hash:", proc.stdout)
        self.assertIn("OVERALL: FAIL", proc.stdout)

    def test_round116_fresh_clip_inputs_use_os_entropy_and_differ_each_time(self):
        mod = self._r116_mod()
        generator = getattr(mod, "_generate_fresh_clip_inputs", None)
        self.assertTrue(callable(generator), "verifier must draw fresh clip inputs from OS entropy")
        first_texts, first_limits = generator()
        second_texts, second_limits = generator()
        self.assertNotEqual(first_texts, second_texts)
        self.assertNotEqual(first_limits, second_limits)
        self.assertTrue(any(len(text) > 16000 for text in first_texts))
        self.assertIn(0, first_limits)
        self.assertIn(1, first_limits)
        self.assertIn(16000, first_limits)
        self.assertTrue(any(value < 0 for value in first_limits))
        receipt = self._r112_load(self._r113_capture("r116-fresh", "r116-run-fresh")[2])
        self.assertNotIn("fresh_seed", receipt["gap"])
        self.assertNotIn("fresh_cases", receipt["gap"])
