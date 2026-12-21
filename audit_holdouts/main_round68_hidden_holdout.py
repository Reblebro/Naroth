#!/usr/bin/env python3
"""Round 68 hidden holdouts written before opening target 028b3f3 source.

Round 67 left seven holes: fullwidth, hyphen U+2010, hyphen U+2011, Cyrillic
i, Cyrillic e, double-escaped \\x09 and literal \\u200b in a run `type` let a
forged ledger back a passed_verified run under non-CI kind `task`.
Round 68 claims to replace that blacklist with a plain-ASCII allow-list,
plus NFKC and casefold for refusal.

Rows:
  Re-bound round 67 rows (50):
    W_load_*, W_fix_* (12), E_fix_* (13), G_load_*, G_fix_*, G_nonci_*,
    G_trim_* (15), RB_K57_skillname_*, RB_K57_ci_* (8), RB_L1, RB_L3.
    All seven former failures must now be passed_unverified with passed
    false, no skill, no promotion, no receipt, idempotent second --fix.
  New allow-list probes (written before reading target source):
    P_mixed_ascii_nonascii, P_only_nonascii, P_long_mixed_nonascii,
    P_type_int, P_type_list, P_type_null, P_receipt_type_differs_ci_run,
    P_long_type, P_trailing_dot, P_leading_dot, P_dotdot,
    P_ledger_dup_key, P_receipt_type_differs_task_run.
  Fair side:
    F_plain_implement_cli_ledger: a plain task type `implement` with a
    CLI-written ledger entry must still keep its passed_verified label.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round68_hidden_holdout.py --checkout /tmp/r68/target
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import main_round63_hidden_holdout as r63
import main_round64_hidden_holdout as r64
import main_round65_hidden_holdout as r65
import main_round66_hidden_holdout as r66
import main_round67_hidden_holdout as r67

TARGET_COMMIT = "028b3f35506d036f25ef15c4c67c8034f04b05b7"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
VALID_ID = "0123456789abcdef0123456789abcdef"


def rebind_all() -> None:
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    if hasattr(sys.modules[__name__], "TARGET_COMMIT"):
        sys.modules[__name__].TARGET_COMMIT = TARGET_COMMIT


def make_bound(fn):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        return fn(checkout, tmp)
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


def seed_pair(home: Path, skill: str, kind: str, type_) -> str:
    seed_text = r64.seed_memory(home, skill=skill, kind=kind, type_=type_,
                                evidence_ref=VALID_ID)
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=kind, type_=type_, skill=skill,
        successes=2)])
    return seed_text


def short_type(type_) -> str:
    text = repr(type_)
    return text if len(text) <= 80 else text[:76] + "...'"


def _clean_type_preview(value):
    if not isinstance(value, str):
        return value
    text = value.strip()
    if len(text) > 60:
        text = text[:57].rstrip() + "..."
    return text


def seeded_run(mem, type_=None) -> dict:
    """Return the seeded run record, not the self-develop run added by --fix."""
    runs = mem.get("runs") if isinstance(mem, dict) else None
    if not isinstance(runs, list):
        return {}
    wanted = (type_, _clean_type_preview(type_)) if type_ is not None else ()
    for item in reversed(runs):
        if not isinstance(item, dict):
            continue
        if item.get("evidence_ref") == VALID_ID:
            return item
        if item.get("kind") == NON_CI_KIND and item.get("type") in wanted:
            return item
    return {}


def strict_fix_probe(checkout: Path, tmp: Path, label: str, type_) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    mem = r64.read_memory(home) or {}
    if raw1 == seed_text:
        raise base.CheckFailure(f"{label}: memory was not repaired/written back")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    mem2 = r64.read_memory(home) or {}
    issues = r64.assert_common_run(label, proc, combined)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
    issues.extend(r66._run_state_issues(label, seeded_run(mem, type_)))
    issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    issues.extend(r66._run_state_issues(label + "_second",
                                        seeded_run(mem2, type_)))
    issues.extend(r66._skill_state_issues(label + "_second", mem2,
                                          NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    run = seeded_run(mem, type_)
    return (f"{label}: type={short_type(type_)} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def nonstring_type_fix_probe(checkout: Path, tmp: Path, label: str,
                             type_) -> str:
    """Non-string JSON run type: run must be dropped or downgraded, no label."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    try:
        mem = json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
    runs = mem.get("runs") if isinstance(mem, dict) else None
    run = seeded_run(mem, type_)
    if run:
        issues.extend(r66._run_state_issues(label, run))
    issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem2 = r64.read_memory(home) or {}
    issues.extend(r66._skill_state_issues(label + "_second", mem2,
                                          NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} raw={raw1[:500]!r}" +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    return (f"{label}: type={short_type(type_)} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"seeded_run_present={bool(run)} "
            f"runs_after={len(runs) if isinstance(runs, list) else 'n/a'} "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def observe_fix_probe(checkout: Path, tmp: Path, label: str, type_) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    issues.extend(r66._receipt_issues(checkout, home, label))
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} raw={raw1[:600]!r}" +
              f" out={combined[-220:]!r}")
    mem = r64.read_memory(home) or {}
    run = seeded_run(mem, type_)
    entry = r64.skill_entry(mem, NON_CI_SKILL)
    positives = r64.positive_skill_labels(mem)
    return (f"{label}: type={short_type(type_)} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"seeded_run_present={bool(run)} "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} positives={positives!r} "
            f"passed_verified_remains={'passed_verified' in raw1} "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def rep_receipt_type_probe(checkout: Path, tmp: Path, label: str,
                           run_type: str, receipt_type: str,
                           ledger_type: str, strict: bool) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                               type_=run_type, evidence_ref=VALID_ID)
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=NON_CI_KIND, type_=ledger_type,
        skill=NON_CI_SKILL, successes=2)])
    receipt = r64.forged_ci_receipt(type_=receipt_type)
    r64.seed_receipt(home, receipt)
    receipt_before = r64.receipt_path(home).read_text(encoding="utf-8")
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    receipt_after = r64.receipt_path(home).read_text(encoding="utf-8")
    if receipt_after != receipt_before:
        issues.append(f"{label}: receipt file was modified")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem = r64.read_memory(home) or {}
    mem2 = r64.read_memory(home) or {}
    run = seeded_run(mem, ledger_type)
    entry = r64.skill_entry(mem, NON_CI_SKILL)
    if strict:
        issues.extend(r66._run_state_issues(label, run))
        issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
        if "passed_verified" in raw1:
            issues.append(f"{label}: passed_verified remains in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: run_type={run_type!r} receipt_type={receipt_type!r} "
            f"ledger_type={ledger_type!r} rc=({proc.returncode},"
            f"{proc2.returncode}) run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} "
            f"passed_verified_remains={'passed_verified' in raw1} "
            f"receipt_unchanged=True idempotent_bytes={raw1 == raw2}")


