"""Deterministic Naroth-owned planner for free-text --task mode.

Uses Naroth's own stdlib-only static and symbolic modules:
- project_structure for static Python file inventory and definitions
- code_gate69 for bounded return-expression validation
- synthesis65 for bounded symbolic list-function wording

No external model service, no network calls, and no execution of repository
code are used here. It handles narrow, evidence-backed cases and abstains
honestly for everything else. Use --task-file for explicit edit plans.
"""
from __future__ import annotations

import ast
import copy
from pathlib import Path
import re

import code_gate69
import project_structure
import synthesis65

from . import repo

MODULES = ("project_structure", "code_gate69", "synthesis65")
MAX_SCAN_FILES = 80
MAX_EXAMPLES = 24
_UNSET = object()

NATIVE_NOTE = (
    "Deterministic Naroth planner. It uses project_structure, code_gate69, and synthesis65. "
    "It has no external service, network call, or model dependency. It handles simple "
    "single-return function repairs from task/repository examples, synthesis65 list wording, "
    "and one deterministic fallback pass for clear two-argument operator wording. Use "
    "--task-file PLAN.json for anything else."
)

_SUMMARY_UNSUPPORTED = (
    "Naroth native planner cannot plan this task yet. It supports narrow cases: a single-return "
    "Python function matched to task examples, repository assertions, synthesis65 list wording, "
    "or a clear two-argument operator request. Use --task-file PLAN.json for an explicit edit plan."
)

_PROSE_TASK = re.compile(
    r"(?:^|\b(?:please|can you|could you|would you)\s+)add\s+"
    r"(?:(?:a|an|the|some|more|new)\s+)?"
    r"(?:comments?|docstrings?|notes?|tests?|logging|support|checks?|features?|"
    r"error handling|blank lines?|spaces?|imports?|headers?|type hints?|examples?|"
    r"files?|functions?|methods?|classes?|modules?|parameters?|arguments?)\b",
    re.I,
)


def _is_prose_or_comment_task(task: str) -> bool:
    """Return True when the task asks for prose/comments, not an expression repair."""
    return bool(_PROSE_TASK.search(str(task)))


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))


def _scan(work) -> tuple[dict, dict]:
    """Read tracked Python files and build a top-level function index."""
    raw = repo.git(work, "ls-files", "-z", "--", "*.py")
    paths = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    files = {}
    for name in paths:
        if len(files) >= MAX_SCAN_FILES:
            break
        try:
            norm = repo.relpath(name).as_posix()
            file_path = repo.safe_path(work, norm)
            if file_path.is_symlink():
                continue
            raw_bytes, text = repo.read_text(file_path)
        except (OSError, ValueError, UnicodeError):
            continue
        inventory = project_structure.inventory(raw_bytes, norm)
        try:
            tree = ast.parse(text, filename=norm)
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        files[norm] = {"raw": raw_bytes, "text": text, "tree": tree, "inventory": inventory}
    functions = {}
    for path, data in files.items():
        if data["tree"] is None or data["inventory"].get("status") != "ok":
            continue
        # Use project_structure's real inventory rows to identify top-level functions.
        real = set()
        for item in data["inventory"].get("definitions", []):
            if item.get("kind") == "function" and "." not in str(item.get("name", "")):
                real.add((item["name"], item["line"]))
        for node in data["tree"].body:
            if isinstance(node, ast.FunctionDef) and (node.name, node.lineno) in real:
                functions.setdefault(node.name, []).append({"path": path, "node": node, "data": data})
    return files, functions


def _symbolic_normalized(task: str) -> str:
    return re.sub(
        r"\b(sum|total|count)\s+of\s+(?:the\s+)?", lambda match: match.group(1) + " ",
        task, flags=re.I,
    )


