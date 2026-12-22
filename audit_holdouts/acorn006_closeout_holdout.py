#!/usr/bin/env python3
"""Acorn 006 closeout holdout written before opening target 9143c9b source.

Target: fleet/acorn-literal-unpacking at
9143c9b2c97e448851f173712b7c99090ba83bd0.

Rules checked from the stated README contract and worker claims:
  - A wildcard `from ... import *` before a bare call, after an alias import,
    between import and call, in a nested scope, in try/with/if, or in a class
    body (before or after the call; a nested-scope wildcard is refused
    conservatively) refuses the source as unsupported_source.
  - A call evaluated before a later wildcard stays checked.
  - Class body calls, decorators, defaults, annotations, and eager
    comprehensions follow the order of their statement.
  - A lazy generator or lambda that reads the module under a wildcard and is
    used only after a restoring import is refused as unsupported_source.
  - A function called before a restoring import is refused; a function
    defined after the restore is checked.
  - A function-local explicit import of the target module binds the name for
    calls in that function, with a module-level wildcard before or after.
    A class body that makes the same name local after the call does not see
    the function-local import; this defect probe was added after code review.
  - The plain no-wildcard control is checked.
  - Four shadowing kinds (Store, class, except, match) for module names and
    aliases, and a nested alias, stay refused.
  - Basic Acorn 003/004/005 controls stay checked/refused as documented.

Run from the audit workspace:
    python3 -B audit_holdouts/acorn006_closeout_holdout.py --checkout /tmp/a71/target
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

TARGET_COMMIT = "9143c9b2c97e448851f173712b7c99090ba83bd0"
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
    # Plain controls.
    ("AC06_plain_control",
     "import sample\nsample.f(1)\n", PASS_STATUS, 1),
    ("AC06_alias_plain_control",
     "import sample as s\ns.f(1)\n", PASS_STATUS, 1),
    # Wildcard shadowing before calls and aliases.
    ("AC06_wildcard_before_bare_call",
     "from other import *\nsample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_after_alias_import",
     "import sample as s\nfrom other import *\ns.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_between_import_and_call",
     "import sample\nfrom other import *\nsample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_in_nested_scope",
     "import sample\n"
     "def g():\n"
     "    from other import *\n"
     "    sample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_in_try",
     "import sample\n"
     "try:\n"
     "    from other import *\n"
     "except ImportError:\n"
     "    pass\n"
     "sample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_in_with",
     "import sample\n"
     "with ctx:\n"
     "    from other import *\n"
     "sample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_wildcard_in_if",
     "import sample\n"
     "if cond:\n"
     "    from other import *\n"
     "sample.f(1)\n", REFUSE_STATUS, 0),
    # Class body order.
    ("AC06_class_body_wildcard_before_call",
     "import sample\n"
     "class C:\n"
     "    from other import *\n"
     "    sample.f(1)\n", REFUSE_STATUS, 0),
    # Wildcard inside the class body is a nested-scope wildcard: refused
    # conservatively even though the call text comes first.
    ("AC06_class_body_call_before_later_wildcard",
     "import sample\n"
     "class C:\n"
     "    sample.f(1)\n"
     "    from other import *\n", REFUSE_STATUS, 0),
    ("AC06_class_body_call_before_top_wildcard",
     "import sample\n"
     "class C:\n"
     "    sample.f(1)\n"
     "from other import *\n", PASS_STATUS, 1),
    # Decorators and defaults follow statement evaluation.
    ("AC06_decorator_before_later_wildcard",
     "import sample\n"
     "@sample.f(1)\n"
     "def g():\n"
     "    pass\n"
     "from other import *\n", PASS_STATUS, 1),
    ("AC06_decorator_after_wildcard",
     "import sample\n"
     "from other import *\n"
     "@sample.f(1)\n"
     "def g():\n"
     "    pass\n", REFUSE_STATUS, 0),
    ("AC06_default_before_later_wildcard",
     "import sample\n"
     "def g(x=sample.f(1)):\n"
     "    pass\n"
     "from other import *\n", PASS_STATUS, 1),
    ("AC06_default_after_wildcard",
     "import sample\n"
     "from other import *\n"
     "def g(x=sample.f(1)):\n"
     "    pass\n", REFUSE_STATUS, 0),
    # Documented precision limits.
    ("AC06_lazy_generator_documented_refusal",
     "import sample\n"
     "from other import *\n"
     "g = (sample.f(1) for _ in range(1))\n"
     "import sample\n"
     "list(g)\n", REFUSE_STATUS, 0),
    ("AC06_lambda_documented_refusal",
     "import sample\n"
     "from other import *\n"
     "f = lambda: sample.f(1)\n"
     "import sample\n"
     "f()\n", REFUSE_STATUS, 0),
    # Eager comprehension vs wildcard order.
    ("AC06_eager_comprehension_before_wildcard",
     "import sample\n"
     "x = [sample.f(1) for _ in range(1)]\n"
     "from other import *\n", PASS_STATUS, 1),
    ("AC06_eager_comprehension_after_wildcard",
     "import sample\n"
     "from other import *\n"
     "x = [sample.f(1) for _ in range(1)]\n", REFUSE_STATUS, 0),
    # Function called before or after a restoring import.
    ("AC06_function_call_before_restoring_import",
     "import sample\n"
     "from other import *\n"
     "def g():\n"
     "    return sample.f(1)\n"
     "g()\n"
     "import sample\n", REFUSE_STATUS, 0),
    ("AC06_top_call_before_restoring_import",
     "import sample\n"
     "from other import *\n"
     "sample.f(1)\n"
     "import sample\n", REFUSE_STATUS, 0),
    ("AC06_function_defined_after_restore",
     "import sample\n"
     "from other import *\n"
     "import sample\n"
     "def g():\n"
     "    return sample.f(1)\n", PASS_STATUS, 1),
    ("AC06_top_restore_after_wildcard",
     "from other import *\n"
     "import sample\n"
     "sample.f(1)\n", PASS_STATUS, 1),
    ("AC06_call_before_later_wildcard_top",
     "import sample\n"
     "sample.f(1)\n"
     "from other import *\n", PASS_STATUS, 1),
    # Function-local explicit import vs module wildcard.
    ("AC06_local_import_module_wildcard_before",
     "from other import *\n"
     "def g():\n"
     "    import sample\n"
     "    return sample.f(1)\n", PASS_STATUS, 1),
    ("AC06_local_import_module_wildcard_after",
     "def g():\n"
     "    import sample\n"
     "    return sample.f(1)\n"
     "from other import *\n", PASS_STATUS, 1),
    ("AC06_local_import_module_wildcard_before_and_after",
     "from other import *\n"
     "def g():\n"
     "    import sample\n"
     "    return sample.f(1)\n"
     "from other import *\n", PASS_STATUS, 1),
    ("AC06_local_import_after_call_in_function",
     "from other import *\n"
     "def g():\n"
     "    sample.f(1)\n"
     "    import sample\n", REFUSE_STATUS, 0),
    # Defect probe added after source review. The class-body import makes
    # `sample` local to the class body, so the earlier class-body call reads
    # the module wildcard, not the enclosing function's local import.
    ("AC06_class_body_call_before_class_local_import",
     "from other import *\n"
     "def h():\n"
     "    import sample\n"
     "    class C:\n"
     "        sample.f(1)\n"
     "        import sample\n"
     "h()\n", REFUSE_STATUS, 0),
    # Shadowing kinds and nested alias.
    ("AC06_shadow_module_store",
     "import sample\n"
     "sample = 1\n"
     "sample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_shadow_module_class",
     "import sample\n"
     "class sample:\n"
     "    pass\n"
     "sample.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_shadow_alias_store",
     "import sample as s\n"
     "s = 1\n"
     "s.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_shadow_alias_class",
     "import sample as s\n"
     "class s:\n"
     "    pass\n"
     "s.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_shadow_alias_except",
     "import sample as s\n"
     "try:\n"
     "    pass\n"
     "except Exception as s:\n"
     "    pass\n"
     "s.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_shadow_alias_match",
     "import sample as s\n"
     "match x:\n"
     "    case s:\n"
     "        pass\n"
     "s.f(1)\n", REFUSE_STATUS, 0),
    ("AC06_nested_alias",
     "def g():\n"
     "    import sample as s\n"
     "    s.f(1)\n", REFUSE_STATUS, 0),
    # Acorn 003/004/005 controls.
    ("AC03_literal_star_unpack_control",
     "import sample\nsample.f(*[1])\n", PASS_STATUS, 1),
    ("AC03_literal_dict_unpack_control",
     "import sample\nsample.f(**{'a': 1})\n", PASS_STATUS, 1),
    ("AC05_alias_shadowed_control",
     "import sample as s\n"
     "s = None\n"
     "s.f(1)\n", REFUSE_STATUS, 0),
]


def _load_acorn(checkout: Path):
    sys.path.insert(0, str(checkout / "naroth"))
    import acorn  # noqa: E402
    return acorn


def _top_status(result) -> str | None:
    if not isinstance(result, dict):
        return None
    for key in ("status", "result", "state"):
        value = result.get(key)
        if isinstance(value, str):
            return value
    return None


def _calls(result) -> list:
    if not isinstance(result, dict):
        return []
    for key in ("calls", "results", "items"):
        value = result.get(key)
        if isinstance(value, list):
            return value
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    acorn = _load_acorn(checkout)
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="acorn006-") as raw:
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
                sha = receipt["source_sha256"]
                result = acorn.inspect_calls(db, "sample", sha, source)
                status = _top_status(result)
                calls = _calls(result)
                if status != expected:
                    issues.append(
                        f"status={status!r}, expected {expected!r}; "
                        f"result={json.dumps(result, sort_keys=True)[:500]}")
                if expected == PASS_STATUS:
                    if want_calls and len(calls) != want_calls:
                        issues.append(f"checked calls count={len(calls)}, "
                                      f"expected {want_calls}; "
                                      f"result={json.dumps(result, sort_keys=True)[:500]}")
                else:
                    if status == PASS_STATUS:
                        issues.append("wrong checked status")
                detail = f"status={status!r} calls={len(calls)}"
            except Exception as exc:  # noqa: BLE001
                issues.append(f"unexpected {type(exc).__name__}: {exc}")
                detail = f"error={type(exc).__name__}"
            if issues:
                print(f"FAIL {name}: " + "; ".join(issues))
            else:
                passed += 1
                print(f"PASS {name}: expected={expected} {detail}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
