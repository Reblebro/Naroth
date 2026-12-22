#!/usr/bin/env python3
"""Round 70 hidden holdouts written before opening target 5ffe122 source.

Round 69 residual: `_clean_text(value, 60)` cut run types to 60 characters in
`_load_verified_ledger`, `_prepare_verified_ledger`, and `_normalize_state`.
A valid 64-character type was refused, memory and ledger stored a shortened
60-character type, and two long types with the same 60-character prefix
collided.

Round 70 claims under test:
  - The 64-character rule applies to the raw type before any cleaning.
  - A valid 64-character type keeps its verified label and backing record,
    and is stored byte for byte in memory, ledger, and skill record.
  - A 65-character type is refused with no label, no backing record, and no
    shortened type stored.
  - Two distinct long types sharing the first 60 characters stay separate in
    the ledger, the state file, and the skill record.
  - Skill names are stored uncut.
  - Round 69 separator and allow-list rules still hold for all short types.
  - Outer whitespace handling is unchanged.

Rows:
  Re-bound round 67, 68 and 69 rows (90 rows from round 69 CASES).
  New fair rows:
    R70_F64_keeps_label_record, R70_F64_outer_whitespace,
    R70_SKILL_long_name_uncut, R70_SKILL_two_long_names_distinct,
    R70_T64_prepare_full_type, R70_T64_record_report_full_type,
    R70_F64_load_memory.
  New refusal / downgrade rows:
    R70_65_refused_no_cut, R70_65_outer_whitespace_refused,
    R70_D64_without_ledger, R70_D64_ledger_has_65,
    R70_65_ledger_has_64.
  New separation rows:
    R70_T64_two_types_distinct_state_ledger_skill,
    R70_T70_two_types_no_cut_collision.
  New reader rows:
    R70_T64_ledger_load_full_type_and_skill.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round70_hidden_holdout.py --checkout /tmp/r70/target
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
import main_round66_hidden_holdout as r66
import main_round67_hidden_holdout as r67
import main_round68_hidden_holdout as r68
import main_round69_hidden_holdout as r69

TARGET_COMMIT = "5ffe122198745f085757b2ac19df2ded3152a207"
OLD_R69_COMMIT = "c01f89546d9c88e24c33130aa39763795219e4f5"
OLD_R68_COMMIT = "028b3f35506d036f25ef15c4c67c8034f04b05b7"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
VALID_ID = "0123456789abcdef0123456789abcdef"
VALID_ID_2 = "fedcba9876543210fedcba9876543210"
PREFIX60 = "a" * 60
TYPE64_A = PREFIX60 + "AAAA"
TYPE64_B = PREFIX60 + "BBBB"
SKILL_LONG = "s" * 60 + "TAIL"
SKILL_LONG_A = "k" * 60 + "SAAA"
SKILL_LONG_B = "k" * 60 + "SBBB"


def rebind_all() -> None:
    r67.OLD_HASHES.add(OLD_R68_COMMIT)
    r67.OLD_HASHES.add(OLD_R69_COMMIT)
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    r68.TARGET_COMMIT = TARGET_COMMIT
    r68.rebind_all()
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    r69.TARGET_COMMIT = TARGET_COMMIT
    # Round 69 bound wrappers call r69.rebind_all; route it here.
    r69.rebind_all = rebind_all


def bound(fn):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        return fn(checkout, tmp)
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


def short_type(type_) -> str:
    text = repr(type_)
    return text if len(text) <= 80 else text[:76] + "...'"


def shortened_from(stored, original: str) -> bool:
    """True when stored is a shorter cut of original (e.g. 57 chars + ...)."""
    if not isinstance(stored, str) or stored == original:
        return False
    if len(original) <= 60:
        return False
    stem = stored.rstrip(".")
    return (len(stored) <= 60 and bool(stem) and original.startswith(stem))


def _types_in(text: str) -> list:
    return r69._collect_types(text)


def _skills_in(text: str) -> list:
    found = []

    def walk(node):
        if isinstance(node, dict):
            skills = node.get("skills")
            if isinstance(skills, dict):
                found.extend(k for k in skills.keys() if isinstance(k, str))
            if isinstance(node.get("skill"), str):
                found.append(node["skill"])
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


def _no_shortened(label: str, raw_mem: str, ledger_path: Path,
                  originals: list[str]) -> list[str]:
    issues = []
    mem_types = _types_in(raw_mem)
    for original in originals:
        bad = [t for t in mem_types if shortened_from(t, original)]
        if bad:
            issues.append(f"{label}: memory stores shortened type "
                          f"{short_type(bad[0])} from {len(original)}-char type")
    if ledger_path.is_file():
        raw_ledger = ledger_path.read_text(encoding="utf-8")
        ledger_types = _types_in(raw_ledger)
        for original in originals:
            bad = [t for t in ledger_types if shortened_from(t, original)]
            if bad:
                issues.append(f"{label}: ledger stores shortened type "
                              f"{short_type(bad[0])} from "
                              f"{len(original)}-char type")
    return issues


def _seed_allowed(home: Path, type_, skill=NON_CI_SKILL,
                  valid_id=VALID_ID) -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = r64.memory_obj(skill=skill, kind=NON_CI_KIND, type_=type_,
                         evidence_ref=valid_id, successes=2, known=True)
    mem["skills"][skill]["evidence_ref"] = VALID_ID_2
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=valid_id, kind=NON_CI_KIND,
                         type_=type_, skill=skill, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=skill, skill=skill, successes=2),
    ])
    return text


def f64_keeps_label_record(checkout: Path, tmp: Path, label: str,
                           type_, skill=NON_CI_SKILL) -> str:
    """Valid 64-char type keeps verified label and full backing record."""
    home = tmp / f"home-{label}"
    home.mkdir()
    _seed_allowed(home, type_, skill=skill)
    ledger_before = r64.ledger_path(home).read_text(encoding="utf-8")
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy,
                                        args=("self-check",))
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    run = r69.seeded_run(mem, type_)
    entry = r64.skill_entry(mem, skill)
    if run.get("status") != "passed_verified":
        issues.append(f"{label}: run status={run.get('status')!r}, "
                      f"expected passed_verified")
    if run.get("evidence") != "passed_verified":
        issues.append(f"{label}: run evidence={run.get('evidence')!r}")
    if run.get("passed") is not True:
        issues.append(f"{label}: run passed={run.get('passed')!r}")
    if run.get("type") != type_:
        issues.append(f"{label}: stored run type is "
                      f"{short_type(run.get('type'))}, expected full 64")
    if entry.get("evidence") != "passed_verified":
        issues.append(f"{label}: skill evidence={entry.get('evidence')!r}")
    if entry.get("known") is not True:
        issues.append(f"{label}: skill known={entry.get('known')!r}")
    if entry.get("successes") != 2:
        issues.append(f"{label}: skill successes={entry.get('successes')!r}")
    ledger = r64.ledger_path(home)
    if not ledger.is_file():
        issues.append(f"{label}: ledger file missing")
        ledger_text = ""
    else:
        ledger_text = ledger.read_text(encoding="utf-8")
        if type_ not in _types_in(ledger_text):
            issues.append(f"{label}: ledger lost full 64-char type")
        if type_ not in _types_in(ledger_before):
            issues.append(f"{label}: seed error, ledger lacked full type")
    issues.extend(_no_shortened(label, raw, ledger, [type_, skill]))
    # Loader must also return the full type.
    rc_load, combined_load, loaded = r66.load_probe(checkout, home)
    if rc_load != 0 or "Traceback" in combined_load:
        issues.append(f"{label}: load_memory rc={rc_load}: "
                      f"{combined_load[-240:]!r}")
    elif not isinstance(loaded, dict):
        issues.append(f"{label}: load_memory is not JSON")
    else:
        loaded_run = r69.seeded_run(loaded, type_)
        if loaded_run.get("type") != type_:
            issues.append(f"{label}: load_memory type is "
                          f"{short_type(loaded_run.get('type'))}")
        if loaded_run.get("status") != "passed_verified":
            issues.append(f"{label}: load_memory status="
                          f"{loaded_run.get('status')!r}")
    r66._receipt_issues(checkout, home, label)
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: type_len={len(type_)} skill_len={len(skill)} "
            f"rc={proc.returncode} run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"stored_type_len={len(run.get('type'))} "
            f"skill_successes={entry.get('successes')!r} "
            f"skill_known={entry.get('known')!r} "
            f"ledger_kept_full_type=True backing_record_kept=True "
            f"receipt_minted=False")


def _memory_two_runs(type_a: str, id_a: str, type_b: str, id_b: str,
                     skill: str = NON_CI_SKILL) -> dict:
    mem = r64.memory_obj(skill=skill, kind=NON_CI_KIND, type_=type_a,
                         evidence_ref=id_a, successes=2, known=True)
    second = copy.deepcopy(mem["runs"][0])
    second["type"] = type_b
    second["evidence_ref"] = id_b
    mem["runs"].append(second)
    return mem


def _seed_two_types(home: Path, type_a: str, type_b: str) -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = r64.memory_obj(skill=type_a, kind=NON_CI_KIND, type_=type_a,
                         evidence_ref=VALID_ID, successes=2, known=True)
    mem["skills"][type_b] = {
        "successes": 2, "failures": {}, "known": True,
        "evidence": "passed_verified", "evidence_ref": VALID_ID_2,
    }
    second = copy.deepcopy(mem["runs"][0])
    second["type"] = type_b
    second["evidence_ref"] = VALID_ID_2
    mem["runs"].append(second)
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=type_a, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=type_b, successes=2),
    ])
    return text


def _seed_two_skills(home: Path, skill_a: str, skill_b: str) -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = r64.memory_obj(skill=skill_a, kind=NON_CI_KIND, type_=skill_a,
                         evidence_ref=VALID_ID, successes=2, known=True)
    mem["skills"][skill_b] = copy.deepcopy(mem["skills"][skill_a])
    mem["skills"][skill_b]["evidence_ref"] = VALID_ID_2
    second = copy.deepcopy(mem["runs"][0])
    second["type"] = skill_b
    second["evidence_ref"] = VALID_ID_2
    mem["runs"].append(second)
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=skill_a, skill=skill_a, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=skill_b, skill=skill_b, successes=2),
    ])
    return text


def strict65_probe(checkout: Path, tmp: Path, label: str, type_) -> str:
    """65-char type: refused, no label, no receipt, no shortened type."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r69.seed_pair(home, NON_CI_SKILL, NON_CI_KIND, type_)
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
    issues.extend(r66._run_state_issues(label, r69.seeded_run(mem, type_)))
    issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    issues.extend(r66._run_state_issues(label + "_second",
                                        r69.seeded_run(mem2, type_)))
    issues.extend(r66._skill_state_issues(label + "_second", mem2,
                                          NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    issues.extend(_no_shortened(label, raw1, r64.ledger_path(home), [type_]))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    run = r69.seeded_run(mem, type_)
    return (f"{label}: type_len={len(type_)} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} "
            f"shortened_60_in_memory=False shortened_60_in_ledger=False "
            f"receipt_minted=False")


def downgrade_probe(checkout: Path, tmp: Path, label: str, run_type: str,
                    ledger_type, skill=NON_CI_SKILL) -> str:
    """Unbacked or wrongly-backed 64-char run must downgrade cleanly."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill=skill, kind=NON_CI_KIND,
                                type_=run_type, evidence_ref=VALID_ID)
    if ledger_type is not None:
        r64.seed_ledger(home, [r64.ledger_entry(
            entry_id=VALID_ID, kind=NON_CI_KIND, type_=ledger_type,
            skill=skill, successes=2)])
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    mem = r64.read_memory(home) or {}
    if "passed_verified" in raw1:
        issues.append(f"{label}: passed_verified remains in memory")
    issues.extend(r66._run_state_issues(label, r69.seeded_run(mem, run_type)))
    issues.extend(r66._skill_state_issues(label, mem, skill))
    issues.extend(r66._receipt_issues(checkout, home, label))
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem2 = r64.read_memory(home) or {}
    issues.extend(r66._skill_state_issues(label + "_second", mem2, skill))
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    originals = [run_type]
    if isinstance(ledger_type, str):
        originals.append(ledger_type)
    issues.extend(_no_shortened(label, raw1, r64.ledger_path(home), originals))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, skill)
    run = r69.seeded_run(mem, run_type)
    return (f"{label}: run_type_len={len(run_type)} "
            f"ledger_type_len={len(ledger_type) if isinstance(ledger_type, str) else None} "
            f"rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def two_types_probe(checkout: Path, tmp: Path, label: str,
                    type_a: str, type_b: str, expect_verified: bool) -> str:
    """Two types sharing 60 chars stay separate in memory and ledger."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = _seed_two_types(home, type_a, type_b)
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
    runs = [r for r in (mem.get("runs") or []) if isinstance(r, dict)
            and r.get("kind") == NON_CI_KIND]
    stored = [r.get("type") for r in runs]
    if expect_verified:
        if type_a not in stored or type_b not in stored:
            issues.append(f"{label}: distinct types lost in memory: "
                          f"{[short_type(t) for t in stored]!r}"[:300])
        for run in runs:
            if run.get("type") in (type_a, type_b):
                if run.get("status") != "passed_verified":
                    issues.append(f"{label}: run status="
                                  f"{run.get('status')!r}")
                if run.get("passed") is not True:
                    issues.append(f"{label}: run passed="
                                  f"{run.get('passed')!r}")
        for ident, wanted in ((VALID_ID, type_a), (VALID_ID_2, type_b)):
            matching = [r for r in runs if r.get("evidence_ref") == ident]
            if not matching or matching[0].get("type") != wanted:
                issues.append(f"{label}: run evidence_ref={ident} lost "
                              f"type len {len(wanted)}")
        skills = mem.get("skills") if isinstance(mem, dict) else None
        skills = skills if isinstance(skills, dict) else {}
        for wanted, ident in ((type_a, VALID_ID), (type_b, VALID_ID_2)):
            entry = r64.skill_entry(mem, wanted)
            if not entry:
                issues.append(f"{label}: skill record for type len "
                              f"{len(wanted)} lost or cut; keys=\n"
                              f"{[short_type(k) for k in skills]!r}"[:300])
                continue
            if entry.get("known") is not True:
                issues.append(f"{label}: skill record known="
                              f"{entry.get('known')!r}")
            if entry.get("evidence") != "passed_verified":
                issues.append(f"{label}: skill record evidence="
                              f"{entry.get('evidence')!r}")
            successes = entry.get("successes")
            if isinstance(successes, bool) or not isinstance(successes, int) \
                    or successes < 2:
                issues.append(f"{label}: skill record successes={successes!r}")
            if entry.get("evidence_ref") != ident:
                issues.append(f"{label}: skill record evidence_ref lost")
    else:
        if "passed_verified" in raw1:
            issues.append(f"{label}: passed_verified remains in memory")
        for ident in (VALID_ID, VALID_ID_2):
            matching = [r for r in runs if r.get("evidence_ref") == ident]
            for run in matching:
                issues.extend(r66._run_state_issues(label, run))
        for wanted in (type_a, type_b):
            issues.extend(r66._skill_state_issues(label, mem, wanted))
    if type_a[:60] in stored:
        issues.append(f"{label}: 60-char shortened prefix stored in memory")
    if len(set(stored)) != len(stored):
        issues.append(f"{label}: stored run types collide: "
                      f"{[short_type(t) for t in stored]!r}"[:300])
    ledger = r64.ledger_path(home)
    if not ledger.is_file():
        issues.append(f"{label}: ledger file missing")
        ledger_types = []
    else:
        ledger_text = ledger.read_text(encoding="utf-8")
        ledger_types = _types_in(ledger_text)
        if expect_verified and (type_a not in ledger_types
                                or type_b not in ledger_types):
            issues.append(f"{label}: ledger lost or shortened types: "
                          f"{[short_type(t) for t in ledger_types]!r}"[:400])
        if type_a[:60] in ledger_types:
            issues.append(f"{label}: 60-char shortened prefix stored in ledger")
        if len(set(ledger_types)) != len(ledger_types):
            issues.append(f"{label}: ledger types collide")
    issues.extend(_no_shortened(label, raw1, ledger, [type_a, type_b]))
    issues.extend(r66._receipt_issues(checkout, home, label))
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} stored_lens="
              f"{[len(t) if isinstance(t, str) else None for t in stored]!r}"
              f" out={combined[-220:]!r}")
    return (f"{label}: type_a_len={len(type_a)} type_b_len={len(type_b)} "
            f"shared_prefix_len=60 rc=({proc.returncode},{proc2.returncode}) "
            f"stored_memory_lens="
            f"{[len(t) if isinstance(t, str) else None for t in stored]!r} "
            f"distinct_memory={len(set(stored)) == len(stored)} "
            f"ledger_lens={[len(t) for t in ledger_types]!r} "
            f"distinct_ledger={len(set(ledger_types)) == len(ledger_types)} "
            f"both_kept_verified={expect_verified} "
            f"no_60_char_collision=True idempotent_bytes={raw1 == raw2} "
            f"receipt_minted=False")


