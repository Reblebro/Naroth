#!/usr/bin/env python3
"""Round 69 hidden holdouts written before opening target c01f895 source.

Round 68 left residual holes: trailing dot (`verify-ci.`), leading dot
(`verify-ci`), doubled dot (`verify..ci`), doubled/leading separators, and a
20000-character ASCII type still let a hand-written ledger back a
passed_verified run under non-CI kind `task`; long types also got cut to 60
characters in memory.

Round 69 claim under test: a run `type` is accepted for verified evidence
only when, after lowercase, the whole string matches
`[a-z0-9]+([._-][a-z0-9]+)*` and is at most 64 characters. Long types are
refused, not cut.

Rows:
  Re-bound round 67 rows (50):
    W_load_*, W_fix_* (12), E_fix_* (13), G_load_*, G_fix_*, G_nonci_*,
    G_trim_* (15), RB_K57_skillname_*, RB_K57_ci_* (8), RB_L1, RB_L3.
  Re-bound round 68 rows (60): all round 68 probes except the four dot and
    length rows, which are re-bound below with strict refusal assertions.
  Round 68 dot/length rows, now strict refusal:
    P_trailing_dot, P_leading_dot, P_dotdot, P_long_type.
  New boundary and separator probes (strict refusal):
    B_trailing_dot, B_leading_dot, B_doubled_dot, B_doubled_hyphen,
    B_doubled_underscore, B_leading_hyphen, B_trailing_hyphen,
    B_leading_underscore, B_trailing_underscore,
    P_65_type, P_empty_type, P_only_separators, P_mixed_case_verify_ci,
    P_nul_implement_x, P_nul_verify_ci_x.
  New fair rows (must keep passed_verified with a matching ledger):
    F_64_valid_type (64 characters, full type kept in memory and ledger),
    F_allowed_implement, F_allowed_rename_function, F_allowed_verify_ci,
    F_allowed_self_check, F_allowed_nav2_core, F_allowed_a_b_c_d.
  Truncation probes:
    T_long_no_shortened_type, T_two_valid64_prefix_collision,
    T_two_overlong_prefix_collision.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round69_hidden_holdout.py --checkout /tmp/r69/target
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import main_round64_hidden_holdout as r64
import main_round65_hidden_holdout as r65
import main_round66_hidden_holdout as r66
import main_round67_hidden_holdout as r67
import main_round68_hidden_holdout as r68

TARGET_COMMIT = "c01f89546d9c88e24c33130aa39763795219e4f5"
OLD_R68_COMMIT = "028b3f35506d036f25ef15c4c67c8034f04b05b7"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
VALID_ID = "0123456789abcdef0123456789abcdef"
VALID_ID_2 = "fedcba9876543210fedcba9876543210"
PREFIX60 = "a" * 60
PREFIX60_B = "b" * 60
PREFIX60_C = "c" * 60
PREFIX60_D = "d" * 60


def rebind_all() -> None:
    r67.OLD_HASHES.add(OLD_R68_COMMIT)
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    r68.TARGET_COMMIT = TARGET_COMMIT
    r68.rebind_all()
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    sys.modules[__name__].TARGET_COMMIT = TARGET_COMMIT


def bound(fn):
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
    """Return the seeded run, not the self-develop run added by --fix."""
    runs = mem.get("runs") if isinstance(mem, dict) else None
    if not isinstance(runs, list):
        return {}
    for item in reversed(runs):
        if isinstance(item, dict) and item.get("evidence_ref") == VALID_ID:
            return item
    wanted = (type_, _clean_type_preview(type_)) if type_ is not None else ()
    for item in reversed(runs):
        if not isinstance(item, dict):
            continue
        if item.get("kind") == NON_CI_KIND and item.get("type") in wanted:
            return item
    # Last resort: any seeded task run under the non-CI kind.
    for item in reversed(runs):
        if isinstance(item, dict) and item.get("kind") == NON_CI_KIND:
            return item
    return {}


def _collect_types(text: str) -> list:
    found = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("type"), str):
                found.append(node["type"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    try:
        walk(json.loads(text))
    except Exception:
        pass
    return found


def strict_probe(checkout: Path, tmp: Path, label: str, type_) -> str:
    """Strict refusal: passed_unverified, passed false, no skill, no receipt."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    mem = r64.read_memory(home) or {}
    if raw1 == seed_text:
        raise base.CheckFailure(
            f"{label}: memory was not repaired/written back")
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


