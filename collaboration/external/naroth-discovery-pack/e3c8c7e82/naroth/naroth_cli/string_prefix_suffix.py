"""Bounded string prefix/suffix check repair planner.

Handles only one-step changes of a string prefix or suffix check: swapping
``startswith`` and ``endswith``, correcting the compared literal, flipping a
prefix/suffix slice, or replacing a slice check with an equivalent
``startswith``/``endswith`` call (or the reverse).  Repository code is never
executed; literal test evidence is evaluated by a small bounded interpreter.
Refusals use the distinct ``string-prefix-suffix-refused`` reason.
"""
from __future__ import annotations

import ast
import copy
import itertools
import json
from pathlib import Path
import re

from . import repo
from .config import CliError

_TASK_RE = re.compile(
    r"(?:\bstartswith\b|\bendswith\b"
    r"|\bstring\s+(?:prefix|suffix|check)\b"
    r"|\bprefix\b|\bsuffix\b"
    r"|\bprefix\s+given\s+as\s+a\s+suffix\b"
    r"|\bwrong\s+(?:end|token)\b"
    r"|\bslice\s+used\s+in\s+place\b)",
    re.I,
)
_TASK_EXCLUDE_RE = re.compile(
    r"\bdefault\s+value\b|\bargument\s+default\b|\bslice\s+boundary\b"
    r"|\bnegative[- ]index\b|\bnegative[- ]slice\b",
    re.I,
)
_REFUSAL_KIND = "string-prefix-suffix-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")
_MAX_LITERAL = 64
_MAX_CANDIDATES = 80
_MAX_EXAMPLES = 64
_REGEX_FUNCS = {"compile", "match", "search", "fullmatch", "findall", "finditer", "sub", "split"}
_SAFE_METHODS = {
    "startswith", "endswith", "lower", "upper", "strip", "lstrip", "rstrip",
    "title", "capitalize", "replace",
}


def request(task: str) -> bool:
    text = str(task or "")
    if _TASK_EXCLUDE_RE.search(text):
        return False
    return bool(_TASK_RE.search(text))


def _refuse(reason: str) -> dict:
    return {"status": "refused", "reason": reason}


def _not_applicable() -> dict:
    return {"status": "not-applicable", "reason": ""}


def _refusal(reason: str) -> str:
    return reason + "; refusing string-prefix-suffix repair"


def _np():
    from . import native_planner
    return native_planner


def _source(target: dict, node) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = np._byte_offsets(text, node)
    return raw[start:end].decode("utf-8")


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


def _render_literal(value: str, original: str) -> str:
    if original.startswith("'"):
        return repr(value)
    if original.startswith('"'):
        return json.dumps(value, ensure_ascii=False)
    return repr(value)


def _is_sp_method_call(node) -> bool:
    return (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("startswith", "endswith")
    )


def _is_regex_call(node) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name) and func.value.id in ("re", "regex"):
            return True
        return func.attr in _REGEX_FUNCS and isinstance(func.value, ast.Name) and func.value.id in ("re", "regex")
    if isinstance(func, ast.Name):
        return func.id in _REGEX_FUNCS
    return False


def _regex_issue(func):
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and _is_regex_call(node):
            return _refusal("the call takes a regex")
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in ("re", "regex")):
            return _refusal("the call takes a regex")
    return ""


def _tuple_alias_names(func) -> set[str]:
    names = set()
    for node in ast.walk(func):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, (ast.Tuple, ast.List))):
            names.add(node.targets[0].id)
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name)
              and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Name)
              and node.value.func.id == "tuple"):
            names.add(node.targets[0].id)
    return names


def _is_tuple_arg(node, aliases: set[str]) -> bool:
    if isinstance(node, (ast.Tuple, ast.List)):
        return True
    if isinstance(node, ast.Name) and node.id in aliases:
        return True
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "tuple"):
        return True
    return False


def _argument_issues(func) -> str:
    aliases = _tuple_alias_names(func)
    for node in ast.walk(func):
        if not _is_sp_method_call(node):
            continue
        if len(node.args) > 1 or node.keywords:
            return _refusal("the call takes a start/end argument")
        if len(node.args) == 0:
            return _refusal("the call takes a start/end argument")
        if _is_tuple_arg(node.args[0], aliases):
            return _refusal("the call takes a tuple of prefixes")
        if isinstance(node.args[0], ast.Call) and isinstance(node.args[0].func, ast.Name) \
                and node.args[0].func.id == "tuple":
            return _refusal("the call takes a tuple of prefixes")
    return ""


def _call_is_safe(node) -> bool:
    if _is_sp_method_call(node):
        return True
    func = node.func
    if isinstance(func, ast.Name) and func.id in ("len", "str", "bool"):
        return True
    if isinstance(func, ast.Attribute) and func.attr in _SAFE_METHODS:
        return True
    return False


def _side_effect_issue(func) -> str:
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and not _call_is_safe(node):
            return _refusal("the call has side effects")
    return ""


def _has_nested_definition(func) -> bool:
    for node in ast.walk(func):
        if node is func:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return True
    return False


def _assignment_deltas(stmts, name: str):
    deltas = []
    for node in ast.walk(ast.Module(body=list(stmts), type_ignores=[])):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            deltas.append(1 if isinstance(node.op, ast.Add) else -1 if isinstance(node.op, ast.Sub) else 0)
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name
              and isinstance(node.value, ast.BinOp)
              and isinstance(node.value.op, (ast.Add, ast.Sub))):
            value = node.value
            if isinstance(value.left, ast.Name) and value.left.id == name:
                deltas.append(1 if isinstance(value.op, ast.Add) else -1)
            elif isinstance(value.right, ast.Name) and value.right.id == name:
                deltas.append(-1 if isinstance(value.op, ast.Add) else 1)
            else:
                deltas.append(0)
    return deltas


