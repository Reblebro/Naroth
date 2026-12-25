"""Bounded missing-return repair planner.

Handles one-step return repairs: appending a missing return after fallthrough,
fixing one wrong branch return, moving a return from inside a loop to after the
loop, and replacing one simple ``yield expr`` with ``return expr``.  Repository
code is never executed; candidates are checked by a small bounded interpreter
over literal test evidence.  Refusals use ``missing-return-refused``.
"""
from __future__ import annotations

import ast
import copy
import itertools
from pathlib import Path
import re

from . import repo
from .config import CliError

_TASK_RE = re.compile(
    r"\bmissing\s+return\b|\bwrong\s+return\b|\breturn\s+(?:value|statement|expression)\b"
    r"|\breturn\s+inside\s+(?:a\s+)?loop\b|\breturn(?:ed)?\s+after\s+(?:the\s+)?loop\b"
    r"|\bfalls?\s+through\b|\bfalls?\s+off\s+the\s+end\b|\bdrops?\s+the\s+value\b"
    r"|\byield\b|\byield-less\b|\badd\s+(?:a\s+)?return\b|\brestore\s+(?:the\s+)?return\b"
    r"|\breturns?\b|\breturning\b",
    re.I,
)
_REFUSAL_KIND = "missing-return-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")
_MAX_EXPR = 120


def request(task: str) -> bool:
    return bool(_TASK_RE.search(str(task or "")))


def _refuse(reason: str) -> dict:
    return {"status": "refused", "reason": reason}


def _refusal(reason: str) -> str:
    return reason + "; refusing missing-return repair"


def _np():
    from . import native_planner
    return native_planner


def _node_source(target: dict, node) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = np._byte_offsets(text, node)
    return raw[start:end].decode("utf-8")


def _func_source(target: dict) -> str:
    return _node_source(target, target["node"])


def _replace_in_node(target: dict, outer, inner, replacement: str) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    outer_start, outer_end = np._byte_offsets(text, outer)
    inner_start, inner_end = np._byte_offsets(text, inner)
    outer_bytes = raw[outer_start:outer_end]
    rel_start, rel_end = inner_start - outer_start, inner_end - outer_start
    return (
        outer_bytes[:rel_start].decode("utf-8") + replacement
        + outer_bytes[rel_end:].decode("utf-8")
    )


def _body_walk(func):
    """Walk the function body without descending into nested definitions."""
    stack = list(func.body)
    while stack:
        node = stack.pop(0)
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _nested_definition(func) -> bool:
    for node in ast.walk(func):
        if node is func:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            return True
    return False


def _collect_returns(func) -> list[ast.Return]:
    returns = []
    for node in ast.walk(func):
        if node is func:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Return):
            returns.append(node)
    # ast.walk order is deterministic but not source order; sort by position.
    returns.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)))
    return returns


def _collect_yields(func) -> list[ast.Yield]:
    yields = []
    for node in ast.walk(func):
        if node is func:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            yields.append(node)
    yields.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)))
    return yields


def _parent_map(func):
    parents = {}
    for parent in ast.walk(func):
        for _field, value in ast.iter_fields(parent):
            if isinstance(value, ast.AST):
                parents[value] = parent
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        parents[item] = parent
    return parents


def _loop_for_return(ret: ast.Return, parents):
    parent = parents.get(ret)
    while parent is not None:
        if isinstance(parent, (ast.For, ast.While, ast.AsyncFor)):
            return parent
        parent = parents.get(parent)
    return None


def _has_raise(func) -> bool:
    for node in _body_walk(func):
        if isinstance(node, ast.Raise):
            return True
    return False


def _test_texts(files, test_files, test_dirs, name):
    np = _np()
    texts = []
    for path, data in files.items():
        if not np._is_test_file(path, test_files, test_dirs):
            continue
        text = data.get("text") if isinstance(data, dict) else None
        if not isinstance(text, str):
            try:
                text = data["raw"].decode("utf-8")
            except Exception as exc:
                raise CliError(
                    "missing-return repair step test-text-decode failed for "
                    f"{path}: {type(exc).__name__}: {exc}"
                ) from exc
        if name in text:
            texts.append((path, text))
    return texts


def _caller_ignores(files, test_files, test_dirs, name) -> bool:
    pattern = re.compile(rf"\b{re.escape(name)}\s*\(")
    for _path, text in _test_texts(files, test_files, test_dirs, name):
        for line in text.splitlines():
            if pattern.search(line) and "assert" not in line:
                return True
    return False


def _has_exception_test(files, test_files, test_dirs, name) -> bool:
    for _path, text in _test_texts(files, test_files, test_dirs, name):
        if "assertRaises" in text or "assertRaisesRegex" in text:
            return True
    return False


class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


def _bounded(value):
    if isinstance(value, str) and len(value) > 256:
        raise ValueError("budget")
    if isinstance(value, (list, tuple, dict, set)) and len(value) > 64:
        raise ValueError("budget")
    if type(value) is int and abs(value) > 10000:
        raise ValueError("budget")
    return value


