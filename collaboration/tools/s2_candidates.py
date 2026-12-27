#!/usr/bin/env python3
"""List candidate edits for the S2 fixture."""
import ast, sys
sys.path.insert(0, "naroth")
from naroth_cli import native_planner
import code_gate69

calc = "def f(i):\n    i -= 2\n    return i\n"
tree = ast.parse(calc)
func = tree.body[0]
target = {"node": func, "data": {"text": calc, "raw": calc.encode(), "tree": tree}, "constants": {}, "path": "calc.py"}
params = native_planner._simple_params(func)
shape = native_planner._straight_line_body(target)
print("params:", params)
print("shape:", shape)
if shape is None:
    print("no straight-line shape"); sys.exit(1)

ex = {"c0": ((5,), 4, "test"), "c1": ((10,), 9, "test"),
      "c2": ((0,), -1, "test"), "c3": ((-2,), -3, "test")}

cands = list(native_planner._straight_line_candidates(target, shape, ex, None))
print("num candidates:", len(cands))

# dedupe by (replace_node location, new_node text)
seen = set()
unique = []
for replace_node, new_node, kind in cands:
    key = (getattr(replace_node,'lineno',0), getattr(replace_node,'col_offset',0), ast.unparse(new_node))
    if key in seen:
        continue
    seen.add(key)
    unique.append((replace_node, new_node, kind))

cases = [((5,), 4), ((10,), 9), ((0,), -1), ((-2,), -3)]
for replace_node, new_node, kind in unique:
    edit, cand_src = native_planner._function_node_edit(target, replace_node, new_node)
    if edit is None:
        print(f"  {ast.unparse(new_node)!r:12s} kind={kind:20s} edit=None")
        continue
    try:
        ok = code_gate69.verify_function(cand_src, "f", params, cases, constants={})
    except Exception as e:
        ok = f"ERR {e}"
    mark = "VERIFY" if ok else ""
    print(f"  {ast.unparse(new_node)!r:12s} kind={kind:20s} verify={ok} {mark}")
    if ok:
        print("     source:", repr(cand_src))
PY