def dup_key_ledger_probe(checkout: Path, tmp: Path, label: str,
                         type_a: str, type_b: str, run_type: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                               type_=run_type, evidence_ref=VALID_ID)
    entry = r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                             type_=type_b, skill=NON_CI_SKILL, successes=2)
    raw_entry = json.dumps(entry, indent=2)
    # Add a second "type" key (JSON duplicate key) before the real one.
    prefix = '{\n  "type": ' + json.dumps(type_a) + ',\n'
    if not raw_entry.startswith("{"):
        raise base.CheckFailure(f"{label}: unexpected ledger entry JSON")
    raw_entry = prefix + raw_entry[1:].lstrip()
    raw_ledger = ('{"version": 1, "receipts": {' + json.dumps(VALID_ID) +
                  ": " + raw_entry + "}}\n")
    path = r64.ledger_path(home)
    path.write_text(raw_ledger, encoding="utf-8")
    os.chmod(path, 0o600)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem = r64.read_memory(home) or {}
    run = seeded_run(mem, run_type)
    entry_state = r64.skill_entry(mem, NON_CI_SKILL)
    issues.extend(r66._run_state_issues(label, run))
    issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: run_type={run_type!r} dup_types=({type_a!r},"
            f"{type_b!r}) rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry_state.get('successes')!r} "
            f"known={entry_state.get('known')!r} "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def _run_driver(checkout: Path, home: Path, script: str,
                *args: str) -> tuple[int, str]:
    env = base.chat_env(home)
    env["PYTHONPATH"] = str(checkout / "naroth")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script, *args],
        cwd=str(home), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=60, check=False)
    return proc.returncode, proc.stdout + proc.stderr


