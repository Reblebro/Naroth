#!/usr/bin/env python3
"""Retest the exact Round 87 false-close defect at the Round 87 and Round 88 heads.

Same fixture as defect_probe_r87.py: one broken module function add_numbers,
then a passing test that only mentions add_numbers in a comment and a string.
Round 87 closed the gap and dropped the function from untested. Round 88 must
keep the gap open and keep the function in untested.

Runs each head in a separate worker process (no shared module cache). Writes
defect_retest_r88.json next to this script. Does not change product code.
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
OLD_HEAD = "e7cf3d422a6c0cd50c225d7da0e3cdf25043a81e"
OLD_TARGET = Path("/tmp/naroth-cli-head-r87-24405f95")
NEW_HEAD = "2ec9b0f77ba60154abe090f358fba8ee108f4320"
NEW_TARGET = Path("/tmp/naroth-cli-head-r88-24405f95")

PLACEHOLDER_TEST = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
MENTION_TEST = (
    "import unittest\n"
    "from naroth_cli.samplemod import add_numbers\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_mentions_name_only(self):\n"
    "        \"\"\"add_numbers is named in a docstring, not called.\"\"\"\n"
    "        # add_numbers(2, 3) would fail here.\n"
    "        note = 'add_numbers is only a string'\n"
    "        self.assertEqual(note, 'add_numbers is only a string')\n"
    "        self.assertTrue(callable(add_numbers))\n"
)


def worker(target: Path) -> dict:
    head = subprocess.run(
        ["git", "-c", f"safe.directory={target}", "-C", str(target), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    sys.path.insert(0, str(target / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="naroth-r88-retest-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            repo = root / "retest-repo"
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

            test_path.write_text(MENTION_TEST, encoding="utf-8")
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
            result = {
                "head": head,
                "target": str(target),
                "module_path": str(Path(naroth_cli.__file__).resolve()),
                "gap_present_before": gap is not None,
                "gap_id": gap["id"] if gap else None,
                "probe_before": list(probe_before) if probe_before else None,
                "probe_after": list(probe_after) if probe_after else None,
                "inspect_untested_before": inspect_before.get("untested"),
                "inspect_untested_after": inspect_after.get("untested"),
                "direct_call_returncode": direct.returncode,
                "direct_call_error": direct_error,
            }
            if head == OLD_HEAD:
                result["false_close_after_mention"] = bool(
                    probe_before is not None and probe_before[0] is True
                    and probe_after is not None and probe_after[0] is False
                    and "samplemod.py.add_numbers" not in inspect_after.get("untested", [])
                    and direct.returncode != 0
                )
            else:
                result["false_close_after_mention"] = bool(
                    probe_before is not None and probe_before[0] is True
                    and probe_after is not None and probe_after[0] is False
                    and "samplemod.py.add_numbers" not in inspect_after.get("untested", [])
                    and direct.returncode != 0
                )
            return result
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home


def run_head(target: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(target)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"worker failed for {target}: {proc.stdout}\n{proc.stderr}")
    return json.loads(proc.stdout)


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        print(json.dumps(worker(Path(sys.argv[2]).resolve()), ensure_ascii=False))
        return 0

    before = run_head(OLD_TARGET)
    after = run_head(NEW_TARGET)
    before_ok = before["head"] == OLD_HEAD and before["false_close_after_mention"]
    after_ok = after["head"] == NEW_HEAD and not after["false_close_after_mention"]
    fixed = bool(before_ok and after_ok)
    evidence = (
        f"Before at {before['head'][:8]}: probe before={before['probe_before']}; "
        f"after comment/string/docstring mention test probe={before['probe_after']}; "
        f"untested after={before['inspect_untested_after']}; direct call fails={before['direct_call_returncode'] != 0}. "
        f"Now at {after['head'][:8]}: probe before={after['probe_before']}; "
        f"after same mention test probe={after['probe_after']}; "
        f"untested after={after['inspect_untested_after']}; direct call fails={after['direct_call_returncode'] != 0}."
    )
    payload = {
        "checked_head": after["head"],
        "expected_head": NEW_HEAD,
        "old_head": OLD_HEAD,
        "fixture_test_after": MENTION_TEST,
        "before": before,
        "after": after,
        "fixed": fixed,
        "evidence": evidence,
    }
    (HERE / "defect_retest_r88.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("before_ok", before_ok, "after_fixed", after_ok, "fixed", fixed)
    print(evidence)
    return 0 if fixed else 1


if __name__ == "__main__":
    raise SystemExit(main())