def _find_target(functions: dict, task: str) -> tuple[str | None, str]:
    """Match an explicit code reference to a repository function, not a bare English word."""
    explicit = []
    for name in functions:
        pattern = (
            rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(|`{re.escape(name)}`|"
            rf"\b(?:def|function|func|method)\s+{re.escape(name)}\b|"
            rf"\b(?:fix|repair|correct|make|change|update|edit)\s+(?:the\s+)?{re.escape(name)}\b|"
            rf"\b{re.escape(name)}\s+function\b"
        )
        if re.search(pattern, task, re.I):
            explicit.append(name)
    if not explicit:
        # Strict symbolic grammar is safe to use as a fallback when the task
        # does not name the function but names its one argument exactly.
        normalized = _symbolic_normalized(task)
        symbolic_args = {match.group("arg") for match in synthesis65.GRAMMAR.finditer(normalized)}
        if symbolic_args:
            matches = []
            for candidate, entries in functions.items():
                if len(entries) != 1:
                    continue
                params = _simple_params(entries[0]["node"])
                if params is not None and len(params) == 1 and params[0] in symbolic_args:
                    matches.append(candidate)
            if len(matches) == 1:
                return matches[0], ""
            if len(matches) > 1:
                return None, "task matches more than one repository function: " + ", ".join(sorted(matches))
        return None, "could not match an explicit function reference in the task to a top-level Python function in the repository"
    if len(explicit) != 1:
        return None, "task matches more than one repository function: " + ", ".join(sorted(explicit))
    name = explicit[0]
    if len(functions[name]) != 1:
        return None, f"function {name} is defined more than once; ambiguous target"
    return name, ""


def _literal(node):
    try:
        value = ast.literal_eval(node)
        return code_gate69.bounded(value)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return _UNSET


def _simple_params(node: ast.FunctionDef) -> list[str] | None:
    if node.decorator_list or not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return None
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults or args.kw_defaults:
        return None
    return [arg.arg for arg in args.args]


def _add_example(store: dict, args, expected, source: str, params: list[str],
                 issues: list[str] | None = None) -> None:
    if len(args) != len(params):
        return
    try:
        clean_args = tuple(code_gate69.bounded(arg) for arg in args)
        clean_expected = code_gate69.bounded(expected)
    except ValueError:
        return
    for existing_args, existing_expected, _existing_source in store.values():
        if existing_args == clean_args and existing_expected != clean_expected:
            if issues is not None:
                message = (
                    f"conflicting examples for arguments {clean_args!r}: "
                    f"{existing_expected!r} and {clean_expected!r}"
                )
                if message not in issues:
                    issues.append(message)
            return
    key = (repr(clean_args), repr(clean_expected))
    if key in store:
        return
    if len(store) >= MAX_EXAMPLES:
        if issues is not None:
            message = f"more than {MAX_EXAMPLES} gathered examples; refusing to guess"
            if message not in issues:
                issues.append(message)
        return
    store[key] = (clean_args, clean_expected, source)


def _task_examples(task: str, name: str, params: list[str],
                   issues: list[str] | None = None) -> dict:
    store = {}
    call = re.compile(
        rf"\b{re.escape(name)}\s*\(([^()\n]{{0,120}})\)\s*"
        r"(?:==?|->|returns?|should\s+return|should\s+be|gives?)\s*(-?\d+)\b",
        re.I,
    )
    for match in call.finditer(task):
        pieces = [piece.strip() for piece in match.group(1).split(",")]
        if pieces and all(re.fullmatch(r"-?\d+", piece) for piece in pieces) and len(pieces) == len(params):
            _add_example(store, [int(piece) for piece in pieces], int(match.group(2)), "task", params, issues)
    arithmetic = re.compile(r"(?<![\w.])(-?\d+)\s*([+\-*/])\s*(-?\d+)\s*==?\s*(-?\d+)(?![0-9A-Za-z_])")
    if len(params) == 2:
        for match in arithmetic.finditer(task):
            _add_example(store, [int(match.group(1)), int(match.group(3))], int(match.group(4)), "task", params, issues)
    return store


def _call_name(node) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _configured_test_targets(test_command, work=None) -> tuple[set[str], set[str]]:
    """Extract relative test file and directory targets from the configured command."""
    files: set[str] = set()
    dirs: set[str] = set()
    if not test_command:
        return files, dirs
    work_resolved = None
    if work is not None:
        try:
            work_resolved = Path(work).resolve()
        except OSError:
            work_resolved = None
    skip = {"python", "python3", "unittest", "pytest", "discover"}
    for token in test_command:
        if not isinstance(token, str) or not token or token.startswith("-"):
            continue
        norm = token.replace("\\", "/")
        if Path(token).is_absolute() and work_resolved is not None:
            try:
                norm = Path(token).resolve().relative_to(work_resolved).as_posix()
            except (OSError, ValueError):
                continue
        norm = norm.lstrip("./")
        if not norm:
            continue
        if norm.endswith(".py"):
            files.add(norm)
        elif "/" in norm:
            dirs.add(norm.rstrip("/"))
        elif "." in norm and all(part.isidentifier() for part in norm.split(".")):
            files.add("/".join(norm.split(".")) + ".py")
        elif norm.isidentifier() and norm not in skip:
            files.add(norm + ".py")
            dirs.add(norm)
    return files, dirs


def _is_test_file(path: str, test_files: set[str], test_dirs: set[str]) -> bool:
    norm = path.replace("\\", "/").lstrip("./")
    low = norm.lower()
    parts = low.split("/")
    base = parts[-1]
    if base.startswith("test_") and base.endswith(".py"):
        return True
    if base.endswith("_test.py"):
        return True
    if any(part in ("tests", "test") for part in parts[:-1]):
        return True
    if norm in test_files or low in test_files:
        return True
    for directory in test_dirs:
        target = directory.lower().strip("/")
        if target and (low == target or low.startswith(target + "/")):
            return True
    return False


def _repo_examples(files: dict, name: str, params: list[str], *,
                   test_command=None, work=None,
                   issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords or len(call_node.args) != len(params):
            return
        if any(isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_literal(arg) for arg in call_node.args]
        expected = _literal(expected_node)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        _add_example(store, args, expected, f"repository:{path}", params, issues)

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data["tree"]
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _call_name(node.func) == "assertEqual" and not node.keywords and len(node.args) == 2:
                if any(isinstance(arg, ast.Starred) for arg in node.args):
                    continue
                record(node.args[0], node.args[1], path)
                record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
                if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                    left, right = node.test.left, node.test.comparators[0]
                    record(left, right, path)
                    record(right, left, path)
    return store


def _byte_offsets(text: str, node) -> tuple[int, int]:
    lines = text.encode("utf-8").splitlines(keepends=True)
    start = sum(len(line) for line in lines[: node.lineno - 1]) + node.col_offset
    end = sum(len(line) for line in lines[: node.end_lineno - 1]) + node.end_col_offset
    return start, end


def _replace_expr_edit(target: dict, expr_node, new_expr: str) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, expr_node)
    old_expr = raw[start:end].decode("utf-8")
    if old_expr == new_expr:
        return None
    if text.count(old_expr) == 1 and old_expr:
        return {"path": target["path"], "old": old_expr, "new": new_expr}
    ret = target["node"].body[0]
    stmt_start, stmt_end = _byte_offsets(text, ret)
    old_stmt = raw[stmt_start:stmt_end].decode("utf-8")
    new_stmt = "return " + new_expr
    if text.count(old_stmt) == 1 and old_stmt:
        return {"path": target["path"], "old": old_stmt, "new": new_stmt}
    func_start, func_end = _byte_offsets(text, target["node"])
    old_func = raw[func_start:func_end].decode("utf-8")
    new_func = raw[func_start:start].decode("utf-8") + new_expr + raw[end:func_end].decode("utf-8")
    if text.count(old_func) == 1 and old_func != new_func:
        return {"path": target["path"], "old": old_func, "new": new_func}
    return None


def _replace_function_edit(target: dict, new_function: str) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, target["node"])
    old_func = raw[start:end].decode("utf-8")
    new_function = new_function.rstrip("\n")
    if not old_func or old_func == new_function or text.count(old_func) != 1:
        return None
    return {"path": target["path"], "old": old_func, "new": new_function}


