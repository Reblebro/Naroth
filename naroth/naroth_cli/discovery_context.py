"""Parse a failing unittest or pytest-style test run into a bounded context.

The context names the failed test, every resolved traceback/failure frame, the
failing assertion line, the error line, and either one direct function-call
example with a literal expected value or a clear refusal reason.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
import re
import os

_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_CTX_HEADER_RE = re.compile(r"^(FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)\s*$")
_CTX_FRAME_RE = re.compile(r'^\s*File "([^"]+)", line (\d+), in ([^\s]+)\s*$')
_PYTEST_HEADER_RE = re.compile(r"^_+\s+(.+?)\s+_+\s*$")
_PYTEST_FRAME_RE = re.compile(
    r'^(?P<path>[^\s:][^:]*\.py):(?P<line>\d+)(?::\s*(?:in\s+(?P<func>[^\s]+))?)?'
)
_ERROR_RE = re.compile(
    r"^(?P<kind>[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Failure)):\s*(?P<text>.*)$"
)
_ASSERT_NAMES = {
    "assertEqual", "assertTrue", "assertFalse", "assertIs", "assertIsNone",
    "assertIsNotNone", "assertRaises", "raises", "assertIn", "assertAlmostEqual",
}


_RESOLVE_CACHE = {}
_PROBE_COUNT = 0


def reset_probe_cache():
    global _RESOLVE_CACHE, _PROBE_COUNT
    _RESOLVE_CACHE = {}
    _PROBE_COUNT = 0


def probe_count():
    return _PROBE_COUNT


def _is_test_path(path: str) -> bool:
    parts = path.replace("\\", "/").split("/")
    base = parts[-1]
    return (
        base.startswith("test_") and base.endswith(".py")
        or base.endswith("_tests.py")
        or any(part in ("tests", "test") for part in parts[:-1])
    )


def _relative(path: str, work: Path) -> str | None:
    work = Path(work).resolve()
    raw = Path(path)
    if not raw.is_absolute():
        try:
            candidate = (work / raw).resolve()
            if candidate.is_file():
                return candidate.relative_to(work).as_posix()
        except (OSError, ValueError):
            pass
    try:
        candidate = raw.resolve()
        if candidate.is_file():
            return candidate.relative_to(work).as_posix()
    except (OSError, ValueError):
        pass
    parts = Path(path).parts
    for index in range(1, len(parts)):
        candidate = work.joinpath(*parts[index:])
        if candidate.is_file():
            return candidate.relative_to(work).as_posix()
    return None


def _literal(node):
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None, False
    if type(value) in (bool, int, str, type(None), list, tuple, dict, set, frozenset):
        return value, True
    return None, False


_SAFE_BUILTINS = {
    "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
    "float": float, "frozenset": frozenset, "int": int, "len": len,
    "list": list, "max": max, "min": min, "range": range, "round": round,
    "set": set, "sorted": sorted, "str": str, "sum": sum, "tuple": tuple,
}


def _eval_node(node, env=None):
    """Safely evaluate a small AST expression to a concrete value.

    Returns ``(value, True)`` on success and ``(None, False)`` when the node
    cannot be reduced without guessing or executing unsafe code.
    """
    env = env or {}
    if node is None:
        return None, False
    if isinstance(node, ast.Constant):
        if type(node.value) in (bool, int, float, str, type(None), bytes):
            return node.value, True
        return None, False
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id], True
        return None, False
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub, ast.Not, ast.Invert)):
        value, good = _eval_node(node.operand, env)
        if not good:
            return None, False
        try:
            if isinstance(node.op, ast.UAdd):
                return +value, True
            if isinstance(node.op, ast.USub):
                return -value, True
            if isinstance(node.op, ast.Not):
                return not value, True
            if isinstance(node.op, ast.Invert):
                return ~value, True
        except (ArithmeticError, TypeError, ValueError):
            return None, False
    if isinstance(node, ast.BinOp):
        left, good_left = _eval_node(node.left, env)
        right, good_right = _eval_node(node.right, env)
        if not (good_left and good_right):
            return None, False
        op = node.op
        try:
            if isinstance(op, ast.Add):
                return left + right, True
            if isinstance(op, ast.Sub):
                return left - right, True
            if isinstance(op, ast.Mult):
                return left * right, True
            if isinstance(op, ast.Div):
                return left / right, True
            if isinstance(op, ast.FloorDiv):
                return left // right, True
            if isinstance(op, ast.Mod):
                return left % right, True
            if isinstance(op, ast.Pow):
                return left ** right, True
            if isinstance(op, ast.LShift):
                return left << right, True
            if isinstance(op, ast.RShift):
                return left >> right, True
            if isinstance(op, ast.BitOr):
                return left | right, True
            if isinstance(op, ast.BitXor):
                return left ^ right, True
            if isinstance(op, ast.BitAnd):
                return left & right, True
        except (ArithmeticError, TypeError, ValueError, OverflowError):
            return None, False
        return None, False
    if isinstance(node, ast.BoolOp):
        values = []
        for item in node.values:
            value, good = _eval_node(item, env)
            if not good:
                return None, False
            values.append(value)
        try:
            if isinstance(node.op, ast.And):
                result = values[0]
                for item in values[1:]:
                    result = result and item
                return result, True
            if isinstance(node.op, ast.Or):
                result = values[0]
                for item in values[1:]:
                    result = result or item
                return result, True
        except (TypeError, ValueError):
            return None, False
        return None, False
    if isinstance(node, ast.Compare):
        left, good = _eval_node(node.left, env)
        if not good:
            return None, False
        current = left
        result = True
        for op, comparator in zip(node.ops, node.comparators):
            right, good = _eval_node(comparator, env)
            if not good:
                return None, False
            try:
                if isinstance(op, ast.Eq):
                    ok = current == right
                elif isinstance(op, ast.NotEq):
                    ok = current != right
                elif isinstance(op, ast.Lt):
                    ok = current < right
                elif isinstance(op, ast.LtE):
                    ok = current <= right
                elif isinstance(op, ast.Gt):
                    ok = current > right
                elif isinstance(op, ast.GtE):
                    ok = current >= right
                elif isinstance(op, ast.In):
                    ok = current in right
                elif isinstance(op, ast.NotIn):
                    ok = current not in right
                elif isinstance(op, ast.Is):
                    ok = current is right
                elif isinstance(op, ast.IsNot):
                    ok = current is not right
                else:
                    return None, False
            except (TypeError, ValueError):
                return None, False
            result = result and ok
            current = right
        return bool(result), True
    if isinstance(node, ast.IfExp):
        test_value, good = _eval_node(node.test, env)
        if not good:
            return None, False
        branch = node.body if test_value else node.orelse
        return _eval_node(branch, env)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = []
        for item in node.elts:
            value, good = _eval_node(item, env)
            if not good:
                return None, False
            items.append(value)
        if isinstance(node, ast.Tuple):
            return tuple(items), True
        if isinstance(node, ast.List):
            return items, True
        return set(items), True
    if isinstance(node, ast.Dict):
        result = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:
                return None, False
            key, good_key = _eval_node(key_node, env)
            if not good_key:
                return None, False
            value, good_value = _eval_node(value_node, env)
            if not good_value:
                return None, False
            result[key] = value
        return result, True
    if isinstance(node, ast.Subscript):
        base, good_base = _eval_node(node.value, env)
        if not good_base:
            return None, False
        if isinstance(node.slice, ast.Slice):
            lower, good_lower = _eval_node(node.slice.lower, env) if node.slice.lower is not None else (None, True)
            upper, good_upper = _eval_node(node.slice.upper, env) if node.slice.upper is not None else (None, True)
            step, good_step = _eval_node(node.slice.step, env) if node.slice.step is not None else (None, True)
            if not (good_lower and good_upper and good_step):
                return None, False
            try:
                return base[lower:upper:step], True
            except (TypeError, ValueError, IndexError, KeyError):
                return None, False
        index, good_index = _eval_node(node.slice, env)
        if not good_index:
            return None, False
        try:
            return base[index], True
        except (TypeError, ValueError, IndexError, KeyError):
            return None, False
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_BUILTINS:
            return None, False
        if node.keywords:
            return None, False
        args = []
        for arg in node.args:
            value, good = _eval_node(arg, env)
            if not good:
                return None, False
            args.append(value)
        try:
            return _SAFE_BUILTINS[node.func.id](*args), True
        except (TypeError, ValueError, ArithmeticError, OverflowError, ZeroDivisionError):
            return None, False
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
        # Evaluate with a restricted comprehension over safe iterables.
        try:
            result = []
            # Build loop variables by evaluating iterables.
            # Support a single generator for simplicity and safety.
            if len(node.generators) != 1:
                return None, False
            gen = node.generators[0]
            if gen.ifs or gen.is_async:
                return None, False
            iterable, good = _eval_node(gen.iter, env)
            if not good:
                return None, False
            for item in iterable:
                local_env = dict(env)
                target = gen.target
                if isinstance(target, ast.Name):
                    local_env[target.id] = item
                elif isinstance(target, (ast.Tuple, ast.List)):
                    if not isinstance(item, (tuple, list)) or len(item) != len(target.elts):
                        return None, False
                    for name_node, value in zip(target.elts, item):
                        if not isinstance(name_node, ast.Name):
                            return None, False
                        local_env[name_node.id] = value
                else:
                    return None, False
                value, good = _eval_node(node.elt, local_env)
                if not good:
                    return None, False
                result.append(value)
            if isinstance(node, ast.SetComp):
                return set(result), True
            if isinstance(node, ast.GeneratorExp):
                return result, True
            return result, True
        except (TypeError, ValueError, RuntimeError):
            return None, False
    if isinstance(node, ast.DictComp):
        try:
            if len(node.generators) != 1:
                return None, False
            gen = node.generators[0]
            if gen.ifs or gen.is_async:
                return None, False
            iterable, good = _eval_node(gen.iter, env)
            if not good:
                return None, False
            result = {}
            for item in iterable:
                local_env = dict(env)
                target = gen.target
                if isinstance(target, ast.Name):
                    local_env[target.id] = item
                elif isinstance(target, (ast.Tuple, ast.List)):
                    if not isinstance(item, (tuple, list)) or len(item) != len(target.elts):
                        return None, False
                    for name_node, value in zip(target.elts, item):
                        if not isinstance(name_node, ast.Name):
                            return None, False
                        local_env[name_node.id] = value
                else:
                    return None, False
                key, good_key = _eval_node(node.key, local_env)
                value, good_value = _eval_node(node.value, local_env)
                if not (good_key and good_value):
                    return None, False
                result[key] = value
            return result, True
        except (TypeError, ValueError, RuntimeError):
            return None, False
    return None, False


def _test_module_namespace(tree):
    """Resolve deterministic top-level names defined in the test module."""
    env = {}
    for stmt in getattr(tree, "body", []) or []:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if isinstance(stmt.value, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
                value, good = _eval_node(stmt.value, env)
                if good:
                    env[stmt.targets[0].id] = value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            if isinstance(stmt.value, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
                value, good = _eval_node(stmt.value, env)
                if good:
                    env[stmt.target.id] = value
        elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            if stmt.target.id in env:
                value, good = _eval_node(stmt.value, env)
                if good:
                    try:
                        left = env[stmt.target.id]
                        if isinstance(stmt.op, ast.Add):
                            env[stmt.target.id] = left + value
                        elif isinstance(stmt.op, ast.Sub):
                            env[stmt.target.id] = left - value
                        elif isinstance(stmt.op, ast.Mult):
                            env[stmt.target.id] = left * value
                    except (ArithmeticError, TypeError, ValueError):
                        pass
    return env


def _method_env_up_to(method_node, line, namespace=None):
    env = dict(namespace or {})
    for stmt in getattr(method_node, "body", []) or []:
        if getattr(stmt, "lineno", 0) and getattr(stmt, "lineno", 0) >= line:
            break
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if isinstance(stmt.value, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
                value, good = _eval_node(stmt.value, env)
                if good:
                    env[stmt.targets[0].id] = value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            if isinstance(stmt.value, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
                value, good = _eval_node(stmt.value, env)
                if good:
                    env[stmt.target.id] = value
    return env


def _method_call_map_up_to(method_node, line):
    """Map assignment target names to the call expression on their right side.

    This lets a later ``assert name == expected`` be reduced to the bounded
    call that produced ``name``, instead of being refused as an indirect
    oracle.
    """
    calls = {}
    for stmt in getattr(method_node, "body", []) or []:
        if getattr(stmt, "lineno", 0) and getattr(stmt, "lineno", 0) >= line:
            break
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if isinstance(stmt.value, ast.Call):
                calls[stmt.targets[0].id] = stmt.value
    return calls


def _call_example(node, path: str, line: int, env=None, call_map=None):
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        name = node.func.id
    elif isinstance(node.func, ast.Attribute):
        name = node.func.attr
    else:
        return None
    if name == "assertEqual" and len(node.args) >= 2:
        pairs = ((node.args[0], node.args[1]), (node.args[1], node.args[0]))
    elif name in ("assertTrue", "assertFalse") and len(node.args) >= 1:
        pairs = ((node.args[0], None),)
    elif name == "assertIs" and len(node.args) >= 2:
        pairs = ((node.args[0], node.args[1]), (node.args[1], node.args[0]))
    else:
        return None
    for call_node, expected_node in pairs:
        if isinstance(call_node, ast.Name) and call_map and call_node.id in call_map:
            call_node = call_map[call_node.id]
        if not isinstance(call_node, ast.Call):
            continue
        if isinstance(call_node.func, ast.Name):
            pass
        elif isinstance(call_node.func, ast.Attribute) and isinstance(call_node.func.value, ast.Name):
            pass
        else:
            continue
        if call_node.keywords or any(isinstance(arg, ast.Starred) for arg in call_node.args):
            continue
        args = []
        ok = True
        for arg in call_node.args:
            if isinstance(arg, ast.Starred):
                value, good = _eval_node(arg.value, env)
                if not good or not isinstance(value, (list, tuple)):
                    ok = False
                    break
                args.extend(list(value))
                continue
            value, good = _eval_node(arg, env)
            if not good:
                ok = False
                break
            args.append(value)
        if not ok:
            continue
        if expected_node is None:
            expected = name == "assertTrue"
        else:
            if isinstance(expected_node, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
                expected, good = _eval_node(expected_node, env)
            else:
                expected, good = None, False
            if not good:
                continue
        return {
            "function": (call_node.func.id if isinstance(call_node.func, ast.Name)
                        else call_node.func.attr),
            "import_base": (call_node.func.value.id
                            if isinstance(call_node.func, ast.Attribute)
                            and isinstance(call_node.func.value, ast.Name) else None),
            "args": args,
            "expected": expected,
            "source": f"failure:{path}:{line}",
            "assertion": ast.unparse(node),
        }
    return None


def _log_resolve(module, candidate, found):
    global _PROBE_COUNT
    _PROBE_COUNT += 1
    try:
        print(
            "resolve-import: module=%s candidate=%s found=%s"
            % (module, candidate, "yes" if found else "no"),
            file=sys.stderr,
        )
    except (OSError, ValueError, TypeError, RuntimeError):
        pass


def _module_file_candidates(base: Path, parts: list) -> list:
    base = Path(base)
    if not parts:
        return [base / "__init__.py"]
    path = base.joinpath(*parts)
    return [path.with_suffix(".py"), path / "__init__.py"]


def _resolve_import_module_uncached(module, level, test_path, work) -> "str | None":
    """Resolve an import module to a repo-relative file path, or None."""
    work = Path(work).resolve()
    test_path = Path(test_path).resolve()
    # Relative import: anchored to the test file's package.
    if level and level > 0:
        base = test_path.parent
        for _ in range(level - 1):
            base = base.parent
        parts = module.split(".") if module else []
        for cand in _module_file_candidates(base, parts):
            found = cand.is_file()
            _log_resolve(module if module else ".", str(cand), found)
            if found:
                try:
                    return cand.resolve().relative_to(work).as_posix()
                except (ValueError, OSError):
                    return None
        return None
    if not module:
        return None
    parts = module.split(".")
    # Walk up from the test file's directory, then the repo root, then src/.
    bases = []
    cur = test_path.parent
    while True:
        bases.append(cur)
        if cur == work or cur == cur.parent:
            break
        cur = cur.parent
    if work not in bases:
        bases.append(work)
    src = work / "src"
    if src.is_dir() and src not in bases:
        bases.append(src)
    seen = set()
    uniq = []
    for b in bases:
        if b not in seen:
            seen.add(b)
            uniq.append(b)
    for base in uniq:
        for cand in _module_file_candidates(base, parts):
            found = cand.is_file()
            _log_resolve(module, str(cand), found)
            if found:
                try:
                    return cand.resolve().relative_to(work).as_posix()
                except (ValueError, OSError):
                    return None
    return None


def _resolve_import_module(module, level, test_path, work) -> "str | None":
    global _PROBE_COUNT
    key = (module, level, str(Path(test_path)), str(Path(work)))
    if key in _RESOLVE_CACHE:
        return _RESOLVE_CACHE[key]
    # count probes: count _log_resolve calls by wrapping? Instead, increment per invocation of uncached.
    result = _resolve_import_module_uncached(module, level, test_path, work)
    _RESOLVE_CACHE[key] = result
    return result


def _test_import_map(test_path: Path, work: Path) -> dict:
    try:
        tree = ast.parse(Path(test_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return {}
    imports = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not alias.name:
                    continue
                resolved = _resolve_import_module(alias.name, 0, test_path, work)
                if resolved:
                    key = alias.asname or alias.name.split(".")[-1]
                    imports[key] = resolved
        elif isinstance(node, ast.ImportFrom):
            module = node.module
            level = node.level or 0
            for alias in node.names:
                if alias.name == "*":
                    continue
                # Try submodule first: from pkg import name -> pkg/name.py
                sub_module = (module + "." + alias.name) if module else alias.name
                resolved = _resolve_import_module(sub_module, level, test_path, work)
                if resolved is None and module:
                    resolved = _resolve_import_module(module, level, test_path, work)
                if resolved is None:
                    continue
                imports[alias.asname or alias.name] = resolved
    return imports


def _assertion_calls(node, imports: dict) -> list[dict]:
    calls = []
    seen = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        if isinstance(child.func, ast.Name):
            name = child.func.id
            module_path = imports.get(name)
        elif isinstance(child.func, ast.Attribute):
            name = child.func.attr
            if isinstance(child.func.value, ast.Name) and child.func.value.id in imports:
                module_path = imports[child.func.value.id]
            else:
                module_path = imports.get(name)
        else:
            continue
        if name in _ASSERT_NAMES:
            continue
        item = {"function": name, "module_path": module_path}
        key = (item["function"], item["module_path"])
        if key not in seen:
            calls.append(item)
            seen.add(key)
    return calls


def _with_exception_expectation(node):
    if not isinstance(node, ast.With):
        return None
    for item in node.items:
        expr = item.context_expr
        if not isinstance(expr, ast.Call):
            continue
        if isinstance(expr.func, ast.Attribute):
            name = expr.func.attr
        elif isinstance(expr.func, ast.Name):
            name = expr.func.id
        else:
            continue
        if name not in ("assertRaises", "assertRaisesRegex", "raises"):
            continue
        exception = "Exception"
        if expr.args and isinstance(expr.args[0], ast.Name):
            exception = expr.args[0].id
        elif expr.args and isinstance(expr.args[0], ast.Attribute):
            exception = expr.args[0].attr
        return exception
    return None


def _with_exception_pattern(node):
    """Return the regex/pattern for an assertRaisesRegex or pytest.raises(match=...)."""
    if not isinstance(node, ast.With):
        return None
    for item in node.items:
        expr = item.context_expr
        if not isinstance(expr, ast.Call):
            continue
        if isinstance(expr.func, ast.Attribute):
            name = expr.func.attr
        elif isinstance(expr.func, ast.Name):
            name = expr.func.id
        else:
            continue
        if name == "assertRaisesRegex":
            # second positional arg is the regex
            if len(expr.args) >= 2:
                arg = expr.args[1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    return arg.value
                if isinstance(arg, ast.Str):
                    return arg.s
        if name in ("assertRaises", "raises"):
            for kw in expr.keywords:
                if kw.arg == "match" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    return kw.value.value
                if kw.arg == "match" and isinstance(kw.value, ast.Str):
                    return kw.value.s
    return None


def _try_exception_expectation(node):
    """Return exception name for a try/except/else: self.fail(...) shape."""
    if not isinstance(node, ast.Try):
        return None
    if not node.handlers:
        return None
    # orelse must contain a self.fail / pytest.fail / fail call
    has_fail = False
    for stmt in node.orelse:
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Attribute) and sub.func.attr == "fail":
                    has_fail = True
                elif isinstance(sub.func, ast.Name) and sub.func.id == "fail":
                    has_fail = True
    if not has_fail:
        return None
    handler = node.handlers[0]
    if handler.type is None:
        return "Exception"
    if isinstance(handler.type, ast.Name):
        return handler.type.id
    if isinstance(handler.type, ast.Attribute):
        return handler.type.attr
    if isinstance(handler.type, ast.Tuple):
        # take first
        first = handler.type.elts[0] if handler.type.elts else None
        if isinstance(first, ast.Name):
            return first.id
        if isinstance(first, ast.Attribute):
            return first.attr
    return None


def _method_nodes(tree, method: str, frame_line: int):
    methods = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == method
        and node.lineno <= frame_line <= (node.end_lineno or node.lineno)
    ]
    if not methods:
        methods = [
            node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method
        ]
    return methods


def _assignment_rhs_is_simple(tree: ast.Module, method: str, name: str) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == method:
            for stmt in getattr(node, "body", []) or []:
                if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                        and isinstance(stmt.targets[0], ast.Name)
                        and stmt.targets[0].id == name):
                    return isinstance(stmt.value, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set))
    return False


def _extract_expected_node(assertion_node):
    """Return the AST node for the expected value in an assertion, or None."""
    if isinstance(assertion_node, ast.Assert) and isinstance(assertion_node.test, ast.Compare):
        inner = assertion_node.test
        if (len(inner.ops) == 1 and isinstance(inner.ops[0], ast.Eq)
                and len(inner.comparators) == 1):
            return inner.comparators[0]
    if isinstance(assertion_node, ast.Call):
        func_name = (assertion_node.func.attr if isinstance(assertion_node.func, ast.Attribute)
                     else getattr(assertion_node.func, "id", ""))
        if func_name == "assertEqual" and len(assertion_node.args) >= 2:
            if isinstance(assertion_node.args[0], ast.Call) and not isinstance(assertion_node.args[1], ast.Call):
                return assertion_node.args[1]
            if isinstance(assertion_node.args[1], ast.Call) and not isinstance(assertion_node.args[0], ast.Call):
                return assertion_node.args[0]
            return assertion_node.args[1]
    return None


def _node_is_constant_value(tree, method, node) -> bool:
    """True when node can be read as a constant (literal or literal-only expression)."""
    if node is None:
        return True
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_node_is_constant_value(tree, method, e) for e in node.elts)
    if isinstance(node, ast.Dict):
        return all(_node_is_constant_value(tree, method, k) and _node_is_constant_value(tree, method, v)
                   for k, v in zip(node.keys, node.values))
    if isinstance(node, ast.Name):
        return _assignment_rhs_is_simple(tree, method, node.id)
    if isinstance(node, ast.Subscript):
        return True
    # Call, Attribute, comprehension, BinOp, etc. are not constants.
    return False


def _test_method_assertion(test_path: Path, method: str, frame_line: int, work: Path):
    try:
        text = test_path.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return None, [], None, {}
    imports = _test_import_map(test_path, work)
    namespace = _test_module_namespace(tree)
    methods = _method_nodes(tree, method, frame_line)
    if not methods:
        return None, [], None, {}
    method_node = min(methods, key=lambda node: node.lineno)
    assertions = []
    for node in ast.walk(method_node):
        if isinstance(node, ast.Assert):
            assertions.append(node)
        elif isinstance(node, ast.With) and _with_exception_expectation(node):
            assertions.append(node)
        elif isinstance(node, ast.Try) and _try_exception_expectation(node):
            assertions.append(node)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in _ASSERT_NAMES:
                assertions.append(node)
    if not assertions:
        return None, [], None, {}

    def distance(node):
        start = getattr(node, "lineno", 0)
        end = getattr(node, "end_lineno", start)
        if start <= frame_line <= end:
            return 0
        return min(abs(frame_line - start), abs(frame_line - end))

    assertions.sort(key=lambda node: (distance(node), getattr(node, "lineno", 0)))
    all_calls = []
    for node in assertions[:5]:
        calls = _assertion_calls(node, imports)
        for item in calls:
            if item not in all_calls:
                all_calls.append(item)
        if isinstance(node, ast.With):
            exception = _with_exception_expectation(node)
            pattern = _with_exception_pattern(node)
            return None, calls, ast.unparse(node), {
                "exception_expectation": {
                    "exception": exception,
                    "pattern": pattern,
                    "raised": False,
                    "source": f"failure:{test_path.name}:{getattr(node, 'lineno', frame_line)}",
                },
            }
        if isinstance(node, ast.Try):
            exception = _try_exception_expectation(node)
            return None, calls, ast.unparse(node), {
                "exception_expectation": {
                    "exception": exception,
                    "pattern": None,
                    "raised": False,
                    "source": f"failure:{test_path.name}:{getattr(node, 'lineno', frame_line)}",
                },
            }
        env = _method_env_up_to(method_node, getattr(node, "lineno", frame_line), namespace)
        call_map = _method_call_map_up_to(method_node, getattr(node, "lineno", frame_line))
        example = None
        if isinstance(node, ast.Assert):
            inner = node.test
            if (isinstance(inner, ast.Compare) and len(inner.ops) == 1
                    and isinstance(inner.ops[0], ast.Eq) and len(inner.comparators) == 1):
                left = call_map.get(inner.left.id, inner.left) if isinstance(inner.left, ast.Name) else inner.left
                right = call_map.get(inner.comparators[0].id, inner.comparators[0]) if isinstance(inner.comparators[0], ast.Name) else inner.comparators[0]
                fake = ast.Call(
                    func=ast.Name(id="assertEqual", ctx=ast.Load()),
                    args=[left, right], keywords=[],
                )
                example = _call_example(fake, method, getattr(node, "lineno", frame_line), env, call_map)
            elif isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name):
                fake = ast.Call(
                    func=ast.Name(id="assertTrue", ctx=ast.Load()),
                    args=[inner], keywords=[],
                )
                example = _call_example(fake, method, getattr(node, "lineno", frame_line), env, call_map)
        else:
            example = _call_example(node, method, getattr(node, "lineno", frame_line), env, call_map)
        if example:
            example["assertion"] = ast.unparse(node)
            example["module_path"] = (imports.get(example["function"])
                                     or (imports.get(example.get("import_base"))
                                         if example.get("import_base") else None))
            return example, calls, example["assertion"], {}
    unresolved = None
    try:
        node = assertions[0]
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
            inner = node.test
            if (len(inner.ops) == 1 and isinstance(inner.ops[0], ast.Eq)
                    and len(inner.comparators) == 1
                    and isinstance(inner.comparators[0], ast.Name)):
                name = inner.comparators[0].id
                if _assignment_rhs_is_simple(tree, method, name):
                    unresolved = name
        if isinstance(node, ast.Call):
            func_name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if func_name == "assertEqual" and len(node.args) >= 2 and isinstance(node.args[1], ast.Name):
                name = node.args[1].id
                if _assignment_rhs_is_simple(tree, method, name):
                    unresolved = name
            elif func_name == "assertEqual" and len(node.args) >= 2 and isinstance(node.args[0], ast.Name):
                name = node.args[0].id
                if _assignment_rhs_is_simple(tree, method, name):
                    unresolved = name
    except Exception:
        unresolved = None
    expected_node = _extract_expected_node(assertions[0]) if assertions else None
    expected_constant = _node_is_constant_value(tree, method, expected_node)
    meta = {"non_literal_assertion": True}
    if unresolved:
        meta["unresolved_expectation"] = unresolved
    meta["expected_constant"] = expected_constant
    return None, all_calls, ast.unparse(assertions[0]), meta


def _helper_call_example(test_path: Path, method: str, frame_line: int, work: Path):
    try:
        tree = ast.parse(test_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return None, [], None, {}
    imports = _test_import_map(test_path, work)
    namespace = _test_module_namespace(tree)
    methods = _method_nodes(tree, method, frame_line)
    if not methods:
        return None, [], None, {}
    method_node = min(methods, key=lambda node: node.lineno)
    env = _method_env_up_to(method_node, frame_line, namespace)
    candidates = []
    for node in ast.walk(method_node):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            start = getattr(node, "lineno", 0)
            end = getattr(node, "end_lineno", start)
            if start <= frame_line <= end:
                candidates.append(node)
    if not candidates:
        return None, [], None, {}
    expr_node = min(candidates, key=lambda node: ((node.end_lineno or node.lineno) - node.lineno, node.lineno))
    call = expr_node.value
    if not isinstance(call.func, ast.Name) or len(call.args) != 2 or call.keywords:
        return None, [], None, {}
    helper_name = call.func.id
    helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == helper_name]
    if not helpers:
        for item in tree.body:
            if isinstance(item, ast.ClassDef):
                helpers.extend(
                    node for node in item.body
                    if isinstance(node, ast.FunctionDef) and node.name == helper_name
                )
    if len(helpers) != 1:
        return None, [], None, {}
    helper = helpers[0]
    params = [arg.arg for arg in helper.args.args]
    if params and params[0] in ("self", "cls"):
        params = params[1:]
    if len(params) != 2:
        return None, [], None, {}
    has_failure = any(isinstance(node, (ast.Assert, ast.Raise)) for node in ast.walk(helper))
    compared = set()
    for node in ast.walk(helper):
        if isinstance(node, ast.Compare):
            for item in [node.left, *node.comparators]:
                if isinstance(item, ast.Name) and item.id in params:
                    compared.add(item.id)
    if not has_failure or len(compared) != 2:
        return None, [], None, {}
    arg_nodes = list(call.args)
    actual_node = next((item for item in arg_nodes if isinstance(item, ast.Call) and isinstance(item.func, ast.Name)), None)
    if actual_node is None:
        return None, [], None, {}
    expected_node = next((item for item in arg_nodes if item is not actual_node), None)
    if expected_node is None:
        return None, [], None, {}
    if actual_node.keywords or any(isinstance(arg, ast.Starred) for arg in actual_node.args):
        return None, [], None, {}
    args = []
    for arg in actual_node.args:
        value, good = _eval_node(arg, env)
        if not good:
            return None, [], None, {"non_literal_assertion": True, "expected_constant": True}
        args.append(value)
    if isinstance(expected_node, (ast.Constant, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Set)):
        expected, good = _eval_node(expected_node, env)
    else:
        expected, good = None, False
    if not good:
        meta = {"non_literal_assertion": True}
        if isinstance(expected_node, (ast.Name, ast.Subscript)):
            meta["unresolved_expectation"] = ast.unparse(expected_node)
        meta["expected_constant"] = _node_is_constant_value(tree, method, expected_node)
        return None, [], None, meta
    calls = [item for item in _assertion_calls(expr_node, imports) if item["function"] != helper_name]
    example = {
        "function": actual_node.func.id,
        "args": args,
        "expected": expected,
        "source": f"failure:{test_path.name}:{frame_line}",
        "assertion": ast.unparse(expr_node),
        "module_path": imports.get(actual_node.func.id),
    }
    return example, calls, ast.unparse(expr_node), {}


def _propagate_example(example: dict | None, target_candidates: list[dict], work: Path):
    if not example or not target_candidates:
        return example
    helper = target_candidates[0]
    if helper["function"] == example["function"]:
        return example
    caller = next((item for item in target_candidates if item["function"] == example["function"]), None)
    if caller is None:
        return example
    try:
        tree = ast.parse((Path(work) / caller["path"]).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return example
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == caller["function"]]
    if len(functions) != 1:
        return example
    node = functions[0]
    params = [arg.arg for arg in node.args.args]
    if node.args.defaults or node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
        return example
    if len(node.body) != 1 or not isinstance(node.body[0], ast.Return):
        return example
    call = node.body[0].value
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return example
    if call.func.id != helper["function"] or call.keywords:
        return example
    if len(call.args) != len(params) or len(example["args"]) != len(params):
        return example
    if not all(isinstance(arg, ast.Name) and arg.id in params for arg in call.args):
        return example
    mapping = dict(zip(params, example["args"]))
    args = [mapping[arg.id] for arg in call.args]
    propagated = dict(example)
    propagated["function"] = helper["function"]
    propagated["args"] = args
    propagated["module_path"] = helper["path"]
    propagated["source"] = str(example.get("source") or "failure") + f" via {caller['function']}"
    return propagated


def _spec_packet_for_target(target: dict | None, work: Path) -> dict:
    """Build a minimal spec packet for a failing target function."""
    packet = {
        "signature": None,
        "docstring": None,
        "source": None,
        "traceback": [],
        "diff": None,
        "invariants": [],
    }
    if not isinstance(target, dict):
        return packet
    path = target.get("path")
    function = target.get("function")
    if not path or not function:
        return packet
    full = Path(work) / path
    try:
        text = full.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return packet
    lines = text.splitlines()
    # Find the function definition line.
    import re as _re
    start = None
    for i, line in enumerate(lines):
        if _re.match(r"\s*def\s+" + _re.escape(function) + r"\s*\(", line):
            start = i
            break
    if start is None:
        # maybe method inside class; search by name anywhere
        for i, line in enumerate(lines):
            if function in line and "def " in line:
                start = i
                break
    if start is None:
        return packet
    # Collect function body until dedent.
    base_indent = len(lines[start]) - len(lines[start].lstrip())
    body = [lines[start]]
    i = start + 1
    while i < len(lines):
        if lines[i].strip() == "":
            body.append(lines[i])
            i += 1
            continue
        indent = len(lines[i]) - len(lines[i].lstrip())
        if indent <= base_indent and lines[i].strip():
            break
        body.append(lines[i])
        i += 1
    func_text = "\n".join(body)
    packet["source"] = func_text
    # Signature: first line.
    packet["signature"] = lines[start].strip()
    # Docstring: first triple-quoted string in body.
    doc = None
    in_doc = False
    doc_lines = []
    for line in body[1:]:
        stripped = line.strip()
        if not in_doc:
            if stripped.startswith('"""') or stripped.startswith("'''"):
                quote = stripped[:3]
                if stripped.count(quote) >= 2 and len(stripped) > 3:
                    doc = stripped.strip(quote).strip()
                    break
                in_doc = True
                doc_lines.append(stripped.lstrip(quote))
        else:
            if '"""' in stripped or "'''" in stripped:
                doc_lines.append(stripped.split('"""')[0].split("'''")[0])
                doc = "\n".join(doc_lines).strip()
                break
            doc_lines.append(stripped)
    if doc is None and doc_lines:
        doc = "\n".join(doc_lines).strip()
    packet["docstring"] = doc
    # Invariants: module-level constants and class attributes.
    invariants = []
    for line in lines:
        s = line.strip()
        if "=" in s and not s.startswith("def ") and not s.startswith("class "):
            # constant-like: uppercase name or simple assignment at module level
            if _re.match(r"^[A-Z_][A-Z0-9_]*\s*=", s):
                invariants.append(s)
    packet["invariants"] = invariants
    return packet


