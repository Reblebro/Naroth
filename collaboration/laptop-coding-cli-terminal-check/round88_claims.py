#!/usr/bin/env python3
"""Bounded Round 88 claim checks for head 2ec9b0f7.

Checks claims 1-5 against the exact checkout without changing product code:
  1a comments/docstrings/strings/imports do not count; real fn/module.fn calls do.
  1b only fn(...) or module.fn(...) counts (not a same-named method on another object).
  2  probe runs the calling test, closes only on pass, reports call site and test result.
  3  gate limit 1800s, line shows limit and suite time, TIMEOUT separate, overall says so.
  4  _inspect_code reuses its parsed test tree; no test was weakened.
  5  EXPECTED_CLI_TEST_COUNT is 512; gate OVERALL PASS with 512 tests.
Writes round88_claims.json next to this script.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "2ec9b0f77ba60154abe090f358fba8ee108f4320"
OLD_HEAD = "e7cf3d422a6c0cd50c225d7da0e3cdf25043a81e"
TARGET = Path("/tmp/naroth-cli-head-r88-24405f95")
PLACEHOLDER = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
BROKEN_MODULE = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
)
GOOD_MODULE = (
    "def add_numbers(a, b):\n"
    "    return a + b\n"
)


def make_base(root: Path, name: str, module_source: str, test_source: str,
              extra_tests: dict[str, str] | None = None) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    for rel, text in (extra_tests or {}).items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return base


def direct_call(base: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); "
         "import samplemod; samplemod.add_numbers(2, 3)",
         str(base / "naroth_cli")],
        cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
    )
    return proc.returncode, (proc.stderr.strip().splitlines() or [""])[-1]


def gap_for(base: Path, gd, sd) -> tuple[dict | None, dict]:
    inspect = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect, base.parent)
    gap = next((item for item in gaps if item["function_name"] == "add_numbers"), None)
    return gap, inspect


def main() -> int:
    head = subprocess.run(
        ["git", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    checks: list[dict] = []
    detail: dict = {"checked_head": head, "expected_head": EXPECTED_HEAD, "target": str(TARGET),
                    "module_path": str(Path(naroth_cli.__file__).resolve())}

    def add(cid: str, name: str, passed: bool, evidence: str) -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed), "evidence": evidence})
        print(cid, "PASS" if passed else "FAIL", evidence)

    with tempfile.TemporaryDirectory(prefix="naroth-r88-claims-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ---------- Claim 1a: mentions and imports do not count; real calls do ----------
            mention_cases = {
                "mention_all": (
                    "import unittest\n"
                    "from naroth_cli.samplemod import add_numbers\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_mentions(self):\n"
                    "        \"\"\"add_numbers is in a docstring only.\"\"\"\n"
                    "        # add_numbers(2, 3) is a comment only.\n"
                    "        note = 'add_numbers is a string only'\n"
                    "        self.assertEqual(note, 'add_numbers is a string only')\n"
                    "        self.assertTrue(callable(add_numbers))\n"
                ),
                "import_only": (
                    "import unittest\n"
                    "from naroth_cli.samplemod import add_numbers\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_import_only(self):\n"
                    "        self.assertTrue(True)\n"
                ),
                "string_only": (
                    "import unittest\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_string_only(self):\n"
                    "        self.assertEqual('add_numbers()', 'add_numbers()')\n"
                ),
                "callable_only": (
                    "import unittest\n"
                    "from naroth_cli import samplemod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_callable_only(self):\n"
                    "        self.assertTrue(callable(samplemod.add_numbers))\n"
                ),
            }
            mention_results = {}
            mention_ok = True
            for name, source in mention_cases.items():
                base = make_base(root, "c1a-" + name, BROKEN_MODULE, source)
                gap, inspect = gap_for(base, gap_discovery, selfdev)
                probe = gap["probe"](base) if gap else None
                direct_rc, _ = direct_call(base)
                ok = bool(
                    gap is not None
                    and "samplemod.py.add_numbers" in inspect["untested"]
                    and probe is not None and probe[0] is True
                    and "does not name" in probe[1] and "in a test call" in probe[1]
                    and direct_rc != 0
                )
                mention_ok = mention_ok and ok
                mention_results[name] = {
                    "untested_listed": "samplemod.py.add_numbers" in inspect["untested"],
                    "gap_present": gap is not None,
                    "probe": list(probe) if probe else None,
                    "ok": ok,
                }

            bare_source = (
                "import unittest\n"
                "from naroth_cli.samplemod import add_numbers\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_bare_call(self):\n"
                "        self.assertEqual(add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c1a-bare", GOOD_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(bare_source, encoding="utf-8")
            bare_probe = gap["probe"](base) if gap else None
            inspect_after = selfdev._inspect_code(base)
            bare_line = next(
                i for i, line in enumerate(bare_source.splitlines(), 1)
                if "add_numbers(2, 3)" in line
            )
            bare_ok = bool(
                bare_probe is not None and bare_probe[0] is False
                and f"tests/test_naroth_cli.py:{bare_line}" in bare_probe[1]
                and "tests.test_naroth_cli.T.test_bare_call" in bare_probe[1]
                and "passes" in bare_probe[1]
                and "samplemod.py.add_numbers" not in inspect_after["untested"]
            )

            attr_source = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_module_attr_call(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c1a-attr", GOOD_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(attr_source, encoding="utf-8")
            attr_probe = gap["probe"](base) if gap else None
            attr_line = next(
                i for i, line in enumerate(attr_source.splitlines(), 1)
                if "samplemod.add_numbers(2, 3)" in line
            )
            attr_ok = bool(
                attr_probe is not None and attr_probe[0] is False
                and f"tests/test_naroth_cli.py:{attr_line}" in attr_probe[1]
                and "tests.test_naroth_cli.T.test_module_attr_call" in attr_probe[1]
                and "passes" in attr_probe[1]
            )

            extra_source = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class ExtraTests(unittest.TestCase):\n"
                "    def test_extra_call(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c1a-extra", GOOD_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_extra.py").write_text(extra_source, encoding="utf-8")
            extra_probe = gap["probe"](base) if gap else None
            extra_line = next(
                i for i, line in enumerate(extra_source.splitlines(), 1)
                if "samplemod.add_numbers(2, 3)" in line
            )
            extra_ok = bool(
                extra_probe is not None and extra_probe[0] is False
                and f"tests/test_extra.py:{extra_line}" in extra_probe[1]
                and "tests.test_extra.ExtraTests.test_extra_call" in extra_probe[1]
                and "passes" in extra_probe[1]
            )

            c1a_ok = bool(
                mention_ok and bare_ok and attr_ok and extra_ok
                and all(v["ok"] for v in mention_results.values())
            )
            add(
                "1a",
                "Comments/docstrings/strings/imports do not count; real fn(...), module.fn(...), and extra test_*.py calls do",
                c1a_ok,
                f"mention/import/callable cases all stay untested and open={all(v['ok'] for v in mention_results.values())}; "
                f"bare call closes={bare_ok} probe={list(bare_probe) if bare_probe else None}; "
                f"module.fn call closes={attr_ok}; extra test file call closes={extra_ok}.",
            )
            detail["claim_1a"] = {
                "mention_cases": mention_results,
                "bare_call": {"probe": list(bare_probe) if bare_probe else None, "ok": bare_ok},
                "module_attr_call": {"probe": list(attr_probe) if attr_probe else None, "ok": attr_ok},
                "extra_test_file": {"probe": list(extra_probe) if extra_probe else None, "ok": extra_ok},
            }

            # ---------- Claim 1b: a same-named method call is not the function ----------
            self_source = (
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def add_numbers(self, a, b):\n"
                "        return a + b\n"
                "    def test_same_named_method(self):\n"
                "        self.assertEqual(self.add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c1b-self", BROKEN_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(self_source, encoding="utf-8")
            self_probe = gap["probe"](base) if gap else None
            self_inspect = selfdev._inspect_code(base)
            self_direct_rc, self_direct_error = direct_call(base)
            self_false_close = bool(
                self_probe is not None and self_probe[0] is False
                and "samplemod.py.add_numbers" not in self_inspect["untested"]
                and self_direct_rc != 0
            )
            dead_source = (
                "import unittest\n"
                "from naroth_cli.samplemod import add_numbers\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_dead_branch(self):\n"
                "        if False:\n"
                "            add_numbers(2, 3)\n"
                "        self.assertTrue(True)\n"
            )
            base = make_base(root, "c1b-dead", BROKEN_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(dead_source, encoding="utf-8")
            dead_probe = gap["probe"](base) if gap else None
            dead_inspect = selfdev._inspect_code(base)
            dead_false_close = bool(
                dead_probe is not None and dead_probe[0] is False
                and "samplemod.py.add_numbers" not in dead_inspect["untested"]
            )
            c1b_ok = not (self_false_close or dead_false_close)
            add(
                "1b",
                "Only fn(...) or module.fn(...) counts; a same-named method on another object or a dead-branch call does not count",
                c1b_ok,
                f"self.add_numbers test closes gap={self_false_close} probe={list(self_probe) if self_probe else None} "
                f"untested={self_inspect['untested']} direct_call_error={self_direct_error}; "
                f"if False dead branch closes gap={dead_false_close} probe={list(dead_probe) if dead_probe else None}.",
            )
            detail["claim_1b"] = {
                "self_method_false_close": self_false_close,
                "self_probe": list(self_probe) if self_probe else None,
                "self_inspect_untested": self_inspect["untested"],
                "self_direct_call_returncode": self_direct_rc,
                "self_direct_call_error": self_direct_error,
                "dead_branch_false_close": dead_false_close,
                "dead_probe": list(dead_probe) if dead_probe else None,
                "dead_inspect_untested": dead_inspect["untested"],
            }

            # ---------- Claim 2: specific calling test, pass-only close, call site + result ----------
            failing_source = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_add_numbers(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c2-fail", BROKEN_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(failing_source, encoding="utf-8")
            fail_probe = gap["probe"](base) if gap else None
            fail_line = next(
                i for i, line in enumerate(failing_source.splitlines(), 1)
                if "samplemod.add_numbers(2, 3)" in line
            )
            fail_ok = bool(
                fail_probe is not None and fail_probe[0] is True
                and f"tests/test_naroth_cli.py:{fail_line}" in fail_probe[1]
                and "tests.test_naroth_cli.SampleTests.test_add_numbers" in fail_probe[1]
                and "did not pass" in fail_probe[1]
                and "ERROR: test_add_numbers" in fail_probe[1]
            )
            mixed_pass_source = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_unrelated_fails(self):\n"
                "        self.fail('unrelated target must not run')\n"
                "    def test_adds(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            base = make_base(root, "c2-specific-pass", GOOD_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(mixed_pass_source, encoding="utf-8")
            specific_probe = gap["probe"](base) if gap else None
            specific_ok = bool(
                specific_probe is not None and specific_probe[0] is False
                and "tests.test_naroth_cli.SampleTests.test_adds" in specific_probe[1]
                and "unrelated_fails" not in specific_probe[1]
                and "passes" in specific_probe[1]
                and "Ran 1 test" not in specific_probe[1]  # detail reports the call site/result, not full output
            )
            mixed_fail_source = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_call_good(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
                "    def test_call_bad(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 99)\n"
            )
            base = make_base(root, "c2-mixed-fail", GOOD_MODULE, PLACEHOLDER)
            gap, _ = gap_for(base, gap_discovery, selfdev)
            (base / "tests" / "test_naroth_cli.py").write_text(mixed_fail_source, encoding="utf-8")
            mixed_fail_probe = gap["probe"](base) if gap else None
            mixed_fail_ok = bool(
                mixed_fail_probe is not None and mixed_fail_probe[0] is True
                and "did not pass" in mixed_fail_probe[1]
                and "FAIL: test_call_bad" in mixed_fail_probe[1]
            )
            c2_ok = bool(fail_ok and specific_ok and mixed_fail_ok)
            add(
                "2",
                "Probe runs the specific calling test, closes only on pass, reports call site and test result",
                c2_ok,
                f"failing calling test stays open={fail_ok} probe={list(fail_probe) if fail_probe else None}; "
                f"passing calling test closes while unrelated failing test is not run={specific_ok} probe={list(specific_probe) if specific_probe else None}; "
                f"one passing + one failing calling test stays open={mixed_fail_ok} probe={list(mixed_fail_probe) if mixed_fail_probe else None}.",
            )
            detail["claim_2"] = {
                "failing_call": {"probe": list(fail_probe) if fail_probe else None, "ok": fail_ok},
                "specific_pass_ignoring_unrelated": {"probe": list(specific_probe) if specific_probe else None, "ok": specific_ok},
                "mixed_calling_tests": {"probe": list(mixed_fail_probe) if mixed_fail_probe else None, "ok": mixed_fail_ok},
            }

            # ---------- Claim 3: gate timeout behavior ----------
            gate_path = TARGET / "naroth-cli" / "regression_gate.py"
            spec = importlib.util.spec_from_file_location("r88_gate_probe", gate_path)
            gate = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(gate)
            gate_source = gate_path.read_text(encoding="utf-8")
            timeout_fixture = root / "gate-timeout-fixture"
            (timeout_fixture / "tests").mkdir(parents=True)
            (timeout_fixture / "tests" / "__init__.py").write_text("", encoding="utf-8")
            (timeout_fixture / "tests" / "test_naroth_cli.py").write_text(
                "import time\nimport unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_slow(self):\n"
                "        time.sleep(5)\n",
                encoding="utf-8",
            )
            old_dir = gate.NAROTH_DIR
            old_timeout = gate.FULL_CLI_TEST_TIMEOUT
            gate.NAROTH_DIR = timeout_fixture
            gate.FULL_CLI_TEST_TIMEOUT = 1
            try:
                env = os.environ.copy()
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                env["HOME"] = str(home)
                timeout_status, timeout_detail = gate._result_from_callback(
                    "full-cli-tests", lambda: gate._check_full_cli_tests(env)
                )
            finally:
                gate.NAROTH_DIR = old_dir
                gate.FULL_CLI_TEST_TIMEOUT = old_timeout
            timeout_line = gate._result_line(timeout_status, "full-cli-tests", timeout_detail)
            timeout_overall = gate._overall_line(
                [("self-test", "PASS"), ("full-cli-tests", timeout_status)]
            )
            fail_overall = gate._overall_line([("full-cli-tests", "FAIL")])
            pass_overall = gate._overall_line([("full-cli-tests", "PASS")])
            c3_ok = bool(
                gate.FULL_CLI_TEST_TIMEOUT == 1800
                and "timeout=FULL_CLI_TEST_TIMEOUT" in gate_source
                and "limit {FULL_CLI_TEST_TIMEOUT}s" in gate_source
                and timeout_status == "TIMEOUT"
                and timeout_line.startswith("TIMEOUT full-cli-tests: ")
                and "limit 1s" in timeout_detail
                and timeout_overall == "OVERALL: FAIL (TIMEOUT)"
                and fail_overall == "OVERALL: FAIL"
                and pass_overall == "OVERALL: PASS"
            )
            add(
                "3",
                "Gate full-cli-tests limit is 1800s, line shows limit and suite time, timeout is TIMEOUT and overall says FAIL (TIMEOUT)",
                c3_ok,
                f"constant={gate.FULL_CLI_TEST_TIMEOUT}; real 1s timeout on a 5s test returned status={timeout_status} "
                f"line={timeout_line!r} detail={timeout_detail!r}; overall(TIMEOUT)={timeout_overall!r}; "
                f"overall(FAIL)={fail_overall!r}; overall(PASS)={pass_overall!r}.",
            )
            detail["claim_3"] = {
                "constant": gate.FULL_CLI_TEST_TIMEOUT,
                "timeout_status": timeout_status,
                "timeout_detail": timeout_detail,
                "timeout_line": timeout_line,
                "timeout_overall": timeout_overall,
                "fail_overall": fail_overall,
                "pass_overall": pass_overall,
            }

            # ---------- Claim 4a: _inspect_code reuses its parsed test tree ----------
            extra_parse_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class ExtraTests(unittest.TestCase):\n"
                "    def test_extra(self):\n"
                "        self.assertTrue(True)\n"
            )
            base = make_base(root, "c4-tree", GOOD_MODULE, PLACEHOLDER,
                             {"tests/test_extra.py": extra_parse_test})
            orig_parse = ast.parse
            parse_calls: list[str] = []

            def spy_parse(source, filename="<unknown>", mode="exec", **kwargs):
                parse_calls.append(str(filename))
                return orig_parse(source, filename=filename, mode=mode, **kwargs)

            with mock.patch.object(ast, "parse", side_effect=spy_parse):
                selfdev._inspect_code(base)
            own_parses = parse_calls.count("test_naroth_cli.py")
            extra_parses = parse_calls.count("test_extra.py")
            c4a_ok = bool(own_parses == 1 and extra_parses == 1)
            add(
                "4a",
                "_inspect_code reuses its parsed test tree (own test file parsed once)",
                c4a_ok,
                f"ast.parse filenames={parse_calls}; test_naroth_cli.py parsed {own_parses} time(s), "
                f"test_extra.py parsed {extra_parses} time(s).",
            )
            detail["claim_4a"] = {
                "parse_filenames": parse_calls,
                "own_test_parses": own_parses,
                "extra_test_parses": extra_parses,
            }

            # ---------- Claim 4b: no test was weakened ----------
            old_text = subprocess.run(
                ["git", "-C", str(TARGET), "show", f"{OLD_HEAD}:naroth/tests/test_naroth_cli.py"],
                capture_output=True, text=True, check=True,
            ).stdout
            new_text = (TARGET / "naroth" / "tests" / "test_naroth_cli.py").read_text(encoding="utf-8")
            old_tree = ast.parse(old_text, filename="test_naroth_cli.py")
            new_tree = ast.parse(new_text, filename="test_naroth_cli.py")

            def function_dumps(tree):
                out: dict[str, str] = {}

                def visit(node, classes):
                    if isinstance(node, ast.ClassDef):
                        for child in node.body:
                            visit(child, classes + [node.name])
                        return
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        key = ".".join(classes + [node.name])
                        out[key] = ast.dump(node, include_attributes=False)
                    for child in ast.iter_child_nodes(node):
                        visit(child, classes)

                visit(tree, [])
                return out

            old_funcs = function_dumps(old_tree)
            new_funcs = function_dumps(new_tree)
            missing = sorted(set(old_funcs) - set(new_funcs))
            changed = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            new_expected = None
            old_expected = None
            for node in ast.walk(new_tree):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            for node in ast.walk(old_tree):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    old_expected = node.value.value
            test_diff_names = subprocess.run(
                ["git", "-C", str(TARGET), "diff", "--name-status", OLD_HEAD, head, "--", "naroth/tests"],
                capture_output=True, text=True, check=True,
            ).stdout.strip().splitlines()
            expected_test_changes = {
                "M\tnaroth/tests/test_naroth_cli.py",
                "A\tnaroth/tests/cli_gap_discovery_round88_tests.py",
            }
            c4b_ok = bool(
                not missing and not changed and old_funcs
                and new_expected == 512 and old_expected == 507
                and set(test_diff_names) == expected_test_changes
            )
            add(
                "4b",
                "No test was weakened (all old test methods identical by AST; only R88 tests added)",
                c4b_ok,
                f"old test methods={len(old_funcs)}, new test methods in test_naroth_cli.py={len(new_funcs)}, "
                f"missing={len(missing)}, changed={len(changed)}; EXPECTED_CLI_TEST_COUNT {old_expected} -> {new_expected}; "
                f"tests tree diff={test_diff_names}.",
            )
            detail["claim_4b"] = {
                "old_test_methods": len(old_funcs),
                "new_test_methods": len(new_funcs),
                "missing": missing,
                "changed": changed,
                "old_expected_count": old_expected,
                "new_expected_count": new_expected,
                "tests_tree_diff": test_diff_names,
            }

            # ---------- Claim 5: count and actual gate ----------
            expected_ok = new_expected == 512
            gate_json_path = HERE / "gate_r88.json"
            gate_info = None
            if gate_json_path.is_file():
                gate_info = json.loads(gate_json_path.read_text(encoding="utf-8"))
            gate_line = (gate_info or {}).get("full_cli_line", "")
            gate_overall = (gate_info or {}).get("overall", "")
            gate_exit = (gate_info or {}).get("exit_code")
            gate_ok = bool(
                gate_info is not None
                and gate_info.get("checked_head") == head
                and gate_overall in ("PASS", "OVERALL: PASS")
                and gate_exit == 0
                and re.search(r"\b512 tests in [0-9.]+s; limit 1800s\b", gate_line)
            )
            c5_ok = bool(expected_ok and gate_ok)
            add(
                "5",
                "EXPECTED_CLI_TEST_COUNT is 512; gate says OVERALL: PASS with 512 tests and 1800s limit",
                c5_ok,
                f"EXPECTED_CLI_TEST_COUNT={new_expected}; gate_r88.json present={gate_info is not None}; "
                f"full-cli-tests line={gate_line!r}; overall={gate_overall!r}; exit={gate_exit}.",
            )
            detail["claim_5"] = {
                "expected_cli_test_count": new_expected,
                "gate_r88_present": gate_info is not None,
                "gate_full_cli_line": gate_line,
                "gate_overall": gate_overall,
                "gate_exit_code": gate_exit,
            }
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round88_claims.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"])
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