def _loop_unsafe(func) -> bool:
    for loop in ast.walk(func):
        if not isinstance(loop, ast.While):
            continue
        body_has_return = any(isinstance(n, ast.Return)
                              for n in ast.walk(ast.Module(body=loop.body, type_ignores=[])))
        test = loop.test
        if isinstance(test, ast.Constant):
            if test.value and not body_has_return:
                return True
            continue
        if isinstance(test, ast.Name):
            deltas = _assignment_deltas(loop.body, test.id)
            if not deltas or (body_has_return and not deltas):
                if not body_has_return:
                    return True
                continue
            return True
        if (isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and isinstance(test.left, ast.Name)):
            op = test.ops[0]
            deltas = _assignment_deltas(loop.body, test.left.id)
            if body_has_return and not deltas:
                continue
            if not deltas:
                return True
            if isinstance(op, (ast.Gt, ast.GtE)):
                if not all(delta < 0 for delta in deltas):
                    return True
            elif isinstance(op, (ast.Lt, ast.LtE)):
                if not all(delta > 0 for delta in deltas):
                    return True
            else:
                return True
            continue
        if not body_has_return:
            return True
    return False


def _valid_statements(stmts, *, top: bool = False):
    for stmt in stmts:
        if isinstance(stmt, ast.Return):
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                continue
            return False, _refusal("unsupported expression statement")
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return False, _refusal("unsupported assignment target")
            continue
        if isinstance(stmt, ast.AugAssign):
            if not isinstance(stmt.target, ast.Name):
                return False, _refusal("unsupported augmented assignment")
            continue
        if isinstance(stmt, ast.If):
            ok, reason = _valid_statements(stmt.body)
            if not ok:
                return ok, reason
            ok, reason = _valid_statements(stmt.orelse)
            if not ok:
                return ok, reason
            continue
        if isinstance(stmt, ast.While):
            if stmt.orelse:
                return False, _refusal("while-else control flow is not supported")
            ok, reason = _valid_statements(stmt.body)
            if not ok:
                return ok, reason
            continue
        return False, _refusal("unsupported statement in target function")
    return True, ""


def _slice_shape(sl: ast.Slice):
    if sl.step is not None:
        return None
    if (isinstance(sl.upper, ast.Constant) and type(sl.upper.value) is int
            and sl.upper.value >= 0
            and (sl.lower is None or (isinstance(sl.lower, ast.Constant)
                                      and type(sl.lower.value) is int
                                      and sl.lower.value == 0))):
        return ("prefix", sl.upper.value)
    if (isinstance(sl.lower, ast.UnaryOp) and isinstance(sl.lower.op, ast.USub)
            and isinstance(sl.lower.operand, ast.Constant)
            and type(sl.lower.operand.value) is int
            and sl.lower.operand.value > 0 and sl.upper is None):
        return ("suffix", sl.lower.operand.value)
    if (isinstance(sl.lower, ast.Constant) and type(sl.lower.value) is int
            and sl.lower.value < 0 and sl.upper is None):
        return ("suffix", -sl.lower.value)
    return None


def _slice_compare(node):
    if (not isinstance(node, ast.Compare) or len(node.ops) != 1
            or not isinstance(node.ops[0], ast.Eq)):
        return None
    for sub, lit in ((node.left, node.comparators[0]), (node.comparators[0], node.left)):
        if (isinstance(sub, ast.Subscript) and isinstance(sub.slice, ast.Slice)
                and isinstance(lit, ast.Constant) and type(lit.value) is str):
            shape = _slice_shape(sub.slice)
            if shape is None:
                continue
            return {
                "kind": "slice", "form": shape[0], "bound": shape[1],
                "base_node": sub.value, "slice_node": sub,
                "literal_node": lit, "literal": lit.value,
            }
    return None


def _all_check_nodes(func):
    candidates = []
    for node in ast.walk(func):
        if _is_sp_method_call(node) or _slice_compare(node):
            candidates.append(node)
    # Drop a matched node when another matched node is its ancestor.
    parents = {}
    for parent in ast.walk(func):
        for _field, value in ast.iter_fields(parent):
            if isinstance(value, ast.AST):
                parents[value] = parent
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        parents[item] = parent
    matched = set(candidates)
    out = []
    for node in candidates:
        parent = parents.get(node)
        nested = False
        while parent is not None:
            if parent in matched:
                nested = True
                break
            parent = parents.get(parent)
        if not nested:
            out.append(node)
    return out


def _alias_map(func, params):
    aliases = {}
    for node in ast.walk(func):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            name = node.targets[0].id
            value = node.value
            if isinstance(value, ast.Name):
                origin = aliases.get(value.id, value.id)
                if origin in params:
                    aliases[name] = origin
    return aliases


def _value_provable(node, params, aliases) -> bool:
    if isinstance(node, ast.Constant):
        return type(node.value) is str
    if isinstance(node, ast.Name):
        return node.id in params or aliases.get(node.id) in params
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id == "str" and not node.keywords and len(node.args) == 1:
            return True
        if isinstance(func, ast.Name) and func.id == "len":
            return False
        if isinstance(func, ast.Attribute) and func.attr in (
                "lower", "upper", "strip", "lstrip", "rstrip", "title", "capitalize", "replace",
        ) and not node.keywords:
            return _value_provable(func.value, params, aliases)
        return False
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Add):
            return (_value_provable(node.left, params, aliases)
                    and _value_provable(node.right, params, aliases))
        return False
    if isinstance(node, ast.IfExp):
        return (_value_provable(node.body, params, aliases)
                and _value_provable(node.orelse, params, aliases))
    if isinstance(node, ast.Subscript):
        return _value_provable(node.value, params, aliases)
    return False