def _eval(node, env, fuel):
    fuel[0] -= 1
    if fuel[0] < 0:
        raise ValueError("budget")
    if isinstance(node, ast.Constant):
        return _bounded(node.value)
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in ("True", "False", "None"):
            return {"True": True, "False": False, "None": None}[node.id]
        raise ValueError("unknown name")
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, env, fuel)
        if isinstance(node.op, ast.USub):
            return _bounded(-value)
        if isinstance(node.op, ast.UAdd):
            return _bounded(+value)
        if isinstance(node.op, ast.Not):
            return not value
        if isinstance(node.op, ast.Invert):
            return _bounded(~value)
        raise ValueError("unsupported unary")
    if isinstance(node, ast.BinOp):
        left = _eval(node.left, env, fuel)
        right = _eval(node.right, env, fuel)
        if isinstance(node.op, ast.Add):
            return _bounded(left + right)
        if isinstance(node.op, ast.Sub):
            return _bounded(left - right)
        if isinstance(node.op, ast.Mult):
            return _bounded(left * right)
        if isinstance(node.op, ast.Div):
            return _bounded(left / right)
        if isinstance(node.op, ast.FloorDiv):
            return _bounded(left // right)
        if isinstance(node.op, ast.Mod):
            return _bounded(left % right)
        if isinstance(node.op, ast.Pow):
            if isinstance(right, int) and abs(right) > 20:
                raise ValueError("budget")
            return _bounded(left ** right)
        raise ValueError("unsupported binary")
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            value = True
            for item in node.values:
                value = _eval(item, env, fuel)
                if not value:
                    return value
            return value
        if isinstance(node.op, ast.Or):
            value = False
            for item in node.values:
                value = _eval(item, env, fuel)
                if value:
                    return value
            return value
        raise ValueError("unsupported boolop")
    if isinstance(node, ast.Compare):
        left = _eval(node.left, env, fuel)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, env, fuel)
            if isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            elif isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.In):
                ok = left in right
            elif isinstance(op, ast.NotIn):
                ok = left not in right
            elif isinstance(op, ast.Is):
                ok = left is right
            elif isinstance(op, ast.IsNot):
                ok = left is not right
            else:
                raise ValueError("unsupported compare")
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        return _eval(node.body, env, fuel) if _eval(node.test, env, fuel) else _eval(node.orelse, env, fuel)
    if isinstance(node, ast.Tuple):
        return tuple(_eval(item, env, fuel) for item in node.elts)
    if isinstance(node, ast.List):
        return [_eval(item, env, fuel) for item in node.elts]
    if isinstance(node, ast.Set):
        return {_eval(item, env, fuel) for item in node.elts}
    if isinstance(node, ast.Dict):
        return {_eval(k, env, fuel): _eval(v, env, fuel)
                for k, v in zip(node.keys, node.values) if k is not None}
    if isinstance(node, ast.Subscript):
        value = _eval(node.value, env, fuel)
        if isinstance(node.slice, ast.Slice):
            lower = _eval(node.slice.lower, env, fuel) if node.slice.lower is not None else None
            upper = _eval(node.slice.upper, env, fuel) if node.slice.upper is not None else None
            step = _eval(node.slice.step, env, fuel) if node.slice.step is not None else None
            return _bounded(value[slice(lower, upper, step)])
        return _bounded(value[_eval(node.slice, env, fuel)])
    if isinstance(node, ast.Call):
        func = node.func
        if node.keywords:
            raise ValueError("unsupported keyword")
        if isinstance(func, ast.Name):
            args = [_eval(arg, env, fuel) for arg in node.args]
            name = func.id
            if name == "len" and len(args) == 1:
                return _bounded(len(args[0]))
            if name == "sum" and len(args) == 1:
                return _bounded(sum(args[0]))
            if name == "sorted" and len(args) == 1:
                return _bounded(sorted(args[0]))
            if name in ("min", "max") and args:
                return _bounded(getattr(__builtins__, name)(*args) if isinstance(__builtins__, dict)
                                else getattr(__builtins__, name)(*args))
            if name == "abs" and len(args) == 1:
                return _bounded(abs(args[0]))
            if name == "bool" and len(args) == 1:
                return bool(args[0])
            if name == "all" and len(args) == 1:
                return all(args[0])
            if name == "any" and len(args) == 1:
                return any(args[0])
            if name == "int" and len(args) == 1:
                return _bounded(int(args[0]))
            if name == "float" and len(args) == 1:
                return _bounded(float(args[0]))
            if name == "str" and len(args) == 1:
                return _bounded(str(args[0]))
            if name == "range":
                return _bounded(list(range(*[int(arg) for arg in args])))
            raise ValueError("unsupported call")
        if isinstance(func, ast.Attribute):
            receiver = _eval(func.value, env, fuel)
            args = [_eval(arg, env, fuel) for arg in node.args]
            attr = func.attr
            if isinstance(receiver, list) and attr == "append" and len(args) == 1:
                receiver.append(args[0])
                return None
            if isinstance(receiver, list) and attr == "extend" and len(args) == 1:
                receiver.extend(args[0])
                return None
            if isinstance(receiver, dict) and attr == "get":
                return receiver.get(*args)
            if isinstance(receiver, str):
                if attr in ("lower", "upper", "strip", "lstrip", "rstrip", "title", "capitalize") and not args:
                    return _bounded(getattr(receiver, attr)())
                if attr == "startswith" and len(args) == 1 and isinstance(args[0], str):
                    return receiver.startswith(args[0])
                if attr == "endswith" and len(args) == 1 and isinstance(args[0], str):
                    return receiver.endswith(args[0])
            raise ValueError("unsupported method")
        raise ValueError("unsupported call")
    raise ValueError("unsupported expression")


def _aug_value(op, left, right):
    if isinstance(op, ast.Add):
        return left + right
    if isinstance(op, ast.Sub):
        return left - right
    if isinstance(op, ast.Mult):
        return left * right
    if isinstance(op, ast.FloorDiv):
        return left // right
    if isinstance(op, ast.Mod):
        return left % right
    if isinstance(op, ast.Div):
        return left / right
    raise ValueError("unsupported augmented operator")