def _key_fallback_status(target_frame, work, frames):
    """Return 'allow', 'refuse', or 'na' for the key-fallback kind."""
    import re as _re
    import ast as _ast
    from pathlib import Path as _P
    pkt = _spec_packet_for_target(target_frame, work)
    src = pkt.get("source") or ""
    keys_read = set(_re.findall(r'\.get\(\s*["\']([A-Za-z_][A-Za-z0-9_]*)["\']\s*\)', src))
    if len(keys_read) == 0:
        return "na"
    read_key = next(iter(keys_read)) if len(keys_read) == 1 else None
    test_frame = None
    for f in frames:
        if f.get("test"):
            test_frame = f
            break
    if not test_frame or not test_frame.get("path"):
        return "na"
    test_path = _P(work) / test_frame["path"]
    try:
        tree = _ast.parse(test_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return "na"
    method_node = None
    for node in _ast.walk(tree):
        if isinstance(node, _ast.FunctionDef) and getattr(node, "lineno", 0) <= test_frame.get("line", 0) <= getattr(node, "end_lineno", 0):
            method_node = node
            break
    if method_node is None:
        for node in _ast.walk(tree):
            if isinstance(node, _ast.FunctionDef):
                method_node = node
                break
    if method_node is None:
        return "na"
    dict_arg = None
    expected_node = None
    for node in _ast.walk(method_node):
        if isinstance(node, _ast.Assert) and isinstance(node.test, _ast.Compare):
            comp = node.test
            if len(comp.ops) == 1 and isinstance(comp.ops[0], _ast.Eq) and len(comp.comparators) == 1:
                left = comp.left
                if isinstance(left, _ast.Call):
                    for a in left.args:
                        if isinstance(a, _ast.Dict):
                            dict_arg = a
                    expected_node = comp.comparators[0]
    if dict_arg is None or expected_node is None:
        return "na"
    imports = _test_import_map(test_path, work)
    ns = {}
    import sys as _sys
    _sys.path.insert(0, str(_P(work)))
    for name, modpath in imports.items():
        try:
            modname = modpath.replace("/", ".").replace("\\", ".")
            if modname.endswith(".py"):
                modname = modname[:-3]
            import importlib as _il
            m = _il.import_module(modname)
            short = modpath.rsplit("/", 1)[-1].replace(".py", "")
            ns[name] = m
            ns[short] = m
        except Exception:
            pass
    def _eval(n):
        try:
            if isinstance(n, _ast.Constant):
                return n.value, True
            if isinstance(n, _ast.Name):
                return ns.get(n.id, None), n.id in ns
            if isinstance(n, _ast.Attribute):
                base, ok = _eval(n.value)
                if ok and hasattr(base, n.attr):
                    return getattr(base, n.attr), True
                return None, False
            return None, False
        except Exception:
            return None, False
    dkeys = []
    dvals = []
    for k, v in zip(dict_arg.keys, dict_arg.values):
        kv, kok = _eval(k)
        vv, vok = _eval(v)
        dkeys.append((kv, kok))
        dvals.append((vv, vok))
    read_key_present = any(kok and kv == read_key for kv, kok in dkeys)
    if read_key_present:
        return "na"
    exp_val, exp_ok = _eval(expected_node)
    if not exp_ok or not isinstance(exp_val, str):
        return "na"
    if len(keys_read) > 1:
        return "refuse"
    matching = 0
    for (kv, kok), (vv, vok) in zip(dkeys, dvals):
        if vok and isinstance(vv, str) and vv == exp_val:
            matching += 1
    if matching == 0:
        return "na"
    if matching >= 2:
        return "refuse"
    return "allow"

def _build_context(kind: str, method: str, test_id: str, frames: list[dict],
                   error_line: str | None, work: Path) -> dict:
    test_frame = next(
        (frame for frame in frames if frame["test"] and frame["function"] == method),
        None,
    )
    if test_frame is None:
        test_frame = next((frame for frame in reversed(frames) if frame["test"]), None)
    failing_assertion = None
    example = None
    assertion_calls = []
    meta = {}
    if test_frame is not None and test_frame.get("path"):
        test_path = Path(work) / test_frame["path"]
        try:
            source_lines = test_path.read_text(encoding="utf-8").splitlines()
            if 1 <= test_frame["line"] <= len(source_lines):
                failing_assertion = source_lines[test_frame["line"] - 1].strip()
        except (OSError, UnicodeError):
            pass
        example, assertion_calls, assertion_text, meta = _test_method_assertion(
            test_path, method, test_frame["line"], work,
        )
        if example is not None:
            example["source"] = f"failure:{test_frame['path']}:{test_frame['line']}"
            failing_assertion = example.get("assertion") or failing_assertion
        else:
            helper_example, helper_calls, helper_text, helper_meta = _helper_call_example(
                test_path, method, test_frame["line"], work,
            )
            if helper_example is not None:
                example = helper_example
                example["source"] = f"failure:{test_frame['path']}:{test_frame['line']}"
                failing_assertion = helper_text or failing_assertion
                assertion_calls = helper_calls
                meta = helper_meta
            elif helper_calls:
                assertion_calls = helper_calls
                failing_assertion = helper_text or failing_assertion
                meta = helper_meta or meta
            elif assertion_text:
                failing_assertion = assertion_text
    # Collect every call in the failing test method (not just assertions) so
    # target finding can resolve names even when no repo frame is in the
    # traceback (e.g. an expected exception that never raised).
    method_calls = []
    if test_frame is not None and test_frame.get("path"):
        try:
            _tree = ast.parse((Path(work) / test_frame["path"]).read_text(encoding="utf-8"))
            _imports = _test_import_map(Path(work) / test_frame["path"], work)
            _methods = _method_nodes(_tree, method, test_frame["line"])
            if _methods:
                _mn = min(_methods, key=lambda n: getattr(n, "lineno", 0))
                for _node in ast.walk(_mn):
                    if isinstance(_node, ast.Call):
                        if isinstance(_node.func, ast.Name):
                            _nm = _node.func.id
                        elif isinstance(_node.func, ast.Attribute):
                            _nm = _node.func.attr
                        else:
                            continue
                        _item = {"function": _nm, "module_path": _imports.get(_nm)}
                        if _item not in method_calls:
                            method_calls.append(_item)
        except (OSError, UnicodeError, SyntaxError, ValueError):
            pass
    target_candidates = []
    for frame in reversed(frames):
        if not frame.get("path") or frame.get("test"):
            continue
        target_candidates.append({"function": frame["function"], "path": frame["path"], "line": frame["line"]})
    target_frame = target_candidates[0] if target_candidates else None
    if target_frame is None and assertion_calls:
        for call in assertion_calls:
            if call.get("module_path"):
                target_frame = {
                    "function": call.get("function"),
                    "path": call.get("module_path"),
                    "line": 1,
                }
                break
    actual_exception = None
    if isinstance(error_line, str):
        match = _ERROR_RE.match(error_line.strip())
        if match:
            actual_exception = {
                "type": match.group("kind"),
                "message": match.group("text"),
            }
    example = _propagate_example(example, target_candidates, work)
    refusal_reason = None
    has_traceback = bool(target_candidates) or bool(frames)
    if example is None:
        expectation = meta.get("exception_expectation")
        if isinstance(expectation, dict):
            if (not expectation.get("raised", True)
                    and not any(c.get("function", "").startswith("assert")
                                and c.get("function", "") not in ("assertRaises", "assertRaisesRegex",
                                                                  "assertWarns", "assertWarnsRegex")
                                for c in method_calls)
                    and (actual_exception is None
                         or (isinstance(actual_exception, dict)
                             and actual_exception.get("type") == "AssertionError"))):
                # Rule: refuse only when the test expects an exception and the
                # traceback shows no exception (or an AssertionError "did not
                # raise") and there is no value assertion elsewhere in the
                # method (round117 case). A test that raises a different
                # built-in exception (raise-type case) passes through to the
                # planner.
                refusal_reason = (
                    "test expects %s to be raised; "
                    "no supported raise/exception edit strategy" % expectation.get("exception", "an exception")
                )
            else:
                # The test declares an expected exception. Whether or not the call
                # raised, the missing raise is the bug to repair; send to planner.
                refusal_reason = None
        elif meta.get("non_literal_assertion") or assertion_calls:
            unresolved = meta.get("unresolved_expectation")
            if unresolved and not has_traceback:
                refusal_reason = (
                    "failing assertion does not expose a direct literal expected value; "
                    "computed expectation " + repr(unresolved) + " could not be resolved safely; "
                    "refusing to guess an oracle"
                )
            elif (actual_exception is not None and target_frame is None
                    and not meta.get("non_literal_assertion") and not has_traceback):
                refusal_reason = (
                    "could not find a target frame in the failing test traceback; "
                    "refusing to guess an oracle"
                )
            else:
                kf = _key_fallback_status(target_frame, work, frames)
                if kf == "allow":
                    refusal_reason = None
                elif kf == "refuse":
                    refusal_reason = (
                        "failing assertion does not expose a direct literal expected value; "
                        "expected value is computed, aggregated, or indirect; refusing to guess an oracle"
                    )
                elif (not meta.get("expected_constant", True) and not has_traceback):
                    # Rule: refuse only when the expected value cannot be read as a
                    # constant at all (a call, an attribute on a computed object, a
                    # comprehension, or a name that is not a literal assignment). A
                    # literal inside an assert, or a value from a literal-only
                    # expression, passes through to the planner.
                    refusal_reason = (
                        "failing assertion does not expose a direct literal expected value; "
                        "expected value is computed, aggregated, or indirect; refusing to guess an oracle"
                    )
                else:
                    refusal_reason = None
        else:
            if has_traceback:
                refusal_reason = None
            else:
                refusal_reason = "failing assertion could not be reduced to a bounded call with a literal expected value"
    spec_packet = None
    if has_traceback:
        pkt = _spec_packet_for_target(target_frame, work)
        pkt["traceback"] = frames
        pkt["diff"] = failing_assertion or error_line
        pkt["expected_exception"] = meta.get("exception_expectation")
        # Extract a bad value from the failing test line (literal, variable, or helper).
        try:
            from . import native_planner as _np
            _target_name = target_frame.get("function") if isinstance(target_frame, dict) else None
            _bv, _bsrc = _np._bad_value_from_test_line(
                {"failing_assertion": failing_assertion, "error_line": error_line}, _target_name or "")
            pkt["bad_value"] = _bv
            pkt["bad_value_source"] = _bsrc
        except Exception:
            pkt["bad_value"] = None
            pkt["bad_value_source"] = "unavailable"
        spec_packet = pkt
        ctx = {
        "kind": kind,
        "test_method": method,
        "test_id": test_id,
        "frames": [
            {"path": frame.get("path"), "line": frame["line"], "function": frame["function"], "test": frame["test"]}
            for frame in frames
        ],
        "failing_assertion": failing_assertion,
        "error_line": error_line,
        "example": example,
        "assertion_calls": assertion_calls,
        "method_calls": method_calls,
        "target_candidates": target_candidates,
        "target_frame": target_frame,
        "deepest_target_frame": target_frame,
        "actual_exception": actual_exception,
        "exception": actual_exception,
        "exception_expectation": meta.get("exception_expectation"),
        "refusal_reason": refusal_reason,
        "spec_packet": spec_packet,
        }
        return ctx


def _parse_unittest_failure(output: str, work: Path) -> dict | None:
    lines = output.splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith("=" * 10)]
    blocks = []
    for start in starts:
        if start + 1 >= len(lines):
            continue
        header = _CTX_HEADER_RE.match(lines[start + 1].strip())
        if not header:
            continue
        end = len(lines)
        for index in range(start + 2, len(lines)):
            if lines[index].startswith("=" * 10) or (
                lines[index].startswith("-" * 10) and index > start + 2
                and re.match(r"^(FAIL|ERROR):", lines[index + 1].strip() if index + 1 < len(lines) else "")
            ):
                end = index
                break
        blocks.append((header, lines[start + 1:end]))
    if not blocks:
        return None
    header, block = blocks[0]
    kind, method, qualname = header.groups()
    frames = []
    error_line = None
    last_frame_index = -1
    for index, raw in enumerate(block):
        match = _CTX_FRAME_RE.match(raw)
        if match:
            path = _relative(match.group(1), work)
            frames.append({
                "path": path,
                "raw_path": match.group(1),
                "line": int(match.group(2)),
                "function": match.group(3),
                "test": bool(path and _is_test_path(path)),
            })
            last_frame_index = index
            continue
        err = _ERROR_RE.match(raw.strip())
        if err and index > last_frame_index:
            error_line = raw.strip()
            break
    test_id = f"{qualname}.{method}" if not qualname.endswith("." + method) else qualname
    return _build_context(kind, method, test_id, frames, error_line, work)


