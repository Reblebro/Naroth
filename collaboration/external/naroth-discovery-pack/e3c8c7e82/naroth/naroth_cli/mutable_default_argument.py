"""Bounded mutable-default-argument repair planner.

Repairs mutable defaults in plain functions and methods: list/dict/set
literals and constructor calls, mutable defaults passed to a mutating helper,
and a class-level mutable attribute reached through ``self``.  Refusals use
``mutable-default-refused`` and carry a distinct reason string for each guard.
Repository code is never executed; plain functions are checked with a bounded
AST interpreter.
"""
from __future__ import annotations

import ast
import copy
import re
import textwrap
from pathlib import Path

from . import missing_return_repair as _mr
from . import probe_skips
from .config import CliError

_TASK_RE = re.compile(
    r"\bmutable\s+default(?:\s+(?:argument|parameter|value))?\b"
    r"|\bdefault\s+(?:argument|parameter)\b"
    r"|\bdefault\s+(?:list|dict|set)\b"
    r"|\b(?:mutable|shared)\s+(?:list|dict|set)\s+(?:default|argument|parameter)\b",
    re.I,
)
_TASK_EXCLUDE_RE = re.compile(
    r"\bdefault\s+value\b|\bargument[- ]default\b|\bdefault[- ]value\b"
    r"|\boff[- ]by[- ]one\b|\boff[- ]one\b|\bfencepost\b|\bone[- ]off\b"
    r"|\bcomparison[- ]boundary\b|\brange[- ]boundary\b|\bslice[- ]boundary\b"
    r"|\brange\s+endpoint\b|\bnegative[- ](?:index|slice)\b"
    r"|\bdict[- ]key[- ]missing\b|\bdict[- ]get[- ]default\b"
    r"|\bmissing[- ]return\b|\bstring[- ]prefix[- ]suffix\b"
    r"|\bboolean[- ]operator\b|\bcomparison[- ]swap\b"
    r"|\bmembership[- ]negation\b|\bsort[- ]reverse\b|\bstring[- ]method\b",
    re.I,
)
_REFUSAL_KIND = "mutable-default-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")
_UNSET = object()
_MUTABLE_CONSTRUCTORS = {"list", "dict", "set", "bytearray"}
_IMMUTABLE_CONSTRUCTORS = {"tuple": "tuple", "frozenset": "frozenset"}
_LIST_MUTATORS = {"append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse"}
_DICT_MUTATORS = {"update", "pop", "popitem", "clear", "setdefault"}
_SET_MUTATORS = {"add", "remove", "discard", "update", "clear", "pop"}
_MUTATE_METHODS = _LIST_MUTATORS | _DICT_MUTATORS | _SET_MUTATORS


def request(task: str) -> bool:
    text = str(task or "")
    if not text or _TASK_EXCLUDE_RE.search(text):
        return False
    return bool(_TASK_RE.search(text))


def _np():
    from . import native_planner
    return native_planner


def _refusal(reason: str) -> str:
    return reason + "; refusing mutable-default repair"


def _source(target: dict, node) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = np._byte_offsets(text, node)
    return raw[start:end].decode("utf-8")


def _func_source(target: dict) -> str:
    return _source(target, target["node"])


def _parse_func(target: dict, new_func: str):
    try:
        tree = ast.parse(textwrap.dedent(new_func), filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None
    return tree.body[0]


def _replace_func_region(target: dict, first, last, replacement: str):
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    func = target["node"]
    fs, fe = np._byte_offsets(text, func)
    a, _ = np._byte_offsets(text, first)
    _, b = np._byte_offsets(text, last)
    old = raw[fs:fe]
    rel_a, rel_b = a - fs, b - fs
    if rel_a < 0 or rel_b > len(old) or rel_a > rel_b:
        return None
    new_bytes = old[:rel_a] + replacement.encode("utf-8") + old[rel_b:]
    try:
        new_func = new_bytes.decode("utf-8")
    except UnicodeError:
        return None
    if _parse_func(target, new_func) is None:
        return None
    return new_func


def _edit_from_func(target: dict, new_func: str):
    np = _np()
    if new_func is None or _func_source(target) == new_func:
        return None
    if _parse_func(target, new_func) is None:
        return None
    return np._replace_function_edit(target, new_func)


# ---------------------------------------------------------------------------
# Targets and examples


def _class_attr_map(class_node) -> dict:
    attrs = {}
    if not isinstance(class_node, ast.ClassDef):
        return attrs
    for stmt in class_node.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 \
                and isinstance(stmt.targets[0], ast.Name):
            attrs[stmt.targets[0].id] = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) \
                and stmt.value is not None:
            attrs[stmt.target.id] = stmt.value
    return attrs


def _all_targets(files):
    targets = []
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                targets.append({
                    "path": path, "node": stmt, "data": data,
                    "name": stmt.name, "qualname": stmt.name,
                    "is_method": False, "is_async": isinstance(stmt, ast.AsyncFunctionDef),
                    "class_node": None, "class_attrs": {},
                })
            elif isinstance(stmt, ast.ClassDef):
                attrs = _class_attr_map(stmt)
                for child in stmt.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        targets.append({
                            "path": path, "node": child, "data": data,
                            "name": child.name,
                            "qualname": f"{stmt.name}.{child.name}",
                            "is_method": True,
                            "is_async": isinstance(child, ast.AsyncFunctionDef),
                            "class_node": stmt, "class_attrs": attrs,
                        })
    return targets