def _execute(func, args):
    env = {}
    for param, arg in zip([a.arg for a in func.args.args], args):
        env[param] = _bounded(arg)
    fuel = [600]
    loop_limit = 64

    def block(stmts):
        for stmt in stmts:
            fuel[0] -= 1
            if fuel[0] < 0:
                raise ValueError("budget")
            if isinstance(stmt, ast.Return):
                raise _ReturnSignal(_eval(stmt.value, env, fuel) if stmt.value is not None else None)
            if isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Expr):
                if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                    continue
                if isinstance(stmt.value, (ast.Yield, ast.YieldFrom)):
                    raise ValueError("generator")
                _eval(stmt.value, env, fuel)
                continue
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                    raise ValueError("unsupported assignment")
                env[stmt.targets[0].id] = _bounded(_eval(stmt.value, env, fuel))
                continue
            if isinstance(stmt, ast.AnnAssign):
                if not isinstance(stmt.target, ast.Name) or stmt.value is None:
                    raise ValueError("unsupported assignment")
                env[stmt.target.id] = _bounded(_eval(stmt.value, env, fuel))
                continue
            if isinstance(stmt, ast.AugAssign):
                if not isinstance(stmt.target, ast.Name) or stmt.target.id not in env:
                    raise ValueError("unsupported augmented assignment")
                left = env[stmt.target.id]
                right = _eval(stmt.value, env, fuel)
                env[stmt.target.id] = _bounded(_aug_value(stmt.op, left, right))
                continue
            if isinstance(stmt, ast.If):
                block(stmt.body if _eval(stmt.test, env, fuel) else stmt.orelse)
                continue
            if isinstance(stmt, ast.For):
                if stmt.orelse:
                    raise ValueError("unsupported for-else")
                iterable = _eval(stmt.iter, env, fuel)
                count = 0
                for item in iterable:
                    count += 1
                    if count > loop_limit:
                        raise ValueError("loop budget")
                    if not isinstance(stmt.target, ast.Name):
                        raise ValueError("unsupported loop target")
                    env[stmt.target.id] = _bounded(item)
                    try:
                        block(stmt.body)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                continue
            if isinstance(stmt, ast.While):
                if stmt.orelse:
                    raise ValueError("unsupported while-else")
                count = 0
                while True:
                    count += 1
                    if count > loop_limit:
                        raise ValueError("loop budget")
                    if not _eval(stmt.test, env, fuel):
                        break
                    try:
                        block(stmt.body)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                continue
            if isinstance(stmt, ast.Break):
                raise _BreakSignal()
            if isinstance(stmt, ast.Continue):
                raise _ContinueSignal()
            raise ValueError("unsupported statement")
        return None

    try:
        return True, block(func.body)
    except _ReturnSignal as signal:
        return True, signal.value
    except (ValueError, TypeError, IndexError, KeyError, AttributeError, ArithmeticError, RecursionError) as exc:
        return False, exc
    except Exception as exc:
        raise CliError(
            "missing-return repair step execute failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def _matches(ok, value, expected):
    if not ok:
        return False
    if type(value) is bool or type(expected) is bool:
        return type(value) is type(expected) and value == expected
    try:
        return value == expected
    except Exception as exc:
        raise CliError(
            "missing-return repair step match-compare failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def _literal_ast(value):
    if value is None or type(value) in (bool, int, float, str):
        return ast.Constant(value=value)
    if type(value) in (list, tuple) and len(value) <= 16:
        items = [_literal_ast(item) for item in value]
        if any(item is None for item in items):
            return None
        if type(value) is list:
            return ast.List(elts=items, ctx=ast.Load())
        return ast.Tuple(elts=items, ctx=ast.Load())
    return None


def _dedupe_exprs(entries, path=None):
    seen = set()
    out = []
    for priority, node in entries:
        try:
            key = ast.dump(node, include_attributes=False)
        except Exception as exc:
            raise CliError(
                "missing-return repair step expression-dedupe failed for "
                f"{path or '<unknown>'}: {type(exc).__name__}: {exc}"
            ) from exc
        if key in seen:
            continue
        seen.add(key)
        out.append((priority, node))
        if len(out) >= _MAX_EXPR:
            break
    return out


def _simple_expression_candidates(params, examples, task, func, other_returns=(), path=None):
    np = _np()
    entries = []
    # Structural expressions beat test literals so a general repair is not
    # replaced by a constant that only happens to match the sampled inputs.
    task_expr, _text, _problem = np._task_return_expression(task, params)
    if task_expr is not None:
        entries.append((0, copy.deepcopy(task_expr)))
    for expr in other_returns:
        entries.append((2, copy.deepcopy(expr)))
    # Final value expression or assignment target in the function body.
    body = func.body
    meaningful = [s for s in body
                  if not (isinstance(s, ast.Expr)
                          and isinstance(s.value, ast.Constant)
                          and isinstance(s.value.value, str))]
    if meaningful:
        last = meaningful[-1]
        if isinstance(last, ast.Expr):
            entries.append((1, copy.deepcopy(last.value)))
        elif isinstance(last, ast.Assign) and len(last.targets) == 1 \
                and isinstance(last.targets[0], ast.Name):
            entries.append((1, ast.Name(id=last.targets[0].id, ctx=ast.Load())))
        elif isinstance(last, ast.AnnAssign) and isinstance(last.target, ast.Name):
            entries.append((1, ast.Name(id=last.target.id, ctx=ast.Load())))
        elif isinstance(last, ast.AugAssign) and isinstance(last.target, ast.Name):
            entries.append((1, ast.Name(id=last.target.id, ctx=ast.Load())))
        elif isinstance(last, (ast.For, ast.While)):
            for node in _body_walk(last):
                if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                    entries.append((1, ast.Name(id=node.target.id, ctx=ast.Load())))
                elif isinstance(node, ast.Assign) and len(node.targets) == 1 \
                        and isinstance(node.targets[0], ast.Name):
                    entries.append((2, ast.Name(id=node.targets[0].id, ctx=ast.Load())))
    # Top-level assignment targets and computed values are fallbacks.
    for stmt in meaningful:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 \
                and isinstance(stmt.targets[0], ast.Name):
            entries.append((5, ast.Name(id=stmt.targets[0].id, ctx=ast.Load())))
            entries.append((6, copy.deepcopy(stmt.value)))
        elif isinstance(stmt, ast.Expr):
            entries.append((6, copy.deepcopy(stmt.value)))
    for param in params:
        entries.append((3, ast.Name(id=param, ctx=ast.Load())))
        entries.append((4, ast.UnaryOp(op=ast.USub(), operand=ast.Name(id=param, ctx=ast.Load()))))
        entries.append((4, ast.Call(
            func=ast.Name(id="abs", ctx=ast.Load()),
            args=[ast.Name(id=param, ctx=ast.Load())], keywords=[],
        )))
    ops = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    for index, left in enumerate(params):
        for other_index, right in enumerate(params):
            if index == other_index:
                continue
            for op_type in ops:
                if op_type in (ast.Add, ast.Mult) and other_index < index:
                    continue
                entries.append((7, ast.BinOp(
                    left=ast.Name(id=left, ctx=ast.Load()), op=op_type(),
                    right=ast.Name(id=right, ctx=ast.Load()),
                )))
    for param in params:
        for constant in (1, 2, -1, -2):
            for op_type in (ast.Add, ast.Sub):
                entries.append((8, ast.BinOp(
                    left=ast.Name(id=param, ctx=ast.Load()), op=op_type(),
                    right=ast.Constant(value=constant),
                )))
        for constant in (2, -1, -2):
            entries.append((9, ast.BinOp(
                left=ast.Name(id=param, ctx=ast.Load()), op=ast.Mult(),
                right=ast.Constant(value=constant),
            )))
    for _args, expected, _source in examples.values():
        literal = _literal_ast(expected)
        if literal is not None:
            entries.append((10, literal))
    for param in params:
        for builtin in ("sum", "sorted", "len", "bool", "abs", "min", "max", "all", "any"):
            entries.append((11, ast.Call(
                func=ast.Name(id=builtin, ctx=ast.Load()),
                args=[ast.Name(id=param, ctx=ast.Load())], keywords=[],
            )))
    return _dedupe_exprs(entries, path=path)


def _replace_child(parent, old, new):
    for field, value in ast.iter_fields(parent):
        if value is old:
            setattr(parent, field, new)
            return True
        if isinstance(value, list):
            for i, item in enumerate(value):
                if item is old:
                    value[i] = new
                    return True
    return False


def _apply_change(func, change):
    cloned = copy.deepcopy(func)
    if change["type"] == "append":
        cloned.body.append(ast.Return(value=copy.deepcopy(change["expr"])))
        return cloned
    returns = _collect_returns(cloned)
    if change["type"] == "replace_return":
        site = change["site"]
        if site < 0 or site >= len(returns):
            raise ValueError("return site changed")
        returns[site].value = copy.deepcopy(change["expr"])
        return cloned
    if change["type"] == "yield_to_return":
        yields = _collect_yields(cloned)
        if len(yields) != 1:
            raise ValueError("yield changed")
        target_yield = yields[0]
        parents = _parent_map(cloned)
        parent = parents.get(target_yield)
        if not isinstance(parent, ast.Expr) or not isinstance(parent.value, (ast.Yield, ast.YieldFrom)):
            raise ValueError("unsupported yield shape")
        expr_node = copy.deepcopy(change["expr"])
        ret = ast.Return(value=expr_node)
        grand = parents.get(parent)
        if grand is None or not _replace_child(grand, parent, ret):
            raise ValueError("yield replacement failed")
        return cloned
    if change["type"] == "move_loop_return":
        site = change["site"]
        if site < 0 or site >= len(returns):
            raise ValueError("return site changed")
        ret_node = returns[site]
        parents = _parent_map(cloned)
        loop = _loop_for_return(ret_node, parents)
        if loop is None or not isinstance(loop, (ast.For, ast.While)):
            raise ValueError("loop return missing")
        # The return must be a direct child of the loop body.
        if ret_node not in loop.body:
            raise ValueError("return is nested inside the loop")
        loop.body.remove(ret_node)
        loop_parent = parents.get(loop)
        if loop_parent is not cloned or loop not in cloned.body:
            raise ValueError("loop is not top level")
        idx = cloned.body.index(loop)
        # Insert directly after the loop.
        cloned.body.insert(idx + 1, ast.Return(value=copy.deepcopy(change["expr"])))
        return cloned
    raise ValueError("unknown change")


def _append_return_source(target, expr_text):
    text = target["data"]["text"]
    func = target["node"]
    old_func = _func_source(target)
    if not old_func or text.count(old_func) != 1:
        return None
    if func.body and func.body[0].lineno == func.lineno:
        new_func = old_func.rstrip() + f"; return {expr_text}"
    else:
        lines = text.splitlines()
        first = func.body[0]
        indent = re.match(r"[ \t]*", lines[first.lineno - 1]).group(0)
        new_func = old_func.rstrip("\n") + f"\n{indent}return {expr_text}"
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return new_func


def _move_loop_return_source(target, ret_node, expr_text):
    func = target["node"]
    old_func = _func_source(target)
    lines = old_func.splitlines()
    ret_line = ret_node.lineno - func.lineno
    loop = None
    for stmt in func.body:
        if isinstance(stmt, (ast.For, ast.While)) and stmt.lineno <= ret_node.lineno <= stmt.end_lineno:
            loop = stmt
            break
    if loop is None:
        return None
    if not isinstance(loop.body, list) or ret_node not in loop.body:
        return None
    # Remove the return lines (single-line return expected; bounded edit).
    if ret_node.end_lineno is None or ret_node.end_lineno != ret_node.lineno:
        return None
    remove_index = ret_line
    if remove_index < 0 or remove_index >= len(lines):
        return None
    return_indent_match = re.match(r"[ \t]*", lines[remove_index])
    return_indent = return_indent_match.group(0) if return_indent_match else ""
    del lines[remove_index]
    # Locate the loop end after the removal.
    loop_end_index = None
    for idx, line in enumerate(lines):
        if idx == 0:
            continue
        # Find the loop header and then its last body line by indentation.
        pass
    # Recompute from original source line numbers; after removing one line,
    # the loop's end line shifts by one when it is after the removed line.
    end_line_abs = loop.end_lineno
    if end_line_abs >= ret_node.lineno:
        end_line_abs -= 1
    insert_index = end_line_abs - func.lineno + 1
    if insert_index < 1 or insert_index > len(lines):
        return None
    loop_indent = re.match(r"[ \t]*", lines[loop.lineno - func.lineno]).group(0)
    lines.insert(insert_index, loop_indent + f"return {expr_text}")
    new_func = "\n".join(lines)
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return new_func


def _replace_return_source(target, ret_node, expr_text):
    func = target["node"]
    old_func = _func_source(target)
    if ret_node.value is None:
        replacement = f"return {expr_text}"
        return _replace_in_node(target, func, ret_node, replacement)
    return _replace_in_node(target, func, ret_node.value, expr_text)


def _yield_to_return_source(target, yield_node, expr_text):
    func = target["node"]
    old_func = _func_source(target)
    if yield_node.value is None:
        return None
    stmt = None
    for stmt_node in ast.walk(func):
        if isinstance(stmt_node, ast.Expr) and stmt_node.value is yield_node:
            stmt = stmt_node
            break
    if stmt is None:
        return None
    stmt_source = _node_source(target, stmt)
    new_stmt = re.sub(r"^([ \t]*)yield\b", r"\1return", stmt_source, count=1)
    if new_stmt == stmt_source:
        new_stmt = re.sub(r"^([ \t]*)yield\b", r"\1return", stmt_source, flags=re.M, count=1)
    if new_stmt == stmt_source:
        return None
    new_func = _replace_in_node(target, func, stmt, new_stmt)
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return new_func


def _replace_func_edit(target, new_func):
    np = _np()
    edit = np._replace_function_edit(target, new_func)
    if edit is None:
        return None
    if _func_source(target) == new_func:
        return None
    return edit


def _target(files, functions, name):
    np = _np()
    entries = functions.get(name) or []
    if len(entries) > 1:
        return None, _refusal(f"function {name} is redefined or defined more than once")
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if isinstance(node, ast.AsyncFunctionDef):
            return None, _refusal("function is a generator or async")
        if not isinstance(node, ast.FunctionDef):
            return None, _refusal("function is async or not a plain function")
        if node.decorator_list:
            return None, _refusal("function is decorated in a way that cannot be checked")
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, _refusal(f"function {name} is nested")
        if np._function_def_count(tree, name) != 1:
            return None, _refusal(f"function {name} is redefined or defined more than once")
        return target, ""
    found_async = False
    found_decorated = False
    found = False
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                found_async = True
            elif isinstance(node, ast.FunctionDef) and node.name == name:
                found = True
                if node.decorator_list:
                    found_decorated = True
    if found_async:
        return None, _refusal("function is a generator or async")
    if found_decorated:
        return None, _refusal("function is decorated in a way that cannot be checked")
    if found:
        return None, _refusal(f"function {name} is nested")
    return None, _refusal(f"could not match missing-return target function {name} in repository")


def _base_shape_check(target) -> str | None:
    node = target["node"]
    np = _np()
    if _nested_definition(node):
        return _refusal("function body contains nested definitions or loops")
    params = np._simple_params(node)
    if params is None:
        return _refusal("function is not a supported simple function")
    return None


def _has_body_value(func) -> bool:
    for node in _body_walk(func):
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            return True
        if isinstance(node, ast.Expr) and not (
                isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
            return True
    return False


def _analyze_mode(func):
    yields = _collect_yields(func)
    if yields:
        if len(yields) == 1 and isinstance(yields[0], ast.Yield) and yields[0].value is not None:
            parents = _parent_map(func)
            parent = parents.get(yields[0])
            if isinstance(parent, ast.Expr):
                return {"mode": "yield_to_return", "yields": yields}
        return {"mode": "refused", "reason": _refusal("function is a generator or async")}
    returns = _collect_returns(func)
    parents = _parent_map(func)
    loop_returns = [r for r in returns if _loop_for_return(r, parents) is not None]
    has_value = _has_body_value(func)
    if not returns:
        if not has_value:
            return {"mode": "delegate"}
        # A function whose body computes a value but has no return at all:
        # simple straight-line functions are handled by the earlier planner.
        if not any(isinstance(stmt, (ast.If, ast.For, ast.While)) for stmt in func.body):
            return {"mode": "delegate", "simple": True}
        return {"mode": "fallthrough", "returns": returns, "loop_returns": []}
    if loop_returns:
        return {"mode": "loop_return", "returns": returns, "loop_returns": loop_returns}
    if len(returns) == 1:
        if _is_all_paths_return(func):
            return {"mode": "delegate", "already_returns": True}
        return {"mode": "fallthrough", "returns": returns, "loop_returns": []}
    return {"mode": "branch_or_fallthrough", "returns": returns, "loop_returns": []}


def _is_all_paths_return(func):
    np = _np()
    return np._returns_on_all_paths(func.body)


def _evaluate_candidates(func, examples, candidates, path=None):
    cases = [(args, expected) for args, expected, _source in examples.values()]
    base_outcomes = []
    for args, expected in cases:
        ok, value = _execute(func, args)
        base_outcomes.append((ok, value, _matches(ok, value, expected)))
    failing = [i for i in range(len(cases)) if not base_outcomes[i][2]]
    results = []
    for cand in candidates:
        try:
            new_func = _apply_change(func, cand["change"])
        except Exception as exc:
            raise CliError(
                "missing-return repair step candidate-apply failed for "
                f"{path or '<unknown>'}: {type(exc).__name__}: {exc} "
                "(missing-return repair step pair-candidate-apply failed)"
            ) from exc
        outcomes = []
        for args, expected in cases:
            ok, value = _execute(new_func, args)
            outcomes.append((ok, value, _matches(ok, value, expected)))
        results.append((cand, outcomes))
    return cases, base_outcomes, failing, results


def _candidate_change_label(target, func, change):
    if change["type"] == "append":
        old = _func_source(target)
        return old, "append", change
    returns = _collect_returns(func)
    if change["type"] == "replace_return":
        ret = returns[change["site"]]
        old = _node_source(target, ret)
        new = f"return {change['expr_text']}" if ret.value is None else _replace_in_node(
            target, ret, ret.value, change["expr_text"])
        return old, new, change
    if change["type"] == "yield_to_return":
        yields = _collect_yields(func)
        y = yields[0]
        old = _node_source(target, y)
        return old, f"return {change['expr_text']}", change
    if change["type"] == "move_loop_return":
        ret = returns[change["site"]]
        old = _node_source(target, ret)
        return old, f"return {change['expr_text']}", change
    return "", "", change


def _plan_target(target, files, task, *, test_command=None, work=None, allow_delegate=True):
    np = _np()
    shape_problem = _base_shape_check(target)
    if shape_problem:
        return {"action": "refused", "reason": shape_problem}
    func = target["node"]
    if _has_raise(func):
        return {"action": "refused",
                "reason": _refusal("the edit would change exception behavior")}
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    if _has_exception_test(files, test_files, test_dirs, target["node"].name):
        return {"action": "refused",
                "reason": _refusal("the edit would change exception behavior")}
    info = _analyze_mode(func)
    if info["mode"] == "refused":
        return {"action": "refused", "reason": info["reason"]}
    if info["mode"] == "delegate":
        if not _caller_ignores(files, test_files, test_dirs, func.name):
            return {"action": "delegate"}
        return {"action": "refused",
                "reason": _refusal(
                    "caller ignores the result so the change cannot be observed; "
                    "tests do not cover literal return assertions")}
    params = np._simple_params(func)
    if params is None:
        return {"action": "refused", "reason": _refusal("function is not a supported simple function")}
    # Collect literal examples.
    issues: list[str] = []
    examples = np._repo_examples(
        files, func.name, params, test_command=test_command, work=work, issues=issues)
    if not examples:
        if _caller_ignores(files, test_files, test_dirs, func.name):
            return {"action": "refused",
                    "reason": _refusal(
                        "caller ignores the result so the change cannot be observed; "
                        "tests do not cover literal return assertions")}
        return {"action": "refused",
                "reason": _refusal(
                    "intent cannot be shown: expected return value is not clear; "
                    "tests do not cover literal return assertions")}
    if issues:
        detail = "; ".join(issues[:3])
        return {"action": "refused",
                "reason": _refusal(
                    "intent cannot be shown: expected return value is not clear; "
                    "ambiguous expected return value: " + detail)}
    if len(examples) < 2:
        return {"action": "refused",
                "reason": _refusal(
                    "only one example exists; intent cannot be shown: "
                    "expected return value is not clear")}
    task_expr, _task_text, _task_problem = np._task_return_expression(task, params)
    if _task_problem:
        # Local variables assigned in the body are valid return expressions even
        # though they are not parameters (for example a loop accumulator).
        local_names = set()
        for node in _body_walk(func):
            if isinstance(node, ast.Assign):
                for assign_target in node.targets:
                    if isinstance(assign_target, ast.Name):
                        local_names.add(assign_target.id)
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)) and isinstance(node.target, ast.Name):
                local_names.add(node.target.id)
        raw_matches = list(np._RETURN_EXPR_RE.finditer(str(task)))
        recovered = None
        if len(raw_matches) == 1:
            raw = raw_matches[0].group("expr").strip()
            raw = re.sub(r"^the\s+(?:value|number|constant|literal)\s+", "", raw, flags=re.I)
            try:
                candidate_node = ast.parse(raw, mode="eval").body
            except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
                candidate_node = None
            if isinstance(candidate_node, ast.Name) and candidate_node.id in local_names:
                recovered = candidate_node
        if recovered is None:
            return {"action": "refused",
                    "reason": _refusal("intent cannot be shown: expected return value is not clear; "
                                       + _task_problem)}
        task_expr, _task_text, _task_problem = recovered, ast.unparse(recovered), ""

    candidates = []
    mode = info["mode"]
    func = target["node"]
    if mode == "yield_to_return":
        yields = _collect_yields(func)
        y = yields[0]
        expr_node = y.value
        expr_text = _node_source(target, expr_node).strip()
        candidates.append({
            "change": {"type": "yield_to_return", "expr": copy.deepcopy(expr_node),
                       "expr_text": expr_text},
            "mode": "yield_to_return", "priority": 0,
        })
    elif mode == "loop_return":
        loop_returns = info["loop_returns"]
        returns = info["returns"]
        if len(loop_returns) != 1:
            return {"action": "refused",
                    "reason": _refusal("intent cannot be shown: expected return value is not clear")}
        ret = loop_returns[0]
        if ret.value is None:
            return {"action": "refused",
                    "reason": _refusal("intent cannot be shown: expected return value is not clear")}
        returns_sorted = returns
        site = returns_sorted.index(ret)
        expr_node = ret.value
        expr_text = _node_source(target, expr_node).strip()
        candidates.append({
            "change": {"type": "move_loop_return", "site": site,
                       "expr": copy.deepcopy(expr_node), "expr_text": expr_text},
            "mode": "loop_return", "priority": 0,
        })
        # Also allow correcting the expression while moving it.
        for priority, alt in _simple_expression_candidates(params, examples, task, func, path=target["path"]):
            text = ast.unparse(alt)
            candidates.append({
                "change": {"type": "move_loop_return", "site": site,
                           "expr": copy.deepcopy(alt), "expr_text": text},
                "mode": "loop_return", "priority": priority + 10,
            })
    else:
        returns = info.get("returns") or []
        # Determine whether a missing return at the end is possible.
        possible_fallthrough = not _is_all_paths_return(func) or not returns
        if possible_fallthrough:
            for priority, expr in _simple_expression_candidates(params, examples, task, func, path=target["path"]):
                text = ast.unparse(expr)
                candidates.append({
                    "change": {"type": "append", "expr": copy.deepcopy(expr),
                               "expr_text": text},
                    "mode": "fallthrough", "priority": priority,
                })
        if returns:
            other_exprs = [r.value for r in returns if r.value is not None]
            expr_entries = _simple_expression_candidates(
                params, examples, task, func, other_returns=other_exprs,
                path=target["path"])
            for site, ret in enumerate(returns):
                if ret.value is None:
                    # Bare return can be replaced by a value return.
                    old_text = "return"
                    for priority, expr in expr_entries:
                        text = ast.unparse(expr)
                        candidates.append({
                            "change": {"type": "replace_return", "site": site,
                                       "expr": copy.deepcopy(expr), "expr_text": text},
                            "mode": "branch_return", "priority": priority,
                        })
                    continue
                for priority, expr in expr_entries:
                    # Skip the unchanged expression as a no-op candidate.
                    if ast.dump(expr, include_attributes=False) == ast.dump(
                            ret.value, include_attributes=False):
                        continue
                    text = ast.unparse(expr)
                    candidates.append({
                        "change": {"type": "replace_return", "site": site,
                                   "expr": copy.deepcopy(expr), "expr_text": text},
                        "mode": "branch_return", "priority": priority,
                    })
    if not candidates:
        return {"action": "refused",
                "reason": _refusal("intent cannot be shown: expected return value is not clear")}

    cases, base_outcomes, failing, results = _evaluate_candidates(
        func, examples, candidates, path=target["path"])
    if not failing:
        return {"action": "refused",
                "reason": _refusal("intent cannot be shown: baseline already matches tests")}
    good = []
    seen_good = set()
    for cand, outcomes in results:
        if all(item[2] for item in outcomes):
            key = (cand["change"].get("type"), cand["change"].get("site"),
                   ast.dump(cand["change"]["expr"], include_attributes=False))
            if key in seen_good:
                continue
            seen_good.add(key)
            good.append((cand, outcomes))
    if len(good) == 1:
        cand = good[0][0]
        return _accept_candidate(target, func, cand, examples, params)
    if len(good) > 1:
        # Prefer the explicit task expression when it is unique at top priority.
        top = min(cand["priority"] for cand, _outcomes in good)
        top_good = [cand for cand, _outcomes in good if cand["priority"] == top]
        if len(top_good) == 1:
            return _accept_candidate(target, func, top_good[0], examples, params)
        return {"action": "refused",
                "reason": _refusal(
                    "intent cannot be shown: expected return value is not clear; "
                    "ambiguous expected return value")}

    # Detect two or more wrong returns.  Try pairs of return-expression changes.
    returns = info.get("returns") or []
    if len(returns) >= 2:
        by_site = {}
        for cand in candidates:
            if cand["change"]["type"] == "replace_return":
                by_site.setdefault(cand["change"]["site"], []).append(cand)
        sites = sorted(by_site)
        for left_site, right_site in itertools.combinations(sites, 2):
            for left_cand in by_site[left_site]:
                for right_cand in by_site[right_site]:
                    try:
                        changed = _apply_change(func, left_cand["change"])
                        changed = _apply_change(changed, right_cand["change"])
                    except Exception as exc:
                        raise CliError(
                            "missing-return repair step pair-candidate-apply failed: "
                            f"{type(exc).__name__}: {exc}"
                        ) from exc
                    ok_all = True
                    for args, expected in cases:
                        ok, value = _execute(changed, args)
                        if not _matches(ok, value, expected):
                            ok_all = False
                            break
                    if ok_all:
                        return {"action": "refused",
                                "reason": _refusal("two or more returns are wrong")}
    return {"action": "refused",
            "reason": _refusal("intent cannot be shown: expected return value is not clear")}


def _accept_candidate(target, func, cand, examples, params):
    change = cand["change"]
    mode = cand["mode"]
    expr_text = change["expr_text"]
    if change["type"] == "append":
        new_func = _append_return_source(target, expr_text)
        old_desc, new_desc, _ = _candidate_change_label(target, func, change)
        new_desc = new_func
    elif change["type"] == "replace_return":
        returns = _collect_returns(func)
        ret = returns[change["site"]]
        new_func = _replace_return_source(target, ret, expr_text)
        old_desc, new_desc, _ = _candidate_change_label(target, func, change)
    elif change["type"] == "yield_to_return":
        y = _collect_yields(func)[0]
        new_func = _yield_to_return_source(target, y, expr_text)
        old_desc, new_desc, _ = _candidate_change_label(target, func, change)
    elif change["type"] == "move_loop_return":
        returns = _collect_returns(func)
        ret = returns[change["site"]]
        new_func = _move_loop_return_source(target, ret, expr_text)
        old_desc, new_desc, _ = _candidate_change_label(target, func, change)
    else:
        return {"action": "refused", "reason": _refusal("could not build a one-step return edit")}
    if new_func is None:
        return {"action": "refused",
                "reason": _refusal("could not build a one-step return edit")}
    edit = _replace_func_edit(target, new_func)
    if edit is None:
        return {"action": "refused",
                "reason": _refusal("could not build a one-step return edit")}
    evidence = {
        "mode": mode,
        "kind": mode,
        "from": old_desc,
        "to": new_desc,
        "expression": expr_text,
        "examples": len(examples),
        "path": target["path"],
        "verified": True,
    }
    example_rows = [
        {"args": list(args), "expected": expected, "source": source}
        for args, expected, source in list(examples.values())[:20]
    ]
    return {"action": "planned", "edit": edit, "evidence": evidence,
            "mode": mode, "expression": expr_text, "example_rows": example_rows}


def _summary_base(step_budget=8, retry_budget=1):
    np = _np()
    step_budget = step_budget if type(step_budget) is int and step_budget > 0 else 1
    retry_budget = retry_budget if type(retry_budget) is int and retry_budget > 0 else 0
    return {
        "status": "unsupported",
        "summary": np._SUMMARY_UNSUPPORTED,
        "plan": None,
        "strategy": None,
        "steps": 0,
        "step_budget": step_budget,
        "attempts": 0,
        "retry_budget": retry_budget,
        "evidence": {},
        "modules": list(np.MODULES),
        "note": np.NATIVE_NOTE,
    }


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None):
    np = _np()
    files, functions, scan = np._scan(work)
    explicit_names = np._task_function_names(task, files)

    def refuse(detail, path=None):
        result = _summary_base(step_budget, retry_budget)
        result["evidence"] = {"steps_scanned": len(files), "scan": scan,
                              "refusal_kind": _REFUSAL_KIND}
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail
            + ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": path,
                  "status": "unsupported", "reason": detail[:300]})
        return result

    if np._task_negates_repair(task):
        return refuse(_refusal("task wording negates the requested repair"))
    if len(explicit_names) > 1:
        return refuse(
            "several functions could match missing-return repair: " + ", ".join(explicit_names)
        )
    if not explicit_names:
        return None
    target, reason = _target(files, functions, explicit_names[0])
    if target is None:
        return refuse(reason, path=explicit_names[0])
    evaluated = _plan_target(
        target, files, task, test_command=test_command, work=work,
    )
    if evaluated["action"] == "delegate":
        return None
    if evaluated["action"] == "refused":
        return refuse(evaluated["reason"], path=target["path"])
    result = _summary_base(step_budget, retry_budget)
    result["evidence"] = {"steps_scanned": len(files), "scan": scan}
    evidence = evaluated["evidence"]
    result["target"] = {"function": target["node"].name, "path": target["path"],
                        "line": target["node"].lineno}
    result["attempts"] = 1
    result["steps"] = 1
    result["evidence"]["expression"] = evidence["expression"]
    result["evidence"]["missing_return"] = evidence
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target['node'].name} in {target['path']} "
            "with missing-return."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "missing-return",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "missing-return"})
    return result


