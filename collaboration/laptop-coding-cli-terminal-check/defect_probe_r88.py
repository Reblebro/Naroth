#!/usr/bin/env python3
"""Bounded probe for the Round 88 false-close defect in gap_discovery.py.

Round 88 counts any ``x.fn(...)`` call in a test_* method as a call to the
top-level function ``fn``. It does not check the receiver and does not skip
dead code. A passing test that only calls its own method named ``add_numbers``
(``self.add_numbers(...)``) closes the untested-function gap for a broken
module function ``add_numbers`` that the test never calls, and drops that
function from ``_inspect_code()["untested"]``.

Writes defect_probe_r88.json next to this script. Does not change product code.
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
EXPECTED_HEAD = "2ec9b0f77ba60154abe090f358fba8ee108f4320"
TARGET = Path("/tmp/naroth-cli-head-r88-24405f95")

PLACEHOLDER_TEST = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
SELF_METHOD_TEST = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def add_numbers(self, a, b):\n"
    "        return a + b\n"
    "    def test_same_named_method(self):\n"
    "        self.assertEqual(self.add_numbers(2, 3), 5)\n"
)
DEAD_BRANCH_TEST = (
    "import unittest\n"
    "from naroth_cli.samplemod import add_numbers\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_dead_branch(self):\n"
    "        if False:\n"
    "            add_numbers(2, 3)\n"
    "        self.assertTrue(True)\n"
)


def run_case(base: Path, test_path: Path, gap: dict, source: str, direct_cmd) -> dict:
    test_path.write_text(source, encoding="utf-8")
    from naroth_cli import selfdev  # local import after sys.path setup
    probe_after = gap["probe"](base)
    inspect_after = selfdev._inspect_code(base)
    direct = subprocess.run(
        direct_cmd, cwd=str(base), capture_output=True, text=True, timeout=20, check=False
    )
    error = (direct.stderr.strip().splitlines() or [""])[-1]
    return {
        "probe_after": list(probe_after) if probe_after is not None else None,
        "untested_after": inspect_after.get("untested"),
        "inspect_lists_add_numbers": "samplemod.py.add_numbers" in inspect_after.get("untested", []),
        "direct_call_returncode": direct.returncode,
        "direct_call_error": error,
    }


def main() -> int:
    head = subprocess.run(
        ["git", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="naroth-r88-defect-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            repo = root / "r88-defect-repo"
            base = repo / "naroth"
            (base / "naroth_cli").mkdir(parents=True)
            (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (base / "naroth_cli" / "samplemod.py").write_text(
                "def add_numbers(a, b):\n"
                "    raise RuntimeError('add_numbers is still broken and untested')\n",
                encoding="utf-8",
            )
            (base / "tests").mkdir()
            (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
            test_path = base / "tests" / "test_naroth_cli.py"
            test_path.write_text(PLACEHOLDER_TEST, encoding="utf-8")

            inspect_before = selfdev._inspect_code(base)
            gaps = gap_discovery.scan_untested_functions(inspect_before, base.parent)
            gap = next((item for item in gaps if item["function_name"] == "add_numbers"), None)
            probe_before = gap["probe"](base) if gap else None
            direct_cmd = [
                sys.executable, "-B", "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "import samplemod; samplemod.add_numbers(2, 3)",
                str(base / "naroth_cli"),
            ]

            self_case = run_case(base, test_path, gap, SELF_METHOD_TEST, direct_cmd) if gap else {}
            dead_case = run_case(base, test_path, gap, DEAD_BRANCH_TEST, direct_cmd) if gap else {}
            test_path.write_text(SELF_METHOD_TEST, encoding="utf-8")
            self_inspect = selfdev._inspect_code(base)

            self_reproduced = bool(
                gap is not None
                and probe_before is not None and probe_before[0] is True
                and self_case.get("probe_after", [True])[0] is False
                and self_case.get("inspect_lists_add_numbers") is False
                and self_case.get("direct_call_returncode") != 0
                and "RuntimeError" in self_case.get("direct_call_error", "")
            )
            dead_reproduced = bool(
                gap is not None
                and probe_before is not None and probe_before[0] is True
                and dead_case.get("probe_after", [True])[0] is False
                and dead_case.get("inspect_lists_add_numbers") is False
                and dead_case.get("direct_call_returncode") != 0
            )
            evidence = (
                f"before probe={list(probe_before) if probe_before else None}. "
                f"After adding a passing test that only calls its own method "
                f"self.add_numbers(2, 3) (the samplemod function is never called): "
                f"probe={self_case.get('probe_after')}; untested={self_case.get('untested_after')}; "
                f"direct call still fails: {self_case.get('direct_call_error')}. "
                f"Dead branch case (if False: add_numbers(2, 3)): "
                f"probe={dead_case.get('probe_after')}; untested={dead_case.get('untested_after')}."
            )
            payload = {
                "checked_head": head,
                "expected_head": EXPECTED_HEAD,
                "head_matches": head == EXPECTED_HEAD,
                "target": str(TARGET),
                "module_path": str(Path(naroth_cli.__file__).resolve()),
                "defect_class": (
                    "Any x.fn(...) call in a test method, including a method on the test "
                    "class itself or a call in dead code, closes the untested-function gap "
                    "and removes the function from _inspect_code untested, even when the "
                    "module function is never called."
                ),
                "location": (
                    "naroth/naroth_cli/gap_discovery.py:572 "
                    "(_test_call_target returns func.attr for every ast.Attribute call) "
                    "and naroth/naroth_cli/gap_discovery.py:616 "
                    "(_calls_in_tree walks all calls with ast.walk, including dead branches)."
                ),
                "smallest_reproducer": SELF_METHOD_TEST,
                "reproduced": bool(head == EXPECTED_HEAD and self_reproduced and dead_reproduced),
                "self_method_reproduced": self_reproduced,
                "dead_branch_reproduced": dead_reproduced,
                "evidence": evidence,
                "detail": {
                    "gap_id": gap["id"] if gap else None,
                    "probe_before": list(probe_before) if probe_before else None,
                    "inspect_untested_before": inspect_before.get("untested"),
                    "self_method_case": self_case,
                    "dead_branch_case": dead_case,
                    "inspect_after_self_method": self_inspect.get("untested"),
                },
            }
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    (HERE / "defect_probe_r88.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("head", head, "matches", head == EXPECTED_HEAD)
    print("reproduced", payload["reproduced"])
    print(evidence)
    return 0 if payload["reproduced"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