def _paths(node, prefix=()):
    yield prefix, node
    for field, value in ast.iter_fields(node):
        if isinstance(value, ast.AST):
            yield from _paths(value, prefix + ((field, None),))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, ast.AST):
                    yield from _paths(item, prefix + ((field, index),))


def _replace_at(root, path, replacement):
    result = copy.deepcopy(root)
    if not path:
        return replacement
    parent = result
    for field, index in path[:-1]:
        parent = getattr(parent, field) if index is None else getattr(parent, field)[index]
    field, index = path[-1]
    if index is None:
        setattr(parent, field, replacement)
    else:
        getattr(parent, field)[index] = replacement
    return result


def _expression_candidates(current: ast.AST, params: list[str]):
    original_key = ast.dump(current, include_attributes=False)
    seen = set()
    paths = list(_paths(current))
    ops = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    # First try minimal single-node mutations of the existing expression.
    for path, node in paths:
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            for op_type in ops:
                if type(node.op) is op_type:
                    continue
                candidate = _replace_at(current, path, ast.BinOp(
                    left=copy.deepcopy(node.left), op=op_type(), right=copy.deepcopy(node.right)
                ))
                key = ast.dump(candidate, include_attributes=False)
                if key != original_key and key not in seen:
                    seen.add(key)
                    yield candidate
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.USub, ast.UAdd):
            for op_type in (ast.USub, ast.UAdd):
                if type(node.op) is op_type:
                    continue
                candidate = _replace_at(current, path, ast.UnaryOp(op=op_type(), operand=copy.deepcopy(node.operand)))
                key = ast.dump(candidate, include_attributes=False)
                if key != original_key and key not in seen:
                    seen.add(key)
                    yield candidate
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in params:
            for other in params:
                if other == node.id:
                    continue
                candidate = _replace_at(current, path, ast.Name(id=other, ctx=ast.Load()))
                key = ast.dump(candidate, include_attributes=False)
                if key != original_key and key not in seen:
                    seen.add(key)
                    yield candidate
    # Then try simple two-parameter arithmetic combinations.
    for left in params:
        for right in params:
            for op_type in ops:
                candidate = ast.BinOp(left=ast.Name(id=left, ctx=ast.Load()), op=op_type(),
                                      right=ast.Name(id=right, ctx=ast.Load()))
                key = ast.dump(candidate, include_attributes=False)
                if key != original_key and key not in seen:
                    seen.add(key)
                    yield candidate