def _extract_targets(task: str, targets) -> list[dict]:
    matched = []
    qualnames = [t["qualname"] for t in targets if "." in t["qualname"]]
    for target in targets:
        q = target["qualname"]
        name = target["name"]
        hit = False
        if "." in q:
            if re.search(rf"(?<![A-Za-z0-9_.]){re.escape(q)}(?![A-Za-z0-9_])", task):
                hit = True
            elif re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(", task):
                same = [t for t in targets if t["name"] == name]
                if len(same) == 1 and not any(
                        re.search(rf"(?<![A-Za-z0-9_.]){re.escape(qual)}(?![A-Za-z0-9_])", task)
                        for qual in qualnames if qual != q):
                    hit = True
        else:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(", task):
                hit = True
            elif re.search(rf"\b(?:def|function|func|method)\s+{re.escape(name)}\b", task, re.I):
                hit = True
            elif re.search(
                    rf"\b(?:fix|repair|correct|update|change|edit|make)\s+(?:the\s+)?{re.escape(name)}\b",
                    task, re.I):
                hit = True
        if hit:
            matched.append(target)
    seen = set()
    unique = []
    for item in matched:
        if item["qualname"] in seen:
            continue
        seen.add(item["qualname"])
        unique.append(item)
    return unique


def _simple_params(node):
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return None, None
    names = [arg.arg for arg in args.args]
    defaults = [None] * (len(names) - len(args.defaults)) + list(args.defaults)
    if not names:
        return None, None
    return names, defaults


def _test_files(files, test_command, work):
    np = _np()
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    selected = []
    for path, data in files.items():
        if not np._is_test_file(path, test_files, test_dirs):
            continue
        if data.get("tree") is not None:
            selected.append((path, data))
    return selected, test_files, test_dirs


def _literal(node, source="<unknown>"):
    try:
        value = ast.literal_eval(node)
        _mr._bounded(value)
        return value
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError) as exc:
        probe_skips.record("mutable-default literal", source, node, exc)
        return _UNSET


def _call_args(node, target):
    if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
        return None
    if target["is_method"]:
        if not (isinstance(node.func, ast.Attribute) and node.func.attr == target["name"]):
            return None
    else:
        if not (isinstance(node.func, ast.Name) and node.func.id == target["name"]):
            return None
    values = []
    for arg in node.args:
        value = _literal(arg, target["path"])
        if value is _UNSET:
            return None
        values.append(copy.deepcopy(value))
    return tuple(values)


def _examples_for(target, files, test_command, work):
    test_entries, _tf, _td = _test_files(files, test_command, work)
    events = []
    for path, data in test_entries:
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                    and isinstance(node.targets[0], ast.Name) \
                    and isinstance(node.value, ast.Call):
                if _call_args(node.value, target) is not None:
                    events.append((node.lineno, node.col_offset, "alias",
                                   node.targets[0].id, node.value))
            elif isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 \
                        and isinstance(node.test.ops[0], ast.Eq) \
                        and len(node.test.comparators) == 1:
                    events.append((node.lineno, node.col_offset, "eq",
                                   node.test.left, node.test.comparators[0]))
                    events.append((node.lineno, node.col_offset + 1, "eq",
                                   node.test.comparators[0], node.test.left))
                elif isinstance(node.test, ast.Call):
                    events.append((node.lineno, node.col_offset, "true",
                                   node.test, None))
            elif isinstance(node, ast.Call):
                callee = _np()._call_name(node.func)
                if callee in ("assertEqual", "assertListEqual", "assertSequenceEqual",
                              "assertTupleEqual", "assertDictEqual", "assertSetEqual",
                              "assertCountEqual") and len(node.args) == 2:
                    events.append((node.lineno, node.col_offset, "eq",
                                   node.args[0], node.args[1]))
                    events.append((node.lineno, node.col_offset + 1, "eq",
                                   node.args[1], node.args[0]))
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    events.append((node.lineno, node.col_offset, "bool",
                                   node.args[0], callee == "assertTrue"))
                elif callee in ("assertIsNone", "assertIs") and len(node.args) == 2:
                    events.append((node.lineno, node.col_offset, "eq",
                                   node.args[0], node.args[1]))
                    events.append((node.lineno, node.col_offset + 1, "eq",
                                   node.args[1], node.args[0]))
    events.sort(key=lambda item: (item[0], item[1]))
    aliases = {}
    examples = []
    seen = set()
    for lineno, col, kind, left, right in events:
        if kind == "alias":
            aliases[left] = right
            continue
        call = left if isinstance(left, ast.Call) else None
        if call is None and isinstance(left, ast.Name) and left.id in aliases:
            call = aliases[left.id]
        if call is None:
            continue
        args = _call_args(call, target)
        if args is None:
            continue
        if kind == "bool":
            expected = bool(right)
        elif kind == "true":
            expected = True
        else:
            expected = _literal(right, target["path"])
            if expected is _UNSET:
                continue
        key = (lineno, col, len(examples), repr(args), repr(expected))
        if key in seen:
            continue
        seen.add(key)
        examples.append({"args": args, "expected": expected,
                         "source": f"repository:{path}", "line": lineno})
        if len(examples) >= 64:
            break
    return examples, test_entries


# ---------------------------------------------------------------------------
# Mutable defaults, mutation, and refusal checks


def _mutable_expr_kind(expr, target):
    if isinstance(expr, ast.List):
        return "list"
    if isinstance(expr, ast.Dict):
        return "dict"
    if isinstance(expr, ast.Set):
        return "set"
    if isinstance(expr, ast.Call):
        func = expr.func
        if isinstance(func, ast.Name) and func.id in _MUTABLE_CONSTRUCTORS:
            return func.id
        if isinstance(func, ast.Attribute) and func.attr in ("deque", "OrderedDict", "defaultdict"):
            return func.attr
    if isinstance(expr, ast.Name) and target.get("is_method"):
        attr_node = target.get("class_attrs", {}).get(expr.id)
        if attr_node is not None:
            return _mutable_expr_kind(attr_node, {})
    return None


def _immutable_expr_kind(expr):
    if isinstance(expr, ast.Constant):
        if expr.value is None:
            return "none"
        if type(expr.value) in (int, float, str, bool):
            return type(expr.value).__name__
    if isinstance(expr, ast.Tuple):
        return "tuple"
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.operand, ast.Constant):
        if type(expr.operand.value) in (int, float):
            return type(expr.operand.value).__name__
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) \
            and expr.func.id in _IMMUTABLE_CONSTRUCTORS:
        return expr.func.id
    return None


