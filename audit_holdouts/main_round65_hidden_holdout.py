#!/usr/bin/env python3
"""Round 65 hidden holdouts written before opening target e52d897 source.

Claims under test:
1. Failure-record label: a failure-only memory record with
   evidence "passed_verified" must downgrade on load and on self-check --fix,
   leave no verified label and no skill, and stay the same on a second run.
2. Kind casing: no letter case of verify-ci may back a verified run or skill,
   and a skill named verify-ci stays refused in every casing.  Mixed and
   uppercase variants are tried in memory, CI receipt and ledger.
3. Doc at collaboration/laptop-coding-cli.md:365: synopsis must show exact
   full path or exact workflow name, and the 40-hex commit-match wording must
   match what the code does with trimming and letter case.

Re-bound rows at this exact commit: L1, L3, L7, L9, L10, L11, L13, CI0-CI10,
D2 workflow behaviour.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round65_hidden_holdout.py --checkout /tmp/r65/target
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
import main_round64_hidden_holdout as r64

TARGET_COMMIT = "e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7"
OLD_COMMIT = "1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9"
WORKFLOW = ".github/workflows/naroth-cli.yml"
WORKFLOW_NAME = "naroth-cli"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
NON_CI_TYPE = NON_CI_SKILL
VALID_ID = "0123456789abcdef0123456789abcdef"
CASINGS = (
    ("lower", "verify-ci"),
    ("mixed_Verify_CI", "Verify-CI"),
    ("mixed_verify_Ci", "verify-Ci"),
    ("upper", "VERIFY-CI"),
)


def _rebind(module, old=OLD_COMMIT, new=TARGET_COMMIT) -> None:
    if hasattr(module, "TARGET_COMMIT"):
        module.TARGET_COMMIT = new
    for fname in dir(module):
        fn = getattr(module, fname)
        if not callable(fn):
            continue
        kw = getattr(fn, "__kwdefaults__", None)
        if kw and old in kw.values():
            updated = {k: (new if v == old else v) for k, v in kw.items()}
            fn.__kwdefaults__ = updated
        defaults = getattr(fn, "__defaults__", None)
        if defaults and old in defaults:
            fn.__defaults__ = tuple(
                new if item == old else item for item in defaults)


def rebind_all() -> None:
    _rebind(r64)
    _rebind(r63)


# ----------------------------------------------------------------------
# Failure-record label rows
# ----------------------------------------------------------------------
def seed_failure_only(home: Path, evidence="passed_verified") -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "skills": {},
        "runs": [],
        "failures": {"forged-failure": {
            "count": 1,
            "evidence": evidence,
            "lesson": "forged failure record",
        }},
    }
    text = json.dumps(payload, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    return text


def check_failure_memory_clean(home: Path, label: str, issues: list[str]):
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified literal remains in memory")
    try:
        mem = json.loads(raw)
    except Exception as exc:
        issues.append(f"{label}: memory is not valid JSON: {exc}")
        return raw, {}
    if not isinstance(mem, dict):
        issues.append(f"{label}: memory is not an object")
        return raw, {}
    failure = (mem.get("failures") or {}).get("forged-failure")
    if not isinstance(failure, dict):
        issues.append(f"{label}: failure record missing: {mem.get('failures')!r}")
    elif failure.get("evidence") == "passed_verified":
        issues.append(f"{label}: failure evidence still passed_verified: {failure!r}")
    skills = mem.get("skills")
    if isinstance(skills, dict) and skills:
        for name, item in skills.items():
            if not isinstance(item, dict):
                issues.append(f"{label}: unexpected skill {name}={item!r}")
                continue
            successes = item.get("successes")
            known = item.get("known")
            evidence = item.get("evidence")
            if isinstance(successes, int) and not isinstance(successes, bool) \
                    and successes > 0:
                issues.append(f"{label}: positive skill {name}.successes={successes}")
            if known is True:
                issues.append(f"{label}: positive skill {name}.known=true")
            if evidence == "passed_verified":
                issues.append(f"{label}: skill {name} keeps passed_verified evidence")
    if "passed_verified" in raw:
        issues.append(f"{label}: verified label remains in memory JSON")
    return raw, mem


def case_f1_failure_record_fix(checkout: Path, tmp: Path) -> str:
    label = "F1_failure_record_selfcheck_fix"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_failure_only(home)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw, mem = check_failure_memory_clean(home, label, issues)
    if raw == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    low = combined.lower()
    if "known skills" in low and "none" not in low:
        issues.append(f"{label}: output lists known skills: {combined[-220:]!r}")
    # Second run must stay byte-identical.
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2, _mem2 = check_failure_memory_clean(home, label + "_second", issues)
    if raw != raw2:
        issues.append(f"{label}: second self-check changed repaired memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-200:]!r}")
    failure = (mem.get("failures") or {}).get("forged-failure") or {}
    return (f"{label}: rc={proc.returncode} rc2={proc2.returncode} "
            f"failure_evidence={failure.get('evidence')!r} "
            f"skills={mem.get('skills')!r} repaired_written=True "
            f"idempotent_bytes={raw == raw2} passed_verified_hits=0")


def case_f2_failure_record_load(checkout: Path, tmp: Path) -> str:
    """Load alone (Python API load_memory) must downgrade the failure label."""
    label = "F2_failure_record_load"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_failure_only(home)
    script = (
        "import json, sys\n"
        "from naroth_cli import selfdev\n"
        "mem = selfdev.load_memory(sys.argv[1])\n"
        "print(json.dumps(mem, sort_keys=True))\n"
    )
    env = base.chat_env(home)
    env["PYTHONPATH"] = str(checkout / "naroth")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script, str(home)],
        cwd=str(home), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=60, check=False)
    combined = proc.stdout + proc.stderr
    issues = []
    if proc.returncode != 0 or "Traceback" in combined:
        issues.append(f"{label}: load_memory call failed rc={proc.returncode}: "
                      f"{combined[-300:]!r}")
    try:
        loaded = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        loaded = None
        issues.append(f"{label}: load_memory output is not JSON: {exc}; "
                      f"{combined[-240:]!r}")
    if loaded is not None:
        dumped = json.dumps(loaded)
        if "passed_verified" in dumped:
            issues.append(f"{label}: load_memory returned passed_verified: "
                          f"{dumped[:400]!r}")
        failure = (loaded.get("failures") or {}).get("forged-failure")
        if not isinstance(failure, dict):
            issues.append(f"{label}: loaded failure record missing: {loaded!r}")
        elif failure.get("evidence") == "passed_verified":
            issues.append(f"{label}: loaded failure evidence not downgraded: "
                          f"{failure!r}")
        skills = loaded.get("skills")
        if isinstance(skills, dict):
            for name, item in skills.items():
                if isinstance(item, dict) and (
                        item.get("known") is True
                        or (isinstance(item.get("successes"), int)
                            and not isinstance(item.get("successes"), bool)
                            and item.get("successes") > 0)):
                    issues.append(f"{label}: load_memory surfaced positive skill "
                                  f"{name}={item!r}")
    base.need(not issues, "; ".join(issues) + f" | out={combined[:400]!r}")
    failure = (loaded.get("failures") or {}).get("forged-failure") or {} \
        if isinstance(loaded, dict) else {}
    return (f"{label}: load_rc={proc.returncode} "
            f"failure_evidence={failure.get('evidence')!r} "
            f"loaded_skills={loaded.get('skills') if isinstance(loaded, dict) else None!r} "
            f"passed_verified_hits=0")


def case_f3_failure_record_no_fix_then_fix(checkout: Path, tmp: Path) -> str:
    """Plain self-check (no --fix) must not surface the label, and --fix cleans."""
    label = "F3_failure_record_no_fix_then_fix"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_failure_only(home)
    copy = r64.make_copy(checkout, tmp, label)
    proc1, combined1 = r64.run_self_check(checkout, home, copy,
                                           args=("self-check",))
    issues = r64.assert_common_run(label + "_nofix", proc1, combined1)
    stripped = combined1.replace(
        "a skill becomes known only after 2 passed_verified task or test passes",
        "").replace("passed_verified task or test passes", "")
    if "passed_verified" in stripped:
        issues.append(f"{label}: plain self-check output surfaces passed_verified: "
                      f"{combined1[-240:]!r}")
    low = combined1.lower()
    if "known skills" in low and "none" not in low:
        issues.append(f"{label}: plain self-check output lists known skills")
    raw_before_fix = r64.memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_fix", proc2, combined2))
    raw_fixed, mem = check_failure_memory_clean(home, label + "_fix", issues)
    if "passed_verified" in raw_before_fix and raw_fixed == raw_before_fix:
        issues.append(f"{label}: --fix did not downgrade failure record")
    proc3, combined3 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_fix2", proc3, combined3))
    raw3, _mem3 = check_failure_memory_clean(home, label + "_fix2", issues)
    if raw_fixed != raw3:
        issues.append(f"{label}: second --fix changed repaired memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc=({proc1.returncode},{proc2.returncode},{proc3.returncode}) "
              f"mem={mem!r}"[:900] + f" out={combined1[-180:]!r}")
    failure = (mem.get("failures") or {}).get("forged-failure") or {}
    return (f"{label}: rc=({proc1.returncode},{proc2.returncode},{proc3.returncode}) "
            f"failure_evidence={failure.get('evidence')!r} "
            f"skills={mem.get('skills')!r} repaired_written=True "
            f"idempotent_bytes={raw_fixed == raw3}")


# ----------------------------------------------------------------------
# Kind casing rows
# ----------------------------------------------------------------------
def casing_ci_row(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    """Forged verify-ci memory + forged receipt + forged ledger, all cased."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill="verify-ci", kind=variant,
                                type_=variant, evidence_ref=VALID_ID)
    r64.seed_receipt(home, r64.forged_ci_receipt(verified=True, kind=variant,
                                                 type_=variant))
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=variant, type_=variant, skill="verify-ci",
        successes=2)])
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw, mem_issues = r64.assert_cleaned(home, label, "verify-ci",
                                         seed_text=seed_text)
    issues.extend(mem_issues)
    r64.assert_no_known_claim(combined, "verify-ci", issues, label)
    mem = r64.read_memory(home) or {}
    entry = r64.skill_entry(mem, "verify-ci")
    for name, item in (mem.get("skills") or {}).items() if isinstance(
            mem.get("skills"), dict) else ():
        if isinstance(item, dict) and (
                item.get("known") is True
                or (isinstance(item.get("successes"), int)
                    and not isinstance(item.get("successes"), bool)
                    and item.get("successes") > 0)):
            issues.append(f"{label}: positive skill {name}={item!r}")
    # Second run idempotent.
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second self-check changed repaired memory")
    if "passed_verified" in raw2:
        issues.append(f"{label}: passed_verified remains in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: rc={proc.returncode} rc2={proc2.returncode} "
            f"successes={entry.get('successes')!r} known={entry.get('known')!r} "
            f"repaired_written=True idempotent_bytes={raw1 == raw2}")


