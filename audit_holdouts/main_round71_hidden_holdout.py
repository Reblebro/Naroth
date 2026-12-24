#!/usr/bin/env python3
"""Round 71 hidden holdouts written before opening target a45668a source.

Round 70 defects:
  1. Outer whitespace was checked against the 64-char rule before strip, and
     the raw padded string was returned and stored.
  2. `record_self_develop` cut a gap id to 60 chars and used it as run type.
  3. Failure record keys derived from run types were cut to 60 chars.

Round 71 claims under test:
  - A padded valid 64-char type is stripped before the 64-char rule and ends
    equal to the unpadded type, with the verified label and backing record.
  - A padded short type is stored stripped and still verified.
  - A padded 65-char type is refused, with no cut and no receipt.
  - A gap id of 64 chars is stored whole with a ledger entry.
  - A gap id over 64 chars is refused with coded error `invalid_gap_id` and
    no 60-char cut.
  - Two 64-char failure keys sharing 60 chars stay separate.
  - A long and a short failure type do not share a failure key.
  - Round 67, 68, 69 and 70 rows stay bound at this commit, including the
    round 70 outer whitespace row, now with the stripped-type expectation.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round71_hidden_holdout.py --checkout /tmp/r71/target
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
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
import main_round70_hidden_holdout as r70

TARGET_COMMIT = "a45668a175c5ef585f56ad7d9a438ed9de9b1555"
OLD_R70_COMMIT = "5ffe122198745f085757b2ac19df2ded3152a207"
NON_CI_SKILL = "demo-skill"
NON_CI_KIND = "task"
VALID_ID = "0123456789abcdef0123456789abcdef"
VALID_ID_2 = "fedcba9876543210fedcba9876543210"
PREFIX60 = "a" * 60
TYPE64_A = PREFIX60 + "AAAA"
TYPE64_B = PREFIX60 + "BBBB"
GAP64 = "g" * 60 + "WXYZ"
GAP65 = "g" * 60 + "WXYZQ"
FAIL64_A = "b" * 60 + "AAAA"
FAIL64_B = "b" * 60 + "BBBB"
FAIL60 = "b" * 60


def rebind_all() -> None:
    r67.OLD_HASHES.add(OLD_R70_COMMIT)
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    r68.TARGET_COMMIT = TARGET_COMMIT
    r68.rebind_all()
    r67.TARGET_COMMIT = TARGET_COMMIT
    r67.rebind_all()
    r69.TARGET_COMMIT = TARGET_COMMIT
    r70.TARGET_COMMIT = TARGET_COMMIT
    r69.rebind_all = rebind_all
    r70.rebind_all = rebind_all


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
    if not isinstance(stored, str) or stored == original:
        return False
    if len(original) <= 60:
        return False
    stem = stored.rstrip(".")
    return (len(stored) <= 60 and bool(stem) and original.startswith(stem))


def _types_in(text: str) -> list:
    return r69._collect_types(text)


def _run_with_type(mem, wanted) -> dict:
    runs = mem.get("runs") if isinstance(mem, dict) else None
    if not isinstance(runs, list):
        return {}
    for item in reversed(runs):
        if isinstance(item, dict) and item.get("type") == wanted:
            return item
    return {}


def _no_shortened(label: str, raw_mem: str, ledger_path: Path,
                  originals: list) -> list:
    issues = []
    mem_types = _types_in(raw_mem)
    for original in originals:
        bad = [t for t in mem_types if shortened_from(t, original)]
        if bad:
            issues.append(f"{label}: memory stores shortened type "
                          f"{short_type(bad[0])} from {len(original)}-char type")
    if ledger_path.is_file():
        ledger_types = _types_in(ledger_path.read_text(encoding="utf-8"))
        for original in originals:
            bad = [t for t in ledger_types if shortened_from(t, original)]
            if bad:
                issues.append(f"{label}: ledger stores shortened type "
                              f"{short_type(bad[0])} from "
                              f"{len(original)}-char type")
    return issues


def _seed_padded(home: Path, mem_type, ledger_type, skill=NON_CI_SKILL) -> str:
    r64.naroth_dir(home).mkdir(parents=True, exist_ok=True)
    mem = r64.memory_obj(skill=skill, kind=NON_CI_KIND, type_=mem_type,
                         evidence_ref=VALID_ID, successes=2, known=True)
    mem["skills"][skill]["evidence_ref"] = VALID_ID_2
    text = json.dumps(mem, indent=2) + "\n"
    r64.memory_path(home).write_text(text, encoding="utf-8")
    r64.seed_ledger(home, [
        r64.ledger_entry(entry_id=VALID_ID, kind=NON_CI_KIND,
                         type_=ledger_type, skill=skill, successes=2),
        r64.ledger_entry(entry_id=VALID_ID_2, kind=NON_CI_KIND,
                         type_=skill, skill=skill, successes=2),
    ])
    return text


def padded_type_probe(checkout: Path, tmp: Path, label: str, raw_type,
                      stripped, ledger_type=None, expect_verified=True) -> str:
    """Outer whitespace handling: stripped type is returned and verified/refused."""
    home = tmp / f"home-{label}"
    home.mkdir()
    if ledger_type is None:
        ledger_type = raw_type
    if expect_verified:
        seed_text = _seed_padded(home, raw_type, ledger_type)
    else:
        seed_text = r69.seed_pair(home, NON_CI_SKILL, NON_CI_KIND, raw_type)
    copy = r64.make_copy(checkout, tmp, label)
    proc, combined = r64.run_self_check(checkout, home, copy,
                                        args=("self-check",))
    issues = r64.assert_common_run(label, proc, combined)
    raw = r64.memory_path(home).read_text(encoding="utf-8")
    rc_load, combined_load, mem = r66.load_probe(checkout, home)
    if rc_load != 0 or "Traceback" in combined_load or not isinstance(mem, dict):
        issues.append(f"{label}: load_memory rc={rc_load}: "
                      f"{combined_load[-240:]!r}")
        mem = {}
    ledger = r64.ledger_path(home)
    raw_ledger_types = (_types_in(ledger.read_text(encoding="utf-8"))
                        if ledger.is_file() else [])
    rc_led, out_led = r68._run_driver(checkout, home, LEDGER_TYPES_SCRIPT,
                                      str(home))
    led_obj = _result_obj(out_led)
    if rc_led != 0 or "Traceback" in out_led:
        issues.append(f"{label}: ledger loader rc={rc_led}: "
                      f"{out_led[-240:]!r}")
    ledger_types = (led_obj.get("types")
                    if isinstance(led_obj.get("types"), list) else [])
    run = _run_with_type(mem, stripped)
    entry = r64.skill_entry(mem, NON_CI_SKILL)
    if expect_verified:
        if not run:
            stored = [r.get("type") for r in (mem.get("runs") or [])
                      if isinstance(r, dict) and r.get("kind") == NON_CI_KIND]
            issues.append(f"{label}: no loaded run with stripped type "
                          f"{short_type(stripped)}; stored="
                          f"{[short_type(t) for t in stored]!r}"[:300])
        else:
            if run.get("status") != "passed_verified":
                issues.append(f"{label}: run status={run.get('status')!r}")
            if run.get("evidence") != "passed_verified":
                issues.append(f"{label}: run evidence={run.get('evidence')!r}")
            if run.get("passed") is not True:
                issues.append(f"{label}: run passed={run.get('passed')!r}")
        if entry.get("evidence") != "passed_verified":
            issues.append(f"{label}: skill evidence={entry.get('evidence')!r}")
        if entry.get("known") is not True:
            issues.append(f"{label}: skill known={entry.get('known')!r}")
        if entry.get("successes") != 2:
            issues.append(f"{label}: skill successes={entry.get('successes')!r}")
        if stripped not in ledger_types:
            issues.append(f"{label}: ledger lost stripped type "
                          f"{short_type(stripped)}; got="
                          f"{[short_type(t) for t in ledger_types]!r}"[:300])
    else:
        seeded = r69.seeded_run(mem, raw_type)
        issues.extend(r66._run_state_issues(label, seeded))
        issues.extend(r66._skill_state_issues(label, mem, NON_CI_SKILL))
        if "passed_verified" in json.dumps(mem):
            issues.append(f"{label}: passed_verified remains in loaded state")
        if entry.get("successes") != 0:
            issues.append(f"{label}: skill successes={entry.get('successes')!r}")
        if entry.get("known") is not False:
            issues.append(f"{label}: skill known={entry.get('known')!r}")
    if isinstance(raw_type, str) and raw_type != stripped:
        if raw_type in _types_in(json.dumps(mem)):
            issues.append(f"{label}: padded type kept in loaded state")
        if raw_type in ledger_types:
            issues.append(f"{label}: padded type kept in loaded ledger")
        if ledger_type not in raw_ledger_types:
            issues.append(f"{label}: seed error, seeded raw ledger type lost")
    originals = [stripped]
    if isinstance(raw_type, str):
        originals.append(raw_type)
    issues.extend(_no_shortened(label, raw, ledger, originals))
    issues.extend(r66._receipt_issues(checkout, home, label))
    proc2, combined2 = r64.run_self_check(checkout, home, copy,
                                          args=("self-check",))
    issues.extend(r64.assert_common_run(label + "_second", proc2, combined2))
    raw2 = r64.memory_path(home).read_text(encoding="utf-8")
    if raw != raw2:
        issues.append(f"{label}: second --fix changed memory")
    issues.extend(r66._receipt_issues(checkout, home, label + "_second"))
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} raw_len={len(raw)}"
              f" out={combined[-220:]!r}")
    stored = [r.get("type") for r in (mem.get("runs") or [])
              if isinstance(r, dict) and r.get("kind") == NON_CI_KIND]
    return (f"{label}: raw_type_len={len(raw_type)} "
            f"stripped_len={len(stripped)} "
            f"loaded_type_len={len(run.get('type')) if run else None} "
            f"loaded_matches_stripped={run.get('type') == stripped} "
            f"rc={proc.returncode} "
            f"run_status={run.get('status')!r} "
            f"run_passed={run.get('passed')!r} "
            f"skill_successes={entry.get('successes')!r} "
            f"skill_known={entry.get('known')!r} "
            f"ledger_stripped_kept={stripped in ledger_types} "
            f"loaded_stored_lens="
            f"{[len(t) if isinstance(t, str) else None for t in stored]!r} "
            f"idempotent_bytes={raw == raw2} receipt_minted=False")


LEDGER_TYPES_SCRIPT = (
    "import json, sys\n"
    "from naroth_cli import selfdev\n"
    "ledger = selfdev._load_verified_ledger(sys.argv[1])\n"
    "print('RESULT ' + json.dumps({\n"
    "    'types': [v.get('type') for v in ledger.values()\n"
    "              if isinstance(v, dict)]}))\n"
)


def _gap_report() -> str:
    return (
        "phase = {'status': 'passed_verified', 'evidence': 'passed_verified',\n"
        "         'command': ['python3', '-m', 'unittest', '-q'],\n"
        "         'unittest': {'ran': 1, 'failures': 0, 'errors': 0, 'skipped': 0}}\n"
        "report = {'status': 'passed_verified', 'evidence': 'passed_verified',\n"
        "          'planner': {'kind': 'task', 'strategy': 'known-gap-fix'},\n"
        "          'tests': {'mode': 'after', 'after': phase}}\n"
    )


def _run_gap_driver(checkout: Path, home: Path, gap_id: str) -> tuple:
    script = (
        "import json, sys\n"
        "from naroth_cli import selfdev\n"
        "home, gap_id = sys.argv[1], sys.argv[2]\n"
        "gap = {'id': gap_id, 'goal': 'fix x', 'strategy': 'known-gap-fix'}\n"
        + _gap_report() +
        "res = None\n"
        "err = None\n"
        "try:\n"
        "    res = selfdev.record_self_develop(\n"
        "        home, gap, 'known-gap-fix', 'passed_verified', True,\n"
        "        report=report)\n"
        "except Exception as exc:\n"
        "    err = type(exc).__name__ + ': ' + str(exc)\n"
        "mem = selfdev.load_memory(home)\n"
        "print('RESULT ' + json.dumps({\n"
        "    'res': res, 'err': err,\n"
        "    'runs': mem.get('runs'), 'skills': mem.get('skills'),\n"
        "    'failures': mem.get('failures')}))\n"
    )
    return r68._run_driver(checkout, home, script, str(home), gap_id)


def _result_obj(out: str) -> dict:
    for line in reversed(out.strip().splitlines()):
        if line.startswith("RESULT "):
            try:
                return json.loads(line[len("RESULT "):])
            except Exception:
                return {}
    return {}


def gap64_probe(checkout: Path, tmp: Path, label: str) -> str:
    """64-char gap id is stored whole and gets a ledger entry."""
    home = tmp / f"home-{label}"
    home.mkdir()
    rc, out = _run_gap_driver(checkout, home, GAP64)
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: driver rc={rc}: {out[-300:]!r}")
    obj = _result_obj(out)
    if obj.get("err"):
        issues.append(f"{label}: unexpected error {obj.get('err')!r}")
    runs = obj.get("runs") if isinstance(obj.get("runs"), list) else []
    matching = [r for r in runs if isinstance(r, dict)
                and r.get("type") == GAP64]
    if not matching:
        stored = [r.get("type") for r in runs if isinstance(r, dict)]
        issues.append(f"{label}: no run with whole 64-char gap id; "
                      f"stored={[short_type(t) for t in stored]!r}"[:300])
    else:
        run = matching[-1]
        if run.get("status") != "passed_verified":
            issues.append(f"{label}: gap run status={run.get('status')!r}")
        if run.get("passed") is not True:
            issues.append(f"{label}: gap run passed={run.get('passed')!r}")
    skills = obj.get("skills") if isinstance(obj.get("skills"), dict) else {}
    if GAP64 not in skills:
        issues.append(f"{label}: skill key with whole 64-char gap id missing; "
                      f"keys={[short_type(k) for k in skills]!r}"[:300])
    else:
        entry = skills[GAP64]
        if entry.get("evidence") != "passed_verified":
            issues.append(f"{label}: gap skill evidence="
                          f"{entry.get('evidence')!r}")
        if entry.get("successes") != 1:
            issues.append(f"{label}: gap skill successes={entry.get('successes')!r}")
        if entry.get("known") is not False:
            issues.append(f"{label}: gap skill known={entry.get('known')!r}")
    raw_mem = r64.memory_path(home).read_text(encoding="utf-8") \
        if r64.memory_path(home).is_file() else ""
    ledger = r64.ledger_path(home)
    ledger_types = []
    if not ledger.is_file():
        issues.append(f"{label}: no ledger entry written for 64-char gap id")
    else:
        ledger_types = _types_in(ledger.read_text(encoding="utf-8"))
        if GAP64 not in ledger_types:
            issues.append(f"{label}: ledger lost whole 64-char gap id; "
                          f"got={[short_type(t) for t in ledger_types]!r}"[:300])
    issues.extend(_no_shortened(label, raw_mem, ledger, [GAP64]))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} out={out[-260:]!r}")
    return (f"{label}: gap_id_len={len(GAP64)} driver_rc={rc} "
            f"run_type_len={len(matching[-1].get('type')) if matching else None} "
            f"run_status={matching[-1].get('status') if matching else None!r} "
            f"skill_key_kept={GAP64 in skills} "
            f"ledger_type_lens={[len(t) for t in ledger_types]!r} "
            f"ledger_entry_present={GAP64 in ledger_types} "
            f"shortened_60_in_memory=False shortened_60_in_ledger=False")


def gap65_probe(checkout: Path, tmp: Path, label: str) -> str:
    """Gap id over 64 chars: coded error invalid_gap_id, no cut, no ledger."""
    home = tmp / f"home-{label}"
    home.mkdir()
    rc, out = _run_gap_driver(checkout, home, GAP65)
    issues = []
    obj = _result_obj(out)
    if obj.get("res") is not False:
        issues.append(f"{label}: record_self_develop did not return False: "
                      f"{obj.get('res')!r}")
    attempt_script = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from naroth_cli import selfdev\n"
        "home, naroth_dir, gap_id = sys.argv[1], sys.argv[2], sys.argv[3]\n"
        "res = selfdev._attempt_known_gap(\n"
        "    Path(naroth_dir), Path(naroth_dir).parent, home,\n"
        "    {'id': gap_id, 'goal': 'g'}, 'Smart')\n"
        "print('RESULT ' + json.dumps({'status': res.get('status'),\n"
        "    'error': res.get('error'), 'gap': res.get('gap')}))\n"
    )
    rc_a, out_a = r68._run_driver(checkout, home, attempt_script,
                                  str(home), str(checkout / "naroth"), GAP65)
    obj_a = _result_obj(out_a)
    coded = ("invalid_gap_id" in str(obj_a.get("error") or "")
             or "invalid_gap_id" in out_a)
    if rc_a != 0 or "Traceback" in out_a:
        issues.append(f"{label}: attempt driver rc={rc_a}: {out_a[-300:]!r}")
    if not coded or obj_a.get("status") != "error":
        issues.append(f"{label}: no coded error invalid_gap_id from "
                      f"_attempt_known_gap: {out_a[-400:]!r}")
    runs = obj.get("runs") if isinstance(obj.get("runs"), list) else []
    stored = [r.get("type") for r in runs if isinstance(r, dict)]
    if any(isinstance(t, str) and shortened_from(t, GAP65) for t in stored):
        issues.append(f"{label}: memory stores 60-char cut gap id: "
                      f"{[short_type(t) for t in stored]!r}"[:300])
    if GAP65 in stored:
        issues.append(f"{label}: 65-char gap id stored as run type")
    for run in runs:
        if isinstance(run, dict) and run.get("evidence") == "passed_verified":
            issues.append(f"{label}: refused gap produced passed_verified run")
    raw_mem = r64.memory_path(home).read_text(encoding="utf-8") \
        if r64.memory_path(home).is_file() else ""
    ledger = r64.ledger_path(home)
    ledger_types = []
    if ledger.is_file():
        ledger_types = _types_in(ledger.read_text(encoding="utf-8"))
        if any(isinstance(t, str) and shortened_from(t, GAP65)
               for t in ledger_types):
            issues.append(f"{label}: ledger stores 60-char cut gap id")
        if GAP65 in ledger_types:
            issues.append(f"{label}: 65-char gap id in ledger")
    issues.extend(_no_shortened(label, raw_mem, ledger, [GAP65]))
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} out={out[-320:]!r}")
    return (f"{label}: gap_id_len={len(GAP65)} driver_rc={rc} "
            f"record_self_develop_false={obj.get('res') is False} "
            f"attempt_rc={rc_a} attempt_status={obj_a.get('status')!r} "
            f"coded_invalid_gap_id={coded} "
            f"run_types_lens={[len(t) if isinstance(t, str) else None for t in stored]!r} "
            f"ledger_present={ledger.is_file()} "
            f"stored_shortened_60=False ledger_cut=False")


def _run_failure_driver(checkout: Path, home: Path, types: list) -> tuple:
    script = (
        "import json, sys\n"
        "from naroth_cli import selfdev\n"
        "home = sys.argv[1]\n"
        "types = json.loads(sys.argv[2])\n"
        "st = selfdev.load_memory(home)\n"
        "for t in types:\n"
        "    selfdev._apply_outcome(\n"
        "        st, kind='task', task_type=t, strategy='implement',\n"
        "        success=False, status='failed', goal='g',\n"
        "        tests_status='failed', lesson='x', evidence='failed')\n"
        "ok = selfdev.save_memory(st, home)\n"
        "mem = selfdev.load_memory(home)\n"
        "print('RESULT ' + json.dumps({\n"
        "    'ok': ok,\n"
        "    'failure_keys': list((mem.get('failures') or {}).keys()),\n"
        "    'run_types': [r.get('type') for r in mem.get('runs', [])\n"
        "                  if isinstance(r, dict)]}))\n"
    )
    return r68._run_driver(checkout, home, script, str(home),
                           json.dumps(types))


def failure_keys_probe(checkout: Path, tmp: Path, label: str,
                       types: list) -> str:
    """Failure keys keep full run types distinct and uncut."""
    home = tmp / f"home-{label}"
    home.mkdir()
    rc, out = _run_failure_driver(checkout, home, types)
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: driver rc={rc}: {out[-300:]!r}")
    obj = _result_obj(out)
    keys = obj.get("failure_keys") if isinstance(obj.get("failure_keys"),
                                                  list) else []
    for wanted in types:
        if wanted not in keys:
            issues.append(f"{label}: failure key missing for len "
                          f"{len(wanted)} type; keys="
                          f"{[short_type(k) for k in keys]!r}"[:300])
    for key in keys:
        if key not in types:
            issues.append(f"{label}: unexpected failure key "
                          f"len={len(key) if isinstance(key, str) else None} "
                          f"that is not one of the input types")
        if isinstance(key, str) and key.endswith("..."):
            issues.append(f"{label}: failure key ends with ellipsis cut")
    if len(keys) != len(set(keys)):
        issues.append(f"{label}: failure keys collide")
    if set(keys) != set(types):
        issues.append(f"{label}: failure keys do not match the full run "
                      f"types; expected {len(set(types))} keys, got {len(keys)}")
    raw_mem = r64.memory_path(home).read_text(encoding="utf-8") \
        if r64.memory_path(home).is_file() else ""
    for original in types:
        if len(original) > 60:
            cut = original[:57] + "..."
            if cut in raw_mem:
                issues.append(f"{label}: 57+... cut key in memory")
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} out={out[-300:]!r}")
    return (f"{label}: type_lens={[len(t) for t in types]!r} driver_rc={rc} "
            f"failure_key_lens={[len(k) for k in keys]!r} "
            f"distinct_keys={len(set(keys))} "
            f"full_types_kept={all(t in keys for t in types)} "
            f"shared_60_cut=False")


CASES = []

# Re-bound round 67, 68, 69 and 70 rows (105 rows); the round 70 outer
# whitespace row is replaced below with the round 71 stripped expectation.
for _name, _fn in r70.CASES:
    if _name == "R70_F64_outer_whitespace":
        continue
    CASES.append((_name, bound(_fn)))

CASES += [
    ("R70_F64_outer_whitespace",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R70_F64_outer_whitespace",
         "\t  " + TYPE64_A + " \r\n", TYPE64_A,
         expect_verified=True))),
    ("R71_PAD64_matches_unpadded",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R71_PAD64_matches_unpadded",
         "  \t" + TYPE64_A + "\r\n ", TYPE64_A,
         expect_verified=True))),
    ("R71_PAD64_load_memory",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R71_PAD64_load_memory",
         "\n " + TYPE64_A + "\t", TYPE64_A,
         expect_verified=True))),
    ("R71_PAD_SHORT_stripped_verified",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R71_PAD_SHORT_stripped_verified",
         "  implement  ", "implement",
         expect_verified=True))),
    ("R71_PAD_SHORT_mem_stripped_ledger",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R71_PAD_SHORT_mem_stripped_ledger",
         "  implement  ", "implement", ledger_type="implement",
         expect_verified=True))),
    ("R71_PAD65_refused_no_cut",
     bound(lambda checkout, tmp: padded_type_probe(
         checkout, tmp, "R71_PAD65_refused_no_cut",
         "  \t" + GAP65 + " \n", GAP65, expect_verified=False))),
    ("R71_GAP64_stored_whole_with_ledger",
     bound(lambda checkout, tmp: gap64_probe(
         checkout, tmp, "R71_GAP64_stored_whole_with_ledger"))),
    ("R71_GAP65_refused_invalid_gap_id_no_cut",
     bound(lambda checkout, tmp: gap65_probe(
         checkout, tmp, "R71_GAP65_refused_invalid_gap_id_no_cut"))),
    ("R71_FAIL_KEYS_two64_separate",
     bound(lambda checkout, tmp: failure_keys_probe(
         checkout, tmp, "R71_FAIL_KEYS_two64_separate",
         [FAIL64_A, FAIL64_B]))),
    ("R71_FAIL_KEYS_long_short_separate",
     bound(lambda checkout, tmp: failure_keys_probe(
         checkout, tmp, "R71_FAIL_KEYS_long_short_separate",
         [FAIL64_A, FAIL60]))),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r71-") as raw:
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
            finally:
                shutil.rmtree(case_tmp, ignore_errors=True)
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