def _walk_body(node):
    stack = list(node.body)
    while stack:
        current = stack.pop()
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield current
        children = list(ast.iter_child_nodes(current))
        for child in reversed(children):
            stack.append(child)


def _name_in_target(node, name: str) -> bool:
    if isinstance(node, ast.Name) and node.id == name:
        return True
    if isinstance(node, ast.Subscript):
        return _name_in_target(node.value, name)
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(_name_in_target(item, name) for item in node.elts)
    return False


def _uses_param(func, param: str) -> bool:
    for stmt in _walk_body(func):
        if isinstance(stmt, ast.Name) and stmt.id == param and isinstance(stmt.ctx, ast.Load):
            return True
        if isinstance(stmt, ast.Subscript) and _name_in_target(stmt.value, param) \
                and isinstance(stmt.ctx, ast.Load):
            return True
    return False


def _direct_mutation(func, param: str) -> bool:
    for stmt in _walk_body(func):
        if isinstance(stmt, ast.Call) and isinstance(stmt.func, ast.Attribute):
            receiver = stmt.func.value
            if isinstance(receiver, ast.Name) and receiver.id == param \
                    and stmt.func.attr in _MUTATE_METHODS:
                return True
            if isinstance(receiver, ast.Subscript) \
                    and _name_in_target(receiver.value, param) \
                    and stmt.func.attr in _MUTATE_METHODS:
                return True
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Subscript) and _name_in_target(tgt.value, param):
                    return True
        if isinstance(stmt, ast.AugAssign) and _name_in_target(stmt.target, param):
            if isinstance(stmt.target, ast.Name) or isinstance(stmt.target, ast.Subscript):
                if isinstance(stmt.op, (ast.Add, ast.BitOr, ast.Sub)):
                    return True
        if isinstance(stmt, ast.Delete):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Subscript) and _name_in_target(tgt.value, param):
                    return True
    return False


def _helper_functions(files, exclude_target=None):
    helpers = {}
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for stmt in tree.body:
            if isinstance(stmt, ast.FunctionDef):
                helpers.setdefault(stmt.name, (stmt, path, data))
    return helpers


def _helper_mutates_param(func, index: int) -> bool:
    args = func.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return False
    names = [a.arg for a in args.args]
    if index >= len(names):
        return False
    return _direct_mutation(func, names[index])


def _mutation_mode(func, param: str, helpers, files) -> str | None:
    if _direct_mutation(func, param):
        return "direct"
    for stmt in _walk_body(func):
        if not isinstance(stmt, ast.Call):
            continue
        if isinstance(stmt.func, ast.Name):
            helper = helpers.get(stmt.func.id)
            if helper is None:
                continue
            hfunc, _path, _data = helper
            for index, arg in enumerate(stmt.args):
                if isinstance(arg, ast.Name) and arg.id == param:
                    if _helper_mutates_param(hfunc, index):
                        return "helper"
    return None


def _find_self_alias(func, param: str):
    for stmt in func.body:
        if not isinstance(stmt, ast.If):
            continue
        test = stmt.test
        if not (isinstance(test, ast.Compare) and len(test.ops) == 1
                and isinstance(test.ops[0], ast.Is)
                and isinstance(test.left, ast.Name) and test.left.id == param
                and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value is None):
            continue
        if not test or len(stmt.body) != 1 or not isinstance(stmt.body[0], ast.Assign):
            continue
        assign = stmt.body[0]
        if len(assign.targets) != 1 or not isinstance(assign.targets[0], ast.Name) \
                or assign.targets[0].id != param:
            continue
        value = assign.value
        if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) \
                and value.value.id == "self":
            return value
    return None


def _shared_intent(target, test_entries) -> bool:
    func_text = _func_source(target)
    positive = re.compile(
        r"\b(?:shared|share[ds]?|intended|on\s+purpose|by\s+design|persist(?:ent|s)?)\b",
        re.I,
    )
    negative = re.compile(
        r"\b(?:not|never|no|must\s+not|should\s+not|isn't|is\s+not)\s+(?:be\s+)?shared\b",
        re.I,
    )
    for line in func_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or '"""' in line or "'''" in line:
            if positive.search(line) and not negative.search(line):
                return True
    doc = ast.get_docstring(target["node"]) or ""
    if positive.search(doc) and not negative.search(doc):
        return True
    name = target["name"]
    for path, data in test_entries:
        text = data.get("text") or ""
        if name not in text:
            continue
        for line in text.splitlines():
            if name not in line and not positive.search(line):
                continue
            if positive.search(line) and not negative.search(line):
                return True
    return False


# ---------------------------------------------------------------------------
# Bounded evaluator


class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


class _Instance:
    def __init__(self, attrs: dict):
        self.attrs = attrs


def _bounded(value):
    return _mr._bounded(value)


