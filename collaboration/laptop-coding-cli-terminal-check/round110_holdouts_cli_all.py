#!/usr/bin/env python3
"""Run all 47 H1 + 9 H2 prompts in the real CLI on exact head 4b9d253d.

Uses the verbatim fixtures and prompts from round110_holdouts.py.
Writes round110_holdouts_cli_all.json.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

import sys
sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("h110", HERE / "round110_holdouts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


def main() -> int:
    out = {"head": h.HEAD_HEAD, "rows": {}, "summary": {}}
    with tempfile.TemporaryDirectory(prefix="naroth-r110-hcli-home-") as hd:
        home = Path(hd)
        for fx, files, prompts in (("H1", h.FIX_H1, h.H1_PROMPTS),
                                   ("H2", h.FIX_H2, h.H2_PROMPTS)):
            out["rows"][fx] = {}
            for index, prompt in enumerate(prompts):
                r = h.run_cli(h.HEAD_WT, files, prompt, home / fx / str(index))
                out["rows"][fx][prompt] = r
    api = json.loads((HERE / "round110_holdouts.json").read_text(encoding="utf-8"))
    bad = []
    mism = []
    for fx in ("H1", "H2"):
        api_rows = api["rows"] if fx == "H1" else api["rows_h2"]
        for prompt, r in out["rows"][fx].items():
            if r["returncode"] != 0 or r["traceback"] or not r["checkout_clean"]:
                bad.append([fx, prompt, r["returncode"], r["traceback"],
                            r["checkout_clean"], r["stderr"]])
            expected = " ".join(api_rows[prompt]["head_simple"].split())
            if r["stdout_flat"] != expected:
                mism.append([fx, prompt, expected, r["stdout_flat"]])
    expected_pass = 0
    expected_fail = []
    for prompt, r in out["rows"]["H1"].items():
        exp = h.H1_EXPECTED.get(prompt)
        if exp is not None:
            if r["stdout_flat"] == exp:
                expected_pass += 1
            else:
                expected_fail.append([prompt, exp, r["stdout_flat"]])
    out["summary"] = {
        "h1_cli_total": len(out["rows"]["H1"]),
        "h2_cli_total": len(out["rows"]["H2"]),
        "cli_bad": bad,
        "api_cli_mismatch": mism,
        "h1_expected_total": len(h.H1_EXPECTED),
        "h1_expected_cli_pass": expected_pass,
        "h1_expected_cli_fail": expected_fail,
    }
    (HERE / "round110_holdouts_cli_all.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