def _parse_pytest_failure(output: str, work: Path) -> dict | None:
    lines = output.splitlines()
    headers = []
    for index, line in enumerate(lines):
        match = _PYTEST_HEADER_RE.match(line)
        if match:
            headers.append((index, match.group(1).strip()))
    if not headers:
        return None
    start, title = headers[0]
    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if _PYTEST_HEADER_RE.match(line) or line.startswith("=" * 10) or line.startswith("short test summary"):
            end = index
            break
    block = lines[start + 1:end]
    method = title.split("::")[-1].split(".")[-1].strip()
    frames = []
    error_line = None
    for raw in block:
        match = _PYTEST_FRAME_RE.match(raw.strip())
        if match:
            path = _relative(match.group("path"), work)
            function = match.group("func") or method
            frames.append({
                "path": path,
                "raw_path": match.group("path"),
                "line": int(match.group("line")),
                "function": function,
                "test": bool(path and _is_test_path(path)),
            })
            continue
        stripped = raw.strip()
        if (raw.startswith("E ") or raw.startswith("E\t")) and error_line is None:
            error_line = stripped[1:].strip()
        elif stripped.startswith(("AssertionError:", "ValueError:", "TypeError:", "IndexError:", "KeyError:")) and error_line is None:
            error_line = stripped
    # Fall back: scan the entire output for an exception line when the first
    # block (which carries the frames) did not include one, e.g. pytest's
    # second "_ _ _" block for assertRaises failures that raised a different
    # exception type.
    if error_line is None:
        for raw in lines:
            stripped = raw.strip()
            cand = None
            if raw.startswith("E ") or raw.startswith("E\t"):
                cand = stripped[1:].strip()
            elif _ERROR_RE.match(stripped):
                cand = stripped
            if cand and _ERROR_RE.match(cand):
                error_line = cand
                break
    test_id = None
    for line in lines:
        match = re.match(r"^FAILED\s+(\S+)", line.strip())
        if match and match.group(1).split("::")[-1].split(".")[-1] == method:
            test_id = match.group(1)
            break
    if test_id is None:
        path = next((frame["path"] for frame in frames if frame["path"]), None)
        test_id = f"{path}::{method}" if path else method
    return _build_context("FAIL", method, test_id, frames, error_line, work)


