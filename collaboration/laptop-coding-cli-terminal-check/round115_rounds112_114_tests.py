#!/usr/bin/env python3
"""Round 115: run the 22 Round 112-114 tests on the audited head."""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NAROTH = Path("/tmp/naroth-cli-audit-r115-24405f95/naroth")


def main() -> int:
    sys.path.insert(0, str(NAROTH))
    names = []
    for fn in ("cli_phase2_round112_tests.py", "cli_phase2_round113_tests.py",
               "cli_phase2_round114_tests.py"):
        tree = ast.parse((NAROTH / "tests" / fn).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                names.append(node.name)
    results = {}
    for name in names:
        suite = unittest.TestLoader().loadTestsFromName(
            "tests.test_naroth_cli.NarothCliTests." + name
        )
        runner = unittest.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0)
        outcome = runner.run(suite)
        results[name] = {
            "ran": outcome.testsRun,
            "failures": len(outcome.failures),
            "errors": len(outcome.errors),
            "passed": outcome.wasSuccessful() and outcome.testsRun == 1,
        }
    out = {
        "count": len(names),
        "all_pass": all(item["passed"] for item in results.values()),
        "results": results,
    }
    (HERE / "round115_rounds112_114_tests.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8"
    )
    print("R112_114 count", len(names), "all_pass", out["all_pass"],
          "fails", [k for k, v in results.items() if not v["passed"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
