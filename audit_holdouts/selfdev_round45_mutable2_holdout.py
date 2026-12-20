#!/usr/bin/env python3
"""Holdout for the Worker 9 mutable-default exception-swallow batch.

Cases:
- B2_6d0_run_example: an unexpected RuntimeError in _execute_function must
  raise coded CliError with step, path calc.py, RuntimeError and original text;
  a normal result mismatch must still return False.
- B2_b63_class_env: a RuntimeError in _initial_class_env evaluation must raise
  coded CliError with step, path calc.py, type and original text; a normal
  class attribute returns its value.
- B2_e2c_initial_defaults: a RuntimeError in _initial_defaults evaluation must
  raise coded CliError with step, path calc.py, type and original text; a
  normal default returns its value.

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_round45_mutable2_holdout.py --checkout <path> [--only PREFIX]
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


def probe_json(checkout: Path, code: str, home: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("__HOLDOUT_JSON__")]
    base.need(
        proc.returncode == 0 and lines and "Traceback" not in proc.stderr,
        f"probe failed rc={proc.returncode} stderr={proc.stderr[-1200:]!r} stdout={proc.stdout[-800:]!r}",
    )
    try:
        return json.loads(lines[-1][len("__HOLDOUT_JSON__"):])
    except Exception as exc:
        raise base.CheckFailure(f"bad probe JSON: {exc!r}") from exc


EXAMPLE_PROBE = r'''
import ast, json
from unittest import mock
from naroth_cli import mutable_default_argument as md, config

func = ast.parse("def f(x):\n    return x\n").body[0]
target = {"path": "calc.py"}
example = {"args": [], "expected": 5}
out = {"raised": None}
try:
    with mock.patch.object(
        md, "_execute_function", side_effect=RuntimeError("synthetic example probe"),
    ):
        result = md._run_example(func, example, target=target, helpers={}, class_env={})
    out["raised"] = "RETURNED"
    out["returned"] = result
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)

with mock.patch.object(md, "_execute_function", return_value=7):
    out["mismatch"] = md._run_example(func, example, target=target, helpers={}, class_env={})
with mock.patch.object(md, "_execute_function", return_value=5):
    out["match"] = md._run_example(func, example, target=target, helpers={}, class_env={})
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

CLASS_ENV_PROBE = r'''
import ast, json
from unittest import mock
from naroth_cli import mutable_default_argument as md, config

target = {"path": "calc.py", "class_attrs": {"X": ast.Constant(1)}}
out = {"raised": None}
try:
    with mock.patch.object(
        md, "_eval", side_effect=RuntimeError("synthetic class env probe"),
    ):
        result = md._initial_class_env(target, {})
    out["raised"] = "RETURNED"
    out["returned"] = result
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["normal"] = md._initial_class_env(target, {})
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

DEFAULTS_PROBE = r'''
import ast, json
from unittest import mock
from naroth_cli import mutable_default_argument as md, config

func = ast.parse("def f(x=make()):\n    return x\n").body[0]
target = {"path": "calc.py", "is_method": False}
out = {"raised": None}
try:
    with mock.patch.object(
        md, "_eval", side_effect=RuntimeError("synthetic default probe"),
    ):
        result = md._initial_defaults(func, target, {}, {})
    out["raised"] = "RETURNED"
    out["returned"] = result
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
normal_func = ast.parse("def f(x=5):\n    return x\n").body[0]
out["normal"] = md._initial_defaults(normal_func, target, {}, {})
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def check_coded_error(data: dict, label: str, step_tokens: set[str], original: str):
    base.need(data.get("raised") == "CliError", f"{label}: did not raise CliError: {data!r}")
    message = str(data.get("message") or "")
    base.need(any(tok.lower() in message.lower() for tok in step_tokens),
              f"{label}: message lacks step token {sorted(step_tokens)!r}: {message!r}")
    base.need("calc.py" in message, f"{label}: message lacks file path calc.py: {message!r}")
    base.need("RuntimeError" in message, f"{label}: message lacks RuntimeError: {message!r}")
    base.need(original in message, f"{label}: message lacks original text {original!r}: {message!r}")
    base.need(data.get("cause_type") == "RuntimeError",
              f"{label}: cause type={data.get('cause_type')!r}, expected RuntimeError")
    base.need(original in str(data.get("cause_text") or ""),
              f"{label}: cause text lacks original text: {data.get('cause_text')!r}")


def case_run_example(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, EXAMPLE_PROBE, home)
    check_coded_error(data, "mutable-default example run", {"example", "run"}, "synthetic example probe")
    base.need(data.get("mismatch") is False, f"normal mismatch changed: {data.get('mismatch')!r}")
    base.need(data.get("match") is True, f"normal match changed: {data.get('match')!r}")
    return "PASS", "example RuntimeError raises coded CliError; normal match stays boolean"


def case_class_env(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, CLASS_ENV_PROBE, home)
    check_coded_error(data, "mutable-default class env", {"class", "env"}, "synthetic class env probe")
    base.need(data.get("normal") == {"X": 1}, f"normal class env changed: {data.get('normal')!r}")
    return "PASS", "class-env RuntimeError raises coded CliError; normal env returns values"


def case_initial_defaults(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, DEFAULTS_PROBE, home)
    check_coded_error(data, "mutable-default initial defaults", {"default"}, "synthetic default probe")
    base.need(data.get("normal") == {"x": 5}, f"normal defaults changed: {data.get('normal')!r}")
    return "PASS", "default RuntimeError raises coded CliError; normal defaults return values"


CASES = [
    ("B2_6d0_run_example", case_run_example),
    ("B2_b63_class_env", case_class_env),
    ("B2_e2c_initial_defaults", case_initial_defaults),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    selected = [
        (cid, func) for cid, func in CASES
        if not args.only or any(cid.startswith(prefix) or prefix in cid for prefix in args.only)
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="selfdev-r45-b2-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(selected, 1):
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", detail))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