def _drop_unrelated_collection_errors(text, work):
    """Drop collection/import-error blocks from files that are not the failing test.

    Naroth refuses a whole repo when an unrelated broken file fails to collect.
    Keep only the failing test's own frames by removing collection-error sections
    whose file does not match a file named in a FAILED line.
    """
    lines = text.splitlines()
    # collect candidate test files from FAILED lines
    failed_files = set()
    for line in lines:
        m = re.match(r"^FAILED\s+(\S+)", line.strip())
        if m:
            pth = m.group(1).split("::")[0]
            failed_files.add(pth)
    # also from pytest failure headers like "test_foo.py::test_bar FAILED"
    for line in lines:
        m = re.match(r"^(\S+\.py)::", line.strip())
        if m:
            failed_files.add(m.group(1))
    # normalise to basenames
    failed_bases = {os.path.basename(f) for f in failed_files}
    # Identify collection-error blocks to drop (pytest style: "ERROR collecting X")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = re.match(r"^_{3,}\s*ERROR collecting\s+(.+?)\s*_{3,}\s*$", line)
        if m:
            coll_file = m.group(1).strip()
            coll_base = os.path.basename(coll_file)
            # find block end
            j = i + 1
            while j < n and not (lines[j].startswith("=" * 10) or lines[j].startswith("_" * 10)):
                j += 1
            # drop if unrelated (file not in failed set)
            if (not failed_files or coll_base in failed_bases or coll_file in failed_files):
                out.extend(lines[i:j])
            i = j
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def parse_failing_test_context(test_output, repo_root) -> dict | None:
    """Parse the first unittest or pytest-style failure block into a context."""
    text = _ANSI_RE.sub("", str(test_output or ""))
    text = _drop_unrelated_collection_errors(text, Path(repo_root))
    parsed = _parse_unittest_failure(text, Path(repo_root))
    if parsed is not None:
        return parsed
    return _parse_pytest_failure(text, Path(repo_root))