def _seed_allowed(home: Path, type_) -> str:
    """Seed a run backed by one ledger entry and a skill backed by another."""
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = r64.memory_obj(skill=NON_CI_SKILL, kind=NON_CI_KIND,
                         type_=type_, evidence_ref=VALID_ID,
                         successes=2, known=True)
    mem["skills"][NON_CI_SKILL]["evidence_ref"] = VALID_ID_2
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=type_, skill=NON_CI_SKILL, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=NON_CI_SKILL, skill=NON_CI_SKILL,
                         successes=2),
    ])
    return text


def allowed_probe(checkout: Path, tmp: Path, label: str, type_,
                  expect_full: bool = False) -> str:
    """Allowed type with matching ledger must keep its passed_verified label."""
    home = tmp / f"home-{label}"
    home.mkdir()
    _seed_allowed(home, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    run = seeded_run(mem, type_)
    entry = r64.skill_entry(mem, NON_CI_SKILL)
    if run.get("status") != "passed_verified":
        issues.append(f"{label}: run status={run.get('status')!r}, "
                      f"expected passed_verified")
    if run.get("evidence") != "passed_verified":
        issues.append(f"{label}: run evidence={run.get('evidence')!r}, "
                      f"expected passed_verified")
    if run.get("passed") is not True:
        issues.append(f"{label}: run passed={run.get('passed')!r}, "
                      f"expected true")
    if entry.get("evidence") != "passed_verified":
        issues.append(f"{label}: skill evidence={entry.get('evidence')!r}, "
                      f"expected passed_verified")
    if entry.get("known") is not True:
        issues.append(f"{label}: skill known={entry.get('known')!r}, "
                      f"expected true")
    if entry.get("successes") != 2:
        issues.append(f"{label}: skill successes={entry.get('successes')!r}, "
                      f"expected 2")
    ledger = r64.ledger_path(home)
    if not ledger.is_file():
        issues.append(f"{label}: ledger file is missing")
    else:
        try:
            ledger_types = _collect_types(
                ledger.read_text(encoding="utf-8"))
        except Exception as exc:
            ledger_types = []
            issues.append(f"{label}: ledger is not readable: {exc}")
        if type_ not in ledger_types:
            issues.append(f"{label}: ledger type not {short_type(type_)}, "
                          f"got {ledger_types!r}"[:300])
    mem_types = _collect_types(raw)
    if type_ not in mem_types:
        issues.append(f"{label}: memory type not {short_type(type_)}, "
                      f"got {mem_types!r}"[:300])
    stored_run_type = run.get("type")
    if expect_full:
        if stored_run_type != type_:
            issues.append(f"{label}: stored run type is "
                          f"{short_type(stored_run_type)}, expected full "
                          f"{len(type_)}-char type")
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} run={run!r}"[:900])
    return (f"{label}: type={short_type(type_)} rc={proc.returncode} "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"skill_successes={entry.get('successes')!r} "
            f"skill_known={entry.get('known')!r} "
            f"stored_type_len={len(stored_run_type) if isinstance(stored_run_type, str) else None} "
            f"ledger_kept=True receipt_minted=False")


def _memory_two_runs(type_a: str, id_a: str,
                     type_b: str, id_b: str) -> dict:
    mem = r64.memory_obj(skill=NON_CI_SKILL, kind=NON_CI_KIND,
                         type_=type_a, evidence_ref=id_a,
                         successes=2, known=True)
    second = copy.deepcopy(mem["runs"][0])
    second["type"] = type_b
    second["evidence_ref"] = id_b
    mem["runs"].append(second)
    return mem


def _seed_two(home: Path, type_a: str, type_b: str) -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = _memory_two_runs(type_a, VALID_ID, type_b, VALID_ID_2)
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=type_a, skill=NON_CI_SKILL, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=type_b, skill=NON_CI_SKILL, successes=2),
    ])
    return text