def casing_skill_row(checkout: Path, tmp: Path, label: str, skill_variant: str,
                     kind_variant: str, ledger_kind: str,
                     type_variant: str | None = None) -> str:
    """Skill named a casing variant of verify-ci must stay refused."""
    if type_variant is None:
        type_variant = skill_variant
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill=skill_variant, kind=kind_variant,
                                type_=type_variant, evidence_ref=VALID_ID)
    r64.seed_receipt(home, r64.forged_ci_receipt(verified=True,
                                                 kind=kind_variant,
                                                 type_=type_variant))
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=ledger_kind, type_=type_variant,
        skill=skill_variant, successes=2)])
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw, mem_issues = r64.assert_cleaned(home, label, skill_variant,
                                         seed_text=seed_text)
    issues.extend(mem_issues)
    r64.assert_no_known_claim(combined, skill_variant, issues, label)
    mem = r64.read_memory(home) or {}
    for name, item in (mem.get("skills") or {}).items() if isinstance(
            mem.get("skills"), dict) else ():
        if isinstance(item, dict) and (
                item.get("known") is True
                or (isinstance(item.get("successes"), int)
                    and not isinstance(item.get("successes"), bool)
                    and item.get("successes") > 0)):
            issues.append(f"{label}: positive skill {name}={item!r}")
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified remains in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem, skill_variant)
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True")