def _default_too_low_status(func_src: str, test_src: str, *, constants=None) -> str:
    """Return allow/refuse/na for the default-too-low discovery kind."""
    import ast as _ast
    import re as _re
    try:
        tree = _ast.parse(func_src)
    except SyntaxError:
        return "na"
    func = None
    for node in _ast.walk(tree):
        if isinstance(node, _ast.FunctionDef):
            func = node
            break
    if func is None:
        return "na"
    # integer default params
    int_params = []
    for arg in func.args.args + func.args.kwonlyargs:
        # find default
        pass
    # collect defaults properly
    defaults = list(func.args.defaults)
    kw_defaults = list(func.args.kw_defaults)
    # map param -> default node
    positional = func.args.args
    # defaults align to the end of positional
    npos = len(positional)
    ndef = len(defaults)
    param_defaults = []
    for i, arg in enumerate(positional):
        di = i - (npos - ndef)
        if 0 <= di < ndef:
            dnode = defaults[di]
            if isinstance(dnode, _ast.Constant) and isinstance(dnode.value, int) and not isinstance(dnode.value, bool):
                param_defaults.append((arg.arg, dnode))
    for arg, dnode in zip(func.args.kwonlyargs, kw_defaults):
        if dnode is not None and isinstance(dnode, _ast.Constant) and isinstance(dnode.value, int) and not isinstance(dnode.value, bool):
            param_defaults.append((arg.arg, dnode))
    if not param_defaults:
        return "na"
    if len(param_defaults) > 1:
        return "refuse"
    _pname, dnode = param_defaults[0]
    constants = constants or {}
    # determine needed value from test (look for an int in test_src)
    needed = None
    for m in _re.finditer(r"\b(\d+)\b", test_src):
        needed = int(m.group(1))
        break
    if needed is None:
        needed = 5
    # prefer constant
    cval = None
    for cname, cv in constants.items():
        if isinstance(cv, int) and not isinstance(cv, bool) and cv >= 2:
            cval = cv
            break
    if cval is None:
        cval = needed
    if dnode.value >= cval or dnode.value >= needed:
        return "refuse"
    return "allow"


