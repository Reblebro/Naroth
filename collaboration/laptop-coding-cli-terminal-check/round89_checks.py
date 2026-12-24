#!/usr/bin/env python3
"""Bounded Round 89 checks for head 34fbaab2.

Runs the Round 88 defect routes against the Round 89 checkout and checks they no
longer false-close, then checks the Round 89 claims. Uses small temp fixtures;
does not change product code. Writes round89_checks.json next to this script.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "34fbaab26f36cb37f4517ec5faed9136fb18aea4"
OLD_HEAD = "2ec9b0f77ba60154abe090f358fba8ee108f4320"
TARGET = Path("/tmp/naroth-cli-head-r89-24405f95")

BROKEN = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
)
GOOD = (
    "def add_numbers(a, b):\n"
    "    return a + b\n"
)
PLACEHOLDER = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
TOP_SHIM = "from naroth_cli.samplemod import add_numbers\n"


def git(args: list[str]) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr.strip()}")
    return proc.stdout


def make_base(root: Path, name: str, module_source: str, test_source: str,
              extra: dict[str, str] | None = None) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    for rel, text in (extra or {}).items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return base


def direct_call(base: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); "
         "import samplemod; print(samplemod.add_numbers(2, 3))",
         str(base / "naroth_cli")],
        cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
    )
    out = (proc.stdout.strip().splitlines() or [""])[-1]
    err = (proc.stderr.strip().splitlines() or [""])[-1]
    return proc.returncode, out if proc.returncode == 0 else err


def evaluate(root: Path, gd, sd, name: str, test_source: str, module_source: str,
             expect_closed: bool, extra: dict[str, str] | None = None,
             extra_modules: dict[str, str] | None = None,
             test_id_contains: str = "tests.test_naroth_cli.T.test_x",
             failing_call: bool = False) -> dict:
    extra_files = dict(extra or {})
    for rel, text in (extra_modules or {}).items():
        extra_files[rel] = text
    base = make_base(root, name, module_source, PLACEHOLDER, extra_files)
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == "untested:samplemod:add_numbers"), None)
    if gap is None:
        return {"name": name, "ok": False, "error": "no samplemod add_numbers gap before",
                "inspect_untested_before": inspect_before.get("untested")}
    probe_before = list(gap["probe"](base))
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    probe_after = list(gap["probe"](base))
    inspect_after = sd._inspect_code(base)
    listed = "samplemod.py.add_numbers" in (inspect_after.get("untested") or [])
    direct_rc, direct_out = direct_call(base)
    if failing_call:
        ok = bool(
            probe_before[0] is True
            and probe_after[0] is True
            and "did not pass" in probe_after[1]
            and "ERROR: test_x" in probe_after[1]
            and direct_rc != 0 and "RuntimeError" in direct_out
        )
    elif expect_closed:
        ok = bool(
            probe_before[0] is True
            and probe_after[0] is False
            and test_id_contains in probe_after[1]
            and "passes" in probe_after[1]
            and "tests/test_naroth_cli.py:" in probe_after[1]
            and not listed
            and direct_rc == 0 and direct_out == "5"
        )
    else:
        ok = bool(
            probe_before[0] is True
            and probe_after[0] is True
            and "in a test call" in probe_after[1]
            and listed
            and direct_rc != 0 and "RuntimeError" in direct_out
        )
    return {
        "name": name,
        "expect_closed": expect_closed,
        "ok": ok,
        "probe_before": probe_before,
        "probe_after": probe_after,
        "untested_after": inspect_after.get("untested"),
        "listed_after": listed,
        "direct_rc": direct_rc,
        "direct_out": direct_out,
        "base": str(base),
    }


def observe_call(root: Path, gd, sd, name: str, test_source: str, module_source: str) -> dict:
    base = make_base(root, name, module_source, PLACEHOLDER)
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == "untested:samplemod:add_numbers"), None)
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    probe_after = list(gap["probe"](base)) if gap else None
    inspect_after = sd._inspect_code(base)
    return {
        "name": name,
        "probe_after": probe_after,
        "listed_after": "samplemod.py.add_numbers" in (inspect_after.get("untested") or []),
    }


def function_dumps(tree) -> dict[str, str]:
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


def main() -> int:
    head = git(["rev-parse", "HEAD"]).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    checks: list[dict] = []
    observations: list[dict] = []
    detail: dict = {"checked_head": head, "expected_head": EXPECTED_HEAD,
                    "target": str(TARGET),
                    "module_path": str(Path(naroth_cli.__file__).resolve())}

    def add(cid: str, name: str, passed: bool, evidence: str, extra: bool = False) -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed),
                       "evidence": evidence, "extra_shape": extra})
        print(cid, "PASS" if passed else "FAIL", evidence)

    with tempfile.TemporaryDirectory(prefix="naroth-r89-checks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # Route 1: same-named test-class method.
            src_self = (
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def add_numbers(self, a, b):\n"
                "        return a + b\n"
                "    def test_x(self):\n"
                "        self.assertEqual(self.add_numbers(2, 3), 5)\n"
            )
            r1 = evaluate(root, gap_discovery, selfdev, "r89-self-method",
                          src_self, BROKEN, False)
            add("R1", "Test-class method self.add_numbers(2, 3) does not close the module gap",
                r1["ok"], f"probe before={r1.get('probe_before')}; after={r1.get('probe_after')}; "
                f"untested={r1.get('untested_after')}; direct call error={r1.get('direct_out')}.")
            detail["R1"] = r1

            # Route 2: dead branches and code after unconditional return.
            dead_cases = [
                ("R2a", "if False: add_numbers(2, 3)", False,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        if False:\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2b", "while False: add_numbers(2, 3)", False,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        while False:\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2c", "if 0: add_numbers(2, 3)", False,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        if 0:\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2d", "call after unconditional return", False,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        return\n        add_numbers(2, 3)\n"),
                ("R2e", "call after return None (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertTrue(True)\n        return None\n        add_numbers(2, 3)\n"),
                ("R2f", "for x in []: add_numbers(2, 3) (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        for x in []:\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2g", "for x in range(0): add_numbers(2, 3) (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        for x in range(0):\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2h", "call after raise inside try/except (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        try:\n            raise ValueError('stop')\n            add_numbers(2, 3)\n"
                 "        except ValueError:\n            pass\n"),
                ("R2i", "call after while True: break (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        while True:\n            break\n            add_numbers(2, 3)\n"),
                ("R2j", "call under if 1 > 2: (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        if 1 > 2:\n            add_numbers(2, 3)\n        self.assertTrue(True)\n"),
                ("R2k", "call under if __name__ == '__never__': (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        if __name__ == '__never__':\n            add_numbers(2, 3)\n"
                 "        self.assertTrue(True)\n"),
                ("R2l", "call in False and add_numbers(2, 3) short circuit (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        ok = False and add_numbers(2, 3)\n        self.assertFalse(ok)\n"),
                ("R2m", "call in True or add_numbers(2, 3) short circuit (extra shape)", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        ok = True or add_numbers(2, 3)\n        self.assertTrue(ok)\n"),
            ]
            for cid, label, is_extra, source in dead_cases:
                result = evaluate(root, gap_discovery, selfdev, "r89-" + cid.lower(),
                                  source, BROKEN, False)
                add(cid, label, result["ok"],
                    f"probe after={result.get('probe_after')}; untested={result.get('untested_after')}; "
                    f"direct call error={result.get('direct_out')}.", extra=is_extra)
                detail[cid] = result

            # Route 3: nested def or lambda the test never calls.
            nested_cases = [
                ("R3a", "Nested def never called does not close the gap", False,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        def helper():\n            samplemod.add_numbers(2, 3)\n"
                 "        self.assertTrue(callable(helper))\n"),
                ("R3b", "Nested lambda never called does not close the gap", False,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        helper = lambda: samplemod.add_numbers(2, 3)\n"
                 "        self.assertTrue(callable(helper))\n"),
                ("R3c", "Nested async def never called does not close the gap (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        async def helper():\n            samplemod.add_numbers(2, 3)\n"
                 "        self.assertTrue(callable(helper))\n"),
                ("R3d", "Nested def inside if True never called does not close (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        if True:\n            def helper():\n                samplemod.add_numbers(2, 3)\n"
                 "        self.assertTrue(True)\n"),
            ]
            for cid, label, is_extra, source in nested_cases:
                result = evaluate(root, gap_discovery, selfdev, "r89-" + cid.lower(),
                                  source, BROKEN, False)
                add(cid, label, result["ok"],
                    f"probe after={result.get('probe_after')}; untested={result.get('untested_after')}; "
                    f"direct call error={result.get('direct_out')}.", extra=is_extra)
                detail[cid] = result

            nested_called = (
                "import unittest\nfrom naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        def helper():\n            return samplemod.add_numbers(2, 3)\n"
                "        self.assertEqual(helper(), 5)\n"
            )
            obs = observe_call(root, gap_discovery, selfdev, "r89-nested-called",
                               nested_called, GOOD)
            observations.append({"name": "nested_def_called_immediately",
                                 "note": "A nested def that the test does call is not entered "
                                         "by _iter_runtime_nodes; the gap stays open (conservative false-open).",
                                 **obs})

            # Route 4: the real close still works.
            src_real = (
                "import unittest\nfrom naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r4 = evaluate(root, gap_discovery, selfdev, "r89-real-call",
                          src_real, GOOD, True)
            add("R4", "Passing test that calls samplemod.add_numbers(2, 3) closes the gap and removes it from untested",
                r4["ok"], f"probe before={r4.get('probe_before')}; after={r4.get('probe_after')}; "
                f"untested={r4.get('untested_after')}; direct call prints={r4.get('direct_out')}.")
            detail["R4"] = r4

            src_bare = (
                "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        self.assertEqual(add_numbers(2, 3), 5)\n"
            )
            r4b = evaluate(root, gap_discovery, selfdev, "r89-real-bare",
                           src_bare, GOOD, True)
            add("R4b", "Passing test that calls the imported add_numbers(2, 3) closes the gap (extra shape)",
                r4b["ok"], f"probe after={r4b.get('probe_after')}; untested={r4b.get('untested_after')}; "
                f"direct call prints={r4b.get('direct_out')}.", extra=True)
            detail["R4b"] = r4b

            src_fail = (
                "import unittest\nfrom naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r4c = evaluate(root, gap_discovery, selfdev, "r89-real-fail",
                           src_fail, BROKEN, False, failing_call=True)
            add("R4c", "Calling test on a broken function stays open with the test error (extra shape)",
                r4c["ok"], f"probe after={r4c.get('probe_after')}; untested={r4c.get('untested_after')}; "
                f"direct call error={r4c.get('direct_out')}.", extra=True)
            detail["R4c"] = r4c

            # Route 5: receiver resolution.
            receiver_cases = [
                ("R5a", "Import alias import naroth_cli.samplemod as sm closes the gap", True,
                 "import unittest\nimport naroth_cli.samplemod as sm\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(sm.add_numbers(2, 3), 5)\n", {}, GOOD),
                ("R5b", "Import alias import samplemod as sm closes the gap (top-level re-export)", True,
                 "import unittest\nimport samplemod as sm\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(sm.add_numbers(2, 3), 5)\n",
                 {"samplemod.py": TOP_SHIM}, GOOD),
                ("R5c", "from naroth_cli.samplemod import add_numbers closes the gap", True,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(add_numbers(2, 3), 5)\n", {}, GOOD),
                ("R5d", "from samplemod import add_numbers closes the gap (top-level re-export)", True,
                 "import unittest\nfrom samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(add_numbers(2, 3), 5)\n",
                 {"samplemod.py": TOP_SHIM}, GOOD),
                ("R5e", "self.<module> alias in setUp closes the gap", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def setUp(self):\n        self.mod = samplemod\n"
                 "    def test_x(self):\n        self.assertEqual(self.mod.add_numbers(2, 3), 5)\n", {}, GOOD),
                ("R5f", "self.<module> alias as class attribute closes the gap (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    mod = samplemod\n"
                 "    def test_x(self):\n        self.assertEqual(self.mod.add_numbers(2, 3), 5)\n", {}, GOOD),
                ("R5g", "Shadowed imported function name does not close the gap", False,
                 "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        add_numbers = lambda a, b: a + b\n"
                 "        self.assertEqual(add_numbers(2, 3), 5)\n", {}, BROKEN),
                ("R5h", "Shadowed imported module name does not close the gap", False,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        samplemod = type('Fake', (), {'add_numbers': staticmethod(lambda a, b: a + b)})\n"
                 "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n", {}, BROKEN),
                ("R5i", "Local object with the same method name does not close the gap", False,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class Fake:\n    def add_numbers(self, a, b):\n        return a + b\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        obj = Fake()\n        self.assertEqual(obj.add_numbers(2, 3), 5)\n", {}, BROKEN),
                ("R5j", "self.<object> local object with the same method name does not close (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class Fake:\n    def add_numbers(self, a, b):\n        return a + b\n\n"
                 "class T(unittest.TestCase):\n    def setUp(self):\n        self.obj = Fake()\n"
                 "    def test_x(self):\n        self.assertEqual(self.obj.add_numbers(2, 3), 5)\n", {}, BROKEN),
                ("R5k", "Same-named function in another module does not close samplemod gap", False,
                 "import unittest\nfrom naroth_cli import othermod\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(othermod.add_numbers(2, 3), 5)\n", {},
                 BROKEN),
                ("R5l", "Module-level shadow of imported module does not close (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class Fake:\n    @staticmethod\n    def add_numbers(a, b):\n        return a + b\n\n"
                 "samplemod = Fake()\n\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                 "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n", {}, BROKEN),
                ("R5m", "self.<module> assigned from a locally shadowed name does not close (extra shape)", True,
                 "import unittest\nfrom naroth_cli import samplemod\n\n"
                 "class Fake:\n    @staticmethod\n    def add_numbers(a, b):\n        return a + b\n\n"
                 "class T(unittest.TestCase):\n    def test_x(self):\n"
                 "        samplemod = Fake()\n        self.mod = samplemod\n"
                 "        self.assertEqual(self.mod.add_numbers(2, 3), 5)\n", {}, BROKEN),
            ]
            other_module_good = "def add_numbers(a, b):\n    return a + b\n"
            for cid, label, is_extra, source, extra_files, module in receiver_cases:
                extra_modules = {"naroth_cli/othermod.py": other_module_good} if cid == "R5k" else None
                expect_closed = label.endswith("closes the gap") or "closes the gap (" in label
                result = evaluate(
                    root, gap_discovery, selfdev, "r89-" + cid.lower(), source, module,
                    expect_closed=expect_closed,
                    extra=extra_files, extra_modules=extra_modules,
                )
                add(cid, label, result["ok"],
                    f"probe before={result.get('probe_before')}; after={result.get('probe_after')}; "
                    f"untested={result.get('untested_after')}; direct call={'ok' if result.get('direct_rc') == 0 else result.get('direct_out')}.",
                    extra=is_extra)
                detail[cid] = result

            # R5k also checks the other module's own gap closes.
            base_other = Path(detail["R5k"].get("base", "")) if detail.get("R5k") else Path("/nonexistent")
            if base_other.is_dir():
                inspect_other = selfdev._inspect_code(base_other)
                obs_other = {
                    "untested_after": inspect_other.get("untested"),
                    "othermod_listed": "othermod.py.add_numbers" in (inspect_other.get("untested") or []),
                }
                detail["R5k"]["other_module_untested_after"] = obs_other

            # Receiver extra observations.
            src_alias_obj = (
                "import unittest\nfrom naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        thing = samplemod\n        self.assertEqual(thing.add_numbers(2, 3), 5)\n"
            )
            obs_alias = observe_call(root, gap_discovery, selfdev, "r89-alias-object",
                                     src_alias_obj, GOOD)
            observations.append({"name": "local_alias_of_module",
                                 "note": "A local variable alias of an imported module is not resolved; "
                                         "the gap stays open (conservative false-open).",
                                 **obs_alias})

            # ---------- Claims ----------
            # C1: test_call_sites and called_functions return module and function pairs.
            real_sites = gap_discovery.test_call_sites(TARGET / "naroth")
            real_pairs = gap_discovery.called_functions(TARGET / "naroth")
            sites_ok = bool(
                real_sites
                and all(isinstance(s, dict) and isinstance(s.get("module"), str) and s.get("module")
                        and isinstance(s.get("name"), str) and s.get("name") for s in real_sites)
            )
            pairs_ok = bool(
                real_pairs
                and all(isinstance(p, tuple) and len(p) == 2
                        and all(isinstance(x, str) and x for x in p) for p in real_pairs)
            )
            c1_base = make_base(
                root, "r89-c1-pairs", BROKEN, PLACEHOLDER,
                {"naroth_cli/othermod.py": "def add_numbers(a, b):\n    return a + b\n"},
            )
            (c1_base / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\nfrom naroth_cli import othermod\n\n"
                "class T(unittest.TestCase):\n    def test_x(self):\n"
                "        self.assertEqual(othermod.add_numbers(2, 3), 5)\n",
                encoding="utf-8",
            )
            c1_sites = gap_discovery.test_call_sites(c1_base)
            c1_pairs = gap_discovery.called_functions(c1_base)
            c1_fixture_ok = bool(
                any(s["module"] == "othermod" and s["name"] == "add_numbers" for s in c1_sites)
                and not any(s["module"] == "samplemod" and s["name"] == "add_numbers" for s in c1_sites)
                and ("othermod", "add_numbers") in c1_pairs
                and ("samplemod", "add_numbers") not in c1_pairs
            )
            c1_ok = bool(sites_ok and pairs_ok and c1_fixture_ok)
            add("C1", "test_call_sites and called_functions return module and function pairs",
                c1_ok,
                f"target sites={len(real_sites)} all have module+name={sites_ok}; "
                f"called_functions={len(real_pairs)} all (module, function) pairs={pairs_ok}; "
                f"site sample={real_sites[0] if real_sites else None}; "
                f"fixture has othermod pair only={c1_fixture_ok} sites={c1_sites} pairs={sorted(c1_pairs)}.")
            detail["C1"] = {
                "target_site_count": len(real_sites),
                "target_site_sample": real_sites[0] if real_sites else None,
                "target_pair_count": len(real_pairs),
                "target_pair_sample": sorted(real_pairs)[:5],
                "fixture_sites": c1_sites,
                "fixture_pairs": sorted(c1_pairs),
                "ok": c1_ok,
            }

            # C2: EXPECTED_CLI_TEST_COUNT is 516; loader count; old tests unchanged.
            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            new_text = test_path.read_text(encoding="utf-8")
            new_tree = ast.parse(new_text, filename="test_naroth_cli.py")
            new_expected = None
            for node in ast.walk(new_tree):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            loader_proc = subprocess.run(
                [sys.executable, "-B", "-c",
                 "import sys, unittest; sys.path.insert(0, sys.argv[1]); "
                 "print(unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli').countTestCases())",
                 str(TARGET / "naroth")],
                cwd=str(TARGET / "naroth"), capture_output=True, text=True, timeout=120,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
                check=False,
            )
            loader_count = int(loader_proc.stdout.strip()) if loader_proc.returncode == 0 and loader_proc.stdout.strip().isdigit() else None
            old_text = git(["show", f"{OLD_HEAD}:naroth/tests/test_naroth_cli.py"])
            old_tree = ast.parse(old_text, filename="test_naroth_cli.py")
            old_funcs = function_dumps(old_tree)
            new_funcs = function_dumps(new_tree)
            missing = sorted(set(old_funcs) - set(new_funcs))
            changed = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            old_expected = None
            for node in ast.walk(old_tree):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    old_expected = node.value.value
            test_diff = git(["diff", "--name-status", OLD_HEAD, head, "--", "naroth/tests"]).strip().splitlines()
            c2_ok = bool(
                new_expected == 516 and old_expected == 512
                and loader_count == 516
                and not missing and not changed and old_funcs
                and set(test_diff) == {
                    "M\tnaroth/tests/test_naroth_cli.py",
                    "A\tnaroth/tests/cli_gap_discovery_round89_tests.py",
                }
            )
            add("C2", "EXPECTED_CLI_TEST_COUNT is 516; loader count is 516; old test methods are unchanged",
                c2_ok,
                f"constant {old_expected} -> {new_expected}; loader count={loader_count}; "
                f"old methods={len(old_funcs)}, new methods={len(new_funcs)}, missing={len(missing)}, "
                f"changed={len(changed)}; tests tree diff={test_diff}.")
            detail["C2"] = {
                "old_expected": old_expected, "new_expected": new_expected,
                "loader_count": loader_count, "old_method_count": len(old_funcs),
                "new_method_count": len(new_funcs), "missing": missing,
                "changed": changed, "tests_tree_diff": test_diff,
                "loader_stderr": loader_proc.stderr.strip()[-300:],
            }

            # C3: gate result (gate_r89.json built by gate_r89_summary.py).
            gate_path = HERE / "gate_r89.json"
            gate_info = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.is_file() else None
            gate_line = (gate_info or {}).get("full_cli_line", "")
            gate_overall = (gate_info or {}).get("overall", "")
            gate_exit = (gate_info or {}).get("exit_code")
            suite_seconds = (gate_info or {}).get("suite_seconds")
            c3_ok = bool(
                gate_info is not None
                and gate_info.get("checked_head") == head
                and gate_overall in ("PASS", "OVERALL: PASS")
                and gate_exit == 0
                and (gate_info.get("suite_status") == "PASS")
                and (gate_info.get("suite_count") == 516)
                and re.search(r"\b516 tests in [0-9.]+s; limit 1800s\b", gate_line)
            )
            add("C3", "Gate says OVERALL: PASS with 516 tests (Round 89 claim about 618 s)",
                c3_ok,
                f"gate_r89.json present={gate_info is not None}; full-cli line={gate_line!r}; "
                f"overall={gate_overall!r}; exit={gate_exit}; suite_seconds={suite_seconds} "
                f"(claimed about 618 s).")
            detail["C3"] = {
                "gate_present": gate_info is not None,
                "gate_line": gate_line,
                "gate_overall": gate_overall,
                "gate_exit": gate_exit,
                "suite_seconds": suite_seconds,
                "claimed_seconds": 618,
                "detail": (gate_info or {}).get("detail"),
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
        "observations": observations,
        "detail": detail,
    }
    (HERE / "round89_checks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"])
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