def _request_defect(task, files, functions, *, norm, line_number, requested, named_files,
                    test_command, work):
    np = _np()
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:missing-return-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "missing-return",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({"refusal_kind": _REFUSAL_KIND,
                     "observed": _refusal("missing-return request must name exactly one function")})
        return base
    target, reason = _target(files, functions, requested[0])
    if target is None:
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": reason})
        return base
    inventory = target["data"].get("inventory") or {}
    base.update({
        "function": requested[0],
        "path": target["path"],
        "params": list(np._simple_params(target["node"]) or []),
        "selected_tests": np._related_tests(files, requested[0], target["path"], test_files, test_dirs),
        "source_sha256": inventory.get("sha256"),
    })
    evaluated = _plan_target(target, files, task, test_command=test_command, work=work)
    if evaluated["action"] == "delegate":
        # Let the older missing-return request logic handle its legacy shapes.
        legacy = np._missing_return_target(files, functions, requested[0])
        if legacy[0] is None:
            base.update({"refusal_kind": _REFUSAL_KIND, "observed": legacy[1]})
            return base
        return base
    if evaluated["action"] == "refused":
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": evaluated["reason"]})
        return base
    evidence = evaluated["evidence"]
    base.update({
        "current_expression": evidence.get("from", ""),
        "example_count": evidence.get("examples", 0),
        "examples": list(evaluated.get("example_rows") or []),
        "observed": (
            f"single {evidence.get('mode')} change {evidence.get('from')} -> "
            f"{evidence.get('to')} passes literal missing-return evidence"
        ),
        "missing_return": evidence,
    })
    return base