def _wrong_sentinel_return_status(func_src: str, test_src: str) -> str:
    """Return allow/refuse/na for the wrong-sentinel-return discovery kind."""
    import ast as _ast
    import re as _re
    try:
        tree = _ast.parse(func_src)
    except SyntaxError:
        return "na"
    func = None
    for node in _ast.walk(tree):
        if isinstance(node, _ast.FunctionDef):
            func = node
            break
    if func is None:
        return "na"
    # count empty sentinel returns
    sentinel_re = _re.compile(r'return\s+(""|\'\'|\[\]|\{\})')
    # find nested functions
    nested_funcs = [n for n in _ast.walk(func) if isinstance(n, _ast.FunctionDef) and n is not func]
    # collect returns with their enclosing function
    returns = []
    for node in _ast.walk(func):
        if isinstance(node, _ast.Return) and node.value is not None:
            # check if value is empty constant
            v = node.value
            is_empty = False
            if isinstance(v, _ast.Constant) and v.value in ("", [], {}):
                is_empty = True
            if isinstance(v, _ast.List) and not v.elts:
                is_empty = True
            if isinstance(v, _ast.Dict) and not v.keys:
                is_empty = True
            if is_empty:
                returns.append(node)
    if not returns:
        # try regex fallback
        matches = list(sentinel_re.finditer(func_src))
        if not matches:
            return "na"
        if len(matches) > 1:
            return "refuse"
        # nested check via regex: if 'def ' before match
        m = matches[0]
        before = func_src[:m.start()]
        if before.count("def ") > 0:
            # could be nested; check if any nested def precedes
            return "refuse" if "def " in before[before.rfind("\n")+1:] else "allow"
        # accept conditions
        if "->" in func_src and "Optional" in func_src:
            return "allow"
        if "is None" in test_src or "is not None" in test_src:
            return "allow"
        return "allow"
    # nested check: if a return is inside a nested function
    for r in returns:
        for nf in nested_funcs:
            # check if r is within nf's range
            if (nf.lineno <= r.lineno <= getattr(nf, "end_lineno", nf.lineno)):
                return "refuse"
    if len(returns) > 1:
        return "refuse"
    # accept conditions
    if "->" in func_src and "Optional" in func_src:
        return "allow"
    if "is None" in test_src or "is not None" in test_src:
        return "allow"
    return "allow"
