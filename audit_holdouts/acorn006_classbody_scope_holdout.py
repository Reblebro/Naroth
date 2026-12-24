#!/usr/bin/env python3
"""Acorn 006 class-body scope probes for target bf81755.

Run:
    python3 -B audit_holdouts/acorn006_classbody_scope_holdout.py --checkout /tmp/a72/target

The first rows cover the requested class-body scope checks. The last three
rows record a wrong `checked` defect found during this re-audit: a class-body
import is accepted for a lambda, generator expression, or comprehension body,
but those bodies resolve the name in global scope, not class scope.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

TARGET_COMMIT = "bf81755cca093e36a3356801222f747442661e28"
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
    ("AC06_cb_nested_class_in_function_own_import",
     "from other import *\n"
     "def h():\n"
     "    class C:\n"
     "        import sample\n"
     "        sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_cb_nested_class_in_function_own_import_after_call",
     "from other import *\n"
     "def h():\n"
     "    class C:\n"
     "        sample.f(1)\n"
     "        import sample\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_nested_class_in_function_no_own_import",
     "from other import *\n"
     "def h():\n"
     "    class C:\n"
     "        sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_in_class_no_inner_import",
     "from other import *\n"
     "class A:\n"
     "    import sample\n"
     "    class B:\n"
     "        sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_in_class_inner_import",
     "from other import *\n"
     "class A:\n"
     "    import sample\n"
     "    class B:\n"
     "        import sample\n"
     "        sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_cb_class_in_class_inner_import_after_call",
     "from other import *\n"
     "class A:\n"
     "    import sample\n"
     "    class B:\n"
     "        sample.f(1)\n"
     "        import sample\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_global_import_no_wildcard",
     "import sample\n"
     "class C:\n"
     "    sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_cb_top_wildcard_then_restore_global",
     "from other import *\n"
     "import sample\n"
     "class C:\n"
     "    sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_cb_class_own_import_with_top_wildcard",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    sample.f(1)\n",
     PASS_STATUS, 1),
    ("AC06_cb_class_wildcard_before_class_import",
     "import sample\n"
     "class C:\n"
     "    from other import *\n"
     "    import sample\n"
     "    sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_own_import_method_body",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    def m(self):\n"
     "        return sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_own_import_method_default",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    def m(self, x=sample.f(1)):\n"
     "        pass\n",
     PASS_STATUS, 1),
    # Defect rows added after source review: expected refusal, actual checked.
    ("AC06_cb_class_own_import_lambda_body",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    f = lambda: sample.f(1)\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_own_import_generator_body",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    g = (sample.f(1) for _ in range(1))\n",
     REFUSE_STATUS, 0),
    ("AC06_cb_class_own_import_listcomp_body",
     "from other import *\n"
     "class C:\n"
     "    import sample\n"
     "    x = [sample.f(1) for _ in range(1)]\n",
     REFUSE_STATUS, 0),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    args = ap.parse_args()
    sys.path.insert(0, str(args.checkout.resolve() / "naroth"))
    import acorn  # noqa: E402

    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="acorn006-cb-") as raw:
        root = Path(raw)
        for index, (name, source, expected, want_calls) in enumerate(CASES, 1):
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
                if status != expected:
                    issues.append(
                        f"status={status!r}, expected {expected!r}; "
                        f"result={json.dumps(result, sort_keys=True)[:500]}")
                if expected == PASS_STATUS and len(calls) != want_calls:
                    issues.append(
                        f"checked calls count={len(calls)}, expected {want_calls}; "
                        f"result={json.dumps(result, sort_keys=True)[:500]}")
                detail = f"status={status!r} calls={len(calls)} reason={result.get('reason')!r}"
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