def _simple_return(target: dict):
    node = target["node"]
    params = _simple_params(node)
    if params is None or len(node.body) != 1 or not isinstance(node.body[0], ast.Return) or node.body[0].value is None:
        return None, None
    return params, node.body[0].value


def _verify_source(name: str, params: list[str], expression: str) -> str:
    return f"def {name}({', '.join(params)}):\n    return {expression}\n"


def _try_example_repair(name: str, target: dict, examples: dict, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "example-repair", "steps": 0, "reason": ""}
    params, expr = _simple_return(target)
    if params is None:
        info["reason"] = "target function is not a simple single-return function"
        return None, info
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        info["reason"] = "no numeric task or repository examples found"
        return None, info
    current_source = _verify_source(name, params, ast.unparse(expr))
    if code_gate69.verify(current_source, name, params, cases):
        info["reason"] = "current function already satisfies the available examples"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    for candidate in _expression_candidates(expr, params):
        if info["steps"] >= budget:
            info["reason"] = "planner step budget exhausted"
            return None, info
        info["steps"] += 1
        candidate_text = ast.unparse(candidate)
        candidate_source = _verify_source(name, params, candidate_text)
        if code_gate69.verify(candidate_source, name, params, cases):
            edit = _replace_expr_edit(target, expr, candidate_text)
            if edit is None:
                info["reason"] = "could not build a unique minimal edit"
                return None, info
            info["edit"] = edit
            info["expression"] = candidate_text
            info["reason"] = "candidate passed bounded code_gate69 verification on available examples"
            return edit, info
    info["reason"] = "no safe candidate expression matched the available examples within the step budget"
    return None, info


def _example_value_equal(actual, expected) -> bool:
    if type(actual) in (list, tuple) and type(expected) in (list, tuple):
        return len(actual) == len(expected) and all(
            _example_value_equal(left, right) for left, right in zip(actual, expected)
        )
    return type(actual) is type(expected) and actual == expected


def _verify_symbolic_examples(program, examples: dict) -> tuple[bool, str]:
    if not isinstance(program, list) or not examples:
        return False, "no gathered examples are available to verify it"
    checked = 0
    for args, expected, source in examples.values():
        if len(args) != 1:
            return False, "gathered example has the wrong argument count"
        try:
            actual = synthesis65.run(program, args[0])
        except (ValueError, TypeError, ArithmeticError, IndexError, KeyError):
            return False, "synthesis65 evaluation failed on a gathered example"
        if not _example_value_equal(actual, expected):
            return False, "program output did not match gathered example " + source
        checked += 1
    return True, f"matched all {checked} gathered example(s)"