def _bin_value(op, left, right):
    if isinstance(op, ast.Add):
        return _bounded(left + right)
    if isinstance(op, ast.Sub):
        return _bounded(left - right)
    if isinstance(op, ast.Mult):
        return _bounded(left * right)
    if isinstance(op, ast.Div):
        return _bounded(left / right)
    if isinstance(op, ast.FloorDiv):
        return _bounded(left // right)
    if isinstance(op, ast.Mod):
        return _bounded(left % right)
    if isinstance(op, ast.Pow):
        if isinstance(right, int) and abs(right) > 20:
            raise ValueError("budget")
        return _bounded(left ** right)
    if isinstance(op, ast.BitOr):
        return _bounded(left | right)
    raise ValueError("unsupported binary")


def _eval(node, env, fuel, helpers, class_env):
    fuel[0] -= 1
    if fuel[0] < 0:
        raise ValueError("budget")
    if isinstance(node, ast.Constant):
        return _bounded(node.value)
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in class_env:
            return class_env[node.id]
        if node.id in ("True", "False", "None"):
            return {"True": True, "False": False, "None": None}[node.id]
        raise ValueError("unknown name")
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, env, fuel, helpers, class_env)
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
        left = _eval(node.left, env, fuel, helpers, class_env)
        right = _eval(node.right, env, fuel, helpers, class_env)
        return _bin_value(node.op, left, right)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            value = True
            for item in node.values:
                value = _eval(item, env, fuel, helpers, class_env)
                if not value:
                    return value
            return value
        if isinstance(node.op, ast.Or):
            value = False
            for item in node.values:
                value = _eval(item, env, fuel, helpers, class_env)
                if value:
                    return value
            return value
        raise ValueError("unsupported boolop")
    if isinstance(node, ast.Compare):
        left = _eval(node.left, env, fuel, helpers, class_env)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, env, fuel, helpers, class_env)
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
        if _eval(node.test, env, fuel, helpers, class_env):
            return _eval(node.body, env, fuel, helpers, class_env)
        return _eval(node.orelse, env, fuel, helpers, class_env)
    if isinstance(node, ast.Tuple):
        return tuple(_eval(item, env, fuel, helpers, class_env) for item in node.elts)
    if isinstance(node, ast.List):
        return [_eval(item, env, fuel, helpers, class_env) for item in node.elts]
    if isinstance(node, ast.Set):
        return {_eval(item, env, fuel, helpers, class_env) for item in node.elts}
    if isinstance(node, ast.Dict):
        return {_eval(k, env, fuel, helpers, class_env):
                _eval(v, env, fuel, helpers, class_env)
                for k, v in zip(node.keys, node.values) if k is not None}
    if isinstance(node, ast.Subscript):
        value = _eval(node.value, env, fuel, helpers, class_env)
        if isinstance(node.slice, ast.Slice):
            lower = _eval(node.slice.lower, env, fuel, helpers, class_env) if node.slice.lower is not None else None
            upper = _eval(node.slice.upper, env, fuel, helpers, class_env) if node.slice.upper is not None else None
            step = _eval(node.slice.step, env, fuel, helpers, class_env) if node.slice.step is not None else None
            return _bounded(value[slice(lower, upper, step)])
        return _bounded(value[_eval(node.slice, env, fuel, helpers, class_env)])
    if isinstance(node, ast.Attribute):
        receiver = _eval(node.value, env, fuel, helpers, class_env)
        if isinstance(receiver, _Instance):
            if node.attr in receiver.attrs:
                return receiver.attrs[node.attr]
            raise ValueError("unknown attribute")
        raise ValueError("unsupported attribute")
    if isinstance(node, ast.Call):
        func = node.func
        if node.keywords:
            return _eval_call_keywords(node, env, fuel, helpers, class_env)
        if isinstance(func, ast.Name):
            args = [_eval(arg, env, fuel, helpers, class_env) for arg in node.args]
            name = func.id
            if name in helpers and name not in env:
                hfunc, _path, _data = helpers[name]
                return _execute_function(
                    hfunc, args, helpers=helpers, class_env={},
                    persistent_defaults=None, is_method=False, self_obj=None)
            if name == "len" and len(args) == 1:
                return _bounded(len(args[0]))
            if name == "sum" and len(args) == 1:
                return _bounded(sum(args[0]))
            if name == "sorted" and len(args) == 1:
                return _bounded(sorted(args[0]))
            if name in ("min", "max") and args:
                return _bounded((min if name == "min" else max)(*args))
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
            if name == "list":
                return _bounded(list(args[0]) if args else [])
            if name == "dict":
                if not args:
                    return {}
                if len(args) == 1 and isinstance(args[0], dict):
                    return dict(args[0])
                if not args:
                    return {}
                raise ValueError("unsupported dict call")
            if name == "set":
                return _bounded(set(args[0]) if args else set())
            if name == "tuple":
                return _bounded(tuple(args[0]) if args else ())
            if name == "frozenset":
                return _bounded(frozenset(args[0]) if args else frozenset())
            if name == "range":
                return _bounded(list(range(*[int(arg) for arg in args])))
            raise ValueError("unsupported call")
        if isinstance(func, ast.Attribute):
            receiver = _eval(func.value, env, fuel, helpers, class_env)
            args = [_eval(arg, env, fuel, helpers, class_env) for arg in node.args]
            attr = func.attr
            if isinstance(receiver, list) and attr in _LIST_MUTATORS:
                getattr(receiver, attr)(*args)
                return None
            if isinstance(receiver, list) and attr == "copy":
                return list(receiver)
            if isinstance(receiver, dict) and attr in _DICT_MUTATORS:
                return _bounded(getattr(receiver, attr)(*args))
            if isinstance(receiver, dict) and attr in ("copy", "keys", "values", "items"):
                return _bounded(getattr(receiver, attr)())
            if isinstance(receiver, set) and attr in _SET_MUTATORS:
                return _bounded(getattr(receiver, attr)(*args))
            if isinstance(receiver, set) and attr == "copy":
                return set(receiver)
            if isinstance(receiver, str):
                if attr in ("lower", "upper", "strip", "lstrip", "rstrip",
                            "title", "capitalize") and not args:
                    return _bounded(getattr(receiver, attr)())
                if attr == "startswith" and len(args) == 1 and isinstance(args[0], str):
                    return receiver.startswith(args[0])
                if attr == "endswith" and len(args) == 1 and isinstance(args[0], str):
                    return receiver.endswith(args[0])
                if attr == "split" and len(args) == 1 and isinstance(args[0], str):
                    return _bounded(receiver.split(args[0]))
            if isinstance(receiver, _Instance) and attr == "copy":
                return _Instance(dict(receiver.attrs))
            raise ValueError("unsupported method")
        if isinstance(func, ast.Attribute):
            raise ValueError("unsupported call")
        raise ValueError("unsupported call")
    raise ValueError("unsupported expression")


