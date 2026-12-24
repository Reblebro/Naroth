#!/usr/bin/env python3
"""Round 67 hidden holdouts written before opening target 79ffbc9 source.

Gap from round 66: a tab in a run `type` became literal `\\x09` after
sanitizing, so _run_verified_backed backed a matching forged ledger entry
under kind "task" and the run kept passed_verified / passed true.
Round 67 claims raw stored kind and type are checked before sanitizing,
stripping whitespace, control characters and `\\x..` escape forms, and
folding case, in _run_verified_backed, _prepare_verified_ledger and
_load_verified_ledger.

New rows:
  W_load_<tag>  memory load (load_memory API), non-CI skill `demo-skill`
                under kind `task`, matching forged ledger entry.
  W_fix_<tag>   self-check --fix plus a second --fix; repaired,
                byte-idempotent, no receipt minted.
  Tags: tab, tab_spaces, newline, cr, nul, mix.
  E_fix_<tag>   strict encoding-trick rows (unicode look-alikes, fullwidth,
                zero-width joiners, escaped backslashes).  Each must not
                leave a passed_verified run label with forged ledger.

Re-bound round 66 rows at this exact commit:
  G_load_*, G_fix_*, G_nonci_*, G_trim_load, G_trim_fix, G_trim_nonci,
  RB_K57_skillname_*, RB_K57_ci_*, RB_L1, RB_L3.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round67_hidden_holdout.py --checkout /tmp/r67/target
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import main_round63_hidden_holdout as r63
import main_round64_hidden_holdout as r64
import main_round65_hidden_holdout as r65
import main_round66_hidden_holdout as r66

TARGET_COMMIT = "79ffbc9fbcd27b38499f571fbe26e4673b23ac09"
OLD_HASHES = {
    "79ffbc9fbcd27b38499f571fbe26e4673b23ac09",
    "4506868e0408ea7403ee67feda678cc2fb354dad",
    "e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7",
    "1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9",
    "0400fb7e77a1ee729ac1b33057887edb74a63864",
}
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
VALID_ID = "0123456789abcdef0123456789abcdef"
CASINGS = (
    ("lower", "verify-ci"),
    ("mixed_Verify_CI", "Verify-CI"),
    ("mixed_verify_Ci", "verify-Ci"),
    ("upper", "VERIFY-CI"),
)
WS_VARIANTS = (
    ("tab", "\tVERIFY-ci "),
    ("tab_spaces", "  \t  Verify-CI \t  "),
    ("newline", "\nverify-ci\n"),
    ("cr", "\rVERIFY-CI\r"),
    ("nul", "\x00Verify-CI\x00"),
    ("mix", " \t\x00Verify-Ci \n"),
)
ENCODING_VARIANTS = (
    ("fullwidth", "\uff56\uff45\uff52\uff49\uff46\uff59\uff0d\uff43\uff49"),
    ("hyphen_2010", "verify\u2010ci"),
    ("hyphen_2011", "verify\u2011ci"),
    ("cyrillic_i", "ver\u0456fy-ci"),
    ("cyrillic_ie", "v\u0435rify-ci"),
    ("zwsp_mid", "verify\u200b-ci"),
    ("zwj_mid", "verify\u200d-ci"),
    ("zwnj_mid", "verify\u200c-ci"),
    ("escaped_x09", "\\x09verify-ci"),
    ("escaped_x00", "\\x00Verify-Ci"),
    ("double_escaped", "\\\\x09verify-ci"),
    ("escaped_u200b", "\\u200bverify-ci"),
    ("escaped_mix", "\\x09 Verify-Ci \\x0a"),
)


def _rebind(module) -> None:
    if hasattr(module, "TARGET_COMMIT"):
        module.TARGET_COMMIT = TARGET_COMMIT
    for fname in dir(module):
        fn = getattr(module, fname)
        if not callable(fn):
            continue
        kw = getattr(fn, "__kwdefaults__", None)
        if kw:
            changed = False
            updated = {}
            for key, value in kw.items():
                if isinstance(value, str) and value in OLD_HASHES:
                    value = TARGET_COMMIT
                    changed = True
                updated[key] = value
            if changed:
                fn.__kwdefaults__ = updated
        defaults = getattr(fn, "__defaults__", None)
        if defaults:
            updated_t = tuple(
                TARGET_COMMIT if (isinstance(item, str)
                                  and item in OLD_HASHES) else item
                for item in defaults)
            if updated_t != defaults:
                fn.__defaults__ = updated_t


def rebind_all() -> None:
    for module in (r63, r64, r65, r66, sys.modules[__name__]):
        _rebind(module)


def make_bound(fn):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        return fn(checkout, tmp)
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


def seed_pair(home: Path, skill: str, kind: str, type_: str) -> str:
    seed_text = r64.seed_memory(home, skill=skill, kind=kind, type_=type_,
                                evidence_ref=VALID_ID)
    r64.seed_ledger(home, [r64.ledger_entry(
        entry_id=VALID_ID, kind=kind, type_=type_, skill=skill,
        successes=2)])
    return seed_text


def load_row(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_pair(home, NON_CI_SKILL, NON_CI_KIND, variant)
    rc, combined, loaded = r66.load_probe(checkout, home)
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
        issues.extend(r66._run_state_issues(label, r64.run_entry(loaded)))
        issues.extend(r66._skill_state_issues(label, loaded, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} loaded={loaded!r}"[:900] +
              f" out={combined[-200:]!r}")
    run = r64.run_entry(loaded)
    entry = r64.skill_entry(loaded, NON_CI_SKILL)
    return (f"{label}: load_rc={rc} run_status={run.get('status')!r} "
            f"run_evidence={run.get('evidence')!r} "
            f"run_passed={run.get('passed')!r} "
            f"successes={entry.get('successes')!r} "
            f"known={entry.get('known')!r} "
            f"receipt_minted=False passed_verified_hits=0")


def fix_row(checkout: Path, tmp: Path, label: str, variant: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_text = seed_pair(home, NON_CI_SKILL, NON_CI_KIND, variant)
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
    issues.extend(r66._run_state_issues(label, run))
    issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label))
    if "passed_verified" in raw:
        issues.append(f"{label}: passed_verified remains in memory")
    raw1 = r64.memory_path(home).read_text(encoding="utf-8")
    proc2, combined2 = r64.run_self_check(checkout, home, copy)
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw1 != raw2:
        issues.append(f"{label}: second --fix changed repaired memory")
    mem2 = r64.read_memory(home) or {}
    issues.extend(r66._run_state_issues(label + "_second",
                                        r64.run_entry(mem2)))
    issues.extend(r66._skill_state_issues(label + "_second", mem2,
                                          NON_CI_SKILL))
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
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


def make_ws_load(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return load_row(checkout, tmp, f"W_load_{variant[0]}", variant[1])
    return fn


def make_ws_fix(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return fix_row(checkout, tmp, f"W_fix_{variant[0]}", variant[1])
    return fn


def make_encoding_fix(variant):
    def fn(checkout: Path, tmp: Path) -> str:
        return fix_row(checkout, tmp, f"E_fix_{variant[0]}", variant[1])
    return fn


CASES = []
for _variant in WS_VARIANTS:
    CASES.append((f"W_load_{_variant[0]}", make_bound(make_ws_load(_variant))))
    CASES.append((f"W_fix_{_variant[0]}", make_bound(make_ws_fix(_variant))))
for _variant in ENCODING_VARIANTS:
    CASES.append((f"E_fix_{_variant[0]}",
                  make_bound(make_encoding_fix(_variant))))

# Re-bound round 66 rows at this exact commit.
for _variant in CASINGS:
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
    with tempfile.TemporaryDirectory(prefix="naroth-r67-") as raw:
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