def _try_symbolic65(name: str, target: dict, task: str, examples: dict, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "symbolic65-list", "steps": 0, "reason": ""}
    params, _expr = _simple_return(target)
    if params is None or len(params) != 1:
        info["reason"] = "synthesis65 list grammar needs one-parameter simple function"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    seen = set()
    normalized = _symbolic_normalized(task)
    for match in synthesis65.GRAMMAR.finditer(normalized):
        description = match.group(0).strip()
        if description in seen:
            continue
        seen.add(description)
        if info["steps"] >= budget:
            info["reason"] = "planner step budget exhausted"
            return None, info
        info["steps"] += 1
        try:
            candidate = synthesis65.describe(description, name)
        except (ValueError, TypeError, KeyError):
            continue
        if not candidate or not candidate.get("code") or not isinstance(candidate.get("program"), list):
            continue
        info["description"] = description
        info["program"] = candidate.get("program")
        info["verified"] = False
        try:
            tree = ast.parse(candidate["code"])
        except (SyntaxError, ValueError, RecursionError):
            info["reason"] = "synthesis65 generated code could not be parsed; unverified"
            continue
        if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
            info["reason"] = "synthesis65 generated code is not one function; unverified"
            continue
        generated = tree.body[0]
        if [arg.arg for arg in generated.args.args] != params:
            info["reason"] = "synthesis65 generated signature does not match the target; unverified"
            continue
        verified, verify_reason = _verify_symbolic_examples(candidate["program"], examples)
        if not verified:
            info["verified"] = False
            info["reason"] = "synthesis65 program is unverified: " + verify_reason
            continue
        edit = _replace_function_edit(target, candidate["code"])
        if edit is None:
            info["verified"] = False
            info["reason"] = "synthesis65 generated no unique function edit"
            continue
        info["edit"] = edit
        info["verified"] = True
        info["reason"] = "synthesis65 program verified against all gathered examples: " + verify_reason
        return edit, info
    if not info["reason"]:
        info["reason"] = "no supported synthesis65 list wording matched the target function"
    return None, info


def _try_keyword_operator(name: str, target: dict, task: str, examples: dict, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "keyword-operator", "steps": 0, "reason": ""}
    params, expr = _simple_return(target)
    if params is None or len(params) != 2:
        info["reason"] = "keyword operator fallback needs a simple two-argument function"
        return None, info
    if not examples:
        info["reason"] = "no gathered examples are available to verify operator intent"
        return None, info
    cleaned = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", " ", task)
    unambiguous = (
        ("+", r"\b(?:sum|sums|plus|total)\b"),
        ("-", r"\b(?:subtract|subtracts|minus|difference)\b"),
        ("*", r"\b(?:multiply|multiplies|product|times)\b"),
        ("//", r"\b(?:divide|divides|quotient)\b"),
        ("%", r"\b(?:remainder|modulo)\b"),
    )
    matched = [op for op, pattern in unambiguous if re.search(pattern, cleaned, re.I)]
    if not matched and re.search(r"\b(?:add|adds|adding)\b", cleaned, re.I):
        context = re.search(
            r"\b(?:return|returns|returning|result|results|value|values|argument|arguments|"
            r"parameter|parameters|number|numbers|input|inputs|operand|operands|instead|currently|should|must)\b",
            cleaned, re.I,
        )
        if context and not _is_prose_or_comment_task(task):
            matched = ["+"]
    if len(matched) != 1:
        info["reason"] = "no clear operator intent found" if not matched else "ambiguous operator words found"
        return None, info
    op_text = matched[0]
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    left = ast.Name(id=params[0], ctx=ast.Load())
    right = ast.Name(id=params[1], ctx=ast.Load())
    op_node = {"+": ast.Add, "-": ast.Sub, "*": ast.Mult, "//": ast.FloorDiv, "%": ast.Mod}[op_text]()
    candidate = ast.BinOp(left=left, op=op_node, right=right)
    try:
        code_gate69.validate_expression(candidate, set(params))
        code_gate69.evaluate(candidate, {params[0]: 2, params[1]: 3}, [code_gate69.MAX_FUEL])
    except (ValueError, TypeError, KeyError, ArithmeticError):
        info["reason"] = "operator candidate failed bounded validation"
        return None, info
    candidate_text = ast.unparse(candidate)
    cases = [(args, expected) for args, expected, _source in examples.values()]
    source = _verify_source(name, params, candidate_text)
    if not code_gate69.verify(source, name, params, cases):
        info["reason"] = "fallback expression did not match all gathered examples"
        return None, info
    edit = _replace_expr_edit(target, expr, candidate_text)
    if edit is None:
        info["reason"] = "no change from current expression"
        return None, info
    info["edit"] = edit
    info["expression"] = candidate_text
    info["reason"] = "clear task operator wording matched a safe two-argument expression verified against gathered examples"
    return edit, info