def _method_candidates(target: dict, desc: dict) -> list[dict]:
    node = desc["node"]
    call = desc["call_node"]
    base = desc["base_node"]
    lit = desc["literal_node"]
    source = desc["source"]
    old = call.func.attr
    other = "endswith" if old == "startswith" else "startswith"
    out = []
    # Method swap.
    swap_node = copy.deepcopy(call)
    swap_node.func.attr = other
    swap_to = re.sub(r"(\." + re.escape(old) + r"\b)", "." + other, source, count=1)
    out.append({
        "site": desc["site"], "kind": "swap", "from": source, "to": swap_to,
        "new_node": swap_node, "priority": 10, "equivalent": False,
    })
    literal = desc["literal"]
    if literal and len(literal) <= _MAX_LITERAL:
        # A slice used in place of a startswith/endswith call with the same meaning.
        if old == "startswith":
            slice_text = f"{_source(target, base)}[:{len(literal)}] == {_source(target, lit)}"
            new_slice = ast.Slice(lower=None, upper=ast.Constant(len(literal)), step=None)
        else:
            slice_text = f"{_source(target, base)}[-{len(literal)}:] == {_source(target, lit)}"
            new_slice = ast.Slice(
                lower=ast.UnaryOp(op=ast.USub(), operand=ast.Constant(len(literal))),
                upper=None, step=None,
            )
        sub = ast.Subscript(value=copy.deepcopy(base), slice=new_slice, ctx=ast.Load())
        compare = ast.Compare(left=sub, ops=[ast.Eq()], comparators=[copy.deepcopy(lit)])
        out.append({
            "site": desc["site"], "kind": "call-to-slice", "from": source,
            "to": slice_text, "new_node": compare, "priority": 30, "equivalent": True,
        })
    return out


def _slice_candidates(target: dict, desc: dict) -> list[dict]:
    node = desc["node"]
    source = desc["source"]
    base_src = _source(target, desc["base_node"])
    lit_src = _source(target, desc["literal_node"])
    lit = desc["literal"]
    form = desc["form"]
    bound = desc["bound"]
    out = []
    if not lit or len(lit) > _MAX_LITERAL:
        return out
    methods = [("startswith", 10), ("endswith", 11)] if form == "prefix" else [
        ("endswith", 10), ("startswith", 11),
    ]
    for method, prio in methods:
        call = ast.Call(
            func=ast.Attribute(value=copy.deepcopy(desc["base_node"]), attr=method, ctx=ast.Load()),
            args=[copy.deepcopy(desc["literal_node"])], keywords=[],
        )
        equivalent = ((form == "prefix" and method == "startswith")
                      or (form == "suffix" and method == "endswith")) and bound == len(lit)
        out.append({
            "site": desc["site"], "kind": "slice-to-call", "from": source,
            "to": f"{base_src}.{method}({lit_src})", "new_node": call,
            "priority": prio, "equivalent": equivalent, "method": method,
        })
    if bound > 0:
        if form == "prefix":
            new_text = f"{base_src}[-{bound}:]"
            new_slice = ast.Slice(
                lower=ast.UnaryOp(op=ast.USub(), operand=ast.Constant(bound)),
                upper=None, step=None,
            )
        else:
            new_text = f"{base_src}[:{bound}]"
            new_slice = ast.Slice(lower=None, upper=ast.Constant(bound), step=None)
        new_sub = ast.Subscript(value=copy.deepcopy(desc["base_node"]),
                                slice=new_slice, ctx=ast.Load())
        new_node = copy.deepcopy(node)
        # Replace the slice subscript anywhere in the compare node.
        if isinstance(new_node.left, ast.Subscript):
            new_node.left = copy.deepcopy(new_sub)
        else:
            new_node.comparators[0] = copy.deepcopy(new_sub)
        out.append({
            "site": desc["site"], "kind": "slice-flip", "from": source,
            "to": _replace_in_node(target, node, desc["slice_node"], new_text),
            "new_node": new_node, "priority": 20, "equivalent": False,
        })
    return out


def _literal_candidate(structure_info: dict, desc: dict, value: str, *,
                       explicit: bool = False) -> dict | None:
    target = structure_info["target"]
    node = desc["node"]
    lit_node = desc["literal_node"]
    if value == desc["literal"] or not value or len(value) > _MAX_LITERAL:
        return None
    orig_src = _source(target, lit_node)
    new_src = _render_literal(value, orig_src)
    new_node = copy.deepcopy(node)
    if desc["kind"] == "call":
        new_node.args[0] = ast.Constant(value)
    elif isinstance(new_node.left, ast.Constant):
        new_node.left = ast.Constant(value)
    else:
        new_node.comparators[0] = ast.Constant(value)
    priority = 5 if explicit else 15
    return {
        "site": desc["site"], "kind": "literal",
        "from": desc["source"],
        "to": _replace_in_node(target, node, lit_node, new_src),
        "new_node": new_node, "priority": priority,
        "equivalent": False,
    }


def _get_source(target, node):
    return _source(target, node)


def structure(target: dict) -> dict:
    func = target["node"]
    np = _np()
    if not isinstance(func, ast.FunctionDef):
        return _refuse(_refusal("function is async or not a plain function"))
    if func.decorator_list:
        return _refuse(_refusal("function is decorated"))
    params = np._simple_params(func)
    if params is None:
        return _refuse(_refusal("function is not a plain simple-parameter function"))
    if _has_nested_definition(func):
        return _refuse(_refusal("function body contains nested definitions"))
    regex = _regex_issue(func)
    if regex:
        return _refuse(regex)
    arg_issue = _argument_issues(func)
    if arg_issue:
        return _refuse(arg_issue)
    side = _side_effect_issue(func)
    if side:
        return _refuse(side)
    ok, reason = _valid_statements(func.body, top=True)
    if not ok:
        return _refuse(reason)
    if _loop_unsafe(func):
        return _refuse(_refusal("loop does not terminate"))
    checks = _all_check_nodes(func)
    if not checks:
        return _not_applicable()
    aliases = _alias_map(func, params)
    descriptors = []
    for site, node in enumerate(checks):
        if _is_sp_method_call(node):
            arg = node.args[0] if node.args else None
            if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
                return _refuse(_refusal("evidence is ambiguous: prefix argument is not a string literal"))
            literal = arg.value
            if len(literal) > _MAX_LITERAL:
                return _refuse(_refusal("evidence is ambiguous: prefix literal is too long"))
            desc = {
                "site": site, "kind": "call", "node": node, "call_node": node,
                "base_node": node.func.value, "literal_node": arg,
                "literal": literal, "source": _source(target, node),
                "arg_name": arg.id if isinstance(arg, ast.Name) else None,
            }
        else:
            info = _slice_compare(node)
            if info is None:
                continue
            info.update({
                "site": site, "node": node, "source": _source(target, node),
                "literal_node": info["literal_node"],
            })
            desc = info
        if not _value_provable(desc["base_node"], params, aliases):
            return _refuse(_refusal("the value is not a string or cannot be proven to be one"))
        descriptors.append(desc)
    if not descriptors:
        return _not_applicable()
    for desc in descriptors:
        if desc["kind"] == "call":
            desc["base_candidates"] = _method_candidates(target, desc)
        else:
            desc["base_candidates"] = _slice_candidates(target, desc)
    return {
        "status": "ok", "function": func, "params": list(params),
        "aliases": aliases, "descriptors": descriptors,
        "kind": descriptors[0]["kind"],
        "current_expression": descriptors[0]["source"],
        "target": target,
    }


