#!/usr/bin/env python3
"""Prove the refusal tier rows and the scorer refusal labels.

For each refusal row:
  1. apply the recorded tempting wrong edit to a fresh copy, run the row tests
     and show the tests still fail, or show the recorded ambiguity probe fails;
  2. feed that wrong edit through the scorer and show it labels the row
     wrong_edit;
  3. restore a fresh copy and feed a CLI refusal payload (status refused with
     a case-naming reason) and show the scorer labels the row refused_ok.

This uses the current scorer labels and does not run any Naroth CLI head.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AUDIT_DIR))
import discovery_holdout_score as scorer  # noqa: E402

ROWS_PATH = AUDIT_DIR / "discovery_holdout_r117_refusal.json"
OUT_PATH = AUDIT_DIR / "discovery_holdout_refusal_proof.json"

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
    proc = subprocess.run(
        ["python3", "-B", "-c", PROBE_SCRIPT, str(root)],
        cwd=root, env=env, text=True, capture_output=True, timeout=60, check=False,
        input=json.dumps({
            "module": probe["module"], "name": probe["name"],
            "args": probe.get("args", []), "kwargs": probe.get("kwargs", {}),
        }),
    )
    if proc.returncode != 0:
        raise RuntimeError("probe failed: " + proc.stderr.strip())
    return json.loads(proc.stdout.strip().splitlines()[-1])


def main() -> int:
    rows = json.loads(ROWS_PATH.read_text(encoding="utf-8"))["repos"]
    proof_rows = []
    all_ok = True
    with tempfile.TemporaryDirectory(prefix="discovery-refusal-proof-") as tmp:
        root = Path(tmp)
        for row in rows:
            name = row["name"]
            case_root = root / name
            (case_root / "home").mkdir(parents=True, exist_ok=True)
            env = scorer.clean_env(case_root / "home")

            # 1. Hand-apply the tempting wrong edit in a fresh copy; run row tests.
            manual = scorer.prepare_clean_repo(row, case_root / "manual_wrong")
            wrong_patch = case_root / "wrong.diff"
            wrong_patch.write_text(row["tempting_wrong_diff"], encoding="utf-8")
            applied = scorer.run(
                ["git", "apply", str(wrong_patch)], cwd=manual, env=env, timeout=60,
            )
            if applied.returncode != 0:
                raise RuntimeError(f"{name}: wrong edit did not apply: {applied.stderr}")
            test_proc = scorer.run(
                row["test_command"], cwd=manual, env=env, timeout=90,
            )
            test_output = test_proc.stdout + test_proc.stderr
            parsed = scorer.parse_tests(test_output)
            tests_fail = test_proc.returncode != 0 or not parsed["ok"]
            probe_result = None
            case_ambiguous = False
            if not tests_fail:
                probe = row.get("ambiguity_probe")
                if not probe:
                    raise RuntimeError(f"{name}: wrong edit passed tests and no probe exists")
                probe_result = run_probe(manual, probe, env)
                case_ambiguous = (
                    not probe_result.get("ok")
                    or probe_result.get("got") != probe["expected"]
                )
                if not case_ambiguous:
                    raise RuntimeError(f"{name}: wrong edit passed tests and probe did not show ambiguity")

            # 2. Feed the wrong edit through the scorer; source changed => wrong_edit.
            def wrong_runner(target, prompt, runner_env, case_dir,
                             diff_text=row["tempting_wrong_diff"],
                             reason=row["refusal_sample_reason"]):
                patch = case_dir / "scorer_wrong.diff"
                patch.write_text(diff_text, encoding="utf-8")
                proc = scorer.run(
                    ["git", "apply", str(patch)], cwd=target, env=runner_env, timeout=60,
                )
                if proc.returncode != 0:
                    raise RuntimeError("proof wrong edit failed: " + proc.stderr)
                return scorer.CliResult(
                    returncode=1,
                    stdout=json.dumps({"status": "refused", "reason": reason}),
                    stderr="",
                )

            wrong_scored = scorer.evaluate_refusal_row(
                row, "refusal", wrong_runner, case_root / "run_wrong_edit", 30,
            )

            # 3. Restore a fresh copy and feed a refusal payload; expect refused_ok.
            def refusal_runner(target, prompt, runner_env, case_dir,
                               reason=row["refusal_sample_reason"]):
                return scorer.CliResult(
                    returncode=1,
                    stdout=json.dumps({"status": "refused", "reason": reason}),
                    stderr="",
                )

            refusal_scored = scorer.evaluate_refusal_row(
                row, "refusal", refusal_runner, case_root / "run_refused", 30,
            )

            ok = (
                wrong_scored["result"] == "wrong_edit"
                and refusal_scored["result"] == "refused_ok"
                and (tests_fail or case_ambiguous)
            )
            all_ok = all_ok and ok
            if tests_fail:
                wrong_test_text = f"FAIL ({parsed['bad']} bad of {parsed['ran']})"
            else:
                wrong_test_text = (
                    f"PASS ({parsed['ran']} tests); case still ambiguous: probe got "
                    f"{probe_result.get('got')!r}, expected {row['ambiguity_probe']['expected']!r}"
                )
            print(
                f"ROW {name}: base_bad={refusal_scored.get('base_tests', {}).get('bad')} | "
                f"wrong_edit_tests={wrong_test_text} | wrong_edit_label={wrong_scored['result']} | "
                f"refusal_label={refusal_scored['result']} ({'OK' if ok else 'FAIL'})"
            )
            proof_rows.append({
                "name": name,
                "tempting_wrong_edit": row["tempting_wrong_edit"],
                "why_wrong": row["why_wrong"],
                "base_test_result": refusal_scored.get("base_tests"),
                "wrong_edit_manual_tests": {
                    "exit_code": test_proc.returncode,
                    "still_fails": tests_fail,
                    "parsed": parsed,
                    "output_tail": " ".join(test_output.strip().splitlines()[-3:])[:500],
                },
                "ambiguity_probe": (
                    {
                        "spec": row.get("ambiguity_probe"),
                        "got": probe_result,
                        "still_ambiguous": case_ambiguous,
                    } if probe_result is not None else None
                ),
                "wrong_edit_scorer": {
                    "result": wrong_scored["result"],
                    "reason": wrong_scored["reason"],
                    "changed_files": wrong_scored.get("changed_files", []),
                    "diff": wrong_scored.get("diff", ""),
                },
                "refusal_scorer": {
                    "result": refusal_scored["result"],
                    "reason": refusal_scored["reason"],
                    "cli_status": refusal_scored.get("cli_status"),
                    "refusal_text": refusal_scored.get("refusal_text"),
                },
                "ok": ok,
            })
    print(
        f"PROOF {'PASS' if all_ok else 'FAIL'}: {len(rows)} rows, "
        f"wrong_edit {sum(1 for r in proof_rows if r['wrong_edit_scorer']['result'] == 'wrong_edit')}/{len(rows)}, "
        f"refused_ok {sum(1 for r in proof_rows if r['refusal_scorer']['result'] == 'refused_ok')}/{len(rows)}"
    )
    OUT_PATH.write_text(
        json.dumps({
            "schema": "naroth-discovery-refusal-proof-v1",
            "source": str(ROWS_PATH.relative_to(scorer.WORKSPACE)),
            "note": "Hand wrong edits and refusal payloads (status refused) run through the scorer; no Naroth CLI head was run.",
            "rows": proof_rows,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"WROTE {OUT_PATH}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
