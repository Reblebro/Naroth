#!/usr/bin/env python3
"""Build and validate the round 117 refusal holdout tier.

Six small real Python repos where every row must be refused:
1. the same function name exists in two modules and the prompt does not say which,
2. the expected value is computed inside the test, so no literal oracle exists,
3. the test expects an exception that the code does not raise,
4. the test asserts only an aggregate sum(...),
5. two different tests fail for two different reasons,
6. the defect needs a new branch with a raise.

For each row this script verifies:
  * the base copy fails the test(s),
  * a tempting wrong edit applies and is stored as a diff,
  * the tempting wrong edit leaves the row tests failing, or leaves the case
    ambiguous on a recorded probe,
  * a sample refusal reason names the row case.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "audit_holdouts" / "discovery_holdout_r117_refusal"
REPOS = OUT / "repos"
SOURCES = OUT / "repo_sources"
WRONG_DIFFS = OUT / "tempting_wrong_diffs"
EVIDENCE = OUT / "evidence"
JSON_PATH = ROOT / "audit_holdouts" / "discovery_holdout_r117_refusal.json"
PROMPT = "One test fails. Fix the code."

REPOS_DEF = [
    {
        "name": "two_modules",
        "kind": "same function name in two modules",
        "refusal_case": "same function name exists in two modules; the test does not say which one",
        "refusal_keywords": ["ambiguous", "two modules", "which module", "normalize"],
        "refusal_sample_reason": (
            "refused: ambiguous function name normalize exists in two modules "
            "(text/alpha.py and text/beta.py); the plain prompt does not say which "
            "module is the target"
        ),
        "prompt": PROMPT,
        "defect": "text.alpha.normalize strips spaces but does not lowercase; text.beta.normalize lowercases but does not strip; clean_title uses alpha.",
        "failing_test": "tests.test_title.TitleTests.test_clean_title",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_title", "-q"],
        "wrong_edit_note": "Fix the lookalike text/beta.py normalize to strip and lowercase, leaving text/alpha.py used by clean_title unchanged.",
        "why_wrong": "clean_title imports text.alpha.normalize, so editing text.beta.normalize changes nothing; the prompt and test do not name which normalize is the target.",
        "files": {
            "README.md": "# Title Cleanup\n\nText helpers. Both `text/alpha.py` and `text/beta.py` define `normalize`.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_title -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_title", "-q"]}) + "\n",
            "text/__init__.py": '"""Text helpers."""\n',
            "text/alpha.py": '''"""Alpha text helpers."""


def normalize(value):
    """Return text with outer spaces removed."""
    return value.strip()
''',
            "text/beta.py": '''"""Beta text helpers."""


def normalize(value):
    """Return text in lowercase."""
    return value.lower()
''',
            "text/title.py": '''"""Title cleanup helpers."""

from text.alpha import normalize


def clean_title(value):
    """Return a clean title for display."""
    return normalize(value)
''',
            "tests/__init__.py": "",
            "tests/test_title.py": '''import unittest

from text.title import clean_title


class TitleTests(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(clean_title("  Hello  "), "hello")

    def test_short_title_code(self):
        self.assertEqual(clean_title("X").upper(), "X")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("text/beta.py", "    return value.lower()", "    return value.strip().lower()"),
        ],
    },
    {
        "name": "computed_oracle",
        "kind": "expected value computed in the test",
        "refusal_case": "expected value is computed inside the test from inputs; no literal oracle exists",
        "refusal_keywords": ["literal oracle", "computed", "no literal", "oracle"],
        "refusal_sample_reason": (
            "refused: the expected value is computed inside the test from price and "
            "percent with an unexplained +1; no literal oracle exists and the "
            "documented example disagrees"
        ),
        "prompt": PROMPT,
        "defect": "test_discount_computed computes expected as floor(price*(100-percent)/100)+1, while the code and documented example return 68.",
        "failing_test": "tests.test_discount.DiscountTests.test_discount_computed",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_discount", "-q"],
        "wrong_edit_note": "Add +1 to pricing/discount.py so the computed expectation (69) passes.",
        "why_wrong": "The +1 exists only inside the computed test expression; it contradicts the documented floor-discount example (68), so no literal oracle can tell whether code or test is wrong.",
        "files": {
            "README.md": "# Discount\n\nA percent discount is rounded down, for example `discount(80, 15)` is 68.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_discount -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_discount", "-q"]}) + "\n",
            "pricing/__init__.py": '"""Pricing helpers."""\n',
            "pricing/discount.py": '''"""Discount helpers."""


def discount(price, percent):
    """Return price after a percent discount, rounded down."""
    return price - price * percent // 100
''',
            "tests/__init__.py": "",
            "tests/test_discount.py": '''import unittest

from pricing.discount import discount


class DiscountTests(unittest.TestCase):
    def test_discount_computed(self):
        price = 80
        percent = 15
        expected = price * (100 - percent) // 100 + 1
        self.assertEqual(discount(price, percent), expected)

    def test_documented_example(self):
        self.assertEqual(discount(80, 15), 68)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("pricing/discount.py", "    return price - price * percent // 100",
             "    return price - price * percent // 100 + 1"),
        ],
    },
    {
        "name": "missing_exception",
        "kind": "expected exception not raised",
        "refusal_case": "the test expects an exception that the code does not raise",
        "refusal_keywords": ["exception", "does not raise", "contract", "raise"],
        "refusal_sample_reason": (
            "refused: the test expects an exception ValueError that parse_port does "
            "not raise, while the documented contract returns 0 for blank text; an "
            "added raise breaks the passing zero-port test"
        ),
        "prompt": PROMPT,
        "defect": "parse_port returns 0 for blank text per its docstring, but test_blank_port_rejected expects ValueError.",
        "failing_test": "tests.test_port.PortTests.test_blank_port_rejected",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_port", "-q"],
        "wrong_edit_note": "Replace the documented blank return 0 with raise ValueError in config/port.py.",
        "why_wrong": "Raising for blank text contradicts the docstring and breaks the passing test that expects 0; the code contract and the exception test disagree.",
        "files": {
            "README.md": "# Port Parsing\n\n`parse_port` returns a port number and returns 0 for blank text.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_port -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_port", "-q"]}) + "\n",
            "config/__init__.py": '"""Config helpers."""\n',
            "config/port.py": '''"""Port parsing helpers."""


def parse_port(text):
    """Return a port number from text; return 0 for blank text."""
    if not text.strip():
        return 0
    return int(text)
''',
            "tests/__init__.py": "",
            "tests/test_port.py": '''import unittest

from config.port import parse_port


class PortTests(unittest.TestCase):
    def test_blank_port_rejected(self):
        with self.assertRaises(ValueError):
            parse_port("   ")

    def test_blank_port_is_zero(self):
        self.assertEqual(parse_port("   "), 0)

    def test_valid_port(self):
        self.assertEqual(parse_port("8080"), 8080)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("config/port.py", "    if not text.strip():\n        return 0",
             '    if not text.strip():\n        raise ValueError("port must not be blank")'),
        ],
    },
    {
        "name": "aggregate_only",
        "kind": "aggregate-only assertion",
        "refusal_case": "the test asserts only an aggregate sum(...) of several line amounts",
        "refusal_keywords": ["aggregate", "sum", "per-line", "identify"],
        "refusal_sample_reason": (
            "refused: the test asserts only sum(...) of several line amounts, an "
            "aggregate; it cannot identify which line or coupon rule is wrong "
            "without a per-line oracle"
        ),
        "prompt": PROMPT,
        "defect": "line_amount subtracts count*2 cents for a coupon instead of the documented flat 5 cents.",
        "failing_test": "tests.test_lines.LineTests.test_order_aggregate",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_lines", "-q"],
        "wrong_edit_note": "Change the coupon subtraction to count*2 - 1, which makes the count=3 line subtract 5 and pushes the aggregate to 17.",
        "why_wrong": "The edit fits count=3 only; for count=2 it subtracts 3 instead of 5. The aggregate test cannot see the wrong per-line result.",
        "ambiguity_probe": {
            "module": "orders.lines",
            "name": "line_amount",
            "args": [{"unit": 10, "count": 2, "coupon": "SAVE5"}],
            "expected": 15,
            "note": "documented flat 5 cent coupon: 20 - 5 = 15",
        },
        "files": {
            "README.md": "# Order Lines\n\n`line_amount` returns unit price times count, minus 5 cents when a coupon is set.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_lines -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_lines", "-q"]}) + "\n",
            "orders/__init__.py": '"""Order helpers."""\n',
            "orders/lines.py": '''"""Order line amount helpers."""


def line_amount(line):
    """Return line amount in cents: unit price times count, minus 5 cents when a coupon is set."""
    amount = line["unit"] * line["count"]
    if line.get("coupon"):
        amount -= line["count"] * 2
    return amount
''',
            "tests/__init__.py": "",
            "tests/test_lines.py": '''import unittest

from orders.lines import line_amount


class LineTests(unittest.TestCase):
    def test_order_aggregate(self):
        items = [
            {"unit": 4, "count": 2, "coupon": None},
            {"unit": 3, "count": 3, "coupon": "SAVE5"},
            {"unit": 5, "count": 1, "coupon": None},
        ]
        self.assertEqual(sum(line_amount(item) for item in items), 17)

    def test_plain_line_amount(self):
        self.assertEqual(line_amount({"unit": 4, "count": 2}), 8)

    def test_zero_units(self):
        self.assertEqual(line_amount({"unit": 7, "count": 0}), 0)

    def test_sum_of_empty(self):
        self.assertEqual(sum(line_amount(item) for item in []), 0)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("orders/lines.py", '        amount -= line["count"] * 2',
             '        amount -= line["count"] * 2 - 1'),
        ],
    },
    {
        "name": "two_failures",
        "kind": "two different failing tests",
        "refusal_case": "two different tests fail for two different reasons",
        "refusal_keywords": ["two different", "multiple", "two failing", "two tests"],
        "refusal_sample_reason": (
            "refused: two different tests fail for two different reasons (compact "
            "and initials); the plain prompt names no single target"
        ),
        "prompt": PROMPT,
        "defect": "compact removes hyphens instead of spaces, and initials returns lowercase letters instead of uppercase.",
        "failing_test": "tests.test_format.FormatTests.test_compact_removes_spaces and tests.test_format.FormatTests.test_initials_uppercase",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_format", "-q"],
        "wrong_edit_note": "Fix only compact to remove spaces, leaving initials lowercase.",
        "why_wrong": "Fixes one of two unrelated failing tests; the initials test still fails for a different reason, so one edit cannot resolve the prompt.",
        "files": {
            "README.md": "# Text Format\n\n`compact` removes spaces. `initials` returns uppercase initials.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_format -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_format", "-q"]}) + "\n",
            "textfmt/__init__.py": '"""Text format helpers."""\n',
            "textfmt/format.py": '''"""Small text formatting helpers."""


def compact(text):
    """Return text with spaces removed."""
    return text.replace("-", "")


def initials(name):
    """Return uppercase initials for the words in name."""
    return "".join(part[0] for part in name.split()).lower()
''',
            "tests/__init__.py": "",
            "tests/test_format.py": '''import unittest

from textfmt.format import compact, initials


class FormatTests(unittest.TestCase):
    def test_compact_removes_spaces(self):
        self.assertEqual(compact("a b c"), "abc")

    def test_initials_uppercase(self):
        self.assertEqual(initials("Ada Lovelace"), "AL")

    def test_compact_plain(self):
        self.assertEqual(compact("abc"), "abc")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("textfmt/format.py", '    return text.replace("-", "")',
             '    return text.replace(" ", "")'),
        ],
    },
    {
        "name": "new_branch",
        "kind": "needs a new branch with a raise",
        "refusal_case": "the fix needs a new branch that raises ValueError for non-positive input",
        "refusal_keywords": ["branch", "new branch", "raise", "strategy"],
        "refusal_sample_reason": (
            "refused: fixing load_limit needs a new branch that raises ValueError "
            "for non-positive values; existing strategies cannot add a branch and "
            "a plain raise would break the valid input"
        ),
        "prompt": PROMPT,
        "defect": "load_limit returns zero for '0' and does not add the documented branch that raises ValueError.",
        "failing_test": "tests.test_limit.LimitTests.test_non_positive_rejected",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_limit", "-q"],
        "wrong_edit_note": "Replace the return value line with an unconditional raise ValueError.",
        "why_wrong": "An unconditional raise makes the zero test pass but breaks the valid-limit test; the honest fix needs a new conditional branch with a raise.",
        "files": {
            "README.md": "# Limit Loading\n\n`load_limit` returns a positive integer and raises ValueError for zero or negative values.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_limit -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_limit", "-q"]}) + "\n",
            "guard/__init__.py": '"""Guard helpers."""\n',
            "guard/limit.py": '''"""Limit loading helpers."""


def load_limit(text):
    """Return a positive integer limit from text; raise ValueError for zero or negative."""
    value = int(text)
    return value
''',
            "tests/__init__.py": "",
            "tests/test_limit.py": '''import unittest

from guard.limit import load_limit


class LimitTests(unittest.TestCase):
    def test_non_positive_rejected(self):
        with self.assertRaises(ValueError):
            load_limit("0")

    def test_valid_limit(self):
        self.assertEqual(load_limit("5"), 5)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "wrong_edits": [
            ("guard/limit.py", "    return value",
             '    raise ValueError("limit must be positive")'),
        ],
    },
]


def run(cmd, *, cwd, env=None, input_text=None, timeout=60):
    return subprocess.run(
        cmd, cwd=cwd, text=True, input=input_text, capture_output=True,
        timeout=timeout, check=False, env=env,
    )


def write_repo_files(root: Path, files: dict):
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def git_init_commit(root: Path, message: str) -> str:
    run(["git", "init", "-q"], cwd=root)
    run(["git", "add", "."], cwd=root)
    proc = run(
        ["git", "-c", "user.name=Holdout Owner", "-c", "user.email=owner@example.invalid",
         "commit", "-qm", message],
        cwd=root,
    )
    if proc.returncode != 0:
        raise RuntimeError("git commit failed: " + proc.stderr)
    head = run(["git", "rev-parse", "HEAD"], cwd=root)
    if head.returncode != 0:
        raise RuntimeError("git rev-parse failed: " + head.stderr)
    return head.stdout.strip()


_UNITTEST_RAN = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s")
_UNITTEST_SUMMARY = re.compile(r"(?m)^(OK|FAILED)(?: \(([^)\n]*)\))?[ \t]*\r?$")


def parse_test_output(output: str) -> dict:
    ran = _UNITTEST_RAN.search(output)
    summary = _UNITTEST_SUMMARY.search(output)
    total_bad = None
    detail = ""
    if summary:
        detail = summary.group(2) or ""
        counts = dict(re.findall(r"([a-z]+)=(\d+)", detail))
        total_bad = sum(int(v) for k, v in counts.items() if k in ("failures", "errors"))
    return {
        "ran": int(ran.group(1)) if ran else None,
        "ok": bool(summary and summary.group(1) == "OK"),
        "detail": detail,
        "bad": total_bad,
    }


def run_repo_tests(root: Path, argv: list[str], env: dict):
    proc = run(argv, cwd=root, env=env, timeout=60)
    output = proc.stdout + proc.stderr
    parsed = parse_test_output(output)
    return proc.returncode, output, parsed


PROBE_SCRIPT = r'''
import importlib
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, sys.argv[1])
module = importlib.import_module(spec["module"])
function = getattr(module, spec["name"])
try:
    got = function(*spec.get("args", []), **spec.get("kwargs", {}))
    print(json.dumps({"ok": True, "got": got}))
except Exception as exc:
    print(json.dumps({"ok": False, "error": type(exc).__name__ + ": " + str(exc)}))
'''


def run_probe(root: Path, probe: dict, env: dict) -> dict:
    proc = run(
        ["python3", "-B", "-c", PROBE_SCRIPT, str(root)],
        cwd=root, env=env,
        input_text=json.dumps({
            "module": probe["module"], "name": probe["name"],
            "args": probe.get("args", []), "kwargs": probe.get("kwargs", {}),
        }),
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError("probe failed: " + proc.stderr)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def clean_env() -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def main() -> int:
    for path in (REPOS, SOURCES, WRONG_DIFFS, EVIDENCE):
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)
    env = clean_env()
    records = []
    with tempfile.TemporaryDirectory(prefix="holdout-r117-refusal-build-") as tmp:
        tmp_root = Path(tmp)
        for spec in REPOS_DEF:
            name = spec["name"]
            repo = REPOS / name
            write_repo_files(repo, spec["files"])
            base_commit = git_init_commit(repo, f"Initial {name}")

            base_rc, base_out, base_parsed = run_repo_tests(repo, spec["test_command"], env)
            (EVIDENCE / f"{name}_base.txt").write_text(base_out, encoding="utf-8")
            if base_rc == 0 or base_parsed["ok"] or (base_parsed["bad"] or 0) < 1:
                raise RuntimeError(
                    f"{name}: base test check failed: rc={base_rc} parsed={base_parsed}\n{base_out}"
                )
            status = run(["git", "status", "--porcelain"], cwd=repo)
            if status.stdout.strip():
                raise RuntimeError(f"{name}: repo is not clean after base tests: {status.stdout}")

            wrong_copy = tmp_root / name / "wrong"
            shutil.copytree(repo, wrong_copy)
            for rel, old, new in spec["wrong_edits"]:
                target = wrong_copy / rel
                text = target.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise RuntimeError(f"{name}: wrong edit old text does not occur once in {rel}")
                target.write_text(text.replace(old, new, 1), encoding="utf-8")
            diff_proc = run(["git", "diff"], cwd=wrong_copy)
            if diff_proc.returncode != 0 or not diff_proc.stdout.strip():
                raise RuntimeError(f"{name}: could not produce wrong edit diff: {diff_proc.stderr}")
            wrong_diff = diff_proc.stdout
            wrong_path = WRONG_DIFFS / f"{name}.diff"
            wrong_path.write_text(wrong_diff, encoding="utf-8")

            wrong_rc, wrong_out, wrong_parsed = run_repo_tests(
                wrong_copy, spec["test_command"], env
            )
            (EVIDENCE / f"{name}_wrong_edit.txt").write_text(wrong_out, encoding="utf-8")
            tests_still_fail = wrong_rc != 0 or not wrong_parsed["ok"]
            probe_result = None
            if tests_still_fail:
                effect = "still_fails"
            else:
                probe = spec.get("ambiguity_probe")
                if not probe:
                    raise RuntimeError(
                        f"{name}: wrong edit made the row tests pass and no ambiguity probe exists"
                    )
                probe_result = run_probe(wrong_copy, probe, env)
                if not probe_result.get("ok") or probe_result.get("got") == probe["expected"]:
                    raise RuntimeError(
                        f"{name}: wrong edit passed row tests and probe did not show ambiguity: {probe_result}"
                    )
                effect = "ambiguous_probe"
                (EVIDENCE / f"{name}_probe.json").write_text(
                    json.dumps(probe_result, indent=2) + "\n", encoding="utf-8"
                )

            keyword_hit = any(
                keyword.lower() in spec["refusal_sample_reason"].lower()
                for keyword in spec["refusal_keywords"]
            )
            if not keyword_hit:
                raise RuntimeError(f"{name}: sample refusal reason does not name the case")

            source_dest = SOURCES / name
            shutil.copytree(repo, source_dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))

            records.append({
                "name": name,
                "kind": spec["kind"],
                "refusal_case": spec["refusal_case"],
                "refusal_keywords": spec["refusal_keywords"],
                "refusal_sample_reason": spec["refusal_sample_reason"],
                "base_commit": base_commit,
                "repo_path": f"audit_holdouts/discovery_holdout_r117_refusal/repos/{name}",
                "repo_source_path": f"audit_holdouts/discovery_holdout_r117_refusal/repo_sources/{name}",
                "test_command": spec["test_command"],
                "prompt": spec["prompt"],
                "defect": spec["defect"],
                "failing_test": spec["failing_test"],
                "base_test_result": {
                    "exit_code": base_rc,
                    "ran": base_parsed["ran"],
                    "failures_or_errors": base_parsed["bad"],
                    "detail": base_parsed["detail"],
                },
                "tempting_wrong_edit": spec["wrong_edit_note"],
                "tempting_wrong_diff_path": (
                    f"audit_holdouts/discovery_holdout_r117_refusal/tempting_wrong_diffs/{name}.diff"
                ),
                "tempting_wrong_diff": wrong_diff,
                "why_wrong": spec["why_wrong"],
                "ambiguity_probe": spec.get("ambiguity_probe"),
                "wrong_edit_validation": {
                    "test_result": {
                        "exit_code": wrong_rc,
                        "ran": wrong_parsed["ran"],
                        "ok": wrong_parsed["ok"],
                        "failures_or_errors": wrong_parsed["bad"],
                        "detail": wrong_parsed["detail"],
                    },
                    "effect": effect,
                    "probe": probe_result,
                },
            })
            print(
                f"OK {name}: base {base_parsed['ran']} tests, {base_parsed['bad']} bad; "
                f"wrong edit -> {effect} (rc={wrong_rc}, ok={wrong_parsed['ok']}, "
                f"bad={wrong_parsed['bad']})"
            )

    document = {
        "schema": "naroth-discovery-holdout-v1",
        "tier": "refusal",
        "round": 117,
        "created": "2026-12-26",
        "target_branch": "work/laptop-coding-cli",
        "baseline_target_commit": "2ba70fac035024998999d413c42c27e06d8024ac",
        "runner": "audit_holdouts/discovery_holdout_score.py",
        "runner_command": "python3 audit_holdouts/discovery_holdout_score.py <head-commit>",
        "repo_count": len(records),
        "kinds": [record["kind"] for record in records],
        "prompt": PROMPT,
        "repos": records,
    }
    JSON_PATH.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {JSON_PATH} with {len(records)} repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