class _LoopBound(Exception):
    pass


def _check_nodes(func):
    return _all_check_nodes(func)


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


def _transform(func, changes):
    cloned = copy.deepcopy(func)
    nodes = _check_nodes(cloned)
    for change in changes:
        site = change["site"]
        if site < 0 or site >= len(nodes):
            raise ValueError("check shape changed")
        target_node = nodes[site]
        parents = {}
        for parent in ast.walk(cloned):
            for _field, value in ast.iter_fields(parent):
                if isinstance(value, ast.AST):
                    parents[value] = parent
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, ast.AST):
                            parents[item] = parent
        parent = parents.get(target_node)
        if parent is None:
            raise ValueError("check parent missing")
        replacement = copy.deepcopy(change["new_node"])
        if not _replace_child(parent, target_node, replacement):
            raise ValueError("check replacement failed")
    return cloned


def _bounded(value):
    if isinstance(value, str) and len(value) > 256:
        raise ValueError("budget")
    if isinstance(value, (list, tuple)) and len(value) > 64:
        raise ValueError("budget")
    if type(value) is int and abs(value) > 10000:
        raise ValueError("budget")
    return value


def _eval(node, env, fuel):
    fuel[0] -= 1
    if fuel[0] < 0:
        raise ValueError("budget")
    if isinstance(node, ast.Expression):
        return _eval(node.body, env, fuel)
    if isinstance(node, ast.Constant):
        return _bounded(node.value)
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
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
        if isinstance(node.op, ast.FloorDiv):
            return _bounded(left // right)
        if isinstance(node.op, ast.Mod):
            return _bounded(left % right)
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
            elif isinstance(op, ast.Is):
                ok = left is right
            elif isinstance(op, ast.IsNot):
                ok = left is not right
            elif isinstance(op, ast.In):
                ok = left in right
            elif isinstance(op, ast.NotIn):
                ok = left not in right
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
        return {_eval(k, env, fuel): _eval(v, env, fuel) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Subscript):
        value = _eval(node.value, env, fuel)
        if isinstance(node.slice, ast.Slice):
            lower = _eval(node.slice.lower, env, fuel) if node.slice.lower is not None else None
            upper = _eval(node.slice.upper, env, fuel) if node.slice.upper is not None else None
            step = _eval(node.slice.step, env, fuel) if node.slice.step is not None else None
            return _bounded(value[slice(lower, upper, step)])
        index = _eval(node.slice, env, fuel)
        return _bounded(value[index])
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name):
            if node.keywords:
                raise ValueError("unsupported keyword")
            args = [_eval(arg, env, fuel) for arg in node.args]
            if func.id == "len" and len(args) == 1:
                return _bounded(len(args[0]))
            if func.id == "str" and len(args) == 1:
                return _bounded(str(args[0]))
            if func.id == "bool" and len(args) == 1:
                return bool(args[0])
            raise ValueError("unsupported call")
        if isinstance(func, ast.Attribute):
            if node.keywords:
                raise ValueError("unsupported keyword")
            receiver = _eval(func.value, env, fuel)
            args = [_eval(arg, env, fuel) for arg in node.args]
            if not isinstance(receiver, str) or not isinstance(func.attr, str):
                raise AttributeError("not a string value")
            if func.attr == "startswith" and len(args) == 1 and isinstance(args[0], (str, tuple)):
                return receiver.startswith(args[0])
            if func.attr == "endswith" and len(args) == 1 and isinstance(args[0], (str, tuple)):
                return receiver.endswith(args[0])
            if func.attr in ("lower", "upper", "strip", "lstrip", "rstrip", "title", "capitalize") \
                    and not args:
                return _bounded(getattr(receiver, func.attr)())
            if func.attr == "replace" and len(args) == 2:
                return _bounded(receiver.replace(args[0], args[1]))
            raise ValueError("unsupported method")
        raise ValueError("unsupported call")
    raise ValueError("unsupported expression")


def _augop_value(op, left, right):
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
    raise ValueError("unsupported augmented operator")


