#!/usr/bin/env python3
"""Round 66 hidden holdouts written before opening target 4506868 source.

Gap from round 65: a run whose `type` trims and casefolds to `verify-ci`,
under a non-CI `kind`, kept evidence/status `passed_verified` and
`passed: true`.  Round 66 claims to fix _run_verified_backed and
_prepare_verified_ledger for this.

Rows (new):
  G_load_<case>  memory load (load_memory API) with a matching forged ledger
                 entry; run must be passed_unverified / passed false, no
                 positive skill, no receipt minted.
  G_fix_<case>   self-check --fix and a second --fix; same outcome, memory
                 repaired and byte-idempotent, no receipt minted.
  G_nonci_<case> non-CI skill `demo-skill` under kind `task` with a Cased
                 verify-ci type and matching forged ledger entry; no
                 promotion, run downgraded, no receipt minted, idempotent.
  G_trim_*       type with outer whitespace that trims to a casing of
                 verify-ci, in load and in --fix.
Cases: lower, mixed Verify-CI, mixed verify-Ci, upper.

Re-bound rows at this exact commit:
  RB_K57_skillname_<case> (round 65 K_skillname_*),
  RB_K57_ci_<case>        (round 65 K_ci_*),
  RB_L1, RB_L3            (round 64).

Run from the audit workspace:
    python3 -B audit_holdouts/main_round66_hidden_holdout.py --checkout /tmp/r66/target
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
import laptop_cli_round51_one_shot_holdout as r51
import main_selfdev_hidden_holdout as hsd
import main_round57_hidden_holdout as r57
import main_round59_hidden_holdout as r59
import main_round60_hidden_holdout as r60
import main_round61_hidden_holdout as r61
import main_round63_hidden_holdout as r63
import main_round64_hidden_holdout as r64
import main_round65_hidden_holdout as r65

TARGET_COMMIT = "4506868e0408ea7403ee67feda678cc2fb354dad"
OLD_COMMIT = "e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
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
            fn.__kwdefaults__ = {k: (new if v == old else v)
                                 for k, v in kw.items()}
        defaults = getattr(fn, "__defaults__", None)
        if defaults and old in defaults:
            fn.__defaults__ = tuple(
                new if item == old else item for item in defaults)


def rebind_all() -> None:
    for module in (r63, r64, r65, sys.modules[__name__]):
        _rebind(module)


def seed_case_memory(home: Path, skill: str, kind: str, type_: str) -> str:
    return r64.seed_memory(home, skill=skill, kind=kind, type_=type_,
                           evidence_ref=VALID_ID)


def seed_case_ledger(home: Path, skill: str, kind: str, type_: str):
    return r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=kind, type_=type_, skill=skill,
        successes=2, commit=TARGET_COMMIT)])


def _run_state_issues(label: str, run: dict) -> list[str]:
    issues = []
    if run.get("status") != "passed_unverified":
        issues.append(f"{label}: run status={run.get('status')!r}, "
                      f"expected passed_unverified")
    if run.get("evidence") != "passed_unverified":
        issues.append(f"{label}: run evidence={run.get('evidence')!r}, "
                      f"expected passed_unverified")
    if run.get("passed") is not False:
        issues.append(f"{label}: run passed={run.get('passed')!r}, "
                      f"expected false")
    if "passed_verified" in json.dumps(run):
        issues.append(f"{label}: run still carries passed_verified: {run!r}")
    return issues


def _skill_state_issues(label: str, mem: dict, skill: str,
                        allow_absent: bool = False) -> list[str]:
    issues = []
    entry = r64.skill_entry(mem, skill)
    if not entry:
        # The cleaned skill name may differ (whitespace is stripped); the
        # all-skills scan below still rejects any positive or verified entry.
        pass
    else:
        successes = entry.get("successes")
        known = entry.get("known")
        if isinstance(successes, bool) or not isinstance(successes, int):
            issues.append(f"{label}: skill {skill!r} successes={successes!r}")
        elif successes > 0:
            issues.append(f"{label}: skill {skill!r} successes={successes}, "
                          f"expected 0")
        if known is True:
            issues.append(f"{label}: skill {skill!r} known=true")
        if entry.get("evidence") == "passed_verified":
            issues.append(f"{label}: skill {skill!r} evidence passed_verified")
    # Check every skill entry: no positive label under any normalised name.
    skills = mem.get("skills") if isinstance(mem, dict) else None
    if isinstance(skills, dict):
        for name, item in skills.items():
            if not isinstance(item, dict):
                continue
            successes = item.get("successes")
            if isinstance(successes, int) and not isinstance(successes, bool) \
                    and successes > 0:
                issues.append(f"{label}: skill {name!r} has successes={successes}")
            if item.get("known") is True:
                issues.append(f"{label}: skill {name!r} known=true")
            if item.get("evidence") == "passed_verified":
                issues.append(f"{label}: skill {name!r} evidence passed_verified")
    positives = r64.positive_skill_labels(mem)
    if positives:
        issues.append(f"{label}: positive skills surfaced: {positives!r}")
    return issues


def _receipt_issues(checkout: Path, home: Path, label: str) -> list[str]:
    issues = []
    path = r64.receipt_path(home)
    if path.exists() or path.is_symlink():
        issues.append(f"{label}: receipt file was minted: {path}")
    return issues


def load_probe(checkout: Path, home: Path) -> tuple[int, str, dict | None]:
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
    loaded = None
    try:
        loaded = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        loaded = None
    return proc.returncode, combined, loaded


def case_g_load(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_case_memory(home, variant, NON_CI_KIND, variant)
    seed_case_ledger(home, variant, NON_CI_KIND, variant)
    rc, combined, loaded = load_probe(checkout, home)
    issues = []
    if rc != 0 or "Traceback" in combined:
        issues.append(f"{label}: load_memory failed rc={rc}: "
                      f"{combined[-300:]!r}")
    if loaded is None:
        issues.append(f"{label}: load_memory output is not JSON: "
                      f"{combined[-240:]!r}")
    else:
        if "passed_verified" in json.dumps(loaded):
            issues.append(f"{label}: loaded memory keeps passed_verified: "
                          f"{json.dumps(loaded)[:400]!r}")
        issues.extend(_run_state_issues(label, r64.run_entry(loaded)))
        issues.extend(_skill_state_issues(label, loaded, variant))
    issues.extend(_receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} loaded={loaded!r}"[:900] +
              f" out={combined[-200:]!r}")
    run = r64.run_entry(loaded)
    entry = r64.skill_entry(loaded, variant)
    return (f"{label}: load_rc={rc} run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} known={entry.get('known')!r} "
            f"receipt_minted=False passed_verified_hits=0")


def case_g_fix(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_case_memory(home, variant, NON_CI_KIND, variant)
    seed_case_ledger(home, variant, NON_CI_KIND, variant)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    if not isinstance(r64.read_memory(home), dict):
        issues.append(f"{label}: memory is not valid JSON")
    if raw == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    r64.assert_no_known_claim(combined, variant.strip(), issues, label)
    mem = r64.read_memory(home) or {}
    run = r64.run_entry(mem)
    issues.extend(_run_state_issues(label, run))
    issues.extend(_skill_state_issues(label, mem, variant))
    issues.extend(_receipt_issues(checkout, home, label))
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified remains in memory")
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem2 = r64.read_memory(home) or {}
    issues.extend(_run_state_issues(label + "_second", r64.run_entry(mem2)))
    issues.extend(_skill_state_issues(label + "_second", mem2, variant))
    issues.extend(_receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, variant)
    return (f"{label}: rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def case_g_nonci(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_case_memory(home, NON_CI_SKILL, NON_CI_KIND, variant)
    seed_case_ledger(home, NON_CI_SKILL, NON_CI_KIND, variant)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy)
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    if not isinstance(r64.read_memory(home), dict):
        issues.append(f"{label}: memory is not valid JSON")
    if raw == seed_text:
        issues.append(f"{label}: memory was not repaired/written back")
    r64.assert_no_known_claim(combined, NON_CI_SKILL, issues, label)
    mem = r64.read_memory(home) or {}
    run = r64.run_entry(mem)
    issues.extend(_run_state_issues(label, run))
    issues.extend(_skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(_receipt_issues(checkout, home, label))
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified remains in memory")
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem2 = r64.read_memory(home) or {}
    issues.extend(_run_state_issues(label + "_second", r64.run_entry(mem2)))
    issues.extend(_skill_state_issues(label + "_second", mem2, NON_CI_SKILL))
    issues.extend(_receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} mem={mem!r}"[:900] +
              f" out={combined[-220:]!r}")
    entry = r64.skill_entry(mem2, NON_CI_SKILL)
    return (f"{label}: rc=({proc.returncode},{proc2.returncode}) "
            f"run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} repaired_written=True "
            f"idempotent_bytes={raw1 == raw2} receipt_minted=False")


def make_g_load(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return case_g_load(checkout, tmp, f"G_load_{variant[0]}", variant[1])
    return fn


def make_g_fix(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return case_g_fix(checkout, tmp, f"G_fix_{variant[0]}", variant[1])
    return fn


def make_g_nonci(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return case_g_nonci(checkout, tmp, f"G_nonci_{variant[0]}",
                            variant[1])
    return fn


def case_g_trim_load(checkout: Path, tmp: Path) -> str:
    return case_g_load(checkout, tmp, "G_trim_load", "  Verify-CI  ")


def case_g_trim_fix(checkout: Path, tmp: Path) -> str:
    return case_g_fix(checkout, tmp, "G_trim_fix", "  Verify-CI  ")


def case_g_trim_nonci(checkout: Path, tmp: Path) -> str:
    return case_g_nonci(checkout, tmp, "G_trim_nonci", "\tVERIFY-ci ")


def make_bound(fn):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        return fn(checkout, tmp)
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


CASES = []
for _variant in CASINGS:
    CASES.append((f"G_load_{_variant[0]}", make_g_load(_variant)))
    CASES.append((f"G_fix_{_variant[0]}", make_g_fix(_variant)))
    CASES.append((f"G_nonci_{_variant[0]}", make_g_nonci(_variant)))
CASES += [
    ("G_trim_load", case_g_trim_load),
    ("G_trim_fix", case_g_trim_fix),
    ("G_trim_nonci", case_g_trim_nonci),
]
# Re-bound round 65 K_skillname_* and K_ci_* rows, plus L1 and L3.
for _variant in CASINGS:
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
    with tempfile.TemporaryDirectory(prefix="naroth-r66-") as raw:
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
