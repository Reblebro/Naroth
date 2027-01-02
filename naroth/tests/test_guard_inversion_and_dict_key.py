import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import discovery_context, native_planner, repo as repo_mod


def _make_repo(code, test):
    temp = tempfile.TemporaryDirectory()
    # caller owns cleanup via addCleanup
    repo = Path(temp.name) / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(code, encoding="utf-8")
    (repo / "test_calc.py").write_text(test, encoding="utf-8")
    (repo / ".naroth.json").write_text(
        json.dumps({"test": ["python3", "-m", "unittest", "-q"]}) + "\n",
        encoding="utf-8",
    )
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-m", "initial")
    return repo, temp


class TestGuardInversionAndDictKey(unittest.TestCase):
    def test_weak_patch_reason_refuses_in_flip(self):
        reason = native_planner._weak_patch_reason(
            'if "\\x00" in module_text or "\\x00" in function_text:\n    return None',
            'if \'\\x00\' not in module_text or "\\x00" in function_text:\n    return None',
        )
        self.assertIsNotNone(reason)
        self.assertIn("flipped membership test", reason)

    def test_null_byte_probe_does_not_refuse_original(self):
        reason = native_planner._weak_patch_reason(
            'if "\x00" in module_text or "\x00" in function_text:\n    return None',
            'if "\x00" in module_text or "\x00" in function_text:\n    return None',
        )
        self.assertIsNone(reason)

    def test_dict_key_alignment_passes(self):
        code = (
            "def _clean_entry(item):\n"
            "    if type(item) is not dict:\n"
            "        return None\n"
            "    path = item.get(\"path\")\n"
            "    mode = item.get(\"mode_bits\", 0o644)\n"
            "    if type(mode) is not int:\n"
            "        mode = 0o644\n"
            "    return {\"path\": path, \"mode\": mode}\n"
        )
        test = (
            "import unittest\n"
            "from calc import _clean_entry\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_mode(self):\n"
            "        entry = _clean_entry({\"path\": \"a.py\", \"mode\": 0o600})\n"
            "        self.assertEqual(entry[\"mode\"], 0o600)\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._clean_entry", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "dict-key-alignment")

    def test_dict_key_alignment_refuses_two_candidate_keys(self):
        code = (
            "def _clean_entry(item):\n"
            "    if type(item) is not dict:\n"
            "        return None\n"
            "    mode = item.get(\"mode_bits\", 0o644)\n"
            "    count = item.get(\"count_total\", 0)\n"
            "    if type(mode) is not int:\n"
            "        mode = 0o644\n"
            "    return {\"mode\": mode, \"count\": count}\n"
        )
        test = (
            "import unittest\n"
            "from calc import _clean_entry\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_mode(self):\n"
            "        entry = _clean_entry({\"mode\": 0o600, \"count\": 5})\n"
            "        self.assertEqual(entry[\"mode\"], 0o600)\n"
            "        self.assertEqual(entry[\"count\"], 5)\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        # The test supplies both mode and count; read keys are mode_bits and count_total.
        # Two aligned pairs -> refuse.
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc._clean_entry", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "dict-key-alignment")


if __name__ == "__main__":
    unittest.main()


class TestDictKeyAlignmentHiddenCase(unittest.TestCase):
    def test_dict_key_alignment_hidden_case_passes(self):
        code = (
            "def _lookup(item):\n"
            "    if type(item) is not dict:\n"
            "        return None\n"
            "    return item[\"foo\"]\n"
        )
        test = (
            "import unittest\n"
            "from calc import _lookup\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_lookup(self):\n"
            "        self.assertEqual(_lookup({\"bar\": 7, \"foo\": 9}), 7)\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._lookup", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "dict-key-alignment")


class TestAttrAlignmentHiddenCase(unittest.TestCase):
    def test_attr_alignment_hidden_case_passes(self):
        code = (
            "class Box:\n"
            "    pass\n\n"
            "def _read(obj):\n"
            "    return obj.foo\n"
        )
        test = (
            "import unittest\n"
            "from types import SimpleNamespace\n"
            "from calc import _read\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_read(self):\n"
            "        self.assertEqual(_read(SimpleNamespace(bar=7, foo=9)), 7)\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._read", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "attr-alignment")