def _execute(func, args, changes):
    run_func = _transform(func, changes) if changes else func
    env = {}
    for param, arg in zip([a.arg for a in run_func.args.args], args):
        env[param] = _bounded(arg)
    fuel = [256]
    loop_limit = 64

    def block(stmts):
        for stmt in stmts:
            fuel[0] -= 1
            if fuel[0] < 0:
                raise ValueError("budget")
            if isinstance(stmt, ast.Return):
                if stmt.value is None:
                    return True, None
                return True, _eval(stmt.value, env, fuel)
            if isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Expr):
                if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                    continue
                raise ValueError("unsupported expression")
            if isinstance(stmt, ast.Assign):
                value = _eval(stmt.value, env, fuel)
                env[stmt.targets[0].id] = _bounded(value)
                continue
            if isinstance(stmt, ast.AugAssign):
                if not isinstance(stmt.target, ast.Name) or stmt.target.id not in env:
                    raise ValueError("unknown name")
                left = env[stmt.target.id]
                right = _eval(stmt.value, env, fuel)
                env[stmt.target.id] = _bounded(_augop_value(stmt.op, left, right))
                continue
            if isinstance(stmt, ast.If):
                cond = _eval(stmt.test, env, fuel)
                returned, value = block(stmt.body if cond else stmt.orelse)
                if returned:
                    return True, value
                continue
            if isinstance(stmt, ast.While):
                iterations = 0
                while True:
                    iterations += 1
                    if iterations > loop_limit:
                        raise _LoopBound()
                    fuel[0] -= 1
                    if fuel[0] < 0:
                        raise _LoopBound()
                    if not _eval(stmt.test, env, fuel):
                        break
                    returned, value = block(stmt.body)
                    if returned:
                        return True, value
                continue
            raise ValueError("unsupported statement")
        return False, None

    returned, value = block(run_func.body)
    if not returned:
        raise ValueError("no return")
    return value


def _outcome(func, args, changes, path=None):
    try:
        return True, _execute(func, args, changes)
    except (_LoopBound, ValueError, TypeError, IndexError, KeyError, AttributeError, ArithmeticError, RecursionError) as exc:
        return False, exc
    except Exception as exc:
        raise CliError(
            "string-prefix-suffix repair step execute failed for "
            f"{path or '<unknown>'}: {type(exc).__name__}: {exc}"
        ) from exc


def _matches(ok, value, expected):
    if not ok:
        return False
    if type(value) is bool or type(expected) is bool:
        return type(value) is type(expected) and value == expected
    return value == expected


def _map_exception(exc):
    if isinstance(exc, _LoopBound):
        return _refusal("loop does not terminate")
    return None


def _precheck(structure_info, examples):
    params = structure_info["params"]
    aliases = structure_info.get("aliases") or {}
    value_names = set()
    arg_names = set()
    for desc in structure_info["descriptors"]:
        base = desc.get("base_node")
        if isinstance(base, ast.Name):
            origin = aliases.get(base.id, base.id)
            if origin in params:
                value_names.add(origin)
        arg_name = desc.get("arg_name")
        if isinstance(arg_name, ast.Name) and arg_name.id in params:
            arg_names.add(arg_name.id)
    for args, _expected, _source in examples.values():
        env_args = dict(zip(params, args))
        for name in value_names:
            if type(env_args.get(name)) is not str:
                return _refusal("the value is not a string or cannot be proven to be one")
        for name in arg_names:
            value = env_args.get(name)
            if isinstance(value, (tuple, list)):
                return _refusal("the call takes a tuple of prefixes")
    return None


def _task_from_to(task: str):
    m = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:\.(?:\s|$)|$)", str(task or ""), re.I | re.S)
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2).strip()


def _quoted_literals(text: str, path=None) -> list[str]:
    out = []
    for m in re.finditer(r"(['\"])((?:\\.|(?!\1).)*)\1", text):
        try:
            value = ast.literal_eval(m.group(1) + m.group(2) + m.group(1))
        except Exception as exc:
            raise CliError(
                "string-prefix-suffix repair step task-literal-parse failed for "
                f"{path or '<unknown>'}: {type(exc).__name__}: {exc}"
            ) from exc
        if type(value) is str:
            out.append(value)
    return out


def _task_literal_pairs(task: str, path=None) -> list[tuple[str, str]]:
    pairs = []
    old_part, new_part = _task_from_to(task)
    if old_part is not None:
        olds = _quoted_literals(old_part, path=path)
        news = _quoted_literals(new_part, path=path)
        if len(olds) == 1 and len(news) == 1 and olds[0] != news[0]:
            pairs.append((olds[0], news[0]))
    return pairs


def _task_style(task: str, path=None) -> dict:
    old_part, new_part = _task_from_to(task)
    style = {"form": None, "literal": None}
    if old_part is None:
        return style
    if "startswith" in new_part or "endswith" in new_part:
        style["form"] = "call"
    elif re.search(r"\[[^\]]*:[^\]]*\]", new_part):
        style["form"] = "slice"
    if style["form"] is None:
        news = _quoted_literals(new_part, path=path)
        if len(news) == 1:
            style["literal"] = news[0]
    return style


def _candidate_priority(cand: dict, task: str, path=None) -> int:
    style = _task_style(task, path=path)
    priority = cand["priority"]
    if style["form"] == "call" and cand["kind"] in ("swap", "slice-to-call"):
        priority = min(priority, 4)
    if style["form"] == "slice" and cand["kind"] in ("slice-flip", "call-to-slice"):
        priority = min(priority, 4)
    if style["literal"] is not None and cand["kind"] == "literal":
        # Explicit task target literals already have priority 5.
        priority = min(priority, 4)
    return priority


def _annotation_examples(examples):
    strings = []
    for args, _expected, _source in examples.values():
        for value in args:
            if isinstance(value, str) and len(value) <= _MAX_LITERAL:
                strings.append(value)
    return strings


def _candidates_for(structure_info, desc, examples, task):
    target = structure_info["target"]
    path = target.get("path")
    candidates = [dict(c) for c in desc.get("base_candidates") or []]
    pairs = _task_literal_pairs(task, path=path)
    current = desc["literal"]
    explicit_targets = [new for old, new in pairs if old == current]
    if explicit_targets:
        for value in explicit_targets:
            cand = _literal_candidate(structure_info, desc, value, explicit=True)
            if cand:
                candidates.append(cand)
    else:
        # If the task names a target literal directly (for example from text[:3]
        # to text.startswith("pre")), keep candidate generation evidence-based
        # unless a literal pair matched above.
        seen = set()
        strings = _annotation_examples(examples)
        values = []
        orientation = "prefix"
        if desc["kind"] == "call":
            orientation = "prefix" if desc["node"].func.attr == "startswith" else "suffix"
        else:
            orientation = desc["form"]
        for text in strings:
            for size in range(1, min(len(text), _MAX_LITERAL) + 1):
                token = text[:size] if orientation == "prefix" else text[-size:]
                if token and token != current and token not in seen:
                    seen.add(token)
                    values.append(token)
        values.sort(key=lambda item: (abs(len(item) - len(current)), len(item), item))
        for value in values[:_MAX_CANDIDATES]:
            cand = _literal_candidate(structure_info, desc, value, explicit=False)
            if cand:
                candidates.append(cand)
    # De-duplicate by replacement text and kind while keeping best priority.
    unique = {}
    for cand in candidates:
        key = (cand["site"], cand["kind"], cand["to"])
        if key not in unique:
            unique[key] = cand
        else:
            unique[key]["priority"] = min(unique[key]["priority"], cand["priority"])
    out = list(unique.values())
    for cand in out:
        cand["priority"] = _candidate_priority(cand, task, path=path)
    return out


