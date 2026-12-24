#!/usr/bin/env python3
"""Bounded probe for one new defect class in Round 87 gap discovery.

Defect class: untested-function gap closure is based on a textual mention of
the function name in a passing test method, not on a test that calls the
function. A comment or string in an unrelated passing test closes the gap.

Runs against the exact target checkout without changing product code.
Writes defect_probe_r87.json next to this script.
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
EXPECTED_HEAD = "e7cf3d422a6c0cd50c225d7da0e3cdf25043a81e"


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/naroth-cli-head-r87-24405f95")
    target = target.resolve()
    head = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    sys.path.insert(0, str(target / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="naroth-r87-defect-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            repo = root / "r87-defect-repo"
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
            test_path.write_text(
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_small(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            inspect_before = selfdev._inspect_code(base)
            gaps = gap_discovery.scan_untested_functions(inspect_before, base.parent)
            gap = next((item for item in gaps if item["function_name"] == "add_numbers"), None)
            probe_before = gap["probe"](base) if gap else None

            mention_test_source = (
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_mentions_name_only(self):\n"
                "        # add_numbers is named here but never called.\n"
                "        self.assertEqual('add_numbers', 'add_numbers')\n"
                "        self.assertTrue(True)\n"
            )
            test_path.write_text(mention_test_source, encoding="utf-8")
            probe_after = gap["probe"](base) if gap else None
            inspect_after = selfdev._inspect_code(base)

            direct = subprocess.run(
                [sys.executable, "-B", "-c",
                 "import sys; sys.path.insert(0, sys.argv[1]); "
                 "import samplemod; samplemod.add_numbers(2, 3)",
                 str(base / "naroth_cli")],
                cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
            )
            direct_error = (direct.stderr.strip().splitlines() or [""])[-1]

            reproduced = bool(
                gap is not None
                and probe_before is not None and probe_before[0] is True
                and probe_after is not None and probe_after[0] is False
                and "passes" in str(probe_after[1])
                and direct.returncode != 0
                and "RuntimeError" in direct_error
            )
            evidence = (
                f"before test addition probe={list(probe_before) if probe_before else None}; "
                f"after adding a passing test that only mentions add_numbers in a comment/string "
                f"probe={list(probe_after) if probe_after else None}; "
                f"direct call still fails: {direct_error}"
            )
            payload = {
                "checked_head": head,
                "expected_head": EXPECTED_HEAD,
                "head_matches": head == EXPECTED_HEAD,
                "target": str(target),
                "module_path": str(Path(naroth_cli.__file__).resolve()),
                "defect_class": (
                    "Untested-function gap probe closes on textual mention in a passing test, "
                    "not on a test that calls the function."
                ),
                "summary": (
                    "Round 87 `_probe_untested_function` finds any test method whose source "
                    "segment contains the function name, runs that test, and returns gap closed "
                    "when the test passes. A comment or string in an unrelated passing test is "
                    "enough. The function itself can still raise when called. The same word match "
                    "also makes `_inspect_code` stop listing the function as untested."
                ),
                "reproduced": reproduced and head == EXPECTED_HEAD,
                "evidence": evidence,
                "detail": {
                    "gap_id": gap["id"] if gap else None,
                    "gap_goal": gap["goal"] if gap else None,
                    "probe_before": list(probe_before) if probe_before else None,
                    "probe_after": list(probe_after) if probe_after else None,
                    "inspect_untested_before": inspect_before.get("untested"),
                    "inspect_untested_after": inspect_after.get("untested"),
                    "test_added": mention_test_source,
                    "direct_call_returncode": direct.returncode,
                    "direct_call_error": direct_error,
                },
            }
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    (HERE / "defect_probe_r87.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("head", head, "matches", head == EXPECTED_HEAD)
    print("reproduced", payload["reproduced"])
    print(evidence)
    return 0 if payload["reproduced"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