def _discover_request_defects(work, files, functions, *, test_command=None):
    np = _np()
    try:
        raw = repo.git(work, "ls-files", "-z", "--", *_TASK_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "missing-return repair step request-list failed for "
            f"{work}: {type(exc).__name__}: {exc}"
        ) from exc
    names = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    defects = []
    for name in names:
        norm = None
        try:
            norm = repo.relpath(name).as_posix()
            if norm not in _TASK_FILES:
                continue
            path = repo.safe_path(work, norm)
            if path.is_symlink() or not path.is_file():
                continue
            raw_bytes, text = repo.read_text(path)
        except (OSError, ValueError, UnicodeError) as exc:
            raise CliError(
                "missing-return repair step request-read failed for "
                f"{norm or name}: {type(exc).__name__}: {exc}"
            ) from exc
        if len(raw_bytes) > 16384:
            continue
        task_lines = []
        line_number = 1
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if not task_lines:
                line_number = number
            task_lines.append(stripped)
        task = " ".join(task_lines).strip()
        if not task or len(task) > 4000 or not request(task):
            continue
        requested = np._requested_functions(task, functions)
        if not requested:
            requested = np._task_function_names(task, files)
        named_files = np._named_python_files(task, files)
        defect = _request_defect(
            task, files, functions, norm=norm, line_number=line_number,
            requested=requested, named_files=named_files,
            test_command=test_command, work=work,
        )
        if defect is not None:
            defects.append(defect)
    return defects


