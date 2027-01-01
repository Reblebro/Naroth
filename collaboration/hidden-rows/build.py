#!/usr/bin/env python3
"""Build helper: inject a defect, check every kind's accept predicate."""
import sys, inspect, ast, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import native_planner as np


def kinds():
    out = []
    for name in sorted(dir(np)):
        if not name.startswith("_try_"):
            continue
        fn = getattr(np, name)
        try:
            sig = inspect.signature(fn)
            if list(sig.parameters.keys())[:3] != ["name", "target", "task"]:
                continue
        except Exception:
            continue
        out.append((name, fn))
    return out


def check(defective, fname="f"):
    target = {"node": ast.parse(defective).body[0] if not defective.strip().startswith("def helper") else ast.parse(defective).body[1],
              "path": "t.py",
              "data": {"text": defective, "raw": defective.encode(), "tree": ast.parse(defective)}}
    # pick the function named fname
    for node in ast.parse(defective).body:
        if isinstance(node, ast.FunctionDef) and node.name == fname:
            target["node"] = node
            break
    results = {}
    for name, fn in kinds():
        try:
            edit, info = fn(fname, target, "Fix " + fname, test_command=None)
            results[name] = bool(info.get("applicable"))
        except Exception:
            results[name] = False
    return results


ROWS = {
    "hidden_arg_order": '''def hidden_arg_order_helper(a, b):
    return a - b

def hidden_arg_order(x, y):
    return hidden_arg_order_helper(x, y)
''',
    "hidden_wrong_var": '''def hidden_wrong_var(a, b):
    x = a + 1
    y = b + 2
    return x
''',
    "hidden_missing_return": '''def hidden_missing_return(cond, x):
    if cond:
        pass
    return x
''',
    "hidden_set_to_list": '''def hidden_set_to_list(a, b):
    return {a, b}
''',
    "hidden_wrong_key": '''def hidden_wrong_key(d):
    return d["foo"]
''',
    "hidden_wrong_attr": '''def hidden_wrong_attr(obj):
    return obj.foo
''',
    "hidden_t_strconcat": '''def hidden_t_strconcat():
    return "a" + "b"
''',
    "hidden_t_bool": '''def hidden_t_bool(x, y):
    return x and y
''',
    "hidden_t_int": '''def hidden_t_int(x):
    return x + 1
''',
    "hidden_t_method": '''def hidden_t_method(s):
    return s.lower()
''',
    "hidden_t_varname": '''def hidden_t_varname(a, b):
    x = a + 1
    y = b + 2
    return x
''',
    "hidden_t_argorder": '''def hidden_t_argorder_helper(a, b):
    return a - b

def hidden_t_argorder(x, y):
    return hidden_t_argorder_helper(x, y)
''',
    "hidden_t_arith": '''def hidden_t_arith(a, b):
    return a + b
''',
    "hidden_t_index": '''def hidden_t_index(items):
    return items[0]
''',
}


INJECTED = {
    "hidden_arg_order": "    return hidden_arg_order_helper(x, y)  # should be helper(y, x)",
    "hidden_wrong_var": "    return x  # should be return y",
    "hidden_missing_return": "    if cond:\n        pass  # missing: return x + 1",
    "hidden_set_to_list": "    return {a, b}  # should be [a, b]",
    "hidden_wrong_key": '    return d["foo"]  # should be d["bar"]',
    "hidden_wrong_attr": "    return obj.foo  # should be obj.bar",
    "hidden_t_strconcat": '    return "a" + "b"  # should be "a" + "/" + "b"',
    "hidden_t_bool": "    return x and y  # should be x or y",
    "hidden_t_int": "    return x + 1  # should be x + 2",
    "hidden_t_method": "    return s.lower()  # should be s.strip()",
    "hidden_t_varname": "    return x  # should be return y",
    "hidden_t_argorder": "    return hidden_t_argorder_helper(x, y)  # should be helper(y, x)",
    "hidden_t_arith": "    return a + b  # should be a - b",
    "hidden_t_index": "    return items[0]  # should be items[1]",
}

def main():
    for row, src in ROWS.items():
        res = check(src, row if row.startswith("hidden_") else "f")
        # function name is the row name
        res = check(src, row)
        print(f"=== {row} ===")
        print("injected line:", INJECTED.get(row, "(see source)"))
        for k in sorted(res):
            print(f"  {k}: {'yes' if res[k] else 'no'}")
        outside = all(not v for v in res.values())
        print(f"outside-library: {'yes' if outside else 'no'}")
        print()


if __name__ == "__main__":
    main()
PY