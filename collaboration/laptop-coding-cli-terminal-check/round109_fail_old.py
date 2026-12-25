#!/usr/bin/env python3
"""Summarize fail-old evidence for Round 109 against da0da56e.

Reads the measured JSON files from this round:
  round109_holdouts.json  (parent = da0da56e, head = 720d775e)
  round109_borders.json   (old = da0da56e, new = 720d775e)
  round109_new_tests.json (old tests run on a copy of da0da56e)
Writes round109_fail_old.json.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    h = json.loads((HERE / "round109_holdouts.json").read_text(encoding="utf-8"))
    b = json.loads((HERE / "round109_borders.json").read_text(encoding="utf-8"))
    t = json.loads((HERE / "round109_new_tests.json").read_text(encoding="utf-8"))
    exp = {p: r for p, r in h["rows"].items() if r["expected"] is not None}
    old_pass = [p for p, r in exp.items() if r["parent_simple"] == r["expected"]]
    new_pass = [p for p, r in exp.items() if r["head_simple"] == r["expected"]]
    old_fail = [p for p in exp if p not in old_pass]
    new_fail = [p for p in exp if p not in new_pass]
    border_rows = {}
    for fx in ("B1", "B2", "B3"):
        s = b["summary"][fx]
        border_rows[fx] = {
            "judged": s["judged"],
            "old_pass": s["old_pass"],
            "old_fail": s["old_fail"],
            "new_pass": s["new_pass"],
            "new_fail": s["new_fail"],
        }
    newtest = {
        m: {"new_passed": r["passed"], "new_failures": r["failures"],
            "new_errors": r["errors"], "old_passed": t["old"][m]["passed"],
            "old_failures": t["old"][m]["failures"],
            "old_errors": t["old"][m]["errors"],
            "old_result": t["old"][m]["result_line"]}
        for m, r in t["new"].items()
    }
    out = {
        "old_head": "da0da56e1fca41eb633313b39a99fa0f4c07c9cb",
        "new_head": "720d775e7045d62a554b61f2cdf63dd725de1d2d",
        "h1_expected_total": len(exp),
        "h1_expected_old_pass": len(old_pass),
        "h1_expected_old_fail": old_fail,
        "h1_expected_new_pass": len(new_pass),
        "h1_expected_new_fail": new_fail,
        "h1_non_expected_old_pass_new_fail": [
            p for p, r in h["rows"].items()
            if r["expected"] is None and "Define any." == p
        ],
        "borders": border_rows,
        "new_tests_on_old": newtest,
    }
    (HERE / "round109_fail_old.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("H1 expected: old da0da56e", len(old_pass), "/", len(exp),
          "| new 720d", len(new_pass), "/", len(exp))
    for fx, row in border_rows.items():
        print(f"BORDER {fx}: old {row['old_pass']}/{row['judged']} pass, "
              f"new {row['new_pass']}/{row['judged']} pass")
    for m, row in newtest.items():
        print(f"NEW TEST {m}: new passed={row['new_passed']} "
              f"old passed={row['old_passed']} old failures={row['old_failures']} "
              f"old errors={row['old_errors']} old result={row['old_result']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