def discover(work, *, test_command=None, result=None):
    np = _np()
    if result is None:
        result = np._original_discover(work, test_command=test_command)
    files, functions, _scan = np._scan(work)
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    defects = []
    for defect in result.get("defects") or []:
        task = defect.get("task") or ""
        if defect.get("request_path") and request(task):
            continue
        defects.append(defect)
    request_defects = _discover_request_defects(work, files, functions, test_command=test_command)
    request_keys = {
        (d.get("path"), d.get("function")) for d in request_defects
        if d.get("request_path") and d.get("function")
    }
    if request_keys:
        defects = [
            d for d in defects
            if (d.get("path"), d.get("function")) not in request_keys
        ]
    defects.extend(request_defects)
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if np._is_test_file(target["path"], test_files, test_dirs):
            continue
        if (target["path"], name) in request_keys:
            continue
        problem = _base_shape_check(target)
        if problem:
            continue
        try:
            boolean_structure = np._boolean_operator_structure(target)
        except Exception as exc:
            raise CliError(
                f"missing-return repair step boolean-structure failed for function {name}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        if boolean_structure.get("status") != "not-boolean":
            # Preserve the existing boolean-operator discovery and refusal surface.
            continue
        info = _analyze_mode(target["node"])
        if info["mode"] in ("delegate", "refused"):
            continue
        evaluated = _plan_target(target, files, "", test_command=test_command, work=work)
        if evaluated["action"] != "planned":
            continue
        evidence = evaluated["evidence"]
        inventory = target["data"].get("inventory") or {}
        defects = [
            d for d in defects
            if not (d.get("path") == target["path"] and d.get("function") == name
                    and d.get("evidence_kind") != "missing-return")
        ]
        if any(d.get("path") == target["path"] and d.get("function") == name
               and d.get("evidence_kind") == "missing-return" for d in defects):
            continue
        defects.append({
            "id": f"{target['path']}:{target['node'].lineno}:{name}",
            "function": name,
            "path": target["path"],
            "line": target["node"].lineno,
            "params": list(np._simple_params(target["node"]) or []),
            "current_expression": evidence.get("from", ""),
            "selected_tests": np._related_tests(files, name, target["path"], test_files, test_dirs),
            "source_sha256": inventory.get("sha256"),
            "example_count": evidence.get("examples", 0),
            "examples": list(evaluated.get("example_rows") or []),
            "evidence_kind": "missing-return",
            "task": (
                f"Fix the missing return in {name}() so it returns {evidence['expression']}."
            ),
            "observed": (
                f"single {evidence.get('mode')} change {evidence.get('from')} -> "
                f"{evidence.get('to')} passes literal missing-return evidence"
            ),
            "missing_return": evidence,
        })
    result["defects"] = defects
    return result
