#!/usr/bin/env python3
"""Acorn 006 deferred-body probes written before opening target c5aeb48.

Contract stated by Worker 1:
  - A matched call inside a lambda, generator expression, or list/set/dict
    comprehension (including async comprehension) is refused as
    unsupported_source when a wildcard `from ... import *` exists anywhere
    in the module.
  - This refusal happens before an enclosing function or class import can
    accept the call.
  - Direct calls in a function or class body keep the earlier binding rules.
  - The same deferred bodies without any wildcard stay checked.
  - A module-level direct call after a restoring import stays checked.

Run:
    python3 -B audit_holdouts/acorn006_deferred_body_holdout.py --checkout /tmp/a73/target
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

TARGET_COMMIT = "c5aeb48026b473c900e641b316aa266549d90dda"
MODULE_SOURCE = (
    "def f(a=1):\n"
    "    return a\n"
    "\n"
    "def g(a, b=2):\n"
    "    return a + b\n"
)
PASS_STATUS = "checked"
REFUSE_STATUS = "unsupported_source"

CASES = [
    # Reproducer from the previous audit.
    ("AC06_DEF_class_body_lambda_reproducer",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    f = lambda: sample.f(1)\n",
     REFUSE_STATUS, 0),
    # Adjacent shapes under a wildcard.
    ("AC06_DEF_lambda_inside_method_wild",
     "from other import *\n"
     "import sample\n"
     "class C:\n"
     "    def m(self):\n"
     "        return lambda: sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_lambda_inside_function_local_import_wild",
     "from other import *\n"
     "def h():\n"
     "    import sample\n"
     "    return lambda: sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_comp_inside_class_inside_function_wild",
     "from other import *\n"
     "def h():\n"
     "    import sample\n"
     "    class C:\n"
     "        x = [sample.f(1) for _ in range(1)]\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_lambda_default_wild",
     "from other import *\n"
     "import sample\n"
     "def g(cb=lambda: sample.f(1)):\n"
     "    pass\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_lambda_default_expr_wild",
     "from other import *\n"
     "def g(cb=lambda x=sample.f(1): x):\n"
     "    pass\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_comp_in_decorator_wild",
     "from other import *\n"
     "import sample\n"
     "@[sample.f(1) for _ in range(1)][0]\n"
     "def g():\n"
     "    pass\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_nested_comp_wild",
     "from other import *\n"
     "import sample\n"
     "x = [[sample.f(1) for _ in range(1)] for _ in range(1)]\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_async_comp_wild",
     "from other import *\n"
     "import sample\n"
     "async def h():\n"
     "    return [sample.f(1) async for _ in agen()]\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_lambda_wild_after",
     "import sample\n"
     "f = lambda: sample.f(1)\n"
     "from other import *\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_generator_wild_after",
     "import sample\n"
     "g = (sample.f(1) for _ in range(1))\n"
     "from other import *\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_listcomp_wild_after",
     "import sample\n"
     "x = [sample.f(1) for _ in range(1)]\n"
     "from other import *\n",
     REFUSE_STATUS, 0),
    # Lambda default expression is evaluated eagerly when the enclosing
    # statement runs, so a restore before or a wildcard after is checked.
    ("AC06_DEF_lambda_default_expr_restore_checked",
     "from other import *\n"
     "import sample\n"
     "def g(cb=lambda x=sample.f(1): x):\n"
     "    pass\n",
     PASS_STATUS, 1),
    ("AC06_DEF_lambda_default_expr_wild_after_checked",
     "import sample\n"
     "def g(cb=lambda x=sample.f(1): x):\n"
     "    pass\n"
     "from other import *\n",
     PASS_STATUS, 1),
    ("AC06_DEF_setcomp_wild",
     "from other import *\n"
     "import sample\n"
     "x = {sample.f(1) for _ in range(1)}\n",
     REFUSE_STATUS, 0),
    ("AC06_DEF_dictcomp_wild",
     "from other import *\n"
     "import sample\n"
     "x = {i: sample.f(1) for i in range(1)}\n",
     REFUSE_STATUS, 0),
    # Direct call controls under wildcard/restore.
    ("AC06_DEF_direct_top_call_after_restore",
     "from other import *\n"
     "import sample\n"
     "sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_DEF_direct_class_own_import_wild",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    sample.f(1)\n",
     PASS_STATUS, 1),
    # Same bodies without a wildcard: must stay checked.
    ("AC06_DEF_lambda_inside_method_no_wild",
     "import sample\n"
     "class C:\n"
     "    def m(self):\n"
     "        return lambda: sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_DEF_comp_inside_class_inside_function_no_wild",
     "import sample\n"
     "def h():\n"
     "    class C:\n"
     "        x = [sample.f(1) for _ in range(1)]\n",
     PASS_STATUS, 1),
    ("AC06_DEF_lambda_default_no_wild",
     "import sample\n"
     "def g(cb=lambda: sample.f(1)):\n"
     "    pass\n",
     PASS_STATUS, 1),
    ("AC06_DEF_lambda_default_expr_no_wild",
     "import sample\n"
     "def g(cb=lambda x=sample.f(1): x):\n"
     "    pass\n",
     PASS_STATUS, 1),
    ("AC06_DEF_comp_in_decorator_no_wild",
     "import sample\n"
     "@[sample.f(1) for _ in range(1)][0]\n"
     "def g():\n"
     "    pass\n",
     PASS_STATUS, 1),
    ("AC06_DEF_nested_comp_no_wild",
     "import sample\n"
     "x = [[sample.f(1) for _ in range(1)] for _ in range(1)]\n",
     PASS_STATUS, 1),
    ("AC06_DEF_async_comp_no_wild",
     "import sample\n"
     "async def h():\n"
     "    return [sample.f(1) async for _ in agen()]\n",
     PASS_STATUS, 1),
    ("AC06_DEF_lambda_no_wild",
     "import sample\n"
     "f = lambda: sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_DEF_generator_no_wild",
     "import sample\n"
     "g = (sample.f(1) for _ in range(1))\n",
     PASS_STATUS, 1),
    ("AC06_DEF_setcomp_no_wild",
     "import sample\n"
     "x = {sample.f(1) for _ in range(1)}\n",
     PASS_STATUS, 1),
    ("AC06_DEF_dictcomp_no_wild",
     "import sample\n"
     "x = {i: sample.f(1) for i in range(1)}\n",
     PASS_STATUS, 1),
    ("AC06_DEF_class_body_lambda_no_wild",
     "import sample\n"
     "class C:\n"
     "    import sample\n"
     "    f = lambda: sample.f(1)\n",
     PASS_STATUS, 1),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    sys.path.insert(0, str(args.checkout.resolve() / "naroth"))
    import acorn  # noqa: E402

    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="acorn006-def-") as raw:
        root = Path(raw)
        for index, (name, source, expected, want_calls) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_dir = root / f"{index:02d}-{name}"
            case_dir.mkdir()
            db = case_dir / "waypoints.sqlite"
            issues = []
            try:
                receipt = acorn.learn_signature(
                    db, "sample", "f", MODULE_SOURCE, "acorn audit fixture")
                result = acorn.inspect_calls(
                    db, "sample", receipt["source_sha256"], source)
                status = result.get("status")
                calls = result.get("calls", [])
                reason = result.get("reason")
                if status != expected:
                    issues.append(
                        f"status={status!r}, expected {expected!r}; "
                        f"reason={reason!r}; "
                        f"result={json.dumps(result, sort_keys=True)[:500]}")
                if expected == PASS_STATUS and len(calls) != want_calls:
                    issues.append(
                        f"checked calls count={len(calls)}, expected {want_calls}; "
                        f"result={json.dumps(result, sort_keys=True)[:500]}")
                detail = f"status={status!r} calls={len(calls)} reason={reason!r}"
            except Exception as exc:  # noqa: BLE001
                issues.append(f"unexpected {type(exc).__name__}: {exc}")
                detail = f"error={type(exc).__name__}"
            if issues:
                print(f"FAIL {name}: " + "; ".join(issues))
            else:
                passed += 1
                print(f"PASS {name}: expected={expected} {detail}")
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