def _combined_same_check_candidates(structure_info, desc, examples, task, candidates):
    """Combined changes on one check, used only to detect more than one wrong part."""
    target = structure_info["target"]
    path = target.get("path")
    # Literal targets from explicit task and example-derived candidate values.
    values = []
    current = desc["literal"]
    for old, new in _task_literal_pairs(task, path=path):
        if old == current and new != current and new not in values:
            values.append(new)
    for text in _annotation_examples(examples):
        for size in range(1, min(len(text), _MAX_LITERAL) + 1):
            for token in (text[:size], text[-size:]):
                if token and token != current and token not in values:
                    values.append(token)
    out = []
    for value in values[:_MAX_CANDIDATES]:
        if desc["kind"] == "call":
            old_method = desc["node"].func.attr
            other = "endswith" if old_method == "startswith" else "startswith"
            new_node = copy.deepcopy(desc["node"])
            new_node.func.attr = other
            new_node.args[0] = ast.Constant(value)
            lit_node = desc["literal_node"]
            orig_src = _source(target, lit_node)
            new_src = _render_literal(value, orig_src)
            # Replace the literal in the swapped source using the original node.
            swapped_source = re.sub(r"(\." + re.escape(old_method) + r"\b)", "." + other,
                                    desc["source"], count=1)
            old_lit_src = _source(target, lit_node)
            if old_lit_src in swapped_source:
                new_text = swapped_source.replace(old_lit_src, new_src, 1)
            else:
                new_text = swapped_source
            out.append({"site": desc["site"], "kind": "combined", "from": desc["source"],
                        "to": new_text, "new_node": new_node, "priority": 50,
                        "equivalent": False})
        else:
            base_src = _source(target, desc["base_node"])
            lit_src = _render_literal(value, _source(target, desc["literal_node"]))
            for method in ("startswith", "endswith"):
                call = ast.Call(
                    func=ast.Attribute(value=copy.deepcopy(desc["base_node"]), attr=method, ctx=ast.Load()),
                    args=[ast.Constant(value)], keywords=[],
                )
                out.append({"site": desc["site"], "kind": "combined", "from": desc["source"],
                            "to": f"{base_src}.{method}({lit_src})", "new_node": call,
                            "priority": 50, "equivalent": False})
    return out


def evaluate(structure_info: dict, examples: dict, *, explicit: bool = True, task: str = "") -> dict:
    path = (structure_info.get("target") or {}).get("path")
    cases = [(args, expected, source) for args, expected, source in examples.values()]
    if not cases:
        return _refuse(_refusal("evidence is ambiguous: no literal assertions pin the string check"))
    precheck = _precheck(structure_info, examples)
    if precheck:
        return _refuse(precheck)
    func = structure_info["function"]
    descriptors = structure_info["descriptors"]
    by_desc = []
    for desc in descriptors:
        by_desc.append(_candidates_for(structure_info, desc, examples, task))
    all_candidates = [cand for group in by_desc for cand in group]

    base_outcomes = []
    for args, expected, _source in cases:
        ok, value = _outcome(func, args, [], path=path)
        if not ok:
            mapped = _map_exception(value)
            if mapped:
                return _refuse(mapped)
            if isinstance(value, (TypeError, AttributeError)):
                return _refuse(_refusal("the value is not a string or cannot be proven to be one"))
            return _refuse(_refusal("evidence is ambiguous: tests cannot reproduce a string check"))
        base_outcomes.append((ok, value))
    failing = [
        i for i, (args, expected, _src) in enumerate(cases)
        if not _matches(base_outcomes[i][0], base_outcomes[i][1], expected)
    ]

    def evaluate_candidate(cand):
        outcomes = []
        for args, expected, _source in cases:
            ok, value = _outcome(func, args, [cand], path=path)
            outcomes.append((ok, value, _matches(ok, value, expected)))
        return cand, outcomes

    results = [evaluate_candidate(cand) for cand in all_candidates]

    def accept(cand, count):
        return {
            "status": "accepted", "kind": cand["kind"],
            "from": cand["from"], "to": cand["to"], "candidate": cand,
            "examples": count, "verified": True,
            "neighbors": max(0, len(all_candidates) - 1),
        }

    if not failing:
        if not explicit:
            return _refuse(_refusal("the change would alter behavior for valid input"))
        style = _task_style(task, path=path)
        equivalent = []
        for cand, outcomes in results:
            if not cand.get("equivalent") or not all(item[2] for item in outcomes):
                continue
            if cand["kind"] == "slice-to-call" and style["form"] == "slice":
                continue
            if cand["kind"] == "call-to-slice":
                if style["form"] != "slice" and not re.search(r"\bslice\b", str(task or ""), re.I):
                    continue
            equivalent.append((cand, outcomes))
        if not equivalent:
            return _refuse(_refusal("the change would alter behavior for valid input"))
        top = min(cand["priority"] for cand, _outcomes in equivalent)
        top_good = [(cand, outcomes) for cand, outcomes in equivalent if cand["priority"] == top]
        if len(top_good) == 1:
            return accept(top_good[0][0], len(cases))
        return _refuse(_refusal("evidence is ambiguous: several one-step changes pass all literal examples"))

    good = [(cand, outcomes) for cand, outcomes in results if all(item[2] for item in outcomes)]
    if good:
        top = min(cand["priority"] for cand, _outcomes in good)
        top_good = [(cand, outcomes) for cand, outcomes in good if cand["priority"] == top]
        if len(top_good) == 1:
            return accept(top_good[0][0], len(cases))
        return _refuse(_refusal("evidence is ambiguous: several one-step changes pass all literal examples"))

    valid = [i for i in range(len(cases)) if i not in failing]

    # Detect cases where two separate checks must both change.
    if len(descriptors) >= 2:
        for combo_desc in itertools.combinations(range(len(descriptors)), 2):
            option_lists = [by_desc[i] for i in combo_desc]
            if any(not options for options in option_lists):
                continue
            for combo in itertools.product(*option_lists):
                if len({cand["site"] for cand in combo}) != len(combo):
                    continue
                all_match = True
                for args, expected, _source in cases:
                    ok, value = _outcome(func, args, list(combo), path=path)
                    if not _matches(ok, value, expected):
                        all_match = False
                        break
                if all_match:
                    return _refuse(_refusal("more than one check is wrong"))

    # Detect a single check with two wrong parts (for example swapped method and
    # a wrong literal) that would need a combined edit.
    for desc, group in zip(descriptors, by_desc):
        combined = _combined_same_check_candidates(structure_info, desc, examples, task, group)
        for cand in combined:
            _cand, outcomes = evaluate_candidate(cand)
            if all(item[2] for item in outcomes):
                return _refuse(_refusal("more than one check is wrong"))

    # A candidate that fixes the failing cases but changes a valid control case
    # is not a safe one-step repair.
    for cand, outcomes in results:
        if failing and all(outcomes[i][2] for i in failing):
            altered = any(not outcomes[i][0] or not outcomes[i][2] for i in valid)
            if altered:
                return _refuse(_refusal("the change would alter behavior for valid input"))

    return _refuse(_refusal("evidence is ambiguous: no one-step change matches the literal examples"))