def _eval_call_keywords(node, env, fuel, helpers, class_env):
    func = node.func
    if isinstance(func, ast.Name) and func.id in ("dict", "list", "set"):
        return _eval(func, env, fuel, helpers, class_env)
    raise ValueError("unsupported keyword call")


def _assign_target(tgt, value, env, fuel, helpers, class_env):
    if isinstance(tgt, ast.Name):
        env[tgt.id] = _bounded(value) if not isinstance(value, (_Instance, list, dict, set)) else value
        return
    if isinstance(tgt, ast.Subscript):
        container = _eval(tgt.value, env, fuel, helpers, class_env)
        if isinstance(tgt.slice, ast.Slice):
            raise ValueError("unsupported slice store")
        key = _eval(tgt.slice, env, fuel, helpers, class_env)
        container[key] = value
        return
    if isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name) \
            and tgt.value.id == "self" and isinstance(env.get("self"), _Instance):
        env["self"].attrs[tgt.attr] = value
        return
    raise ValueError("unsupported assignment")


def _execute_function(func, args, *, helpers, class_env, persistent_defaults=None,
                      is_method=False, self_obj=None):
    env = {}
    params = [a.arg for a in func.args.args]
    defaults = [None] * (len(params) - len(func.args.defaults)) + list(func.args.defaults)
    start = 0
    if is_method:
        if not params or self_obj is None:
            raise ValueError("missing self")
        env[params[0]] = self_obj
        start = 1
    if len(args) + start > len(params):
        raise ValueError("too many arguments")
    for index, value in enumerate(args):
        env[params[start + index]] = value
    for index in range(start + len(args), len(params)):
        param = params[index]
        if persistent_defaults is not None and param in persistent_defaults:
            env[param] = persistent_defaults[param]
            continue
        default = defaults[index]
        if default is None:
            raise ValueError("missing argument")
        env[param] = _eval(default, env, [2000], helpers, class_env)
    fuel = [2000]
    loop_limit = 100

    def block(stmts):
        for stmt in stmts:
            fuel[0] -= 1
            if fuel[0] < 0:
                raise ValueError("budget")
            if isinstance(stmt, ast.Return):
                value = _eval(stmt.value, env, fuel, helpers, class_env) if stmt.value is not None else None
                raise _ReturnSignal(value)
            if isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Expr):
                if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                    continue
                if isinstance(stmt.value, (ast.Yield, ast.YieldFrom)):
                    raise ValueError("generator")
                _eval(stmt.value, env, fuel, helpers, class_env)
                continue
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1:
                    raise ValueError("unsupported assignment")
                value = _eval(stmt.value, env, fuel, helpers, class_env)
                _assign_target(stmt.targets[0], value, env, fuel, helpers, class_env)
                continue
            if isinstance(stmt, ast.AnnAssign):
                if stmt.value is None:
                    raise ValueError("unsupported annotation")
                value = _eval(stmt.value, env, fuel, helpers, class_env)
                _assign_target(stmt.target, value, env, fuel, helpers, class_env)
                continue
            if isinstance(stmt, ast.AugAssign):
                if isinstance(stmt.target, ast.Name):
                    left = env.get(stmt.target.id)
                    right = _eval(stmt.value, env, fuel, helpers, class_env)
                    if left is None:
                        raise ValueError("unknown aug target")
                    env[stmt.target.id] = _bin_value(stmt.op, left, right)
                    continue
                if isinstance(stmt.target, ast.Subscript):
                    container = _eval(stmt.target.value, env, fuel, helpers, class_env)
                    key = _eval(stmt.target.slice, env, fuel, helpers, class_env)
                    container[key] = _bin_value(stmt.op, container[key],
                                                _eval(stmt.value, env, fuel, helpers, class_env))
                    continue
                raise ValueError("unsupported augmented assignment")
            if isinstance(stmt, ast.Delete):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Subscript):
                        container = _eval(tgt.value, env, fuel, helpers, class_env)
                        key = _eval(tgt.slice, env, fuel, helpers, class_env)
                        del container[key]
                    elif isinstance(tgt, ast.Name) and tgt.id in env:
                        del env[tgt.id]
                continue
            if isinstance(stmt, ast.If):
                block(stmt.body if _eval(stmt.test, env, fuel, helpers, class_env) else stmt.orelse)
                continue
            if isinstance(stmt, ast.For):
                if stmt.orelse:
                    raise ValueError("unsupported for-else")
                iterable = _eval(stmt.iter, env, fuel, helpers, class_env)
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
                    if not _eval(stmt.test, env, fuel, helpers, class_env):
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
        value = block(func.body)
    except _ReturnSignal as signal:
        value = signal.value
    return value


def _run_example(func, example, *, target, helpers, class_env, persistent_defaults=None,
                 is_method=False, self_obj=None):
    try:
        value = _execute_function(
            func, [copy.deepcopy(arg) for arg in example["args"]],
            helpers=helpers, class_env=class_env,
            persistent_defaults=persistent_defaults, is_method=is_method,
            self_obj=self_obj,
        )
    except Exception as exc:
        raise CliError(
            "mutable-default repair step example-run failed for "
            f"{target.get('path')}: {type(exc).__name__}: {exc}"
        ) from exc
    return _mr._matches(True, value, example["expected"])


def _initial_class_env(target, helpers):
    env = {}
    for name, node in (target.get("class_attrs") or {}).items():
        try:
            env[name] = _eval(node, {}, [2000], helpers, {})
        except Exception as exc:
            raise CliError(
                "mutable-default repair step class-env-read failed for "
                f"{target.get('path')}: {type(exc).__name__}: {exc}"
            ) from exc
    return env


