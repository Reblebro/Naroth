#!/usr/bin/env python3
"""Decode a probe fixture and list candidate edits."""
import sys, os, re, json, zlib, base64, tempfile, shutil, subprocess
sys.path.insert(0, "naroth-cli")
sys.path.insert(0, "naroth")
import regression_gate as g
from naroth_cli import native_planner
import code_gate69
import ast

PROBE_MAP = {
    "for-loop": ("_for_loop_probe_data", "F03"),
    "while-loop": ("_while_loop_probe_data", "W01"),
    "real": ("_probe_data", None),
}

def decode_spec(probe_name):
    if probe_name == "for-loop":
        return g._for_loop_probe_data()
    if probe_name == "while-loop":
        return g._while_loop_probe_data()
    if probe_name == "real":
        spec = g._probe_data()
        return spec["real"]
    raise ValueError(probe_name)

def parse_examples(test_text):
    # parse self.assertEqual(func(...), expected)
    ex = []
    for m in re.finditer(r'self\.assertEqual\(', test_text):
        # find matching close paren
        start = m.end()-1
        depth=0
        i=start
        while i < len(test_text):
            if test_text[i]=='(':
                depth+=1
            elif test_text[i]==')':
                depth-=1
                if depth==0:
                    break
            i+=1
        expr = test_text[start+1:i]
        # split on top-level comma
        # find the comma separating call and expected
        depth = 0
        split = None
        for i, ch in enumerate(expr):
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif ch == ',' and depth == 0:
                split = i
                break
        if split is None:
            continue
        call = expr[:split].strip()
        expected_str = expr[split+1:].strip()
        # evaluate call to get args: func(arg)
        m2 = re.match(r'(\w+(?:\.\w+)*)\((.*)\)$', call, re.S)
        if not m2:
            continue
        args_str = m2.group(2)
        # eval args
        try:
            args = eval("("+args_str+",)", {"__builtins__": {}})
        except Exception:
            args = (args_str,)
        try:
            expected = eval(expected_str, {"__builtins__": {}})
        except Exception:
            expected = expected_str
        ex.append((args, expected))
    return ex