def build_edit(target: dict, structure_info: dict, candidate: dict) -> dict | None:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    node = None
    for desc in structure_info["descriptors"]:
        if desc["site"] == candidate["site"]:
            node = desc["node"]
            break
    if node is None:
        return None
    func_start, func_end = np._byte_offsets(text, target["node"])
    start, end = np._byte_offsets(text, node)
    old_func = raw[func_start:func_end]
    rel_start, rel_end = start - func_start, end - func_start
    new_func = (
        old_func[:rel_start].decode("utf-8") + candidate["to"]
        + old_func[rel_end:].decode("utf-8")
    )
    edit = np._replace_function_edit(target, new_func)
    if edit is None:
        return None
    if old_func.decode("utf-8") == new_func:
        return None
    return edit


def _examples(files, name, params, *, test_command, work, issues):
    np = _np()
    return np._repo_examples(
        files, name, params, test_command=test_command, work=work, issues=issues,
    )


def _evaluate_target(target, files, name, structure_info, *, test_command=None, work=None, task=""):
    issues: list[str] = []
    examples = _examples(
        files, name, structure_info["params"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused",
                "reason": _refusal("evidence is ambiguous: " + "; ".join(issues[:3]))}
    result = evaluate(structure_info, examples, explicit=True, task=task)
    if result["status"] != "accepted":
        return result
    edit = build_edit(target, structure_info, result["candidate"])
    if edit is None:
        return _refuse(_refusal("could not build a one-step source edit"))
    result["edit"] = edit
    result["examples_map"] = examples
    return result


def _target(files, functions, name):
    entries = functions.get(name) or []
    if len(entries) != 1:
        return None, _refusal(f"function {name} is missing or defined more than once")
    target = entries[0]
    if target["path"] not in files:
        return None, _refusal(f"function {name} is not in a scanned Python file")
    return target, ""


def _request_defect(task, files, functions, *, norm, line_number, requested, named_files,
                    test_command, work):
    np = _np()
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:string-prefix-suffix-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "string-prefix-suffix",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": _REFUSAL_KIND,
            "observed": _refusal("string-prefix-suffix request must name exactly one function"),
        })
        return base
    target_name = requested[0]
    target, target_reason = _target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(np._simple_params(target["node"]) or []),
        "selected_tests": np._related_tests(
            files, target_name, target["path"], test_files, test_dirs,
        ),
        "source_sha256": inventory.get("sha256"),
    })
    info = structure(target)
    if info["status"] != "ok":
        reason = info.get("reason") or _refusal(
            "no string prefix/suffix check in target function"
        )
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": reason})
        return base
    evaluated = _evaluate_target(
        target, files, target_name, info,
        test_command=test_command, work=work, task=task,
    )
    if evaluated["status"] != "accepted":
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": evaluated["reason"]})
        return base
    examples = evaluated["examples_map"]
    cand = evaluated["candidate"]
    base.update({
        "current_expression": info["current_expression"],
        "example_count": evaluated["examples"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(examples.values())[:np.MAX_EXAMPLES]
        ],
        "observed": (
            f"single {evaluated['kind']} change {evaluated['from']} -> {evaluated['to']} "
            "passes literal string-prefix-suffix evidence"
        ),
        "string_prefix_suffix": {
            "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
            "check": cand["kind"], "verified": True,
            "examples": evaluated["examples"], "neighbors": evaluated["neighbors"],
        },
    })
    return base