def _initial_defaults(func, target, helpers, class_env):
    persistent = {}
    params = [a.arg for a in func.args.args]
    defaults = [None] * (len(params) - len(func.args.defaults)) + list(func.args.defaults)
    start = 1 if target.get("is_method") else 0
    for index in range(start, len(params)):
        node = defaults[index]
        if node is None:
            continue
        try:
            value = _eval(node, {}, [2000], helpers, class_env)
        except Exception as exc:
            raise CliError(
                "mutable-default repair step defaults-read failed for "
                f"{target.get('path')}: {type(exc).__name__}: {exc}"
            ) from exc
        persistent[params[index]] = value
    return persistent


# ---------------------------------------------------------------------------
# Candidate building and target analysis


def _guard_insert_source(target, new_func, param, fresh_source, old_func):
    lines = new_func.splitlines(keepends=True)
    node = target["node"]
    func = node
    body = list(func.body)
    insert_lineno = None
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        if len(body) == 1:
            insert_lineno = body[0].end_lineno + 1
        else:
            insert_lineno = body[1].lineno
    elif body:
        insert_lineno = body[0].lineno
    if insert_lineno is None:
        return None
    rel = insert_lineno - node.lineno
    if rel < 1:
        rel = 1
    if rel > len(lines):
        rel = len(lines)
    first_line = target["data"]["text"].splitlines()[node.lineno - 1]
    body_line = target["data"]["text"].splitlines()[body[1].lineno - 1] \
        if len(body) > 1 and isinstance(body[0], ast.Expr) \
        and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str) \
        else target["data"]["text"].splitlines()[body[0].lineno - 1]
    indent = re.match(r"[ \t]*", body_line).group(0)
    if not indent.strip() and first_line.startswith(" "):
        indent = re.match(r"[ \t]*", first_line).group(0) + "    "
    guard = f"{indent}if {param} is None:\n{indent}    {param} = {fresh_source}\n"
    if rel > 0 and not lines[rel - 1].endswith("\n"):
        lines[rel - 1] += "\n"
    lines.insert(rel, guard)
    return "".join(lines).rstrip("\n")


def _front_default_candidate(target, param, default_node, fresh_source):
    old_func = _func_source(target)
    replaced = _replace_func_region(target, default_node, default_node, "None")
    if replaced is None:
        return None, None
    new_func = _guard_insert_source(target, replaced, param, fresh_source, old_func)
    if new_func is None:
        return None, None
    parsed = _parse_func(target, new_func)
    if parsed is None:
        return None, None
    return new_func, parsed


def _class_alias_candidate(target, param, alias_attr, fresh_source):
    new_func = _replace_func_region(target, alias_attr, alias_attr, fresh_source)
    if new_func is None:
        return None, None
    parsed = _parse_func(target, new_func)
    if parsed is None:
        return None, None
    return new_func, parsed


def _base_refusal(reason: str) -> dict:
    return {"action": "refused", "reason": _refusal(reason)}


def _has_any_default(target) -> bool:
    func = target["node"]
    names, defaults = _simple_params(func)
    if names is None or defaults is None:
        return bool(func.args.defaults or func.decorator_list)
    return any(node is not None for node in defaults) or bool(func.decorator_list)


def _fallback_targets(targets) -> list[dict]:
    return [
        t for t in targets
        if _quick_candidate(t) or _has_any_default(t)
        or t.get("is_async") or t["node"].decorator_list
    ]


def _quick_candidate(target) -> bool:
    func = target["node"]
    if isinstance(func, ast.FunctionDef) and (func.decorator_list or target.get("is_async")):
        return True
    names, defaults = _simple_params(func)
    if names is None:
        return False
    for i, node in enumerate(defaults):
        if node is not None and _mutable_expr_kind(node, target):
            return True
        if node is not None and isinstance(node, ast.Constant) and node.value is None:
            if _find_self_alias(func, names[i]) is not None:
                attr = _find_self_alias(func, names[i])
                if isinstance(attr.value, ast.Name) and attr.value.id == "self" \
                        and attr.attr in (target.get("class_attrs") or {}):
                    return True
    return False