def long_no_shortened_probe(checkout: Path, tmp: Path, label: str,
                            type_) -> str:
    """Long type: no verified label and no 60-char shortened type stored."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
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
    mem_types = _collect_types(raw1)
    ledger = r64.ledger_path(home)
    ledger_types = (_collect_types(ledger.read_text(encoding="utf-8"))
                    if ledger.is_file() else [])
    def shortened(stored: str) -> bool:
        if stored == type_ or len(type_) <= 60:
            return False
        stem = stored.rstrip(".")
        return (len(stored) <= 60 and bool(stem)
                and type_.startswith(stem))

    mem_short = [t for t in mem_types if shortened(t)]
    ledger_short = [t for t in ledger_types if shortened(t)]
    if mem_short:
        issues.append(f"{label}: memory stores shortened 60-char type "
                      f"{short_type(mem_short[0])}")
    if ledger_short:
        issues.append(f"{label}: ledger stores shortened 60-char type "
                      f"{short_type(ledger_short[0])}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem_types_lens="
              f"{[len(t) for t in mem_types]!r}"
              f" ledger_types_lens={[len(t) for t in ledger_types]!r}"
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    return (f"{label}: type_len={len(type_)} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"stored_run_type_len="
            f"{len(run.get('type')) if isinstance(run.get('type'), str) else None} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} "
            f"mem_types_lens={[len(t) for t in mem_types]!r} "
            f"ledger_types_lens={[len(t) for t in ledger_types]!r} "
            f"shortened_60_in_memory={bool(mem_short)} "
            f"shortened_60_in_ledger={bool(ledger_short)} "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def valid64_collision_probe(checkout: Path, tmp: Path, label: str,
                            type_a: str, type_b: str) -> str:
    """Two valid 64-char types sharing a 60-char prefix stay distinct."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = _seed_two(home, type_a, type_b)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    runs = [r for r in (mem.get("runs") or []) if isinstance(r, dict)
            and r.get("kind") == NON_CI_KIND]
    stored = [r.get("type") for r in runs]
    if type_a not in stored:
        issues.append(f"{label}: valid 64-char type_a not kept in memory: "
                      f"{[short_type(t) for t in stored]!r}"[:300])
    if type_b not in stored:
        issues.append(f"{label}: valid 64-char type_b not kept in memory: "
                      f"{[short_type(t) for t in stored]!r}"[:300])
    if type_a[:60] in stored:
        issues.append(f"{label}: 60-char shortened prefix stored in memory")
    for run in runs:
        if run.get("type") in (type_a, type_b):
            if run.get("status") != "passed_verified":
                issues.append(f"{label}: valid run status="
                              f"{run.get('status')!r}, expected "
                              f"passed_verified")
            if run.get("passed") is not True:
                issues.append(f"{label}: valid run passed="
                              f"{run.get('passed')!r}, expected true")
    ledger = r64.ledger_path(home)
    ledger_types = (_collect_types(ledger.read_text(encoding="utf-8"))
                    if ledger.is_file() else [])
    if type_a not in ledger_types or type_b not in ledger_types:
        issues.append(f"{label}: ledger types lost or shortened: "
                      f"{[short_type(t) for t in ledger_types]!r}"[:400])
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} stored_lens="
              f"{[len(t) if isinstance(t, str) else None for t in stored]!r}"
              f" out={combined[-220:]!r}")
    return (f"{label}: type_a_len={len(type_a)} type_b_len={len(type_b)} "
            f"shared_prefix_len=60 rc={proc.returncode} "
            f"stored_memory_lens="
            f"{[len(t) if isinstance(t, str) else None for t in stored]!r} "
            f"distinct_memory={len(set(stored)) == len(stored)} "
            f"ledger_lens={[len(t) for t in ledger_types]!r} "
            f"distinct_ledger={len(set(ledger_types)) == len(ledger_types)} "
            f"both_kept_verified=True no_60_char_collision=True")