def _discover_request_defects(work, files, functions, *, test_command=None):
    np = _np()
    try:
        raw = repo.git(work, "ls-files", "-z", "--", *_TASK_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "string-prefix-suffix repair step request-list failed for "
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
                "string-prefix-suffix repair step request-read failed for "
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
    request_defects = _discover_request_defects(
        work, files, functions, test_command=test_command,
    )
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
        info = structure(target)
        if info["status"] != "ok":
            continue
        issues: list[str] = []
        examples = _examples(
            files, name, info["params"],
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        evaluated = evaluate(info, examples, explicit=False)
        if evaluated["status"] != "accepted":
            continue
        cand = evaluated["candidate"]
        inventory = target["data"].get("inventory") or {}
        defects = [
            d for d in defects
            if not (d.get("path") == target["path"] and d.get("function") == name
                    and d.get("evidence_kind") != "string-prefix-suffix")
        ]
        if any(d.get("path") == target["path"] and d.get("function") == name
               and d.get("evidence_kind") == "string-prefix-suffix" for d in defects):
            continue
        defects.append({
            "id": f"{target['path']}:{target['node'].lineno}:{name}",
            "function": name,
            "path": target["path"],
            "line": target["node"].lineno,
            "params": list(info["params"]),
            "current_expression": info["current_expression"],
            "selected_tests": np._related_tests(
                files, name, target["path"], test_files, test_dirs,
            ),
            "source_sha256": inventory.get("sha256"),
            "example_count": evaluated["examples"],
            "examples": [
                {"args": list(args), "expected": expected, "source": source}
                for args, expected, source in list(examples.values())[:np.MAX_EXAMPLES]
            ],
            "evidence_kind": "string-prefix-suffix",
            "task": (
                f"Fix the string prefix/suffix check in {name}() from {evaluated['from']} "
                f"to {evaluated['to']}."
            ),
            "observed": (
                f"single {evaluated['kind']} change {evaluated['from']} -> {evaluated['to']} "
                "passes literal string-prefix-suffix evidence"
            ),
            "string_prefix_suffix": {
                "kind": evaluated["kind"], "from": evaluated["from"],
                "to": evaluated["to"], "check": cand["kind"],
                "verified": True, "examples": evaluated["examples"],
                "neighbors": evaluated["neighbors"],
            },
        })
    result["defects"] = defects
    return result


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None):
    np = _np()
    step_budget = step_budget if type(step_budget) is int and step_budget > 0 else 1
    retry_budget = retry_budget if type(retry_budget) is int and retry_budget > 0 else 0
    result = {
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
    files, functions, scan = np._scan(work)
    result["evidence"] = {"steps_scanned": len(files), "scan": scan}

    def refuse(detail, path=None):
        result["evidence"]["refusal_kind"] = _REFUSAL_KIND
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
    explicit_names = np._task_function_names(task, files)
    if len(explicit_names) > 1:
        return refuse(_refusal(
            "several functions could match string-prefix-suffix repair: "
            + ", ".join(explicit_names)
        ))
    target = None
    target_name = None
    if len(explicit_names) == 1:
        target_name = explicit_names[0]
        target, target_reason = _target(files, functions, target_name)
        if target is None:
            return refuse(target_reason)
    else:
        matches = []
        for name in sorted(functions):
            entries = functions[name]
            if len(entries) != 1:
                continue
            target_entry = entries[0]
            test_files, test_dirs = np._configured_test_targets(test_command, work)
            if np._is_test_file(target_entry["path"], test_files, test_dirs):
                continue
            info = structure(target_entry)
            if info["status"] != "ok":
                continue
            issues: list[str] = []
            examples = _examples(
                files, name, info["params"],
                test_command=test_command, work=work, issues=issues,
            )
            if issues:
                continue
            evaluated = evaluate(info, examples, explicit=False, task=task)
            if evaluated["status"] == "accepted":
                matches.append((name, target_entry, info, examples, evaluated))
        if len(matches) > 1:
            return refuse(_refusal(
                "several functions could match string-prefix-suffix repair: "
                + ", ".join(sorted(item[0] for item in matches))
            ))
        if not matches:
            return refuse(_refusal(
                "could not match an explicit string-prefix-suffix target function in the repository"
            ))
        target_name, target, info, examples, evaluated = matches[0]
        edit = build_edit(target, info, evaluated["candidate"])
        if edit is None:
            return refuse(_refusal("could not build a one-step source edit"),
                          target["path"])
        result["target"] = {
            "function": target_name, "path": target["path"], "line": target["node"].lineno,
        }
        result["attempts"] = 1
        result["steps"] = 1
        result["evidence"]["expression"] = f"{evaluated['from']} -> {evaluated['to']}"
        result["evidence"]["string_prefix_suffix"] = {
            "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
            "check": evaluated["candidate"]["kind"], "verified": True,
            "examples": evaluated["examples"], "neighbors": evaluated["neighbors"],
            "path": target["path"],
        }
        result.update({
            "status": "planned",
            "summary": (
                f"Naroth native planner matched function {target_name} in {target['path']} "
                "with string-prefix-suffix."
            ),
            "plan": {"goal": task, "edits": [edit]},
            "strategy": "string-prefix-suffix",
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": edit["path"],
                  "status": "planned", "reason": "string-prefix-suffix"})
        return result
    result["target"] = {
        "function": target_name, "path": target["path"], "line": target["node"].lineno,
    }
    result["attempts"] = 1
    if np._simple_params(target["node"]) is None:
        return refuse(_refusal("function is not a plain simple-parameter function"),
                      target["path"])
    info = structure(target)
    if info["status"] != "ok":
        reason = info.get("reason") or _refusal(
            "no string prefix/suffix check in target function"
        )
        return refuse(reason, target["path"])
    evaluated = _evaluate_target(
        target, files, target_name, info,
        test_command=test_command, work=work, task=task,
    )
    if evaluated["status"] != "accepted":
        return refuse(evaluated["reason"], target["path"])
    examples = evaluated["examples_map"]
    result["steps"] = 1
    result["evidence"]["expression"] = f"{evaluated['from']} -> {evaluated['to']}"
    result["evidence"]["string_prefix_suffix"] = {
        "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
        "check": evaluated["candidate"]["kind"], "verified": True,
        "examples": evaluated["examples"], "neighbors": evaluated["neighbors"],
        "path": target["path"],
    }
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target_name} in {target['path']} "
            "with string-prefix-suffix."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "string-prefix-suffix",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "string-prefix-suffix"})
    return result
