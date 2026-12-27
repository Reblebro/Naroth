#!/usr/bin/env python3
"""List candidate edits for the S2 fixture."""
import ast, sys
sys.path.insert(0, "naroth")
from naroth_cli import native_planner

calc = "def f(i):\n    i -= 2\n    return i\n"
tree = ast.parse(calc)
func = tree.body[0]
target = {"node": func, "data": {"text": calc, "raw": calc.encode(), "tree": tree}, "constants": {}}
params = native_planner._simple_params(func)
shape = native_planner._straight_line_body(target)
print("params:", params)
print("shape:", shape)
if shape is None:
    print("no straight-line shape"); sys.exit(1)

ex = {}
ex[("case", 0)] = (((5,),), 4, "test") if False else None
# build example dict in the format (args, expected, source)
ex = {}
ex["c0"] = ((5,), 4, "test")
ex["c1"] = ((10,), 9, "test")
# _straight_line_candidates expects examples.values() -> (args, expected, source)
# args must be a tuple; examples dict values are (args_tuple, expected, source)
ex2 = {}
ex2["c0"] = (((5,),), 4, "test")
ex2["c1"] = (((10,),), 9, "test")
# Actually examples.values() yields (args, expected, _source) where args is the args tuple
ex3 = {}
ex3["c0"] = ((5,), 4, "test")
ex3["c1"] = ((10,), 9, "test")

cands = list(native_planner._straight_line_candidates(target, shape, ex3, None))
print("num candidates:", len(cands))

# Collect unique candidate new_node texts
seen = set()
unique = []
for replace_node, new_node, kind in cands:
    txt = ast.unparse(new_node)
    if txt in seen:
        continue
    seen.add(txt)
    unique.append((replace_node, new_node, kind, txt))

import code_gate69
for replace_node, new_node, kind, txt in unique:
    # build candidate source by replacing the constant in the AugAssign
    # The replace_node is the constant 2; construct new source
    new_src = calc.replace("i -= 2", "i -= " + txt, 1)
    try:
        ok = code_gate69.verify_function(new_src, "f", params, [((5,), 4), ((10,), 9)], constants={})
    except Exception as e:
        ok = f"ERR {e}"
    print(f"  candidate={txt!r:8s} kind={kind:20s} verify={ok}")
PY