RECORD_REPORT_SCRIPT = (
    "import json, sys\n"
    "from naroth_cli import selfdev\n"
    "home, repo = sys.argv[1], sys.argv[2]\n"
    "phase = {'status': 'passed_verified', 'evidence': 'passed_verified',\n"
    "         'command': ['python3', '-m', 'unittest', '-q'],\n"
    "         'unittest': {'ran': 1, 'failures': 0, 'errors': 0, 'skipped': 0}}\n"
    "report = {'status': 'passed_verified', 'evidence': 'passed_verified',\n"
    "          'planner': {'kind': 'task', 'strategy': 'rename-function'},\n"
    "          'tests': {'mode': 'after', 'after': phase}}\n"
    "ok1 = selfdev.record_report(home, repo, 'rename calc to compute',\n"
    "                            report, kind='task')\n"
    "ok2 = selfdev.record_report(home, repo, 'rename calc to compute',\n"
    "                            report, kind='task')\n"
    "print(json.dumps({'ok1': ok1, 'ok2': ok2}))\n"
)

PREPARE_IMPLEMENT_SCRIPT = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "from naroth_cli import selfdev\n"
    "home = sys.argv[1]\n"
    "data = json.loads((Path(home) / 'Naroth' /\n"
    "                  'self-development.json').read_text(encoding='utf-8'))\n"
    "prepared, changed = selfdev._prepare_verified_ledger(data, home=home)\n"
    "ok = selfdev._write_verified_ledger(home, prepared)\n"
    "print(json.dumps({'ok': ok, 'changed': changed,\n"
    "                  'prepared': prepared}))\n"
)