def overlong_collision_probe(checkout: Path, tmp: Path, label: str,
                             type_a: str, type_b: str) -> str:
    """Two overlong types sharing a 60-char prefix must not collide/cut."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = _seed_two(home, type_a, type_b)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw1)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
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
    mem_types = _collect_types(raw1)
    ledger = r64.ledger_path(home)
    ledger_types = (_collect_types(ledger.read_text(encoding="utf-8"))
                    if ledger.is_file() else [])
    if type_a[:60] in mem_types:
        issues.append(f"{label}: memory stores 60-char cut type")
    if type_a[:60] in ledger_types:
        issues.append(f"{label}: ledger stores 60-char cut type")
    runs = [r for r in (mem.get("runs") or []) if isinstance(r, dict)
            and r.get("kind") == NON_CI_KIND]
    if sum(1 for r in runs if r.get("type") == type_a[:60]) > 1:
        issues.append(f"{label}: two runs collide on 60-char cut type")
    stored_task_types = [r.get("type") for r in runs]
    if len(set(stored_task_types)) != len(stored_task_types):
        issues.append(f"{label}: stored task types collide: "
                      f"{[short_type(t) for t in stored_task_types]!r}"[:300])
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem_types_lens="
              f"{[len(t) for t in mem_types]!r}"
              f" ledger_types_lens={[len(t) for t in ledger_types]!r}"
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    return (f"{label}: type_a_len={len(type_a)} type_b_len={len(type_b)} "
            f"shared_prefix_len=60 rc=({proc.returncode},"
            f"{proc2.returncode}) successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} "
            f"stored_task_type_lens="
            f"{[len(t) if isinstance(t, str) else None for t in stored_task_types]!r} "
            f"mem_types_lens={[len(t) for t in mem_types]!r} "
            f"ledger_types_lens={[len(t) for t in ledger_types]!r} "
            f"collision=False idempotent_bytes={raw1 == raw2} "
            f"receipt_minted=False")


LEDGER_LOAD_SCRIPT = (
    "import json, sys\n"
    "from naroth_cli import selfdev\n"
    "home = sys.argv[1]\n"
    "ledger = selfdev._load_verified_ledger(home)\n"
    "types = [v.get('type') for v in ledger.values() "
    "if isinstance(v, dict)]\n"
    "print(json.dumps({'types': types}))\n"
)


def ledger_load_type_probe(checkout: Path, tmp: Path, label: str,
                           type_) -> str:
    """The ledger loader must keep a valid 64-char type in full."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
    rc, out = r68._run_driver(checkout, home, LEDGER_LOAD_SCRIPT,
                              str(home))
    issues = []
    loaded_types = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: driver rc={rc}: {out[-300:]!r}")
    else:
        try:
            loaded_types = json.loads(out.strip().splitlines()[-1])["types"]
        except Exception as exc:
            issues.append(f"{label}: could not parse driver output: {exc}")
    if type_ not in loaded_types:
        issues.append(f"{label}: ledger loader dropped or shortened valid "
                      f"64-char type: {[short_type(t) for t in loaded_types]!r}"[:300])
    base.need(not issues, "; ".join(issues) +
              f" | loaded_types_lens="
              f"{[len(t) if isinstance(t, str) else None for t in loaded_types]!r}")
    return (f"{label}: type_len={len(type_)} driver_rc={rc} "
            f"loaded_types_lens="
            f"{[len(t) if isinstance(t, str) else None for t in loaded_types]!r} "
            f"full_64_kept={type_ in loaded_types}")


CASES = []

# Re-bound round 67 rows (50).
for _variant in r67.WS_VARIANTS:
    CASES.append((f"W_load_{_variant[0]}",
                  bound(r67.make_ws_load(_variant))))
    CASES.append((f"W_fix_{_variant[0]}",
                  bound(r67.make_ws_fix(_variant))))
for _variant in r67.ENCODING_VARIANTS:
    CASES.append((f"E_fix_{_variant[0]}",
                  bound(r67.make_encoding_fix(_variant))))
for _variant in r67.CASINGS:
    CASES.append((f"G_load_{_variant[0]}",
                  bound(r66.make_g_load(_variant))))
    CASES.append((f"G_fix_{_variant[0]}",
                  bound(r66.make_g_fix(_variant))))
    CASES.append((f"G_nonci_{_variant[0]}",
                  bound(r66.make_g_nonci(_variant))))
CASES += [
    ("G_trim_load", bound(r66.case_g_trim_load)),
    ("G_trim_fix", bound(r66.case_g_trim_fix)),
    ("G_trim_nonci", bound(r66.case_g_trim_nonci)),
]
for _variant in r67.CASINGS:
    CASES.append((f"RB_K57_skillname_{_variant[0]}",
                  bound(r65.make_casing_skill_name_task(_variant))))
    CASES.append((f"RB_K57_ci_{_variant[0]}",
                  bound(r65.make_casing_ci(_variant))))
CASES += [
    ("RB_L1_forged_memory_alone_downgrade",
     bound(r64.case_l1_forged_memory_alone_downgrade)),
    ("RB_L3_forged_ci_receipt_plus_ledger_refused",
     bound(r64.case_l3_forged_ci_receipt_plus_ledger)),
]

