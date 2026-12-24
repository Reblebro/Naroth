#!/usr/bin/env python3
"""Bounded probe for the remaining Round 89 false-close defects.

The Round 88 route "a call after an unconditional return" must no longer close
the gap. Round 89's _iter_runtime_nodes() skips literal-dead If/While branches
but does not stop at ast.Return, ast.Raise, ast.Break, or non-literal constant
conditions. A passing test with dead code after "return" still closes the gap
for a broken module function it never calls.

Writes defect_probe_r89.json next to this script. Does not change product code.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "34fbaab26f36cb37f4517ec5faed9136fb18aea4"
TARGET = Path("/tmp/naroth-cli-head-r89-24405f95")

BROKEN = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
)
PLACEHOLDER = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
AFTER_RETURN = (
    "import unittest\n"
    "from naroth_cli.samplemod import add_numbers\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_after_return(self):\n"
    "        return\n"
    "        add_numbers(2, 3)\n"
)

CASES = {
    "after_return": AFTER_RETURN,
    "after_return_none": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_after_return_none(self):\n"
        "        self.assertTrue(True)\n"
        "        return None\n"
        "        add_numbers(2, 3)\n"
    ),
    "for_range_zero": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_for_range_zero(self):\n"
        "        for _ in range(0):\n"
        "            add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "try_raise_dead_call": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_try_raise_dead_call(self):\n"
        "        try:\n"
        "            raise ValueError('stop')\n"
        "            add_numbers(2, 3)\n"
        "        except ValueError:\n"
        "            pass\n"
    ),
    "while_true_break_dead_call": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_while_true_break_dead_call(self):\n"
        "        while True:\n"
        "            break\n"
        "            add_numbers(2, 3)\n"
    ),
    "if_one_gt_two": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_if_one_gt_two(self):\n"
        "        if 1 > 2:\n"
        "            add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "if_name_never": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_if_name_never(self):\n"
        "        if __name__ == '__never__':\n"
        "            add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "short_and": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_short_and(self):\n"
        "        ok = False and add_numbers(2, 3)\n"
        "        self.assertFalse(ok)\n"
    ),
    "short_or": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_short_or(self):\n"
        "        ok = True or add_numbers(2, 3)\n"
        "        self.assertTrue(ok)\n"
    ),
    "module_level_shadow": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "samplemod = Fake()\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_module_level_shadow(self):\n"
        "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
    ),
    "self_attr_from_local_shadow": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_self_attr_from_local_shadow(self):\n"
        "        samplemod = Fake()\n"
        "        self.mod = samplemod\n"
        "        self.assertEqual(self.mod.add_numbers(2, 3), 5)\n"
    ),
}


def git_head() -> str:
    return subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()


def run_case(root: Path, gd, sd, name: str, source: str, extra: dict[str, str] | None = None) -> dict:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(BROKEN, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    test_path = base / "tests" / "test_naroth_cli.py"
    test_path.write_text(PLACEHOLDER, encoding="utf-8")
    for rel, text in (extra or {}).items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == "untested:samplemod:add_numbers"), None)
    probe_before = list(gap["probe"](base)) if gap else None
    test_path.write_text(source, encoding="utf-8")
    probe_after = list(gap["probe"](base)) if gap else None
    inspect_after = sd._inspect_code(base)
    direct = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); "
         "import samplemod; samplemod.add_numbers(2, 3)",
         str(base / "naroth_cli")],
        cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
    )
    direct_error = (direct.stderr.strip().splitlines() or [""])[-1]
    direct_rc = direct.returncode
    false_close = bool(
        gap is not None
        and probe_before is not None and probe_before[0] is True
        and probe_after is not None and probe_after[0] is False
        and "samplemod.py.add_numbers" not in (inspect_after.get("untested") or [])
        and direct_rc != 0 and "RuntimeError" in direct_error
    )
    return {
        "name": name,
        "probe_before": probe_before,
        "probe_after": probe_after,
        "untested_after": inspect_after.get("untested"),
        "direct_call_returncode": direct_rc,
        "direct_call_error": direct_error,
        "false_close": false_close,
    }


def main() -> int:
    head = git_head()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    results: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r89-defect-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            for name, source in CASES.items():
                results[name] = run_case(root, gap_discovery, selfdev, name, source)
                print(
                    name,
                    "false_close=" + str(results[name]["false_close"]),
                    results[name]["probe_after"],
                )
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    main_case = results["after_return"]
    extras = {k: v for k, v in results.items() if k != "after_return"}
    reproduced = bool(
        head == EXPECTED_HEAD
        and main_case["false_close"]
        and any(v["false_close"] for v in extras.values())
    )
    evidence = (
        f"Before probe={main_case['probe_before']}. A passing test that does "
        f"'return' and then 'add_numbers(2, 3)' in dead code closes the gap: "
        f"probe={main_case['probe_after']}; untested={main_case['untested_after']}; "
        f"the module function still fails when called directly: "
        f"{main_case['direct_call_error']}. "
        f"Extra false closes: "
        + ", ".join(sorted(k for k, v in extras.items() if v["false_close"]))
        + "."
    )
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
        "defect_class": (
            "Dead code after an unconditional return (and other unreachable "
            "statements: break, raise, range(0), non-literal false conditions, "
            "module-level shadow, self attribute from locally shadowed name) "
            "still counts as a real module call and closes the untested-function gap."
        ),
        "location": (
            "naroth/naroth_cli/gap_discovery.py:632 (_iter_runtime_nodes) has no "
            "ast.Return / ast.Raise / ast.Break / ast.Continue case; its fallback at "
            "lines 727-729 yields unreachable children, which scan_test collects at "
            "line 905 and counts at line 913. Extra receiver holes: line 886 scans "
            "only module-level imports (top-level reassignment is ignored); line 805 "
            "resolves self.<module> RHS roots against imports without local shadowing."
        ),
        "smallest_reproducer": AFTER_RETURN,
        "reproduced": reproduced,
        "main_false_close": main_case["false_close"],
        "evidence": evidence,
        "cases": results,
    }
    (HERE / "defect_probe_r89.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("head", head, "matches", head == EXPECTED_HEAD)
    print("reproduced", reproduced)
    print(evidence)
    return 0 if reproduced else 1


if __name__ == "__main__":
    raise SystemExit(main())