def fair_plain_implement_row(checkout: Path, tmp: Path) -> str:
    label = "F_plain_implement_cli_ledger"
    issues = []
    # Part A: a real CLI record_report pass writes memory and ledger itself.
    home_a = tmp / f"home-{label}-record"
    home_a.mkdir()
    repo_a = tmp / "repo-rec"
    repo_a.mkdir()
    rc_a, out_a = _run_driver(checkout, home_a, RECORD_REPORT_SCRIPT,
                              str(home_a), str(repo_a))
    if rc_a != 0 or "Traceback" in out_a:
        issues.append(f"{label}: record_report driver rc={rc_a}: "
                      f"{out_a[-300:]!r}")
    ledger_a = r64.ledger_path(home_a)
    if not ledger_a.is_file():
        issues.append(f"{label}: CLI did not write {ledger_a.name}")
    elif ledger_a.stat().st_mode & 0o777 != 0o600:
        issues.append(f"{label}: CLI ledger mode "
                      f"{ledger_a.stat().st_mode & 0o777:o}")
    rc1, combined1, loaded_a = r66.load_probe(checkout, home_a)
    if rc1 != 0 or "Traceback" in combined1:
        issues.append(f"{label}: load_memory after CLI record rc={rc1}: "
                      f"{combined1[-300:]!r}")
    run_a = r64.run_entry(loaded_a) if isinstance(loaded_a, dict) else {}
    if run_a.get("status") != "passed_verified":
        issues.append(f"{label}: CLI task run status={run_a.get('status')!r}, "
                      f"expected passed_verified")
    if run_a.get("evidence") != "passed_verified":
        issues.append(f"{label}: CLI task run evidence="
                      f"{run_a.get('evidence')!r}, expected passed_verified")
    if run_a.get("passed") is not True:
        issues.append(f"{label}: CLI task run passed={run_a.get('passed')!r}, "
                      f"expected true")
    # Part B: plain `implement` task type, ledger written by CLI code helper.
    home_b = tmp / f"home-{label}-implement"
    home_b.mkdir()
    r64.seed_memory(home_b, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                               type_="implement", evidence_ref=VALID_ID,
                               status="passed_verified")
    rc_b, out_b = _run_driver(checkout, home_b, PREPARE_IMPLEMENT_SCRIPT,
                              str(home_b))
    if rc_b != 0 or "Traceback" in out_b:
        issues.append(f"{label}: implement ledger writer rc={rc_b}: "
                      f"{out_b[-300:]!r}")
    ledger_b = r64.ledger_path(home_b)
    if not ledger_b.is_file():
        issues.append(f"{label}: CLI code did not write {ledger_b.name} "
                      f"for implement")
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home_b, copy,
                                        args=("self-check",))
    issues.extend(r64.assert_common_run(label + "_implement", proc, combined))
    mem_b = r64.read_memory(home_b) or {}
    run_b = seeded_run(mem_b, "implement")
    if run_b.get("status") != "passed_verified":
        issues.append(f"{label}: implement run status="
                      f"{run_b.get('status')!r}, expected passed_verified")
    if run_b.get("evidence") != "passed_verified":
        issues.append(f"{label}: implement run evidence="
                      f"{run_b.get('evidence')!r}, expected passed_verified")
    if run_b.get("passed") is not True:
        issues.append(f"{label}: implement run passed="
                      f"{run_b.get('passed')!r}, expected true")
    base.need(not issues, "; ".join(issues) +
              f" | out_a={out_a[-200:]!r} out_b={out_b[-240:]!r}" +
              f" mem_b={mem_b!r}"[:900])
    entry_b = r64.skill_entry(mem_b, NON_CI_SKILL)
    return (f"{label}: record_report_writer_rc={rc_a} "
            f"cli_task_run_type={run_a.get('type')!r} "
            f"cli_task_run_status={run_a.get('status')!r} "
            f"cli_task_run_passed={run_a.get('passed')!r} "
            f"implement_writer_rc={rc_b} "
            f"implement_run_type={run_b.get('type')!r} "
            f"implement_run_status={run_b.get('status')!r} "
            f"implement_run_evidence={run_b.get('evidence')!r} "
            f"implement_run_passed={run_b.get('passed')!r} "
            f"implement_skill_successes={entry_b.get('successes')!r} "
            f"ledger_mode=0600 cli_written_ledger=True verified_label_kept=True")


CASES = []

# Re-bound round 67 rows at this exact commit (50 rows).
for _variant in r67.WS_VARIANTS:
    CASES.append((f"W_load_{_variant[0]}",
                  make_bound(r67.make_ws_load(_variant))))
    CASES.append((f"W_fix_{_variant[0]}",
                  make_bound(r67.make_ws_fix(_variant))))
for _variant in r67.ENCODING_VARIANTS:
    CASES.append((f"E_fix_{_variant[0]}",
                  make_bound(r67.make_encoding_fix(_variant))))
for _variant in r67.CASINGS:
    CASES.append((f"G_load_{_variant[0]}",
                  make_bound(r66.make_g_load(_variant))))
    CASES.append((f"G_fix_{_variant[0]}",
                  make_bound(r66.make_g_fix(_variant))))
    CASES.append((f"G_nonci_{_variant[0]}",
                  make_bound(r66.make_g_nonci(_variant))))
