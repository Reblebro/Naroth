#!/usr/bin/env python3
"""Round 72 hidden holdout written before opening target bbdba0f source.

Round 71 observations under test:
  1. `record_self_develop` refuses a bad gap id with a coded result:
     status=error, error=invalid_gap_id, step=record_self_develop, the raw
     value, and the refusing rule; it writes no run, failure key, skill, or
     ledger entry. `_attempt_known_gap` reports the same fields and refuses.
  2. A padded built-in gap id reaches its known talk/probe path, and its plan
     lookup uses the normalized gap key; a padded non-built-in id still
     refuses.
  3. The 64-char gap id rule, 65-char refusal, outer whitespace type rules,
     and long failure-key separation stay unchanged from round 71.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round72_hidden_holdout.py --checkout /tmp/r72/target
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
import main_round68_hidden_holdout as r68
import main_round71_hidden_holdout as r71

TARGET_COMMIT = "bbdba0f37916bd7b5ebacc5941d2e55849d4ff64"
BUILTIN_GAP = "repo-clip-nonpositive-limit"
PADDED_BUILTIN = "  \t" + BUILTIN_GAP + " \r\n"
UNKNOWN_GAP = "acorn-audit-not-a-builtin-gap"
PADDED_UNKNOWN = "  " + UNKNOWN_GAP + " \t"
GAP64 = "g" * 60 + "WXYZ"
GAP65 = "g" * 60 + "WXYZQ"
RAW_BAD = "  " + GAP65 + " \n"


def rebind_all() -> None:
    r71.TARGET_COMMIT = TARGET_COMMIT
    r71.rebind_all()


def bound(fn):
    def wrapper(checkout: Path, tmp: Path) -> str:
        rebind_all()
        return fn(checkout, tmp)
    wrapper.__name__ = getattr(fn, "__name__", "bound_row")
    return wrapper


def _result_obj(out: str) -> dict:
    for line in reversed(out.strip().splitlines()):
        if line.startswith("RESULT "):
            try:
                return json.loads(line[len("RESULT "):])
            except Exception:
                return {}
    return {}


def _contains(value, wanted) -> bool:
    if value == wanted:
        return True
    if isinstance(value, dict):
        return any(_contains(v, wanted) for v in value.values())
    if isinstance(value, list):
        return any(_contains(v, wanted) for v in value)
    return False


def _strings(value) -> list:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out = []
        for v in value.values():
            out.extend(_strings(v))
        return out
    if isinstance(value, list):
        out = []
        for v in value:
            out.extend(_strings(v))
        return out
    return []


def _has_rule(value, raw) -> bool:
    for text in _strings(value):
        if text == raw:
            continue
        low = text.lower()
        if ("64" in low or "gap id" in low or "valid" in low
                or "rule" in low or "allowed" in low):
            return True
    return False


def _no_writes(label: str, home: Path, out: str, obj: dict) -> list:
    issues = []
    if obj.get("err"):
        issues.append(f"{label}: unexpected exception {obj.get('err')!r}")
    if obj.get("runs"):
        issues.append(f"{label}: refusal wrote runs {obj.get('runs')!r}"[:240])
    if obj.get("failures"):
        issues.append(f"{label}: refusal wrote failure keys "
                      f"{list((obj.get('failures') or {}).keys())!r}"[:240])
    if obj.get("skills"):
        issues.append(f"{label}: refusal wrote skills "
                      f"{list((obj.get('skills') or {}).keys())!r}"[:240])
    if r64.ledger_path(home).exists():
        issues.append(f"{label}: refusal wrote a verified ledger")
    mem = r64.memory_path(home)
    if mem.exists():
        raw = mem.read_text(encoding="utf-8")
        if '"passed_verified"' in raw:
            issues.append(f"{label}: refusal wrote passed_verified in memory")
    if "Traceback" in out:
        issues.append(f"{label}: traceback in driver output: {out[-200:]!r}")
    return issues


def _run_attempt(checkout: Path, home: Path, copy: Path, gap_id: str) -> tuple:
    script = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from naroth_cli import selfdev\n"
        "root, home, gap_id = sys.argv[1], sys.argv[2], sys.argv[3]\n"
        "res = None\n"
        "err = None\n"
        "try:\n"
        "    res = selfdev._attempt_known_gap(\n"
        "        Path(root) / 'naroth', Path(root), home,\n"
        "        {'id': gap_id, 'goal': 'fix x', 'strategy': 'known-gap-fix'},\n"
        "        'Smart')\n"
        "except Exception as exc:\n"
        "    err = type(exc).__name__ + ': ' + str(exc)\n"
        "print('RESULT ' + json.dumps({\n"
        "    'res': res, 'err': err}))\n"
    )
    return r68._run_driver(checkout, home, script, str(copy), str(home), gap_id)


def gap65_rebound_probe(checkout: Path, tmp: Path, label: str) -> str:
    """Round 71 row rebound to the round 72 coded falsy refusal contract."""
    home = tmp / f"home-{label}"
    home.mkdir()
    script = (
        "import json, sys\n"
        "from naroth_cli import selfdev\n"
        "home, gap_id = sys.argv[1], sys.argv[2]\n"
        "gap = {'id': gap_id, 'goal': 'fix x', 'strategy': 'known-gap-fix'}\n"
        + r71._gap_report() +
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
        "    'res': res, 'res_bool': bool(res), 'err': err,\n"
        "    'runs': mem.get('runs'), 'skills': mem.get('skills'),\n"
        "    'failures': mem.get('failures')}))\n"
    )
    rc, out = r68._run_driver(checkout, home, script, str(home), GAP65)
    obj = _result_obj(out)
    res = obj.get("res") if isinstance(obj.get("res"), dict) else {}
    issues = []
    if rc != 0 or "Traceback" in out:
        issues.append(f"{label}: driver rc={rc}: {out[-300:]!r}")
    if obj.get("err"):
        issues.append(f"{label}: unexpected exception {obj.get('err')!r}")
    if obj.get("res_bool") is not False:
        issues.append(f"{label}: record refusal is not falsy: "
                      f"bool={obj.get('res_bool')!r}")
    if (res.get("status"), res.get("error"), res.get("step")) != (
            "error", "invalid_gap_id", "record_self_develop"):
        issues.append(f"{label}: wrong coded refusal fields: {res!r}"[:300])
    if res.get("raw") != GAP65:
        issues.append(f"{label}: raw bad gap id not preserved: {res.get('raw')!r}")
    if not _has_rule(res, GAP65):
        issues.append(f"{label}: refusing rule absent: {res!r}"[:300])
    if obj.get("runs") or obj.get("skills") or obj.get("failures"):
        issues.append(f"{label}: refusal wrote state: runs={obj.get('runs')!r} "
                      f"skills={obj.get('skills')!r} "
                      f"failures={obj.get('failures')!r}"[:300])
    if r64.ledger_path(home).exists():
        issues.append(f"{label}: refusal wrote ledger")
    raw_mem = r64.memory_path(home).read_text(encoding="utf-8") \
        if r64.memory_path(home).is_file() else ""
    if GAP65[:57] + "..." in raw_mem:
        issues.append(f"{label}: 57+... cut gap id in memory")
    # _attempt_known_gap refusal and no writes.
    home_a = tmp / f"home-{label}-attempt"
    home_a.mkdir()
    copy = r64.make_copy(checkout, tmp, label + "-attempt")
    rc_a, out_a = _run_attempt(checkout, home_a, copy, GAP65)
    obj_a = _result_obj(out_a)
    res_a = obj_a.get("res") if isinstance(obj_a.get("res"), dict) else {}
    if rc_a != 0 or "Traceback" in out_a:
        issues.append(f"{label}: attempt driver rc={rc_a}: {out_a[-240:]!r}")
    if (res_a.get("status"), res_a.get("error")) != ("error", "invalid_gap_id"):
        issues.append(f"{label}: attempt coded refusal missing: {res_a!r}"[:300])
    if res_a.get("raw") != GAP65 or not _has_rule(res_a, GAP65):
        issues.append(f"{label}: attempt raw/rule missing: {res_a!r}"[:300])
    if r64.ledger_path(home_a).exists() or r64.memory_path(home_a).exists():
        issues.append(f"{label}: attempt refusal wrote memory or ledger")
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} res={res!r}"[:500] + f" out={out[-220:]!r}")
    return (f"{label}: gap_id_len={len(GAP65)} driver_rc={rc} "
            f"record_falsy={obj.get('res_bool') is False} "
            f"status={res.get('status')!r} error={res.get('error')!r} "
            f"step={res.get('step')!r} raw_preserved={res.get('raw') == GAP65} "
            f"rule_present={_has_rule(res, GAP65)} writes_none=True "
            f"attempt_rc={rc_a} attempt_status={res_a.get('status')!r} "
            f"attempt_error={res_a.get('error')!r} "
            f"shortened_60_in_memory=False ledger_cut=False")


def bad_gap_record_probe(checkout: Path, tmp: Path, label: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    rc, out = r71._run_gap_driver(checkout, home, RAW_BAD)
    issues = []
    if rc != 0:
        issues.append(f"{label}: driver rc={rc}")
    obj = _result_obj(out)
    res = obj.get("res")
    issues.extend(_no_writes(label, home, out, obj))
    if not isinstance(res, dict):
        issues.append(f"{label}: record_self_develop result is not a coded "
                      f"dict: {res!r}")
        res = {}
    if res.get("status") != "error":
        issues.append(f"{label}: status={res.get('status')!r}")
    if res.get("error") != "invalid_gap_id":
        issues.append(f"{label}: error={res.get('error')!r}")
    if res.get("step") != "record_self_develop":
        issues.append(f"{label}: step={res.get('step')!r}")
    if not _contains(res, RAW_BAD):
        issues.append(f"{label}: raw bad value absent from result")
    if not _has_rule(res, RAW_BAD):
        issues.append(f"{label}: refusing rule absent from result: {res!r}"[:300])
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} res={res!r}"[:500] + f" out={out[-220:]!r}")
    return (f"{label}: raw_len={len(RAW_BAD)} status={res.get('status')!r} "
            f"error={res.get('error')!r} step={res.get('step')!r} "
            f"raw_preserved={_contains(res, RAW_BAD)} "
            f"rule_present={_has_rule(res, RAW_BAD)} "
            f"writes_none={not obj.get('runs') and not obj.get('skills') and not obj.get('failures')}")


def bad_gap_attempt_probe(checkout: Path, tmp: Path, label: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    copy = r64.make_copy(checkout, tmp, label)
    rc, out = _run_attempt(checkout, home, copy, RAW_BAD)
    issues = []
    if rc != 0:
        issues.append(f"{label}: driver rc={rc}")
    obj = _result_obj(out)
    res = obj.get("res")
    if obj.get("err"):
        issues.append(f"{label}: unexpected exception {obj.get('err')!r}")
    if not isinstance(res, dict):
        issues.append(f"{label}: _attempt_known_gap result is not a coded "
                      f"dict: {res!r}")
        res = {}
    if res.get("status") != "error":
        issues.append(f"{label}: status={res.get('status')!r}")
    if res.get("error") != "invalid_gap_id":
        issues.append(f"{label}: error={res.get('error')!r}")
    if not isinstance(res.get("step"), str) or not res.get("step"):
        issues.append(f"{label}: step missing: {res.get('step')!r}")
    if not _contains(res, RAW_BAD):
        issues.append(f"{label}: raw bad value absent from result")
    if not _has_rule(res, RAW_BAD):
        issues.append(f"{label}: refusing rule absent from result: {res!r}"[:300])
    if r64.ledger_path(home).exists():
        issues.append(f"{label}: attempt wrote a verified ledger")
    if "Traceback" in out:
        issues.append(f"{label}: traceback: {out[-200:]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} res={res!r}"[:500] + f" out={out[-220:]!r}")
    return (f"{label}: raw_len={len(RAW_BAD)} status={res.get('status')!r} "
            f"error={res.get('error')!r} step={res.get('step')!r} "
            f"raw_preserved={_contains(res, RAW_BAD)} "
            f"rule_present={_has_rule(res, RAW_BAD)} writes_none=True")


def padded_builtin_probe(checkout: Path, tmp: Path, label: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    copy = r64.make_copy(checkout, tmp, label)
    rc, out = _run_attempt(checkout, home, copy, PADDED_BUILTIN)
    issues = []
    if rc != 0:
        issues.append(f"{label}: driver rc={rc}")
    if "Traceback" in out:
        issues.append(f"{label}: traceback: {out[-240:]!r}")
    obj = _result_obj(out)
    res = obj.get("res")
    if obj.get("err"):
        issues.append(f"{label}: unexpected exception {obj.get('err')!r}")
    if not isinstance(res, dict):
        issues.append(f"{label}: result is not a dict: {res!r}")
        res = {}
    text = json.dumps(res, sort_keys=True)
    if res.get("error") == "invalid_gap_id":
        issues.append(f"{label}: valid padded built-in id was refused as "
                      f"invalid_gap_id: {text[:300]}")
    low = text.lower()
    if "unknown" in low and BUILTIN_GAP not in text:
        issues.append(f"{label}: padded built-in id treated as unknown: "
                      f"{text[:300]}")
    if BUILTIN_GAP not in text:
        issues.append(f"{label}: normalized built-in gap id absent from "
                      f"result: {text[:300]}")
    if "no probe for this gap" in low:
        issues.append(f"{label}: known probe lookup missed the padded id: "
                      f"{text[:300]}")
    if res.get("gap_closed") is not True:
        issues.append(f"{label}: known probe did not close the gap: "
                      f"{text[:300]}")
    if res.get("applied") is not True:
        issues.append(f"{label}: known plan was not applied: {text[:300]}")
    if not res.get("changed_files"):
        issues.append(f"{label}: known plan changed no file: {text[:300]}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} res={text[:500]} out={out[-220:]!r}")
    return (f"{label}: padded_len={len(PADDED_BUILTIN)} "
            f"normalized_id_seen={BUILTIN_GAP in text} "
            f"gap_closed={res.get('gap_closed')!r} "
            f"applied={res.get('applied')!r} "
            f"changed_files={res.get('changed_files')!r} "
            f"status={res.get('status')!r} error={res.get('error')!r} "
            f"rc={rc}")


def padded_nonbuiltin_probe(checkout: Path, tmp: Path, label: str) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    copy = r64.make_copy(checkout, tmp, label)
    rc, out = _run_attempt(checkout, home, copy, PADDED_UNKNOWN)
    issues = []
    if rc != 0:
        issues.append(f"{label}: driver rc={rc}")
    if "Traceback" in out:
        issues.append(f"{label}: traceback: {out[-240:]!r}")
    obj = _result_obj(out)
    res = obj.get("res")
    if obj.get("err"):
        issues.append(f"{label}: unexpected exception {obj.get('err')!r}")
    if not isinstance(res, dict):
        issues.append(f"{label}: result is not a dict: {res!r}")
        res = {}
    if res.get("error") == "invalid_gap_id":
        issues.append(f"{label}: valid padded non-builtin id refused as "
                      f"invalid_gap_id instead of unknown/refused: {res!r}"[:300])
    if res.get("status") != "error":
        issues.append(f"{label}: padded non-builtin id was not refused with "
                      f"status=error: {res!r}"[:300])
    if not res.get("error"):
        issues.append(f"{label}: padded non-builtin refusal has no coded "
                      f"error: {res!r}"[:300])
    if r64.ledger_path(home).exists():
        issues.append(f"{label}: non-builtin attempt wrote a verified ledger")
    normalized_key_seen = False
    memory_ok = True
    if r64.memory_path(home).exists():
        raw = r64.memory_path(home).read_text(encoding="utf-8")
        if '"passed_verified"' in raw:
            issues.append(f"{label}: non-builtin attempt wrote passed_verified")
        mem = json.loads(raw)
        runs = mem.get("runs") if isinstance(mem.get("runs"), list) else []
        for run in runs:
            if not isinstance(run, dict):
                continue
            t = run.get("type")
            if t == UNKNOWN_GAP:
                normalized_key_seen = True
            elif isinstance(t, str) and t.strip() == UNKNOWN_GAP:
                issues.append(f"{label}: run stored padded raw gap id {t!r}")
        failures = mem.get("failures") if isinstance(mem.get("failures"), dict) else {}
        for key in failures:
            if key == UNKNOWN_GAP:
                normalized_key_seen = True
            elif isinstance(key, str) and key.strip() == UNKNOWN_GAP:
                issues.append(f"{label}: failure key stored padded raw gap id {key!r}")
        if failures and not normalized_key_seen:
            issues.append(f"{label}: failure record lacks normalized gap key")
        memory_ok = "passed_verified" not in raw
    base.need(not issues, "; ".join(issues) +
              f" | rc={rc} res={json.dumps(res, sort_keys=True)[:500]} "
              f"out={out[-220:]!r}")
    return (f"{label}: padded_len={len(PADDED_UNKNOWN)} "
            f"status={res.get('status')!r} error={res.get('error')!r} "
            f"normalized_key_seen={normalized_key_seen} "
            f"memory_no_verified={memory_ok} rc={rc}")


CASES = []

# Re-bound round 67-71 rows, including all 10 round 71 rows. The old
# R71_GAP65 row checked exact `res is False`; round 72 intentionally returns
# a falsy coded refusal dict, so that row is rebound to the new contract.
for _name, _fn in r71.CASES:
    if _name == "R71_GAP65_refused_invalid_gap_id_no_cut":
        CASES.append((_name, bound(lambda checkout, tmp: gap65_rebound_probe(
            checkout, tmp, "R71_GAP65_refused_invalid_gap_id_no_cut"))))
    else:
        CASES.append((_name, bound(_fn)))

CASES += [
    ("R72_BAD_GAP_record_self_develop_coded_refusal",
     bound(lambda checkout, tmp: bad_gap_record_probe(
         checkout, tmp, "R72_BAD_GAP_record_self_develop_coded_refusal"))),
    ("R72_BAD_GAP_attempt_known_gap_coded_refusal",
     bound(lambda checkout, tmp: bad_gap_attempt_probe(
         checkout, tmp, "R72_BAD_GAP_attempt_known_gap_coded_refusal"))),
    ("R72_PADDED_BUILTIN_gap_reaches_known_probe",
     bound(lambda checkout, tmp: padded_builtin_probe(
         checkout, tmp, "R72_PADDED_BUILTIN_gap_reaches_known_probe"))),
    ("R72_PADDED_NONBUILTIN_gap_still_refuses",
     bound(lambda checkout, tmp: padded_nonbuiltin_probe(
         checkout, tmp, "R72_PADDED_NONBUILTIN_gap_still_refuses"))),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r72-") as raw:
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
