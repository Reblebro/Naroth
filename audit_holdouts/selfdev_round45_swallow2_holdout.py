#!/usr/bin/env python3
"""Holdout for the Worker 9 exception-swallow batch after 3db6e76b.

Cases:
- B1_bb1_selftest_patch_check: a git apply --check ValueError in selftest
  must raise coded CliError with step name, ValueError and original text; the
  self-test must not print PASSED.
- B1_c54_selftest_branch_read: a branch --show-current ValueError must raise
  coded CliError with step name, ValueError and original text.
- B1_6e9_missing_return_decode: invalid UTF-8 test bytes in _test_texts must
  raise coded CliError with step name, path, UnicodeDecodeError and original
  text, not skip the file.
- B1_ba1_missing_return_execute: an unexpected RuntimeError in _execute must
  raise coded CliError; normal bounded outcomes (loop budget, valid return)
  must still return outcomes, not raise.
- B1_571_missing_return_match: an __eq__ RuntimeError in _matches must raise
  coded CliError with step name, RuntimeError and original text; normal match
  and mismatch must still return booleans.

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_round45_swallow2_holdout.py --checkout <path> [--only PREFIX]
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


def run_probe(checkout: Path, code: str, home: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    return subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )


def probe_json(checkout: Path, code: str, home: Path):
    proc = run_probe(checkout, code, home)
    lines = [line for line in proc.stdout.splitlines() if line.startswith("__HOLDOUT_JSON__")]
    base.need(
        proc.returncode == 0 and lines and "Traceback" not in proc.stderr,
        f"probe failed rc={proc.returncode} stderr={proc.stderr[-1200:]!r} stdout={proc.stdout[-800:]!r}",
    )
    try:
        return json.loads(lines[-1][len("__HOLDOUT_JSON__"):])
    except Exception as exc:
        raise base.CheckFailure(f"bad probe JSON: {exc!r}; {lines[-1][:500]!r}") from exc


SELFTEST_PROBE = r'''
import contextlib, io, json
from unittest import mock
from naroth_cli import selftest, config

real_git = selftest.repo_lib.git
FAIL_KIND = "PATCH"
if FAIL_KIND == "PATCH":
    def fake_git(repo, *args, **kwargs):
        if "apply" in args and "--check" in args:
            raise ValueError("synthetic patch probe")
        return real_git(repo, *args, **kwargs)
else:
    def fake_git(repo, *args, **kwargs):
        if "branch" in args and "--show-current" in args:
            raise ValueError("synthetic branch probe")
        return real_git(repo, *args, **kwargs)

out = {"raised": None, "rc": None}
outbuf = io.StringIO()
errbuf = io.StringIO()
try:
    with mock.patch.object(selftest.repo_lib, "git", side_effect=fake_git), \
            contextlib.redirect_stdout(outbuf), contextlib.redirect_stderr(errbuf):
        try:
            out["rc"] = selftest.run_self_test()
        except config.CliError as exc:
            out["raised"] = "CliError"
            out["message"] = str(exc)
            cause = exc.__cause__
            out["cause_type"] = type(cause).__name__ if cause is not None else None
            out["cause_text"] = str(cause) if cause is not None else None
        except Exception as exc:
            out["raised"] = type(exc).__name__
            out["message"] = str(exc)
except Exception as exc:
    out["probe_error"] = repr(exc)
out["stdout"] = outbuf.getvalue()[-2500:]
out["stderr"] = errbuf.getvalue()[-1500:]
print("__HOLDOUT_JSON__" + json.dumps(out))
'''.replace('FAIL_KIND = "PATCH"', 'FAIL_KIND = "__KIND__"')

DECODE_PROBE = r'''
import json
from naroth_cli import missing_return_repair as mr, config

out = {"raised": None}
files = {"test_bad.py": {"raw": b"def test_bad():\n    bad(\xff)\n"}}
try:
    result = mr._test_texts(files, set(), set(), "bad")
    out["returned_type"] = type(result).__name__
    out["returned"] = [repr(x) for x in (result or [])]
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

EXECUTE_PROBE = r'''
import ast, json
from unittest import mock
from naroth_cli import missing_return_repair as mr, config

out = {"unexpected_raised": None, "normal_raised": None}
func = ast.parse("def f(x):\n    return x + 1\n").body[0]
try:
    with mock.patch.object(
        mr, "_eval", side_effect=RuntimeError("synthetic unexpected execute probe"),
    ):
        result = mr._execute(func, [1])
    out["unexpected_raised"] = "RETURNED"
    out["unexpected_returned"] = repr(result)
except config.CliError as exc:
    out["unexpected_raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["unexpected_raised"] = type(exc).__name__
    out["message"] = str(exc)

valid = ast.parse("def f(x):\n    return x + 1\n").body[0]
try:
    result = mr._execute(valid, [1])
    out["valid_returned"] = [bool(result[0]), result[1]]
except Exception as exc:
    out["valid_raised"] = type(exc).__name__
    out["valid_message"] = str(exc)

loop = ast.parse("def f():\n    while True:\n        pass\n").body[0]
try:
    result = mr._execute(loop, [])
    out["normal_returned"] = [bool(result[0]), type(result[1]).__name__, str(result[1])]
except config.CliError as exc:
    out["normal_raised"] = "CliError"
    out["normal_message"] = str(exc)
except Exception as exc:
    out["normal_raised"] = type(exc).__name__
    out["normal_message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

MATCH_PROBE = r'''
import json
from naroth_cli import missing_return_repair as mr, config

class Boom:
    def __eq__(self, other):
        raise RuntimeError("synthetic match compare probe")

out = {"raised": None}
try:
    value = mr._matches(True, Boom(), 1)
    out["raised"] = "RETURNED"
    out["returned"] = value
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["normal"] = [
    mr._matches(True, 2, 2),
    mr._matches(True, 2, 3),
    mr._matches(False, Boom(), 1),
]
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def check_coded_error(data: dict, label: str, step_tokens: set[str], original: str,
                      cause_type: str, require_path: str | None = None):
    base.need(data.get("raised") == "CliError", f"{label}: did not raise CliError: {data!r}")
    message = str(data.get("message") or "")
    base.need(any(tok.lower() in message.lower() for tok in step_tokens),
              f"{label}: message lacks step token {sorted(step_tokens)!r}: {message!r}")
    base.need(cause_type in message,
              f"{label}: message lacks exception type {cause_type!r}: {message!r}")
    base.need(original in message,
              f"{label}: message lacks original text {original!r}: {message!r}")
    base.need(data.get("cause_type") == cause_type,
              f"{label}: cause type={data.get('cause_type')!r}, expected {cause_type!r}")
    base.need(original in str(data.get("cause_text") or ""),
              f"{label}: cause text={data.get('cause_text')!r} lacks {original!r}")
    if require_path is not None:
        base.need(require_path in message,
                  f"{label}: message lacks path {require_path!r}: {message!r}")


def case_selftest_patch(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(
        checkout, SELFTEST_PROBE.replace('"__KIND__"', '"PATCH"'), home,
    )
    base.need(data.get("probe_error") is None, f"patch probe error: {data.get('probe_error')}")
    check_coded_error(
        {"raised": data.get("raised"), "message": data.get("message"),
         "cause_type": data.get("cause_type"), "cause_text": data.get("cause_text")},
        "self-test patch check", {"patch", "apply", "check"}, "synthetic patch probe", "ValueError",
    )
    combined = str(data.get("stdout") or "") + str(data.get("stderr") or "")
    base.need("NAROTH SELF-TEST PASSED" not in combined,
              f"self-test printed PASSED after patch-check failure: {combined[-800:]!r}")
    return "PASS", "patch-check ValueError raises coded CliError and cannot print PASSED"


def case_selftest_branch(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(
        checkout, SELFTEST_PROBE.replace('"__KIND__"', '"BRANCH"'), home,
    )
    base.need(data.get("probe_error") is None, f"branch probe error: {data.get('probe_error')}")
    check_coded_error(
        {"raised": data.get("raised"), "message": data.get("message"),
         "cause_type": data.get("cause_type"), "cause_text": data.get("cause_text")},
        "self-test branch read", {"branch"}, "synthetic branch probe", "ValueError",
    )
    combined = str(data.get("stdout") or "") + str(data.get("stderr") or "")
    base.need("NAROTH SELF-TEST PASSED" not in combined,
              f"self-test printed PASSED after branch-read failure: {combined[-800:]!r}")
    return "PASS", "branch-read ValueError raises coded CliError and cannot print PASSED"


def case_decode(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, DECODE_PROBE, home)
    check_coded_error(
        data, "missing-return test decode", {"decode", "test", "text"},
        "invalid start byte", "UnicodeDecodeError", require_path="test_bad.py",
    )
    return "PASS", "invalid UTF-8 test text raises coded CliError with path, type and text"


def case_execute(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, EXECUTE_PROBE, home)
    check_coded_error(
        {"raised": data.get("unexpected_raised"), "message": data.get("message"),
         "cause_type": data.get("cause_type"), "cause_text": data.get("cause_text")},
        "missing-return unexpected execute", {"execute", "missing-return"},
        "synthetic unexpected execute probe", "RuntimeError",
    )
    base.need(data.get("unexpected_raised") == "CliError",
              f"unexpected execute did not raise CliError: {data!r}")
    base.need(data.get("normal_raised") is None,
              f"normal bounded outcome raised: {data.get('normal_raised')}: {data.get('normal_message')!r}")
    normal = data.get("normal_returned")
    base.need(isinstance(normal, list) and len(normal) == 3 and normal[0] is False
              and normal[1] == "ValueError" and "loop budget" in normal[2],
              f"normal loop-budget outcome changed: {normal!r}")
    base.need(data.get("valid_returned") == [True, 2],
              f"normal valid execute changed: {data.get('valid_returned')!r}")
    return "PASS", "unexpected execute raises CliError; normal bounded outcomes stay outcomes"


def case_match(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, MATCH_PROBE, home)
    check_coded_error(
        data, "missing-return match compare", {"match", "compare"},
        "synthetic match compare probe", "RuntimeError",
    )
    base.need(data.get("normal") == [True, False, False],
              f"normal matches changed: {data.get('normal')!r}")
    return "PASS", "comparison RuntimeError raises coded CliError; normal matches return booleans"


CASES = [
    ("B1_bb1_selftest_patch_check", case_selftest_patch),
    ("B1_c54_selftest_branch_read", case_selftest_branch),
    ("B1_6e9_missing_return_decode", case_decode),
    ("B1_ba1_missing_return_execute", case_execute),
    ("B1_571_missing_return_match", case_match),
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
    with tempfile.TemporaryDirectory(prefix="selfdev-r45-b1-") as temp:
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