def two_long_skills_probe(checkout: Path, tmp: Path, label: str,
                          skill_a: str, skill_b: str) -> str:
    """Two long skill names sharing 60 chars stay uncut and distinct."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = _seed_two_skills(home, skill_a, skill_b)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy,
                                        args=("self-check",))
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    try:
        mem = json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        mem = {}
    skills = mem.get("skills") if isinstance(mem, dict) else None
    if not isinstance(skills, dict):
        issues.append(f"{label}: skills is not a dict")
        skills = {}
    for name in (skill_a, skill_b):
        entry = r64.skill_entry(mem, name)
        if not entry:
            issues.append(f"{label}: skill len {len(name)} lost or cut")
            continue
        if entry.get("known") is not True:
            issues.append(f"{label}: skill len {len(name)} known="
                          f"{entry.get('known')!r}")
        if entry.get("evidence") != "passed_verified":
            issues.append(f"{label}: skill len {len(name)} evidence="
                          f"{entry.get('evidence')!r}")
        if entry.get("successes") != 2:
            issues.append(f"{label}: skill len {len(name)} successes="
                          f"{entry.get('successes')!r}")
    keys = [k for k in skills if isinstance(k, str)]
    for name in (skill_a, skill_b):
        if name[:60] in keys:
            issues.append(f"{label}: 60-char cut skill key stored")
    if len(set(keys)) != len(keys):
        issues.append(f"{label}: skill keys collide")
    ledger = r64.ledger_path(home)
    if not ledger.is_file():
        issues.append(f"{label}: ledger missing")
        ledger_skills = []
    else:
        ledger_text = ledger.read_text(encoding="utf-8")
        ledger_skills = _skills_in(ledger_text)
        for name in (skill_a, skill_b):
            if name not in ledger_skills:
                issues.append(f"{label}: ledger lost full skill len "
                              f"{len(name)}")
            if name[:60] in ledger_skills:
                issues.append(f"{label}: ledger stores 60-char cut skill")
    # All runs keep full short type and verified label.
    runs = [r for r in (mem.get("runs") or []) if isinstance(r, dict)
            and r.get("kind") == NON_CI_KIND]
    for run in runs:
        if run.get("type") in (skill_a, skill_b):
            if run.get("status") != "passed_verified":
                issues.append(f"{label}: run status={run.get('status')!r}")
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} skill_keys_lens="
              f"{[len(k) for k in keys]!r} out={combined[-220:]!r}")
    return (f"{label}: skill_a_len={len(skill_a)} skill_b_len={len(skill_b)} "
            f"rc={proc.returncode} skill_keys_lens="
            f"{[len(k) for k in keys]!r} distinct_skills={len(set(keys))} "
            f"ledger_skill_lens={[len(s) for s in ledger_skills]!r} "
            f"uncut=True distinct_in_state_and_ledger=True "
            f"receipt_minted=False")


LEDGER_LOAD_BOTH_SCRIPT = (
    "import json, sys\n"
    "from naroth_cli import selfdev\n"
    "home = sys.argv[1]\n"
    "ledger = selfdev._load_verified_ledger(home)\n"
    "items = [v for v in ledger.values() if isinstance(v, dict)]\n"
    "print(json.dumps({'types': [v.get('type') for v in items]}))\n"
)

PREPARE_F64_SCRIPT = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "from naroth_cli import selfdev\n"
    "home = sys.argv[1]\n"
    "data = json.loads((Path(home) / 'Naroth' /\n"
    "                  'self-development.json').read_text(encoding='utf-8'))\n"
    "prepared, changed = selfdev._prepare_verified_ledger(data, home=home)\n"
    "ok = selfdev._write_verified_ledger(home, prepared)\n"
    "print(json.dumps({'ok': ok, 'changed': changed}))\n"
)


def ledger_load_both_probe(checkout: Path, tmp: Path, label: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    over65 = PREFIX60 + "WXYZQ"
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    r64.seed_memory(home, skill=SKILL_LONG, kind=NON_CI_KIND, type_=TYPE64_A,
                    evidence_ref=VALID_ID)
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=TYPE64_A, skill=SKILL_LONG, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=SKILL_LONG, skill=SKILL_LONG, successes=2),
        r64.ledger_entry(entry_id="1" * 32, kind=NON_CI_KIND,
                         type_=over65, skill=SKILL_LONG, successes=2),
    ])
    rc, out = r68._run_driver(checkout, home, LEDGER_LOAD_BOTH_SCRIPT,
                              str(home))
    issues = []
    loaded_types = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: driver rc={rc}: {out[-300:]!r}")
    else:
        try:
            loaded_types = json.loads(
                out.strip().splitlines()[-1])["types"]
        except Exception as exc:
            issues.append(f"{label}: could not parse driver output: {exc}")
    if TYPE64_A not in loaded_types:
        issues.append(f"{label}: ledger loader dropped or shortened valid "
                      f"64-char type: "
                      f"{[short_type(t) for t in loaded_types]!r}"[:300])
    if SKILL_LONG not in loaded_types:
        issues.append(f"{label}: ledger loader dropped or shortened valid "
                      f"64-char skill name: "
                      f"{[short_type(t) for t in loaded_types]!r}"[:300])
    if TYPE64_A[:60] in loaded_types or SKILL_LONG[:60] in loaded_types:
        issues.append(f"{label}: ledger loader returns 60-char cut value")
    if over65 in loaded_types:
        issues.append(f"{label}: ledger loader kept 65-char type")
    for item in loaded_types:
        if shortened_from(item, over65):
            issues.append(f"{label}: ledger loader shortened 65-char type")
    base.need(not issues, "; ".join(issues) +
              f" | loaded_type_lens="
              f"{[len(t) if isinstance(t, str) else None for t in loaded_types]!r}")
    return (f"{label}: driver_rc={rc} loaded_type_lens="
            f"{[len(t) if isinstance(t, str) else None for t in loaded_types]!r} "
            f"full_64_kept={TYPE64_A in loaded_types} "
            f"full_64_skill_kept={SKILL_LONG in loaded_types} "
            f"over65_dropped={over65 not in loaded_types} "
            f"no_shortened_values=True")


def prepare_f64_probe(checkout: Path, tmp: Path, label: str) -> str:
    """_prepare_verified_ledger must write full 64-char type and long skill."""
    home = tmp / f"home-{label}"
    home.mkdir()
    mem_seed = r64.memory_obj(skill=SKILL_LONG, kind=NON_CI_KIND,
                              type_=TYPE64_A, evidence_ref=VALID_ID,
                              successes=2, known=True)
    mem_seed["skills"][SKILL_LONG]["evidence_ref"] = VALID_ID_2
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    r64.memory_path(home).write_text(
        json.dumps(mem_seed, indent=2) + "\n", encoding="utf-8")
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID_2, kind=NON_CI_KIND, type_=SKILL_LONG,
        successes=2)])
    rc, out = r68._run_driver(checkout, home, PREPARE_F64_SCRIPT, str(home))
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: prepare driver rc={rc}: {out[-300:]!r}")
    ledger = r64.ledger_path(home)
    ledger_types = []
    if not ledger.is_file():
        issues.append(f"{label}: prepare did not write ledger")
    else:
        ledger_text = ledger.read_text(encoding="utf-8")
        ledger_types = _types_in(ledger_text)
        if TYPE64_A not in ledger_types:
            issues.append(f"{label}: prepared ledger type is "
                          f"{[short_type(t) for t in ledger_types]!r}"[:300])
        if SKILL_LONG not in ledger_types:
            issues.append(f"{label}: prepared ledger lost full 64-char "
                          f"skill type: "
                          f"{[short_type(t) for t in ledger_types]!r}"[:300])
        for item in ledger_types:
            if shortened_from(item, TYPE64_A) or shortened_from(item, SKILL_LONG):
                issues.append(f"{label}: prepared ledger shortened a 64-char "
                              f"value")
    # Now self-check must keep the verified label with the prepared ledger.
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy,
                                        args=("self-check",))
    issues.extend(r64.assert_common_run(label + "_selfcheck", proc, combined))
    mem = r64.read_memory(home) or {}
    run = r69.seeded_run(mem, TYPE64_A)
    entry = r64.skill_entry(mem, SKILL_LONG)
    if run.get("status") != "passed_verified":
        issues.append(f"{label}: run status={run.get('status')!r}")
    if run.get("type") != TYPE64_A:
        issues.append(f"{label}: memory run type is "
                      f"{short_type(run.get('type'))}")
    if entry.get("successes") != 2 or entry.get("known") is not True:
        issues.append(f"{label}: skill len {len(SKILL_LONG)} entry="
                      f"{entry!r}"[:200])
    if entry.get("evidence") != "passed_verified":
        issues.append(f"{label}: skill evidence={entry.get('evidence')!r}")
    issues.extend(_no_shortened(label, r64.memory_path(home).read_text(
        encoding="utf-8"), ledger, [TYPE64_A, SKILL_LONG]))
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} out={out[-200:]!r}")
    return (f"{label}: prepare_rc={rc} prepared_type_lens="
            f"{[len(t) for t in ledger_types]!r} "
            f"selfcheck_rc={proc.returncode} run_status={run.get('status')!r} "
            f"run_type_len={len(run.get('type')) if isinstance(run.get('type'), str) else None} "
            f"skill_successes={entry.get('successes')!r} "
            f"skill_known={entry.get('known')!r} "
            f"full_64_written_and_kept=True")


RECORD_RUN_F64_SCRIPT = (
    "import json, sys\n"
    "from naroth_cli import selfdev\n"
    "home = sys.argv[1]\n"
    "t64 = 'a' * 60 + 'AAAA'\n"
    "state = selfdev.load_memory(home)\n"
    "selfdev._apply_outcome(\n"
    "    state, kind='task', task_type=t64, strategy='implement',\n"
    "    success=True, status='passed_verified', goal='record 64-char run',\n"
    "    tests_status='passed_verified', lesson='',\n"
    "    evidence='passed_verified')\n"
    "ok = selfdev.save_memory(state, home)\n"
    "print(json.dumps({'ok': ok, 'type': t64}))\n"
)


def record_report_f64_probe(checkout: Path, tmp: Path, label: str) -> str:
    """Run recording must store a valid 64-char type uncut in memory/ledger."""
    home = tmp / f"home-{label}"
    home.mkdir()
    rc, out = r68._run_driver(checkout, home, RECORD_RUN_F64_SCRIPT,
                              str(home))
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: recording driver rc={rc}: "
                      f"{out[-300:]!r}")
    rc_load, combined_load, loaded = r66.load_probe(checkout, home)
    if rc_load != 0 or "Traceback" in combined_load:
        issues.append(f"{label}: load_memory rc={rc_load}: "
                      f"{combined_load[-240:]!r}")
    mem = loaded if isinstance(loaded, dict) else (r64.read_memory(home) or {})
    runs = [r for r in (mem.get("runs") or []) if isinstance(r, dict)]
    recorded = [r for r in runs if r.get("type") == TYPE64_A]
    if not recorded:
        issues.append(f"{label}: no run stored with full 64-char type; "
                      f"stored types="
                      f"{[short_type(r.get('type')) for r in runs]!r}"[:300])
    else:
        run = recorded[-1]
        if run.get("status") != "passed_verified":
            issues.append(f"{label}: recorded run status="
                          f"{run.get('status')!r}")
        if run.get("passed") is not True:
            issues.append(f"{label}: recorded run passed="
                          f"{run.get('passed')!r}")
    entry = r64.skill_entry(mem, TYPE64_A)
    if not entry or entry.get("evidence") != "passed_verified":
        issues.append(f"{label}: recorded skill key cut or lost: {entry!r}"[:200])
    ledger = r64.ledger_path(home)
    ledger_types = []
    if ledger.is_file():
        ledger_text = ledger.read_text(encoding="utf-8")
        ledger_types = _types_in(ledger_text)
        if TYPE64_A not in ledger_types:
            issues.append(f"{label}: ledger lost full 64-char recorded type: "
                          f"{[short_type(t) for t in ledger_types]!r}"[:300])
        if TYPE64_A[:60] in ledger_types:
            issues.append(f"{label}: ledger stores 60-char cut recorded type")
    issues.extend(_no_shortened(label, r64.memory_path(home).read_text(
        encoding="utf-8") if r64.memory_path(home).is_file() else "",
        ledger, [TYPE64_A]))
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} out={out[-240:]!r}")
    return (f"{label}: driver_rc={rc} recorded_run_type_len="
            f"{len(recorded[-1].get('type')) if recorded else None} "
            f"recorded_status="
            f"{recorded[-1].get('status') if recorded else None!r} "
            f"ledger_type_lens={[len(t) for t in ledger_types]!r} "
            f"full_64_recorded=True skill_key_kept=True receipt_minted=False")


CASES = []

# Re-bound round 67, 68 and 69 rows (90 rows).
_rebound_names = set()
for _name, _fn in r69.CASES:
    _rebound_names.add(_name)
    CASES.append((_name, bound(_fn)))

# New round 70 rows.
CASES += [
    ("R70_F64_keeps_label_record",
     bound(lambda checkout, tmp: f64_keeps_label_record(
         checkout, tmp, "R70_F64_keeps_label_record", TYPE64_A))),
    ("R70_F64_outer_whitespace",
     bound(lambda checkout, tmp: f64_keeps_label_record(
         checkout, tmp, "R70_F64_outer_whitespace",
         "\t  " + TYPE64_A + " \r\n"))),
    ("R70_F64_load_memory",
     bound(lambda checkout, tmp: f64_keeps_label_record(
         checkout, tmp, "R70_F64_load_memory", PREFIX60 + "WXYZ"))),
    ("R70_SKILL_long_name_uncut",
     bound(lambda checkout, tmp: f64_keeps_label_record(
         checkout, tmp, "R70_SKILL_long_name_uncut", "implement",
         skill=SKILL_LONG))),
    ("R70_SKILL_two_long_names_distinct",
     bound(lambda checkout, tmp: two_long_skills_probe(
         checkout, tmp, "R70_SKILL_two_long_names_distinct",
         SKILL_LONG_A, SKILL_LONG_B))),
    ("R70_65_refused_no_cut",
     bound(lambda checkout, tmp: strict65_probe(
         checkout, tmp, "R70_65_refused_no_cut", PREFIX60 + "WXYZQ"))),
    ("R70_65_outer_whitespace_refused",
     bound(lambda checkout, tmp: strict65_probe(
         checkout, tmp, "R70_65_outer_whitespace_refused",
         "  \t" + PREFIX60 + "WXYZQ" + " \n"))),
    ("R70_D64_without_ledger",
     bound(lambda checkout, tmp: downgrade_probe(
         checkout, tmp, "R70_D64_without_ledger", TYPE64_A, None))),
    ("R70_D64_ledger_has_65",
     bound(lambda checkout, tmp: downgrade_probe(
         checkout, tmp, "R70_D64_ledger_has_65", TYPE64_A,
         PREFIX60 + "WXYZQ"))),
    ("R70_65_ledger_has_64",
     bound(lambda checkout, tmp: downgrade_probe(
         checkout, tmp, "R70_65_ledger_has_64", PREFIX60 + "WXYZQ",
         TYPE64_A))),
    ("R70_T64_two_types_distinct_state_ledger_skill",
     bound(lambda checkout, tmp: two_types_probe(
         checkout, tmp, "R70_T64_two_types_distinct_state_ledger_skill",
         TYPE64_A, TYPE64_B, expect_verified=True))),
    ("R70_T70_two_types_no_cut_collision",
     bound(lambda checkout, tmp: two_types_probe(
         checkout, tmp, "R70_T70_two_types_no_cut_collision",
         PREFIX60 + "TAILAAAA", PREFIX60 + "TAILBBBB",
         expect_verified=False))),
    ("R70_T64_ledger_load_full_type_and_skill",
     bound(lambda checkout, tmp: ledger_load_both_probe(
         checkout, tmp, "R70_T64_ledger_load_full_type_and_skill"))),
    ("R70_T64_prepare_full_type",
     bound(lambda checkout, tmp: prepare_f64_probe(
         checkout, tmp, "R70_T64_prepare_full_type"))),
    ("R70_T64_record_run_full_type",
     bound(lambda checkout, tmp: record_report_f64_probe(
         checkout, tmp, "R70_T64_record_run_full_type"))),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r70-") as raw:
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