def _analyze_target(target, files, task, *, test_command=None, work=None, explicit=True):
    np = _np()
    func = target["node"]
    if func.decorator_list:
        return _base_refusal(
            "decorators that wrap the signature and may inspect defaults")
    if target.get("is_async") or isinstance(func, ast.AsyncFunctionDef):
        return _base_refusal(
            "async or generator bodies where the fix is not safe")
    for stmt in _walk_body(func):
        if isinstance(stmt, (ast.Yield, ast.YieldFrom)):
            return _base_refusal(
                "async or generator bodies where the fix is not safe")
    if _parse_func(target, _func_source(target)) is None:
        return _base_refusal("unknown or ambiguous intent")

    names, defaults = _simple_params(func)
    if names is None or defaults is None:
        return _base_refusal("unknown or ambiguous intent")
    helpers = _helper_functions(files)
    class_attrs = target.get("class_attrs") or {}

    mutable = []
    class_alias = []
    for index, node in enumerate(defaults):
        if node is None:
            continue
        param = names[index]
        kind = _mutable_expr_kind(node, target)
        if kind:
            fresh_source = _source(target, node)
            if isinstance(node, ast.Name) and node.id in class_attrs:
                fresh_source = _source(target, class_attrs[node.id])
            mutable.append({
                "mode": "fronted-default", "param": param, "node": node,
                "from": _source(target, node), "fresh": fresh_source,
                "kind": kind,
            })
            continue
        if isinstance(node, ast.Constant) and node.value is None:
            alias = _find_self_alias(func, param)
            if alias is not None and alias.attr in class_attrs:
                attr_node = class_attrs[alias.attr]
                attr_kind = _mutable_expr_kind(attr_node, {})
                if attr_kind:
                    class_alias.append({
                        "mode": "class-attribute", "param": param, "node": alias,
                        "attr": alias.attr,
                        "from": _source(target, alias),
                        "fresh": _source(target, attr_node),
                        "kind": attr_kind,
                    })

    if mutable:
        if len(mutable) > 1:
            return _base_refusal("unknown or ambiguous intent")
        item = mutable[0]
        param = item["param"]
        if not _uses_param(func, param):
            return _base_refusal("the function never uses the parameter")
        test_entries, _tf, _td = _test_files(files, test_command, work)
        if _shared_intent(target, test_entries):
            return _base_refusal(
                "the mutation is the intended shared state, and a comment or test says so")
        mutation = _mutation_mode(func, param, helpers, files)
        if mutation is None:
            return _base_refusal("the default is never mutated in the body")
        item["mutation"] = mutation
    elif class_alias:
        if len(class_alias) > 1:
            return _base_refusal("unknown or ambiguous intent")
        item = class_alias[0]
        param = item["param"]
        if not _uses_param(func, param):
            return _base_refusal("the function never uses the parameter")
        test_entries, _tf, _td = _test_files(files, test_command, work)
        if _shared_intent(target, test_entries):
            return _base_refusal(
                "the mutation is the intended shared state, and a comment or test says so")
        mutation = _mutation_mode(func, param, helpers, files)
        if mutation is None:
            return _base_refusal("the default is never mutated in the body")
        item["mutation"] = mutation
    else:
        has_default = any(node is not None for node in defaults)
        if has_default:
            for index, node in enumerate(defaults):
                if node is None:
                    continue
                param = names[index]
                if not _uses_param(func, param):
                    # An unused immutable default is still reported as immutable
                    # first; an unused mutable default was handled above.
                    if _immutable_expr_kind(node) is not None:
                        return _base_refusal(
                            "the default is immutable (numbers, strings, tuples, frozensets, None)")
            return _base_refusal(
                "the default is immutable (numbers, strings, tuples, frozensets, None)")
        return _base_refusal("unknown or ambiguous intent")

    examples, test_entries = _examples_for(target, files, test_command, work)
    if not examples:
        return _base_refusal("unknown or ambiguous intent")

    if item["mode"] == "fronted-default":
        new_func, parsed = _front_default_candidate(
            target, item["param"], item["node"], item["fresh"])
    else:
        new_func, parsed = _class_alias_candidate(
            target, item["param"], item["node"], item["fresh"])
    if new_func is None or parsed is None:
        return _base_refusal("could not build a one-step mutable-default edit")

    helpers = _helper_functions(files)
    is_method = bool(target.get("is_method"))
    base_class_env = _initial_class_env(target, helpers)
    if base_class_env is None:
        return _base_refusal("unknown or ambiguous intent")
    if is_method:
        base_self = _Instance(base_class_env)
    else:
        base_self = None
    persistent = _initial_defaults(func, target, helpers, base_class_env)
    if persistent is None:
        return _base_refusal("unknown or ambiguous intent")

    base_results = []
    for example in examples:
        base_results.append(_run_example(
            func, example, target=target, helpers=helpers, class_env=base_class_env,
            persistent_defaults=persistent, is_method=is_method, self_obj=base_self,
        ))
    if all(base_results):
        return _base_refusal("unknown or ambiguous intent")

    candidate_ok = True
    for example in examples:
        fresh_class_env = _initial_class_env(target, helpers)
        if fresh_class_env is None:
            return _base_refusal("unknown or ambiguous intent")
        fresh_self = _Instance(fresh_class_env) if is_method else None
        if not _run_example(
                parsed, example, target=target, helpers=helpers,
                class_env=fresh_class_env, persistent_defaults=None,
                is_method=is_method, self_obj=fresh_self):
            candidate_ok = False
            break
    if not candidate_ok:
        return _base_refusal("unknown or ambiguous intent")

    edit = _edit_from_func(target, new_func)
    if edit is None:
        return _base_refusal("could not build a one-step mutable-default edit")

    if item["mode"] == "fronted-default":
        to_text = f"{item['param']}=None; if {item['param']} is None: {item['param']} = {item['fresh']}"
    else:
        to_text = item["fresh"]
    evidence = {
        "from": item["from"],
        "to": to_text,
        "replacement": to_text,
        "kind": item["mode"],
        "mode": item["mode"],
        "parameter": item["param"],
        "mutation": item["mutation"],
        "path": target["path"],
        "verified": True,
    }
    example_rows = [
        {"args": list(ex["args"]), "expected": ex["expected"], "source": ex["source"]}
        for ex in examples[:20]
    ]
    return {
        "action": "planned", "edit": edit, "evidence": evidence,
        "mode": item["mode"],
        "expression": f"{evidence['from']} -> {evidence['to']}",
        "example_rows": example_rows, "examples": examples,
    }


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
    files, _functions, scan = np._scan(work)
    targets = _all_targets(files)
    selected = _extract_targets(task, targets)

    def refuse(detail, path=None):
        result = _summary_base(step_budget, retry_budget)
        result["evidence"] = {"steps_scanned": len(files), "scan": scan,
                              "refusal_kind": _REFUSAL_KIND}
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail
            + ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if "unknown or ambiguous intent" in detail and "intent cannot be shown" not in detail:
            result["summary"] += " intent cannot be shown: expected default repair is not clear."
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": path,
                  "status": "unsupported", "reason": detail[:300]})
        return result

    if np._task_negates_repair(task):
        return refuse(_refusal("task wording negates the requested repair"))
    if not selected:
        candidates = _fallback_targets(targets)
        if len(candidates) == 1:
            selected = candidates
        elif len(candidates) > 1:
            return refuse(_refusal(
                "unknown or ambiguous intent: several functions could match mutable-default repair"))
        else:
            return refuse(_refusal("unknown or ambiguous intent"))
    if len(selected) > 1:
        return refuse(_refusal(
            "unknown or ambiguous intent: several functions could match mutable-default repair"))
    target = selected[0]
    evaluated = _analyze_target(
        target, files, task, test_command=test_command, work=work, explicit=True)
    if evaluated["action"] == "refused":
        return refuse(evaluated["reason"], path=target["path"])
    if evaluated["action"] != "planned":
        return refuse(_refusal("unknown or ambiguous intent"), path=target["path"])
    result = _summary_base(step_budget, retry_budget)
    result["evidence"] = {"steps_scanned": len(files), "scan": scan}
    evidence = evaluated["evidence"]
    result["target"] = {"function": target["qualname"], "path": target["path"],
                        "line": target["node"].lineno}
    result["attempts"] = 1
    result["steps"] = 1
    result["evidence"]["expression"] = evaluated["expression"]
    result["evidence"]["mutable_default"] = evidence
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target['qualname']} in {target['path']} "
            "with mutable-default."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "mutable-default",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "mutable-default"})
    return result