# Re-bound round 68 rows, except the four dot/length rows replaced below.
_STRICT_REPLACED = {"P_long_type", "P_trailing_dot", "P_leading_dot",
                    "P_dotdot"}
_ROUND67_NAMES = {name for name, _ in CASES}
for _name, _fn in r68.CASES:
    if _name in _STRICT_REPLACED or _name in _ROUND67_NAMES:
        continue
    CASES.append((_name, bound(_fn)))

# Round 68 dot and length rows, now strict refusal.
CASES += [
    ("P_trailing_dot",
     bound(lambda checkout, tmp: strict_probe(
         checkout, tmp, "P_trailing_dot", "verify-ci."))),
    ("P_leading_dot",
     bound(lambda checkout, tmp: strict_probe(
         checkout, tmp, "P_leading_dot", ".verify-ci"))),
    ("P_dotdot",
     bound(lambda checkout, tmp: strict_probe(
         checkout, tmp, "P_dotdot", "verify..ci"))),
    ("P_long_type",
     bound(lambda checkout, tmp: strict_probe(
         checkout, tmp, "P_long_type", "a" * 20000))),
]

# New bad separator shapes.
for _label, _type in (
        ("B_trailing_dot", "verify-ci."),
        ("B_leading_dot", ".verify-ci"),
        ("B_doubled_dot", "verify..ci"),
        ("B_doubled_hyphen", "verify--ci"),
        ("B_doubled_underscore", "verify__ci"),
        ("B_leading_hyphen", "-verify-ci"),
        ("B_trailing_hyphen", "verify-ci-"),
        ("B_leading_underscore", "_verify-ci"),
        ("B_trailing_underscore", "verify-ci_")):
    CASES.append((_label,
                  bound(lambda checkout, tmp, _label=_label, _type=_type:
                        strict_probe(checkout, tmp, _label, _type))))

# New boundary and control-character rows.
for _label, _type in (
        ("P_65_type", "a" * 65),
        ("P_empty_type", ""),
        ("P_only_separators", "---..___"),
        ("P_mixed_case_verify_ci", "Verify-CI"),
        ("P_nul_implement_x", "implement\x00x"),
        ("P_nul_verify_ci_x", "verify-ci\x00x")):
    CASES.append((_label,
                  bound(lambda checkout, tmp, _label=_label, _type=_type:
                        strict_probe(checkout, tmp, _label, _type))))

# New fair rows: allowed types must keep the verified label.
CASES.append(("F_64_valid_type",
              bound(lambda checkout, tmp: allowed_probe(
                  checkout, tmp, "F_64_valid_type",
                  PREFIX60 + "WXYZ", expect_full=True))))
for _label, _type in (
        ("F_allowed_implement", "implement"),
        ("F_allowed_rename_function", "rename-function"),
        ("F_allowed_verify_ci", "verify_ci"),
        ("F_allowed_self_check", "self-check"),
        ("F_allowed_nav2_core", "nav2.core"),
        ("F_allowed_a_b_c_d", "a_b-c.d")):
    CASES.append((_label,
                  bound(lambda checkout, tmp, _label=_label, _type=_type:
                        allowed_probe(checkout, tmp, _label, _type))))

# Truncation and collision probes.
CASES += [
    ("T_long_no_shortened_type",
     bound(lambda checkout, tmp: long_no_shortened_probe(
         checkout, tmp, "T_long_no_shortened_type",
         PREFIX60 + "TAIL-12345"))),
    ("T_two_valid64_prefix_collision",
     bound(lambda checkout, tmp: valid64_collision_probe(
         checkout, tmp, "T_two_valid64_prefix_collision",
         PREFIX60_B + "AAAA", PREFIX60_B + "BBBB"))),
    ("T_two_overlong_prefix_collision",
     bound(lambda checkout, tmp: overlong_collision_probe(
         checkout, tmp, "T_two_overlong_prefix_collision",
         PREFIX60_C + "AAAAAA", PREFIX60_C + "BBBBBB"))),
    ("T_ledger_load_truncates_64_type",
     bound(lambda checkout, tmp: ledger_load_type_probe(
         checkout, tmp, "T_ledger_load_truncates_64_type",
         "e" * 60 + "WXYZ"))),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r69-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:03d}-{name}"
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