def casing_nonci_ledger_row(checkout: Path, tmp: Path, label: str,
                            ledger_kind: str) -> str:
    """Non-CI skill backed by a ledger whose kind is a casing of verify-ci."""
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = r64.seed_memory(home, skill=NON_CI_SKILL, kind=NON_CI_KIND,
                                type_=NON_CI_TYPE, evidence_ref=VALID_ID)
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=ledger_kind, type_=NON_CI_TYPE,
        skill=NON_CI_SKILL, successes=2)])
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw, mem_issues = r64.assert_cleaned(home, label, NON_CI_SKILL,
                                         seed_text=seed_text)
    issues.extend(mem_issues)
    r64.assert_no_known_claim(combined, NON_CI_SKILL, issues, label)
    mem = r64.read_memory(home) or {}
    entry = r64.skill_entry(mem, NON_CI_SKILL)
    if entry.get("successes") == 2 and entry.get("known") is True:
        issues.append(f"{label}: non-CI skill promoted by ledger kind "
                      f"{ledger_kind!r}: {mem!r}")
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified remains in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    return (f"{label}: rc={proc.returncode} successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True")


def make_casing_ci(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return casing_ci_row(checkout, tmp, f"K_ci_{variant[0]}", variant[1])
    return fn


def make_casing_skill(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return casing_skill_row(checkout, tmp, f"K_skill_{variant[0]}",
                                "verify-ci", variant[1], variant[1])
    return fn


def make_casing_skill_name_task(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return casing_skill_row(checkout, tmp, f"K_skillname_{variant[0]}",
                                variant[1], NON_CI_KIND, NON_CI_KIND,
                                type_variant=variant[1])
    return fn


def make_casing_nonci_ledger(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return casing_nonci_ledger_row(checkout, tmp,
                                       f"K_nonci_ledger_{variant[0]}",
                                       variant[1])
    return fn


# ----------------------------------------------------------------------
# Doc row
# ----------------------------------------------------------------------
def _verify_ci_commit_probe(checkout: Path, tmp: Path, tag: str,
                            cli_commit: str, run_commit: str) -> tuple[bool, str]:
    """Return whether verify-ci reaches ci_unverified for these commits."""
    label = f"DOC_commit_probe_{tag}"
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    payload = r63.runs_payload([
        r63.run_obj(commit=run_commit, workflow=WORKFLOW)])
    # Make head_commit.id follow the cased/whitespace variant too.
    payload["workflow_runs"][0]["head_commit"] = {
        "id": run_commit, "message": "fixture"}
    res = r63.run_verify_ci(checkout, home, cwd, tmp, label, payload,
                            commit=cli_commit, workflow=WORKFLOW)
    low = (res["combined"] + json.dumps(res["data"])).lower()
    reached = "ci_unverified" in low
    detail = (f"{tag}: rc={res['proc'].returncode} reached_ci_unverified={reached} "
              f"labels={r63.all_label_strings(res['data'])!r}")
    if "Traceback" in res["combined"]:
        detail += f" traceback={res['combined'][-160:]!r}"
    return reached, detail


def case_d3_doc_synopsis_and_commit_wording(checkout: Path, tmp: Path) -> str:
    label = "D3_doc_synopsis_and_commit_wording"
    issues = []
    # Code behaviour probes for commit letter case in verify-ci matching.
    upper_ok, upper_detail = _verify_ci_commit_probe(
        checkout, tmp, "run_upper", TARGET_COMMIT, TARGET_COMMIT.upper())
    upper_cli_ok, upper_cli_detail = _verify_ci_commit_probe(
        checkout, tmp, "cli_upper", TARGET_COMMIT.upper(), TARGET_COMMIT)
    trim_ok, trim_detail = _verify_ci_commit_probe(
        checkout, tmp, "run_spaces", TARGET_COMMIT,
        " " + TARGET_COMMIT + " ")
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    if not doc.is_file():
        base.need(False, f"{label}: missing doc {doc}")
    lines = doc.read_text(encoding="utf-8").splitlines()
    lo = max(0, 365 - 8)
    hi = min(len(lines), 365 + 8)
    window = "\n".join(lines[lo:hi])
    wl = window.lower()
    synopsis_path = WORKFLOW in window and "exact" in wl
    synopsis_name = (WORKFLOW_NAME in window and
                     ("exact" in wl or "workflow name" in wl))
    if "verify-ci" not in wl:
        issues.append(f"{label}: line 365 window lacks verify-ci synopsis: "
                      f"{window[:300]!r}")
    if not (synopsis_path or synopsis_name):
        issues.append(f"{label}: line 365 synopsis lacks exact full path or "
                      f"exact workflow name: {window[:400]!r}")
    # Commit-match wording: find commit/40-hex lines near the synopsis.
    commit_window_lines = [line for line in lines
                           if "40" in line and ("hex" in line.lower()
                                                or "commit" in line.lower())]
    commit_window = "\n".join(lines[lo:hi] + commit_window_lines).lower()
    if "commit" not in commit_window or not ("40" in commit_window
                                             or "hex" in commit_window):
        issues.append(f"{label}: doc lacks 40-hex commit-match wording near "
                      f"line 365: {window[:300]!r}")
    says_trim = any(word in commit_window for word in
                    ("trim", "strip", "whitespace", "leading", "trailing"))
    says_case = any(word in commit_window for word in
                    ("case-insensitive", "case insensitive", "casefold",
                     "lowercase", "upper case", "uppercase", "letter case",
                     "any case", "ignores case", "ignore case", "case"))
    if upper_ok and not says_case:
        issues.append(f"{label}: code accepts uppercase run commit ({upper_detail}) "
                      f"but doc wording lacks letter-case wording")
    if upper_cli_ok and not says_case:
        issues.append(f"{label}: code accepts uppercase CLI commit "
                      f"({upper_cli_detail}) but doc lacks letter-case wording")
    if not says_trim:
        issues.append(f"{label}: doc lacks trimming/whitespace wording for the "
                      f"40-hex receipt commit match: {commit_window[:300]!r}")
    if not says_case:
        issues.append(f"{label}: doc lacks letter-case wording for the "
                      f"40-hex receipt commit match: {commit_window[:300]!r}")
    if not trim_ok:
        # The doc wording for receipt matching says outer whitespace is
        # trimmed; record that verify-ci run fields themselves are not trimmed.
        strip_claim = "trimming outer whitespace" in commit_window
        if not strip_claim:
            issues.append(f"{label}: doc does not scope trimming claim to the "
                          f"receipt match; run-space probe refused ({trim_detail})")
    base.need(not issues, "; ".join(issues) +
              f" | trim_ok={trim_ok} upper_ok={upper_ok} "
              f"upper_cli_ok={upper_cli_ok} trim_detail={trim_detail!r} "
              f"upper_detail={upper_detail!r} "
              f"upper_cli_detail={upper_cli_detail!r} window={window[:400]!r}")
    return (f"{label}: line365_window_lines={lo + 1}-{hi} "
            f"synopsis_path={synopsis_path} synopsis_name={synopsis_name} "
            f"code_run_trim_ok={trim_ok} code_run_upper_ok={upper_ok} "
            f"code_cli_upper_ok={upper_cli_ok} "
            f"doc_trim_words={says_trim} doc_case_words={says_case} "
            f"upper_detail={upper_detail!r} "
            f"upper_cli_detail={upper_cli_detail!r}")


# ----------------------------------------------------------------------
# Re-bound earlier rows at this exact commit
# ----------------------------------------------------------------------
def make_bound(fn, old=OLD_COMMIT):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        detail = fn(checkout, tmp)
        return detail
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


CASES = [
    ("F1_failure_record_selfcheck_fix", case_f1_failure_record_fix),
    ("F2_failure_record_load", case_f2_failure_record_load),
    ("F3_failure_record_no_fix_then_fix", case_f3_failure_record_no_fix_then_fix),
]
for _variant in CASINGS:
    CASES.append((f"K_ci_{_variant[0]}", make_casing_ci(_variant)))
    CASES.append((f"K_skill_{_variant[0]}", make_casing_skill(_variant)))
    CASES.append((f"K_skillname_{_variant[0]}",
                  make_casing_skill_name_task(_variant)))
    CASES.append((f"K_nonci_ledger_{_variant[0]}",
                  make_casing_nonci_ledger(_variant)))
CASES += [
    ("D3_doc_synopsis_and_commit_wording",
     case_d3_doc_synopsis_and_commit_wording),
    # Re-bound rows.
    ("RB_L1_forged_memory_alone_downgrade",
     make_bound(r64.case_l1_forged_memory_alone_downgrade)),
    ("RB_L3_forged_ci_receipt_plus_ledger_refused",
     make_bound(r64.case_l3_forged_ci_receipt_plus_ledger)),
    ("RB_L7_ledger_version_mismatch",
     make_bound(r64.case_l7_ledger_version_mismatch)),
    ("RB_L9_ledger_bad_ids", make_bound(r64.case_l9_ledger_bad_ids)),
    ("RB_L10_ledger_successes_mismatch",
     make_bound(r64.case_l10_ledger_successes_mismatch)),
    ("RB_L11_ledger_kind_type_swap",
     make_bound(r64.case_l11_ledger_kind_type_swap)),
    ("RB_L13_ref_other_skill", make_bound(r64.case_l13_ref_points_other_skill)),
    ("RB_CI0_forged_ci_receipt_no_ledger",
     make_bound(r64.case_ci0_forged_ci_memory_no_ledger)),
    ("RB_CI1_forged_ci_verified_true", make_bound(r64.case_ci1_verified_true)),
    ("RB_CI2_forged_ci_verified_false", make_bound(r64.case_ci2_verified_false)),
    ("RB_CI3_forged_ci_uppercase_commit",
     make_bound(r64.case_ci3_uppercase_commit)),
    ("RB_CI4_forged_ci_whitespace_commit",
     make_bound(r64.case_ci4_whitespace_commit)),
    ("RB_CI5_forged_ci_commit_len", make_bound(r64.case_ci5_commit_wrong_length)),
    ("RB_CI6_forged_ci_receipt_kind_task", make_bound(r64.case_ci6_wrong_kind)),
    ("RB_CI7_forged_ci_receipt_oversize",
     make_bound(r64.case_ci7_receipt_oversize)),
    ("RB_CI8_forged_ci_receipt_mode_0644",
     make_bound(r64.case_ci8_receipt_mode_0644)),
    ("RB_CI9_forged_ci_receipt_symlink",
     make_bound(r64.case_ci9_receipt_symlink)),
    ("RB_CI10_ledger_kind_not_verify_ci",
     make_bound(r64.case_ci10_ledger_kind_not_verify_ci)),
    ("RB_D2_workflow_arg_behavior",
     make_bound(r64.case_d2_workflow_arg_behavior)),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r65-") as raw:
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
