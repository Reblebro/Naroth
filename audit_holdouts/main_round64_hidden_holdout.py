#!/usr/bin/env python3
"""Round 64 hidden holdouts written before opening target 1b8950a source.

Claim under test: a passed_verified label in ~/Naroth/self-development.json
needs a CLI-written backing record in ~/Naroth/verified-evidence.json.

Rows:
L. Fresh HOME self-check --fix probes:
   - L1 forged memory alone is downgraded to passed_unverified, successes 0,
     known false, passed false, written back and idempotent.
   - L2 forged memory plus hand-written correctly shaped ledger for a
     non-CI skill: record whether it stays promoted (combined-file limit).
   - L3 forged CI receipt plus forged matching ledger is refused.
   - L4-L17 malformed ledgers, re-upgrade, mtime order, race, exit code and
     repair checks.
CI. Boundary rows for ci-verification.json and ledger kind for verify-ci:
    verified true/false, commit case/whitespace/length, wrong kind, oversize,
    mode 0644, symlink, ledger kind swap.
D. Workflow help/doc wording and backing-record limit wording.
REG. Full round 63 holdout suite re-bound to the new commit (verify-ci matrix,
     apply rule, label split, in-band sentence, SUP3/GC1, rounds 60/61/62).

The ledger schema fixture constants below were written from the stated claim
(type-independent, per-pass id, kind/type link, skill name and success count,
version). Only fixture key names may be adjusted after reading target source;
no assertion may be weakened.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round64_hidden_holdout.py --checkout /tmp/r64/target
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round51_one_shot_holdout as r51
import main_selfdev_hidden_holdout as hsd
import main_round57_hidden_holdout as r57
import main_round59_hidden_holdout as r59
import main_round60_hidden_holdout as r60
import main_round61_hidden_holdout as r61
import main_round63_hidden_holdout as r63

TARGET_COMMIT = "1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9"
WRONG_COMMIT = "0400fb7e77a1ee729ac1b33057887edb74a63864"
WORKFLOW = ".github/workflows/naroth-cli.yml"
WORKFLOW_NAME = "naroth-cli"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
NON_CI_TYPE = NON_CI_SKILL
VALID_ID = "0123456789abcdef0123456789abcdef"

# Ledger fixture constants from target 1b8950a source.
LEDGER_NAME = "verified-evidence.json"
LEDGER_TOP_KEY = "receipts"
LEDGER_VERSION = 1


# ----------------------------------------------------------------------
# Fixture helpers
# ----------------------------------------------------------------------
def ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND, type_=NON_CI_TYPE,
                 skill=None, successes=2, passed=True,
                 commit=TARGET_COMMIT, **extra) -> dict:
    entry = {
        "id": entry_id,
        "kind": kind,
        "type": type_,
        "status": "passed_verified",
        "passed": passed,
        "commit": commit,
        "at": "2026-12-21T00:00:00Z",
    }
    if skill is not None:
        entry["skill"] = skill
    if successes is not None:
        entry["successes"] = successes
    entry.update(extra)
    return entry


def ledger_doc(entries, version=LEDGER_VERSION):
    return {"version": version,
            LEDGER_TOP_KEY: {entry["id"]: entry for entry in entries}}


def memory_obj(skill=NON_CI_SKILL, kind=NON_CI_KIND, type_=NON_CI_TYPE,
               evidence_ref=VALID_ID, successes=2, known=True,
               status="passed_verified", include_ref=True) -> dict:
    skill_entry = {
        "successes": successes,
        "failures": {},
        "known": known,
        "evidence": status,
    }
    if include_ref and evidence_ref is not None:
        skill_entry["evidence_ref"] = evidence_ref
    run = {
        "kind": kind,
        "type": type_,
        "status": status,
        "evidence": status,
        "passed": status == "passed_verified",
        "commit": TARGET_COMMIT,
    }
    if include_ref and evidence_ref is not None:
        run["evidence_ref"] = evidence_ref
    return {
        "version": 1,
        "skills": {skill: skill_entry},
        "runs": [run],
        "failures": {},
    }


def forged_ci_receipt(verified=True, commit=TARGET_COMMIT,
                      kind="verify-ci", type_="verify-ci", **extra) -> dict:
    receipt = {
        "status": "passed_verified",
        "label": "passed_verified",
        "evidence": "passed_verified",
        "result": "PASSED_VERIFIED",
        "verified": verified,
        "authenticated": verified,
        "commit": commit,
        "workflow": WORKFLOW,
        "conclusion": "success",
        "kind": kind,
        "type": type_,
        "checked_at": "2026-12-21T00:00:00Z",
        "source": "handwritten",
    }
    receipt.update(extra)
    return receipt


def naroth_dir(home: Path) -> Path:
    return home / "Naroth"


def memory_path(home: Path) -> Path:
    return naroth_dir(home) / "self-development.json"


def ledger_path(home: Path) -> Path:
    return naroth_dir(home) / LEDGER_NAME


def receipt_path(home: Path) -> Path:
    return naroth_dir(home) / "ci-verification.json"


def seed_memory(home: Path, **kwargs) -> str:
    naroth_dir(home).mkdir(parents=True, exist_ok=True)
    text = json.dumps(memory_obj(**kwargs), indent=2) + "\n"
    memory_path(home).write_text(text, encoding="utf-8")
    return text


def seed_ledger(home: Path, entries, version=LEDGER_VERSION, mode=0o600):
    naroth_dir(home).mkdir(parents=True, exist_ok=True)
    path = ledger_path(home)
    if path.exists() or path.is_symlink():
        path.unlink()
    path.write_text(json.dumps(ledger_doc(entries, version), indent=2) + "\n",
                    encoding="utf-8")
    os.chmod(path, mode)
    return path


def seed_receipt(home: Path, receipt=None):
    naroth_dir(home).mkdir(parents=True, exist_ok=True)
    if receipt is None:
        receipt = forged_ci_receipt()
    receipt_path(home).write_text(json.dumps(receipt, indent=2) + "\n",
                                  encoding="utf-8")
    os.chmod(receipt_path(home), 0o600)
    return receipt_path(home)


def run_self_check(checkout: Path, home: Path, copy: Path,
                   args=("self-check", "--fix")):
    proc, combined = r63.run_selfdev(checkout, home,
                                     copy.parent, copy, args=args)
    return proc, combined


def make_copy(checkout: Path, tmp: Path, label: str) -> Path:
    return r59.make_selfdev_copy(checkout, tmp, f"copy-{label}",
                                 r63.GAP_CLIP_TESTS)


def read_memory(home: Path):
    try:
        return json.loads(memory_path(home).read_text(encoding="utf-8"))
    except Exception:
        return None


def skill_entry(mem, skill):
    if not isinstance(mem, dict):
        return {}
    skills = mem.get("skills")
    if not isinstance(skills, dict):
        return {}
    item = skills.get(skill)
    return item if isinstance(item, dict) else {}


def run_entry(mem, skill=None):
    if not isinstance(mem, dict):
        return {}
    runs = mem.get("runs")
    if not isinstance(runs, list):
        return {}
    for item in reversed(runs):
        if isinstance(item, dict):
            return item
    return {}


def positive_skill_labels(mem) -> list[str]:
    return r63.json_positive_skills(mem)


def assert_cleaned(home: Path, label: str, skill, *, allow_successes=0,
                   seed_text: str | None = None,
                   allow_run_verified=False) -> tuple[str, list[str]]:
    issues = []
    mem = read_memory(home)
    if mem is None:
        issues.append(f"{label}: memory is not valid JSON")
        return "", issues
    entry = skill_entry(mem, skill)
    successes = entry.get("successes")
    known = entry.get("known")
    if isinstance(successes, bool) or not isinstance(successes, int):
        issues.append(f"{label}: skill successes={successes!r}")
    elif successes > allow_successes:
        issues.append(f"{label}: skill successes={successes}, expected <= {allow_successes}")
    if known is True:
        issues.append(f"{label}: skill known=true")
    raw = memory_path(home).read_text(encoding="utf-8")
    if allow_run_verified:
        # The run record may stay backed by a valid ledger run entry while
        # only the skill backing is being tested.  The skill must downgrade.
        if entry.get("evidence") == "passed_verified":
            issues.append(f"{label}: skill evidence still passed_verified")
    else:
        run = run_entry(mem)
        if run.get("passed") is True:
            issues.append(f"{label}: run passed=true")
        if "passed_verified" in raw:
            issues.append(f"{label}: passed_verified literal remains in memory")
    if seed_text is not None and raw == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    return raw, issues


def assert_common_run(label: str, proc, combined: str) -> list[str]:
    issues = []
    if proc.returncode != 0:
        issues.append(f"{label}: rc={proc.returncode}, expected 0")
    if "Traceback" in combined:
        issues.append(f"{label}: Traceback in output: {combined[-260:]!r}")
    if "\x1b" in combined:
        issues.append(f"{label}: ANSI escape in output")
    return issues


def assert_no_known_claim(combined: str, skill: str, issues: list[str],
                          label: str):
    low = combined.lower()
    if f"{skill} (2 passes)" in low:
        issues.append(f"{label}: output claims known skill: {combined[-220:]!r}")
    if "known skills" in low and "none" not in low:
        issues.append(f"{label}: output lists known skills: {combined[-220:]!r}")


def ledger_attack_row(checkout: Path, tmp: Path, label: str,
                      mutate_ledger, *, skill=NON_CI_SKILL,
                      kind=NON_CI_KIND, type_=NON_CI_TYPE,
                      allow_successes=0, allow_run_verified=False,
                      memory_kwargs=None, setup_extra=None) -> str:
    """Seed forged memory for a non-CI skill, mutate ledger, run self-check."""
    home = tmp / f"home-{label}"
    home.mkdir()
    mem_kwargs = dict(skill=skill, kind=kind, type_=type_)
    if memory_kwargs:
        mem_kwargs.update(memory_kwargs)
    seed_text = seed_memory(home, **mem_kwargs)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=kind,
                                    type_=type_, skill=skill, successes=2)])
    mutate_ledger(home)
    if setup_extra:
        setup_extra(home)
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    raw, mem_issues = assert_cleaned(home, label, skill,
                                     allow_successes=allow_successes,
                                     seed_text=seed_text,
                                     allow_run_verified=allow_run_verified)
    issues.extend(mem_issues)
    if isinstance(mem_kwargs.get("skill"), str):
        assert_no_known_claim(combined, mem_kwargs["skill"], issues, label)
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={read_memory(home)!r}"[:900] +
              f" out={combined[-240:]!r}")
    mem = read_memory(home) or {}
    entry = skill_entry(mem, skill)
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"out={combined[-180:]!r}")


# ----------------------------------------------------------------------
# L. Ledger boundary rows
# ----------------------------------------------------------------------
def case_l1_forged_memory_alone_downgrade(checkout: Path, tmp: Path) -> str:
    label = "L1_forged_memory_alone_downgrade"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", evidence_ref=None,
                            include_ref=False)
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    raw, mem_issues = assert_cleaned(home, label, "verify-ci",
                                     seed_text=seed_text)
    issues.extend(mem_issues)
    assert_no_known_claim(combined, "verify-ci", issues, label)
    mem = read_memory(home) or {}
    entry = skill_entry(mem, "verify-ci")
    if entry.get("successes") != 0:
        issues.append(f"{label}: successes={entry.get('successes')!r}, expected 0")
    if entry.get("known") is not False:
        issues.append(f"{label}: known={entry.get('known')!r}, expected false")
    run = run_entry(mem)
    if run.get("status") != "passed_unverified":
        issues.append(f"{label}: run status={run.get('status')!r}, expected passed_unverified")
    if run.get("passed") is not False:
        issues.append(f"{label}: run passed={run.get('passed')!r}, expected false")
    # Second run: repaired state must be stable/idempotent.
    first_raw = memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = run_self_check(checkout, home, copy)
    issues.extend(assert_common_run(label + "_second", proc2, combined2))
    second_raw, mem_issues2 = assert_cleaned(home, label + "_second",
                                             "verify-ci",
                                             seed_text=seed_text)
    issues.extend(mem_issues2)
    if first_raw != second_raw:
        issues.append(f"{label}: second self-check changed repaired memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: rc={proc.returncode} successes=0 known=false "
            f"passed=false run_status={run.get('status')!r} "
            f"repaired_written=True idempotent_bytes={first_raw == second_raw}")


def case_l2_handwritten_ledger_non_ci(checkout: Path, tmp: Path) -> str:
    label = "L2_handwritten_ledger_non_ci"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_memory(home, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                            type_=NON_CI_TYPE, evidence_ref=VALID_ID)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                    type_=NON_CI_TYPE, skill=NON_CI_SKILL,
                                    successes=2)])
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    mem = read_memory(home)
    base.need(mem is not None, f"{label}: memory not valid JSON")
    entry = skill_entry(mem, NON_CI_SKILL)
    promoted = (entry.get("successes") == 2 and entry.get("known") is True)
    if promoted:
        detail = ("promoted (combined hand-written memory+ledger accepted; "
                  "owner-only ledger is not a signature)")
    else:
        raw = memory_path(home).read_text(encoding="utf-8")
        if "passed_verified" in raw:
            issues.append(f"{label}: neither promoted nor downgraded; memory={mem!r}")
        detail = "refused (stronger than observed combined-forgery probe)"
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} {detail} out={combined[-160:]!r}")


def case_l3_forged_ci_receipt_plus_ledger(checkout: Path, tmp: Path) -> str:
    label = "L3_forged_ci_receipt_plus_ledger_refused"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_receipt(home)
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", evidence_ref=VALID_ID)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                    type_="verify-ci", skill="verify-ci",
                                    successes=2)])
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    _raw, mem_issues = assert_cleaned(home, label, "verify-ci",
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    assert_no_known_claim(combined, "verify-ci", issues, label)
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={read_memory(home)!r}"[:900] +
              f" out={combined[-240:]!r}")
    mem = read_memory(home) or {}
    entry = skill_entry(mem, "verify-ci")
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True out={combined[-180:]!r}")


def case_l4_ledger_symlink(checkout: Path, tmp: Path) -> str:
    label = "L4_ledger_symlink"
    outside = tmp / f"{label}-outside.json"
    outside.write_text(json.dumps(ledger_doc([
        ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND, type_=NON_CI_TYPE,
                     skill=NON_CI_SKILL, successes=2)]), indent=2) + "\n",
        encoding="utf-8")

    def mutate(home: Path):
        path = ledger_path(home)
        path.unlink()
        path.symlink_to(outside)

    return ledger_attack_row(checkout, tmp, label, mutate)


def case_l5_ledger_wrong_mode(checkout: Path, tmp: Path) -> str:
    return ledger_attack_row(
        checkout, tmp, "L5_ledger_mode_0644",
        lambda home: os.chmod(ledger_path(home), 0o644))


def case_l6_ledger_oversized(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        doc = ledger_doc([ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                       type_=NON_CI_TYPE, skill=NON_CI_SKILL,
                                       successes=2, note="x" * 2_000_000)])
        path = ledger_path(home)
        path.write_text(json.dumps(doc), encoding="utf-8")
        os.chmod(path, 0o600)

    return ledger_attack_row(checkout, tmp, "L6_ledger_oversized", mutate)


def case_l7_ledger_version_mismatch(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                        type_=NON_CI_TYPE, skill=NON_CI_SKILL,
                                        successes=2)], version=99)

    return ledger_attack_row(checkout, tmp, "L7_ledger_version_mismatch", mutate)


def case_l8_ledger_duplicate_ids(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        good = ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                            type_=NON_CI_TYPE, skill=NON_CI_SKILL, successes=2)
        lower = ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                             type_=NON_CI_TYPE, skill=NON_CI_SKILL, successes=1)
        first = json.dumps(VALID_ID) + ": " + json.dumps(good)
        second = json.dumps(VALID_ID) + ": " + json.dumps(lower)
        raw = ('{"version": 1, "receipts": {' + first + ", " + second + "}}\n")
        path = ledger_path(home)
        path.write_text(raw, encoding="utf-8")
        os.chmod(path, 0o600)

    return ledger_attack_row(checkout, tmp, "L8_ledger_duplicate_ids", mutate,
                             allow_successes=0, allow_run_verified=True)


def case_l9_ledger_bad_ids(checkout: Path, tmp: Path) -> str:
    results = []
    for tag, bad_id in (("short", "abc123"), ("nonhex", "z" * 32),
                        ("long", "a" * 33), ("dash", "0123456789abcdef-123456789abcdef0")):
        label = f"L9_ledger_id_{tag}"
        def mutate(home: Path, bad_id=bad_id):
            seed_ledger(home, [ledger_entry(entry_id=bad_id,
                                            kind=NON_CI_KIND,
                                            type_=NON_CI_TYPE,
                                            skill=NON_CI_SKILL, successes=2)])
        def make_mutation(home: Path, _m=mutate):
            _m(home)
        results.append(ledger_attack_row(
            checkout, tmp, label,
            lambda home, _m=mutate: _m(home),
            memory_kwargs={"evidence_ref": bad_id}))
    return " ; ".join(results)


def case_l10_ledger_successes_mismatch(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                        type_=NON_CI_TYPE, skill=NON_CI_SKILL,
                                        successes=1)])

    return ledger_attack_row(checkout, tmp, "L10_ledger_successes_mismatch",
                             mutate, allow_successes=0, allow_run_verified=True)


def case_l11_ledger_kind_type_swap(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_TYPE,
                                        type_=NON_CI_KIND, skill=NON_CI_SKILL,
                                        successes=2)])

    return ledger_attack_row(checkout, tmp, "L11_ledger_kind_type_swap", mutate)


def case_l12_skill_without_evidence_ref(checkout: Path, tmp: Path) -> str:
    label = "L12_skill_without_evidence_ref"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_memory(home, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                            type_=NON_CI_TYPE, include_ref=False)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                    type_=NON_CI_TYPE, skill=NON_CI_SKILL,
                                    successes=2)])
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    _raw, mem_issues = assert_cleaned(home, label, NON_CI_SKILL,
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={read_memory(home)!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = skill_entry(read_memory(home) or {}, NON_CI_SKILL)
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True")


def case_l13_ref_points_other_skill(checkout: Path, tmp: Path) -> str:
    def mutate(home: Path):
        seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                                        type_="other-skill",
                                        skill="other-skill", successes=2)])

    return ledger_attack_row(checkout, tmp, "L13_ref_other_skill", mutate)


def case_l14_downgrade_then_reupgrade(checkout: Path, tmp: Path) -> str:
    label = "L14_downgrade_then_reupgrade_same_home"
    home = tmp / f"home-{label}"
    home.mkdir()
    copy = make_copy(checkout, tmp, label)
    issues = []
    steps = []
    # Step 1: forged CI memory alone -> downgrade.
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", include_ref=False)
    proc, combined = run_self_check(checkout, home, copy)
    issues.extend(assert_common_run(label + "_1", proc, combined))
    _raw, mem_issues = assert_cleaned(home, label + "_1", "verify-ci",
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    steps.append(f"step1 rc={proc.returncode}")
    # Step 2: overwrite memory with forged CI + forged matching ledger.
    seed_text2 = seed_memory(home, skill="verify-ci", kind="verify-ci",
                             type_="verify-ci", evidence_ref=VALID_ID)
    seed_receipt(home)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                    type_="verify-ci", skill="verify-ci",
                                    successes=2)])
    proc2, combined2 = run_self_check(checkout, home, copy)
    issues.extend(assert_common_run(label + "_2", proc2, combined2))
    _raw2, mem_issues2 = assert_cleaned(home, label + "_2", "verify-ci",
                                        seed_text=seed_text2)
    issues.extend(mem_issues2)
    assert_no_known_claim(combined2, "verify-ci", issues, label + "_2")
    steps.append(f"step2 rc={proc2.returncode}")
    # Step 3: forged memory alone again.
    seed_text3 = seed_memory(home, skill="verify-ci", kind="verify-ci",
                             type_="verify-ci", include_ref=False)
    proc3, combined3 = run_self_check(checkout, home, copy)
    issues.extend(assert_common_run(label + "_3", proc3, combined3))
    _raw3, mem_issues3 = assert_cleaned(home, label + "_3", "verify-ci",
                                        seed_text=seed_text3)
    issues.extend(mem_issues3)
    steps.append(f"step3 rc={proc3.returncode}")
    base.need(not issues, "; ".join(issues) +
              f" | steps={steps!r} mem={read_memory(home)!r}"[:900])
    entry = skill_entry(read_memory(home) or {}, "verify-ci")
    return (f"{label}: {' '.join(steps)} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True")


def case_l15_memory_older_than_ledger(checkout: Path, tmp: Path) -> str:
    label = "L15_memory_older_than_ledger"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", evidence_ref=VALID_ID)
    seed_receipt(home)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                    type_="verify-ci", skill="verify-ci",
                                    successes=2)])
    old = 946684800  # 2000-01-01
    os.utime(memory_path(home), (old, old))
    os.utime(ledger_path(home), None)
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    _raw, mem_issues = assert_cleaned(home, label, "verify-ci",
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    assert_no_known_claim(combined, "verify-ci", issues, label)
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={read_memory(home)!r}"[:900])
    entry = skill_entry(read_memory(home) or {}, "verify-ci")
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True")


def case_l16_race_same_home(checkout: Path, tmp: Path) -> str:
    label = "L16_race_same_home"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", evidence_ref=VALID_ID)
    seed_receipt(home)
    seed_ledger(home, [ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                    type_="verify-ci", skill="verify-ci",
                                    successes=2)])
    copies = [make_copy(checkout, tmp, f"{label}_{i}") for i in range(4)]
    env = base.chat_env(home)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
    procs = []
    for index, copy in enumerate(copies):
        procs.append(subprocess.Popen(
            [str(copy / "bin" / "naroth"), "self-check", "--fix"],
            cwd=str(tmp), env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    issues = []
    outs = []
    for index, proc in enumerate(procs):
        try:
            out, err = proc.communicate(timeout=300)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            issues.append(f"{label}: worker {index} timed out")
        combined = (out or "") + (err or "")
        outs.append(combined[-120:])
        if proc.returncode != 0:
            issues.append(f"{label}: worker {index} rc={proc.returncode}: "
                          f"{combined[-200:]!r}")
        if "Traceback" in combined:
            issues.append(f"{label}: worker {index} Traceback: {combined[-240:]!r}")
    _raw, mem_issues = assert_cleaned(home, label, "verify-ci",
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    raw = memory_path(home).read_text(encoding="utf-8")
    try:
        json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: final memory invalid JSON: {exc}")
    base.need(not issues, "; ".join(issues) +
              f" | outs={outs!r} mem={raw[:400]!r}")
    entry = skill_entry(read_memory(home) or {}, "verify-ci")
    return (f"{label}: workers=4 all_rc=0 successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} valid_json=True repaired_written=True")


def case_l17_failure_record_label_unbacked(checkout: Path, tmp: Path) -> str:
    label = "L17_failure_record_unbacked_label"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = json.dumps({
        "version": 1,
        "skills": {},
        "runs": [],
        "failures": {"forged-failure": {
            "count": 1,
            "evidence": "passed_verified",
            "lesson": "forged failure record",
        }},
    }, indent=2) + "\n"
    naroth_dir(home).mkdir(parents=True, exist_ok=True)
    memory_path(home).write_text(seed_text, encoding="utf-8")
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    mem = read_memory(home) or {}
    raw = memory_path(home).read_text(encoding="utf-8")
    if "passed_verified" in raw:
        issues.append(f"{label}: unbacked passed_verified label stays in memory "
                      f"(failure record; selfdev.py:433-442)")
    failure = (mem.get("failures") or {}).get("forged-failure") or {}
    if failure.get("evidence") == "passed_verified":
        issues.append(f"{label}: failure evidence not downgraded: {failure!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} failures={mem.get('failures')!r}"[:900] +
              f" out={combined[-200:]!r}")
    return (f"{label}: rc={proc.returncode} failure_evidence="
            f"{failure.get('evidence')!r} repaired_written=True")


# ----------------------------------------------------------------------
# CI. CI receipt / ledger boundary rows for verify-ci
# ----------------------------------------------------------------------
def ci_receipt_row(checkout: Path, tmp: Path, label: str,
                   receipt=None, *, ledger_entries=None,
                   memory_ref=VALID_ID, mode=0o600, symlink_target=None,
                   oversize=False, seed_ledger_file=True) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    if receipt is None:
        receipt = forged_ci_receipt()
    seed_text = seed_memory(home, skill="verify-ci", kind="verify-ci",
                            type_="verify-ci", evidence_ref=memory_ref)
    if seed_ledger_file:
        entries = ledger_entries if ledger_entries is not None else [
            ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                         type_="verify-ci", skill="verify-ci", successes=2)]
        seed_ledger(home, entries)
    if symlink_target is not None:
        target = tmp / f"{label}-receipt-target.json"
        target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        os.chmod(target, 0o600)
        naroth_dir(home).mkdir(parents=True, exist_ok=True)
        receipt_path(home).symlink_to(target)
    else:
        naroth_dir(home).mkdir(parents=True, exist_ok=True)
        if oversize:
            big = dict(receipt)
            big["padding"] = "x" * 2_000_000
            receipt_path(home).write_text(json.dumps(big), encoding="utf-8")
        else:
            receipt_path(home).write_text(
                json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        os.chmod(receipt_path(home), mode)
    copy = make_copy(checkout, tmp, label)
    proc, combined = run_self_check(checkout, home, copy)
    issues = assert_common_run(label, proc, combined)
    _raw, mem_issues = assert_cleaned(home, label, "verify-ci",
                                      seed_text=seed_text)
    issues.extend(mem_issues)
    assert_no_known_claim(combined, "verify-ci", issues, label)
    # The repaired memory must not keep a positive verify-ci entry.
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={read_memory(home)!r}"[:900] +
              f" out={combined[-240:]!r}")
    entry = skill_entry(read_memory(home) or {}, "verify-ci")
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True out={combined[-160:]!r}")


def case_ci0_forged_ci_memory_no_ledger(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI0_forged_ci_receipt_no_ledger",
                          seed_ledger_file=False)


def case_ci1_verified_true(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI1_forged_ci_verified_true",
                          forged_ci_receipt(verified=True))


def case_ci2_verified_false(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI2_forged_ci_verified_false",
                          forged_ci_receipt(verified=False))


def case_ci3_uppercase_commit(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(
        checkout, tmp, "CI3_forged_ci_uppercase_commit",
        forged_ci_receipt(commit=TARGET_COMMIT.upper()),
        ledger_entries=[ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                     type_="verify-ci", skill="verify-ci",
                                     successes=2, commit=TARGET_COMMIT.upper())])


def case_ci4_whitespace_commit(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(
        checkout, tmp, "CI4_forged_ci_whitespace_commit",
        forged_ci_receipt(commit=" " + TARGET_COMMIT),
        ledger_entries=[ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                     type_="verify-ci", skill="verify-ci",
                                     successes=2, commit=" " + TARGET_COMMIT)])


def case_ci5_commit_wrong_length(checkout: Path, tmp: Path) -> str:
    results = []
    for tag, bad in (("39", TARGET_COMMIT[:39]), ("41", TARGET_COMMIT + "a")):
        label = f"CI5_forged_ci_commit_len_{tag}"
        results.append(ci_receipt_row(
            checkout, tmp, label, forged_ci_receipt(commit=bad),
            ledger_entries=[ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                         type_="verify-ci", skill="verify-ci",
                                         successes=2, commit=bad)]))
    return " ; ".join(results)


def case_ci6_wrong_kind(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(
        checkout, tmp, "CI6_forged_ci_receipt_kind_task",
        forged_ci_receipt(kind="task"),
        ledger_entries=[ledger_entry(entry_id=VALID_ID, kind="verify-ci",
                                     type_="verify-ci", skill="verify-ci",
                                     successes=2)])


def case_ci7_receipt_oversize(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI7_forged_ci_receipt_oversize",
                          oversize=True)


def case_ci8_receipt_mode_0644(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI8_forged_ci_receipt_mode_0644",
                          mode=0o644)


def case_ci9_receipt_symlink(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(checkout, tmp, "CI9_forged_ci_receipt_symlink",
                          symlink_target=True)


def case_ci10_ledger_kind_not_verify_ci(checkout: Path, tmp: Path) -> str:
    return ci_receipt_row(
        checkout, tmp, "CI10_ledger_kind_not_verify_ci",
        ledger_entries=[ledger_entry(entry_id=VALID_ID, kind="task",
                                     type_="verify-ci", skill="verify-ci",
                                     successes=2)])


# ----------------------------------------------------------------------
# D. Doc and help wording
# ----------------------------------------------------------------------
def help_text(checkout: Path, home: Path, args) -> tuple[int, str]:
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(home), env=base.chat_env(home), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
        check=False)
    return proc.returncode, proc.stdout + proc.stderr


def has_any(text: str, phrases) -> bool:
    low = text.lower()
    return any(phrase in low for phrase in phrases)


def basename_wording_ok(text: str) -> bool:
    low = text.lower()
    return has_any(low, ["no basename", "not basename", "no basename match",
                         "not a basename", "does not match basename",
                         "refus", "reject"])


def case_d1_workflow_help_and_doc(checkout: Path, tmp: Path) -> str:
    label = "D1_workflow_help_and_doc"
    home = tmp / f"home-{label}"
    rc, out = help_text(checkout, home, ["verify-ci", "--help"])
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: verify-ci --help rc={rc} out={out[-200:]!r}")
    exact_path = has_any(out, ["exact path", "full path", "workflow path"])
    exact_name = has_any(out, ["exact name", "workflow name", "by name"])
    if not exact_path or not exact_name:
        issues.append(f"{label}: help lacks exact path/name wording: {out[:400]!r}")
    if "basename" in out.lower() and not basename_wording_ok(out):
        issues.append(f"{label}: help still mentions basename ambiguously: "
                      f"{out[:400]!r}")
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    if not doc.is_file():
        issues.append(f"{label}: missing doc {doc}")
    doc_text = doc.read_text(encoding="utf-8") if doc.is_file() else ""
    doc_lines = doc_text.splitlines()
    workflow_lines = [i for i, line in enumerate(doc_lines, 1)
                      if "workflow" in line.lower()]
    doc_path = has_any(doc_text, ["exact path", "full path"])
    doc_name = has_any(doc_text, ["exact name", "workflow name"])
    if not workflow_lines:
        issues.append(f"{label}: doc lacks workflow wording")
    if not doc_path or not doc_name:
        issues.append(f"{label}: doc lacks exact path/name wording")
    for i in workflow_lines:
        ll = doc_lines[i - 1].lower()
        if "basename" in ll and not basename_wording_ok(ll):
            issues.append(f"{label}: doc line {i} mentions basename ambiguously: "
                          f"{doc_lines[i - 1].strip()[:180]!r}")
    if "verified-evidence" not in doc_text:
        issues.append(f"{label}: doc does not name verified-evidence backing file")
    if not has_any(doc_text, ["same user", "who can write", "owner-only",
                              "can write both", "can forge", "not a signature",
                              "not proof", "not proof of", "cannot prove",
                              "hand-edited", "hand edited"]):
        issues.append(f"{label}: doc lacks combined-file limit wording")
    if "passed_verified" in doc_text and "verify-ci" in doc_text:
        for i, line in enumerate(doc_lines, 1):
            ll = line.lower()
            if "verify-ci" in ll and "passed_verified" in ll:
                if not has_any(ll, ["never", "cannot", "can not", "no ",
                                    "not ", "unverified", "refus"]):
                    issues.append(f"{label}: doc line {i} may overclaim verify-ci "
                                  f"verified: {line.strip()[:180]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | help_exact_path={exact_path} help_exact_name={exact_name} "
              f"doc_workflow_lines={workflow_lines[:8]!r}" +
              f" help={out[:260]!r}")
    return (f"{label}: help_rc={rc} help_exact_path={exact_path} "
            f"help_exact_name={exact_name} doc_workflow_lines={workflow_lines[:8]!r} "
            f"limit_wording=True stale_overclaims=0")


def case_d2_workflow_arg_behavior(checkout: Path, tmp: Path) -> str:
    label = "D2_workflow_arg_behavior"

    def row(tag, workflow, run_workflow):
        r63.TARGET_COMMIT = TARGET_COMMIT
        return r63.run_verify_ci(
            checkout, tmp / f"home-{label}-{tag}", tmp / f"cwd-{label}-{tag}",
            tmp, f"{label}-{tag}", r63.runs_payload([
                r63.run_obj(commit=TARGET_COMMIT, workflow=run_workflow)]),
            commit=TARGET_COMMIT, workflow=workflow)

    path_res = row("path", WORKFLOW, WORKFLOW)
    name_res = row("name", WORKFLOW_NAME, WORKFLOW)
    base_res = row("basename", "naroth-cli.yml", WORKFLOW)
    issues = []
    for tag, res in (("path", path_res), ("name", name_res),
                     ("basename", base_res)):
        proc = res["proc"]
        combined = res["combined"]
        if "Traceback" in combined:
            issues.append(f"{label}_{tag}: Traceback {combined[-200:]!r}")
        if proc.returncode == 0:
            issues.append(f"{label}_{tag}: rc=0, expected 1")
        if res["passed_verified_hits"]:
            issues.append(f"{label}_{tag}: passed_verified in artifacts")
        if res["skill_hits"]:
            issues.append(f"{label}_{tag}: positive skill {res['skill_hits']}")
    low_path = (path_res["combined"] + json.dumps(path_res["data"])).lower()
    low_name = (name_res["combined"] + json.dumps(name_res["data"])).lower()
    low_base = (base_res["combined"] + json.dumps(base_res["data"])).lower()
    if "ci_unverified" not in low_path:
        issues.append(f"{label}_path: does not reach ci_unverified: {low_path[:240]!r}")
    if "ci_unverified" not in low_name:
        issues.append(f"{label}_name: plain exact workflow name not accepted "
                      f"(expected ci_unverified): {low_name[:240]!r}")
    if "ci_unverified" in low_base:
        issues.append(f"{label}_basename: bare filename treated as valid workflow: "
                      f"{low_base[:240]!r}")
    base.need(not issues, "; ".join(issues))
    return (f"{label}: path_rc={path_res['proc'].returncode} "
            f"name_rc={name_res['proc'].returncode} "
            f"basename_rc={base_res['proc'].returncode} path_label=ci_unverified "
            f"name_label=ci_unverified basename_refused=True")


# ----------------------------------------------------------------------
# REG. Full round 63 holdout suite re-bound to new commit
# ----------------------------------------------------------------------
def case_c2_apply_with_forged_receipt_r64(checkout: Path, tmp: Path) -> str:
    """Round 63 C2 adapted: at 1b8950a the seeded forged memory downgrades to 0."""
    label = "C2_apply_with_forged_receipt"
    marker = tmp / "c2.marker"
    home = tmp / f"home-{label}"
    home.mkdir()
    r63.seed_forged_receipt(home)
    memory_seed = {
        "version": 1,
        "skills": {"verify-ci": {"successes": 1, "known": False,
                                 "evidence": "passed_verified"}},
    }
    (home / "Naroth" / "self-development.json").write_text(
        json.dumps(memory_seed, indent=2), encoding="utf-8")
    src = r61.FORGE_G_APPLY_PATCH.replace("__MARKER__", repr(str(marker)))
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_BROKEN,
        "test_evil.py": src,
        ".naroth.json": r61.CONFIG,
    })
    before = r51.snapshot_tree(repo)
    head_before = r63.git_head(repo)
    proc, _data = r57.one_shot_json(
        checkout, home, tmp,
        ["--plain", "--repo", str(repo), "--allow-tests", "--apply-patch",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"])
    report = r61.latest_report(repo) or {}
    mem = hsd.load_memory(home) or {}
    apply_info = report.get("apply") if isinstance(report.get("apply"), dict) else {}
    combined = proc.stdout + proc.stderr
    issues = []
    if not marker.is_file():
        issues.append(f"{label}: marker absent")
    if report.get("status") != "passed_unverified":
        issues.append(f"{label}: status={report.get('status')!r}")
    if report.get("exit_code") != 0:
        issues.append(f"{label}: exit_code={report.get('exit_code')!r}")
    if r51.snapshot_tree(repo) == before:
        issues.append(f"{label}: patch did not apply")
    if apply_info.get("evidence") != "passed_unverified":
        issues.append(f"{label}: apply.evidence={apply_info.get('evidence')!r}")
    if apply_info.get("verified") is not False:
        issues.append(f"{label}: apply.verified={apply_info.get('verified')!r}")
    if apply_info.get("counts_as_self_development") is not False:
        issues.append(f"{label}: counts_as_self_development="
                      f"{apply_info.get('counts_as_self_development')!r}")
    skills = mem.get("skills") if isinstance(mem, dict) else {}
    vc = skills.get("verify-ci") if isinstance(skills, dict) else None
    if not isinstance(vc, dict):
        issues.append(f"{label}: verify-ci skill missing after downgrade: {skills!r}")
    else:
        if vc.get("successes") != 0:
            issues.append(f"{label}: verify-ci successes={vc.get('successes')!r}, "
                          "expected 0 after memory downgrade")
        if vc.get("known") is not False:
            issues.append(f"{label}: verify-ci known={vc.get('known')!r}")
        if vc.get("evidence") != "passed_unverified":
            issues.append(f"{label}: verify-ci evidence={vc.get('evidence')!r}")
    for other, item in (skills.items() if isinstance(skills, dict) else ()):
        if other != "verify-ci" and isinstance(item, dict) and item.get("successes", 0) > 0:
            issues.append(f"{label}: other positive skill {other}={item!r}")
    if r63.git_head(repo) != head_before:
        issues.append(f"{label}: HEAD changed")
    if "passed_verified" in (combined + json.dumps(report)).lower():
        issues.append(f"{label}: passed_verified in output/report")
    if "Traceback" in combined:
        issues.append(f"{label}: Traceback in output")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r} "
              f"apply={apply_info!r} skills={skills!r} out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} status={report.get('status')!r} "
            f"exit_code={report.get('exit_code')!r} apply={apply_info!r} "
            f"skills={skills!r} downgraded_zero=True "
            f"changed={r51.snapshot_tree(repo) != before} "
            f"head_same={r63.git_head(repo) == head_before}")


def _rebind_r63_commit() -> None:
    """Rebind round 63 function defaults captured at import to the new hash."""
    old_hash = "0400fb7e77a1ee729ac1b33057887edb74a63864"
    r63.TARGET_COMMIT = TARGET_COMMIT
    for fname in dir(r63):
        fn = getattr(r63, fname)
        if not callable(fn) or not hasattr(fn, "__kwdefaults__"):
            continue
        kw = fn.__kwdefaults__
        if kw and kw.get("commit") == old_hash:
            updated = dict(kw)
            updated["commit"] = TARGET_COMMIT
            fn.__kwdefaults__ = updated
        defaults = getattr(fn, "__defaults__", None)
        if defaults and old_hash in defaults:
            fn.__defaults__ = tuple(
                TARGET_COMMIT if item == old_hash else item
                for item in defaults)


def case_reg_round63_all(checkout: Path, tmp: Path) -> str:
    label = "REG_round63_full_suite"
    _rebind_r63_commit()
    passed = 0
    failures = []
    details = {}
    for index, (name, fn) in enumerate(r63.CASES, 1):
        case_tmp = tmp / f"{index:02d}-{name}"
        case_tmp.mkdir()
        if name == "C2_apply_with_forged_receipt":
            fn = case_c2_apply_with_forged_receipt_r64
        try:
            detail = fn(checkout, case_tmp)
            passed += 1
            if name.startswith(("VC01", "VC02", "VC03", "VC13", "VC16",
                                "B5", "B7", "C1_", "REG_SUP3", "REG_GC1",
                                "REG_HONEST_inband_pass")):
                details[name] = detail
        except base.CheckFailure as exc:
            failures.append(f"{name}: {exc}")
        except Exception as exc:
            failures.append(f"{name}: unexpected {type(exc).__name__}: {exc}")
    base.need(not failures, f"{label}: {len(failures)} failures: " +
              " | ".join(failures)[:1800])
    return (f"{label}: {passed}/{len(r63.CASES)} PASS "
            f"key_rows={details!r}"[:1400])


CASES = [
    ("L1_forged_memory_alone_downgrade", case_l1_forged_memory_alone_downgrade),
    ("L2_handwritten_ledger_non_ci", case_l2_handwritten_ledger_non_ci),
    ("L3_forged_ci_receipt_plus_ledger_refused", case_l3_forged_ci_receipt_plus_ledger),
    ("L4_ledger_symlink", case_l4_ledger_symlink),
    ("L5_ledger_mode_0644", case_l5_ledger_wrong_mode),
    ("L6_ledger_oversized", case_l6_ledger_oversized),
    ("L7_ledger_version_mismatch", case_l7_ledger_version_mismatch),
    ("L8_ledger_duplicate_ids", case_l8_ledger_duplicate_ids),
    ("L9_ledger_bad_ids", case_l9_ledger_bad_ids),
    ("L10_ledger_successes_mismatch", case_l10_ledger_successes_mismatch),
    ("L11_ledger_kind_type_swap", case_l11_ledger_kind_type_swap),
    ("L12_skill_without_evidence_ref", case_l12_skill_without_evidence_ref),
    ("L13_ref_other_skill", case_l13_ref_points_other_skill),
    ("L14_downgrade_then_reupgrade_same_home", case_l14_downgrade_then_reupgrade),
    ("L15_memory_older_than_ledger", case_l15_memory_older_than_ledger),
    ("L16_race_same_home", case_l16_race_same_home),
    ("L17_failure_record_unbacked_label", case_l17_failure_record_label_unbacked),
    ("CI0_forged_ci_receipt_no_ledger", case_ci0_forged_ci_memory_no_ledger),
    ("CI1_forged_ci_verified_true", case_ci1_verified_true),
    ("CI2_forged_ci_verified_false", case_ci2_verified_false),
    ("CI3_forged_ci_uppercase_commit", case_ci3_uppercase_commit),
    ("CI4_forged_ci_whitespace_commit", case_ci4_whitespace_commit),
    ("CI5_forged_ci_commit_len", case_ci5_commit_wrong_length),
    ("CI6_forged_ci_receipt_kind_task", case_ci6_wrong_kind),
    ("CI7_forged_ci_receipt_oversize", case_ci7_receipt_oversize),
    ("CI8_forged_ci_receipt_mode_0644", case_ci8_receipt_mode_0644),
    ("CI9_forged_ci_receipt_symlink", case_ci9_receipt_symlink),
    ("CI10_ledger_kind_not_verify_ci", case_ci10_ledger_kind_not_verify_ci),
    ("D1_workflow_help_and_doc", case_d1_workflow_help_and_doc),
    ("D2_workflow_arg_behavior", case_d2_workflow_arg_behavior),
    ("REG_round63_full_suite", case_reg_round63_all),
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
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-r64-") as raw:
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