def main():
    probe_name = sys.argv[1]
    case_id = sys.argv[2] if len(sys.argv) > 2 else None
    spec = decode_spec(probe_name)
    if case_id is None:
        # default: F03/W01/C20/C22
        case_id = {"for-loop":"F03","while-loop":"W01","real":"C20"}[probe_name]
    if "cases" not in spec and "real" in spec:
        spec = spec["real"]
    case = next(c for c in spec["cases"] if c["id"] == case_id)
    print("PROBE:", probe_name, "CASE:", case_id)
    print("target:", case["target"])
    print("prompt:", case["prompt"])
    print("expected_edit:", case.get("expected_edit"))
    print("forbidden_edit:", case.get("forbidden_edit"))
    print("--- test ---")
    print(case["test"])
    print("--- patch ---")
    print(case.get("patch"))
    # parse examples
    examples = parse_examples(case["test"])
    print("parsed examples:", examples)

    # Apply patch to temp repo
    tmp = tempfile.mkdtemp(prefix="probe_")
    repo = os.path.join(tmp, "repo")
    # find naroth repo root
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # root is /workspace/.../ (parent of collaboration)
    naroth_root = os.path.join(root, "naroth") if os.path.isdir(os.path.join(root,"naroth")) else root
    # Actually repo root is the workspace root containing naroth/
    # Use the current working directory's git root
    shutil.copytree("/workspace/chats/147123c55f72b1ba486b61d2", repo, ignore=shutil.ignore_patterns(".git","__pycache__","*.pyc"))
    # apply patch
    if case.get("patch"):
        p = subprocess.run(["git","apply","-"], cwd=repo, input=case["patch"], capture_output=True, text=True)
        if p.returncode != 0:
            print("patch apply failed:", p.stderr)
    # write test file
    test_file = case.get("test_file", spec["test_file"])
    os.makedirs(os.path.dirname(os.path.join(repo, test_file)), exist_ok=True)
    with open(os.path.join(repo, test_file), "w") as f:
        f.write(case["test"])
    # read mutated source
    target_path = os.path.join(repo, case["target"])
    with open(target_path) as f:
        full_src = f.read()
    # find function name from target
    func_name = case["target"].split("/")[-1].replace(".py","") + "??"
    # extract from prompt: "Fix X.funcname"
    m = re.search(r'Fix .*?(\w[\w.]*)\.([\w]+)', case["prompt"])
    modname = m.group(1) if m else None
    fname = m.group(2) if m else None
    print("function:", modname, fname)
    # parse the module to find the function
    # extract func source from full_src
    tree_full = ast.parse(full_src)
    func_node_full = None
    for node in ast.walk(tree_full):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fname:
            func_node_full = node
            break
    lines = full_src.splitlines(keepends=True)
    start = func_node_full.lineno - 1
    end = func_node_full.end_lineno
    func_src = "".join(lines[start:end])
    func_node = ast.parse(func_src).body[0]
    if func_node is None:
        print("function not found"); sys.exit(1)
    # get source lines for function
    print("--- mutated function source ---")
    print(func_src)
    # build target dict
    target = {"node": func_node, "data": {"text": func_src, "raw": func_src.encode(), "tree": ast.parse(func_src)}, "constants": {}, "path": case["target"]}
    params = native_planner._simple_params(func_node)
    print("params:", params)
    # detect shape
    shape = native_planner._straight_line_body(target)
    cond = native_planner._conditional_body(target) if shape is None else None
    elifc = native_planner._elif_chain_body(target) if (shape is None and cond is None) else None
    forl = native_planner._for_loop_body(target) if (shape is None and cond is None and elifc is None) else None
    whl = native_planner._while_loop_body(target) if (shape is None and cond is None and elifc is None and forl is None) else None
    _sh = "straight" if shape else ("conditional" if cond else ("elif" if elifc else ("for" if forl else ("while" if whl else "none"))))
    print("shape:", _sh)
    # build examples dict
    ex = {}
    for i, (args, exp) in enumerate(examples):
        ex[f"c{i}"] = (args, exp, "test")
    # choose candidate generator
    if shape is not None:
        cand_iter = native_planner._straight_line_candidates(target, shape, ex, None)
    elif cond is not None:
        cand_iter = native_planner._conditional_candidates(params, cond, ex, constants={})
    elif elifc is not None:
        cand_iter = native_planner._elif_chain_candidates(params, elifc[1], ex, constants={})
    elif forl is not None:
        snaps, proof = native_planner._for_loop_examples_proven(forl, [(a,e) for a,e in examples], {}, {})
        if proof is not None:
            print("for-loop proof reason:", proof)
            cand_iter = iter([])
        else:
            cand_iter = native_planner._for_loop_candidates(forl, ex, constants={}, helpers={}, snapshots=snaps)
    elif whl is not None:
        snaps, proof = native_planner._while_loop_examples_proven(whl, [(a,e) for a,e in examples], {}, {})
        if proof is not None:
            print("while-loop proof reason:", proof)
            cand_iter = iter([])
        else:
            cand_iter = native_planner._while_loop_candidates(whl, ex, constants={}, helpers={}, snapshots=snaps)
    else:
        cand_iter = native_planner._statement_candidates(target, params, ex, None, allow_constants=True)
    cands = list(cand_iter)
    print("num candidates:", len(cands))
    # dedupe
    seen = set()
    unique = []
    for rn, nn, kind in cands:
        key = (getattr(rn,'lineno',0), getattr(rn,'col_offset',0), ast.unparse(nn))
        if key in seen:
            continue
        seen.add(key)
        unique.append((rn, nn, kind))
    cases_list = [(a, e) for a, e in examples]
    for rn, nn, kind in unique:
        try:
            edit, cand_src = native_planner._function_node_edit(target, rn, nn)
        except Exception as e:
            edit, cand_src = None, str(e)
        if edit is None:
            print(f"  {ast.unparse(nn)!r:14s} kind={kind:20s} edit=None ({cand_src})")
            continue
        try:
            ok = code_gate69.verify_function(cand_src, fname, params, cases_list, constants={})
        except Exception as e:
            ok = f"ERR {e}"
        mark = " VERIFY" if ok else ""
        print(f"  {ast.unparse(nn)!r:14s} kind={kind:20s} verify={ok}{mark}")
        if ok:
            print("     source:", repr(cand_src))

if __name__ == "__main__":
    main()