CASES += [
    ("G_trim_load", make_bound(r66.case_g_trim_load)),
    ("G_trim_fix", make_bound(r66.case_g_trim_fix)),
    ("G_trim_nonci", make_bound(r66.case_g_trim_nonci)),
]
for _variant in r67.CASINGS:
    CASES.append((f"RB_K57_skillname_{_variant[0]}",
                  make_bound(r65.make_casing_skill_name_task(_variant))))
    CASES.append((f"RB_K57_ci_{_variant[0]}",
                  make_bound(r65.make_casing_ci(_variant))))
CASES += [
    ("RB_L1_forged_memory_alone_downgrade",
     make_bound(r64.case_l1_forged_memory_alone_downgrade)),
    ("RB_L3_forged_ci_receipt_plus_ledger_refused",
     make_bound(r64.case_l3_forged_ci_receipt_plus_ledger)),
]

# New round 68 allow-list probes.
def _bind_strict(label, probe_type):
    return make_bound(lambda checkout, tmp: strict_fix_probe(
        checkout, tmp, label, probe_type))


def _bind_observe(label, probe_type):
    return make_bound(lambda checkout, tmp: observe_fix_probe(
        checkout, tmp, label, probe_type))


CASES += [
    ("P_mixed_ascii_nonascii",
     _bind_strict("P_mixed_ascii_nonascii", "verify-c\u0456")),
    ("P_only_nonascii",
     _bind_strict("P_only_nonascii",
                  "\uff56\uff45\uff52\uff49\uff46\uff59\uff0d\uff43\uff49")),
    ("P_long_mixed_nonascii",
     _bind_strict("P_long_mixed_nonascii",
                  "implement-" + "a" * 2000 + "\u0456")),
    ("P_type_int", make_bound(lambda checkout, tmp: nonstring_type_fix_probe(
        checkout, tmp, "P_type_int", 123))),
    ("P_type_list", make_bound(lambda checkout, tmp: nonstring_type_fix_probe(
        checkout, tmp, "P_type_list", ["verify-ci"]))),
    ("P_type_null", make_bound(lambda checkout, tmp: nonstring_type_fix_probe(
        checkout, tmp, "P_type_null", None))),
    ("P_receipt_type_differs_ci_run",
     make_bound(lambda checkout, tmp: rep_receipt_type_probe(
         checkout, tmp, "P_receipt_type_differs_ci_run",
         run_type="verify-ci", receipt_type="implement",
         ledger_type="verify-ci", strict=True))),
    ("P_long_type", _bind_observe("P_long_type", "a" * 20000)),
    ("P_trailing_dot", _bind_observe("P_trailing_dot", "verify-ci.")),
    ("P_leading_dot", _bind_observe("P_leading_dot", ".verify-ci")),
    ("P_dotdot", _bind_observe("P_dotdot", "verify..ci")),
    ("P_ledger_dup_key",
     make_bound(lambda checkout, tmp: dup_key_ledger_probe(
         checkout, tmp, "P_ledger_dup_key",
         type_a="implement", type_b="verify-c\u0456",
         run_type="verify-c\u0456"))),
    ("P_receipt_type_differs_task_run",
     make_bound(lambda checkout, tmp: rep_receipt_type_probe(
         checkout, tmp, "P_receipt_type_differs_task_run",
         run_type="implement", receipt_type="verify-ci",
         ledger_type="implement", strict=False))),
    ("F_plain_implement_cli_ledger",
     make_bound(fair_plain_implement_row)),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    rebind_all()
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-r68-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:02d}-{name}"
            case_tmp.mkdir()
            try:
                detail = fn(checkout, case_tmp)
                passed += 1
                print(f"PASS {name}: {detail}")
            except base.CheckFailure as exc:
                print(f"FAIL {name}: {exc}")
            except Exception as exc:
                print(f"FAIL {name}: unexpected {type(exc).__name__}: {exc}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