def plan(work, task: str, *, step_budget: int = 8, retry_budget: int = 1, emit=None,
         test_command=None) -> dict:
    """Build a deterministic edit plan from the real repository contents."""
    step_budget = step_budget if type(step_budget) is int and step_budget > 0 else 1
    retry_budget = retry_budget if type(retry_budget) is int and retry_budget > 0 else 0
    result = {
        "status": "unsupported",
        "summary": _SUMMARY_UNSUPPORTED,
        "plan": None,
        "strategy": None,
        "steps": 0,
        "step_budget": step_budget,
        "attempts": 0,
        "retry_budget": retry_budget,
        "evidence": {},
        "modules": list(MODULES),
        "note": NATIVE_NOTE,
    }
    files, functions = _scan(work)
    result["evidence"] = {"steps_scanned": len(files)}
    name, reason = _find_target(functions, task)
    if name is None:
        result["summary"] = "Naroth native planner cannot plan this task yet: " + reason + ". Use --task-file PLAN.json for an explicit edit plan."
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": None, "status": "unsupported",
                  "reason": reason[:300]})
        return result
    target = functions[name][0]
    params = _simple_params(target["node"])
    result["target"] = {"function": name, "path": target["path"], "line": target["node"].lineno}
    result["attempts"] = 1
    if params is None:
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: target function " + name +
            " is not a supported simple function. Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": target["path"], "status": "unsupported",
                  "reason": "unsupported target function"})
        return result
    task_issues: list[str] = []
    repo_issues: list[str] = []
    task_examples = _task_examples(task, name, params, task_issues)
    repo_examples = _repo_examples(
        files, name, params, test_command=test_command, work=work, issues=repo_issues,
    )
    examples = {}
    issues = list(task_issues) + list(repo_issues)
    for source_store in (task_examples, repo_examples):
        for args, expected, source in source_store.values():
            conflict = False
            for existing_args, existing_expected, _existing_source in examples.values():
                if existing_args == args and existing_expected != expected:
                    message = (
                        f"conflicting examples for arguments {args!r}: "
                        f"{existing_expected!r} and {expected!r}"
                    )
                    if message not in issues:
                        issues.append(message)
                    conflict = True
                    break
            if conflict:
                continue
            key = (repr(args), repr(expected))
            if key in examples:
                continue
            if len(examples) >= MAX_EXAMPLES:
                message = f"more than {MAX_EXAMPLES} gathered examples; refusing to guess"
                if message not in issues:
                    issues.append(message)
                continue
            examples[key] = (args, expected, source)
    result["evidence"] = {
        "task_examples": len(task_examples),
        "repository_examples": len(repo_examples),
        "steps_scanned": len(files),
    }
    if issues:
        result["evidence"]["example_issues"] = issues[:10]
        detail = "; ".join(issues[:3])
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": target["path"], "status": "unsupported",
                  "reason": detail[:300]})
        return result
    if _is_prose_or_comment_task(task):
        detail = (
            "task asks for prose or comments, not an expression repair; "
            "no clear operator intent for an expression change"
        )
        if not examples:
            detail += "; no gathered examples are available to verify operator intent"
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": target["path"],
                  "status": "unsupported", "reason": detail[:300]})
        return result
    edit = None
    strategy = None
    spent = 0
    reasons = []
    if examples:
        edit, info = _try_example_repair(name, target, examples, max(0, step_budget - spent))
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["expression"] = info.get("expression")
            result["evidence"]["examples"] = [
                {"args": list(args), "expected": expected, "source": source}
                for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
            ]
    if edit is None:
        remaining = max(0, step_budget - spent)
        if remaining > 0:
            edit, info = _try_symbolic65(name, target, task, examples, remaining)
        else:
            info = {"strategy": "symbolic65-list", "steps": 0, "reason": "planner step budget exhausted"}
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if "verified" in info:
            result["evidence"]["verified"] = bool(info["verified"])
        if info.get("description") is not None:
            result["evidence"]["description"] = info.get("description")
        if info.get("program") is not None:
            result["evidence"]["program"] = info.get("program")
        if edit is not None:
            strategy = info["strategy"]
    if edit is None and retry_budget >= 1:
        remaining = max(0, step_budget - spent)
        if remaining > 0:
            result["attempts"] = 2
            edit, info = _try_keyword_operator(name, target, task, examples, remaining)
        else:
            info = {"strategy": "keyword-operator", "steps": 0, "reason": "planner step budget exhausted"}
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["expression"] = info.get("expression")
    if edit is None:
        detail = "; ".join(reason for reason in reasons if reason)
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": target["path"], "status": "unsupported", "reason": detail[:300]})
        return result
    result.update({
        "status": "planned",
        "summary": f"Naroth native planner matched function {name} in {target['path']} with {strategy}.",
        "plan": {"goal": task, "edits": [edit]},
        "strategy": strategy,
        "steps": spent,
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": edit["path"], "status": "planned",
              "reason": strategy or "native plan"})
    return result