# ---------------------------------------------------------------------------
# Discovery


def _request_defect(task, files, targets, *, norm, line_number, requested,
                    named_files, test_command, work):
    np = _np()
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:mutable-default-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "mutable-default",
        "task": task,
        "request_path": norm,
    }
    selected = _extract_targets(task, targets)
    if not selected and requested:
        selected = [t for t in targets if t["qualname"] in requested or t["name"] in requested]
    if not selected:
        candidates = _fallback_targets(targets)
        if len(candidates) == 1:
            selected = candidates
    if len(selected) != 1:
        detail = "unknown or ambiguous intent: mutable-default request must name exactly one function"
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": _refusal(detail)})
        return base
    target = selected[0]
    names, _defaults = _simple_params(target["node"])
    inventory = target["data"].get("inventory") or {}
    test_entries, test_files, test_dirs = _test_files(files, test_command, work)
    base.update({
        "function": target["qualname"],
        "path": target["path"],
        "params": list(names or []),
        "selected_tests": np._related_tests(files, target["name"], target["path"],
                                            test_files, test_dirs),
        "source_sha256": inventory.get("sha256"),
    })
    evaluated = _analyze_target(
        target, files, task, test_command=test_command, work=work, explicit=True)
    if evaluated["action"] == "refused":
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": evaluated["reason"]})
        return base
    if evaluated["action"] != "planned":
        base.update({"refusal_kind": _REFUSAL_KIND,
                     "observed": _refusal("unknown or ambiguous intent")})
        return base
    evidence = evaluated["evidence"]
    base.update({
        "current_expression": evidence.get("from", ""),
        "example_count": len(evaluated.get("examples") or []),
        "examples": list(evaluated.get("example_rows") or []),
        "observed": (
            f"single {evidence.get('mode')} change {evidence.get('from')} -> "
            f"{evidence.get('to')} passes mutable-default evidence"
        ),
        "mutable_default": evidence,
    })
    return base


def _discover_request_defects(work, files, targets, *, test_command=None):
    np = _np()
    try:
        raw = np.repo.git(work, "ls-files", "-z", "--", *_TASK_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "mutable-default repair step request-list failed for "
            f"{work}: {type(exc).__name__}: {exc}"
        ) from exc
    names = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    defects = []
    for name in names:
        norm = None
        try:
            norm = np.repo.relpath(name).as_posix()
            if norm not in _TASK_FILES:
                continue
            path = np.repo.safe_path(work, norm)
            if path.is_symlink() or not path.is_file():
                continue
            raw_bytes, text = np.repo.read_text(path)
        except (OSError, ValueError, UnicodeError) as exc:
            raise CliError(
                "mutable-default repair step request-read failed for "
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
        selected = _extract_targets(task, targets)
        requested = [t["qualname"] for t in selected]
        named_files = np._named_python_files(task, files)
        defect = _request_defect(
            task, files, targets, norm=norm, line_number=line_number,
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
    files, _functions, _scan = np._scan(work)
    targets = _all_targets(files)
    test_entries, test_files, test_dirs = _test_files(files, test_command, work)
    defects = []
    for defect in result.get("defects") or []:
        task = defect.get("task") or ""
        if defect.get("request_path") and request(task):
            continue
        defects.append(defect)
    request_defects = _discover_request_defects(
        work, files, targets, test_command=test_command)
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
    for target in targets:
        if np._is_test_file(target["path"], test_files, test_dirs):
            continue
        if (target["path"], target["qualname"]) in request_keys:
            continue
        if any(d.get("path") == target["path"]
               and d.get("function") in (target["name"], target["qualname"])
               for d in defects):
            continue
        if not _quick_candidate(target):
            continue
        if target.get("is_async") or target["node"].decorator_list:
            continue
        evaluated = _analyze_target(
            target, files, "", test_command=test_command, work=work, explicit=False)
        if evaluated["action"] != "planned":
            continue
        evidence = evaluated["evidence"]
        inventory = target["data"].get("inventory") or {}
        task = (
            f"Fix the mutable default argument in {target['qualname']}() "
            f"so each call gets a fresh value."
        )
        defects.append({
            "id": f"{target['path']}:{target['node'].lineno}:{target['qualname']}",
            "function": target["qualname"],
            "path": target["path"],
            "line": target["node"].lineno,
            "params": list((_simple_params(target["node"])[0] or [])),
            "current_expression": evidence.get("from", ""),
            "selected_tests": np._related_tests(
                files, target["name"], target["path"], test_files, test_dirs),
            "source_sha256": inventory.get("sha256"),
            "example_count": len(evaluated.get("examples") or []),
            "examples": list(evaluated.get("example_rows") or []),
            "evidence_kind": "mutable-default",
            "task": task,
            "observed": (
                f"single {evidence.get('mode')} change {evidence.get('from')} -> "
                f"{evidence.get('to')} passes mutable-default evidence"
            ),
            "mutable_default": evidence,
        })
    result["defects"] = defects
    return result
