"""Bounded off-by-one repair planner.

Repairs one clear boundary slip in a plain function: a guard boundary that
protects an index or slice, a range endpoint that stops one short or one long,
a slice end or skip-side slip, and a counter bound.  Refusals use
``off-by-one-refused`` and carry a distinct reason string for each guard.
Repository code is never executed; plain functions are checked with a bounded
AST interpreter.
"""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

from . import missing_return_repair as _mr
from . import probe_skips
from .config import CliError

_TASK_RE = re.compile(
    r"\boff[- ]by[- ]one\b|\boff[- ]one\b|\bfencepost\b|\bone[- ]off\b"
    r"|\bskip[- ](?:first|last)\b|\bwrong[- ]end\b|\bboundary\b"
    r"|\brange\s+(?:stops?|end|bound)\b|\bslice\s+end\b",
    re.I,
)
_TASK_EXCLUDE_RE = re.compile(
    r"\bcomparison[- ]boundary\b|\brange[- ]boundary\b|\bslice[- ]boundary\b"
    r"|\brange\s+endpoint\b|\bnegative[- ](?:index|slice)\b"
    r"|\bdict[- ]key[- ]missing\b|\bdict[- ]get[- ]default\b"
    r"|\bmissing[- ]return\b|\bstring[- ]prefix[- ]suffix\b"
    r"|\bboolean[- ]operator\b|\bcomparison[- ]swap\b|\bargument[- ]default\b"
    r"|\bmembership[- ]negation\b|\bsort[- ]reverse\b",
    re.I,
)
_REFUSAL_KIND = "off-by-one-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")
_UNSET_VALUE = object()
_OP_ALT = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt,
    ast.Gt: ast.GtE, ast.GtE: ast.Gt,
}
_OP_SYM = {
    ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
    ast.Eq: "==", ast.NotEq: "!=",
}
_SAFE_CALLS = {"len", "abs", "min", "max", "int", "float", "round"}
_SEQUENCE_KINDS = {"list", "tuple", "str", "dict", "set"}


def request(task: str) -> bool:
    text = str(task or "")
    if not text or _TASK_EXCLUDE_RE.search(text):
        return False
    return bool(_TASK_RE.search(text))


def _np():
    from . import native_planner
    return native_planner


def _refusal(reason: str) -> str:
    return reason + "; refusing off-by-one repair"


def _source(target: dict, node) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = np._byte_offsets(text, node)
    return raw[start:end].decode("utf-8")


def _node_text(target: dict, node) -> str:
    return _source(target, node).strip()


def _func_source(target: dict) -> str:
    return _source(target, target["node"])


def _stmt_indent(target: dict, node) -> str:
    line = target["data"]["text"].splitlines()[node.lineno - 1]
    return line[: len(line) - len(line.lstrip(" \t"))]


def _parse_func(target: dict, new_func: str):
    text = textwrap.dedent(new_func)
    tree = ast.parse(text, filename=target["path"])
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None
    return tree.body[0]


def _replace_region(target: dict, first, last, replacement: str):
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
        if _parse_func(target, new_func) is None:
            return None
        return new_func
    except (SyntaxError, ValueError, UnicodeError, RecursionError):
        return None


def _replace_node(target: dict, node, replacement: str):
    return _replace_region(target, node, node, replacement)


def _edit_from_func(target: dict, new_func: str):
    np = _np()
    if new_func is None or _func_source(target) == new_func:
        return None
    try:
        parsed = _parse_func(target, new_func)
    except (SyntaxError, ValueError, RecursionError):
        return None
    if parsed is None:
        return None
    return np._replace_function_edit(target, new_func)


# ---------------------------------------------------------------------------
# Targets and examples


def _simple_params_ext(node):
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return None, None
    names = [arg.arg for arg in args.args]
    defaults = [None] * (len(names) - len(args.defaults)) + list(args.defaults)
    if not names:
        return None, None
    return names, defaults


def _all_targets(files):
    targets = []
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for stmt in tree.body:
            if isinstance(stmt, ast.FunctionDef):
                targets.append({
                    "path": path, "node": stmt, "data": data, "name": stmt.name,
                    "qualname": stmt.name, "is_method": False,
                })
            elif isinstance(stmt, ast.AsyncFunctionDef):
                targets.append({
                    "path": path, "node": stmt, "data": data, "name": stmt.name,
                    "qualname": stmt.name, "is_method": False, "is_async": True,
                })
            elif isinstance(stmt, ast.ClassDef):
                for child in stmt.body:
                    if isinstance(child, ast.FunctionDef):
                        targets.append({
                            "path": path, "node": child, "data": data,
                            "name": child.name, "qualname": f"{stmt.name}.{child.name}",
                            "is_method": True,
                        })
    return targets


def _extract_targets(task: str, targets, files) -> list[dict]:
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


def _walk_function(node):
    stack = [node]
    while stack:
        current = stack.pop()
        if current is not node and isinstance(
                current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield current
        children = list(ast.iter_child_nodes(current))
        for child in reversed(children):
            stack.append(child)


def _parent_map(node):
    parents = {}
    for parent in _walk_function(node):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _comp_ancestor(node, parents):
    parent = parents.get(node)
    while parent is not None:
        if isinstance(parent, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            return parent
        parent = parents.get(parent)
    return None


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


def _test_source_texts(files, test_command, work, name):
    np = _np()
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    texts = []
    for path, data in files.items():
        if not np._is_test_file(path, test_files, test_dirs):
            continue
        text = data.get("text") or ""
        if name in text:
            texts.append((path, text))
    return texts


def _literal_value(node, *, bound: bool = True, source: str = "<unknown>"):
    try:
        value = ast.literal_eval(node)
        if bound:
            _mr._bounded(value)
        return value
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError) as exc:
        probe_skips.record("off-by-one literal", source, node, exc)
        return _UNSET_VALUE


def _examples_for(target, params, defaults, files, test_command, work):
    test_entries, _tf, _td = _test_files(files, test_command, work)
    examples = {}
    issues = []
    call_params = params
    default_nodes = defaults
    default_values = []
    for node in default_nodes:
        if node is None:
            default_values.append(("required", None))
        else:
            value = _literal_value(node, source=target["path"])
            if value is _UNSET_VALUE:
                default_values.append(("unknown", None))
            else:
                default_values.append(("value", value))

    def add_example(args, expected, source):
        if len(args) != len(call_params):
            return
        try:
            clean_args = tuple(args)
            _mr._bounded(clean_args)
            for arg in clean_args:
                _mr._bounded(arg)
            _mr._bounded(expected)
        except (ValueError, TypeError) as exc:
            raise CliError(
                "off-by-one example step bounded-value failed for "
                f"{source} {args!r} -> {expected!r}: {type(exc).__name__}: {exc}"
            ) from exc
        for existing_args, existing_expected, _existing_source in examples.values():
            if existing_args == clean_args:
                if existing_expected != expected:
                    message = (
                        f"conflicting examples for arguments {clean_args!r}: "
                        f"{existing_expected!r} and {expected!r}"
                    )
                    if message not in issues:
                        issues.append(message)
                return
        if len(examples) >= 32:
            message = "more than 32 gathered examples; refusing to guess"
            if message not in issues:
                issues.append(message)
            return
        examples[(repr(clean_args), repr(expected))] = (clean_args, expected, source)

    def match_call(call_node, path):
        if not isinstance(call_node, ast.Call):
            return None
        np = _np()
        if target["is_method"]:
            if not (isinstance(call_node.func, ast.Attribute)
                    and call_node.func.attr == target["name"]):
                return None
        else:
            if not (isinstance(call_node.func, ast.Name)
                    and call_node.func.id == target["name"]):
                return None
        if call_node.keywords or any(isinstance(a, ast.Starred) for a in call_node.args):
            return None
        args = list(call_node.args)
        if len(args) > len(call_params):
            return None
        values = []
        for arg in args:
            val = _literal_value(arg, bound=False, source=path)
            if val is _UNSET_VALUE:
                return None
            values.append(val)
        while len(values) < len(call_params):
            idx = len(values)
            if idx >= len(default_values):
                return None
            kind, value = default_values[idx]
            if kind != "value":
                return None
            values.append(value)
        return tuple(values)

    def record(call_node, expected_node, path):
        np = _np()
        args = match_call(call_node, path)
        if args is None:
            return
        expected = _literal_value(expected_node, bound=False, source=path)
        if expected is _UNSET_VALUE:
            return
        add_example(args, expected, f"repository:{path}")

    for path, data in test_entries:
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and not node.keywords:
                callee = _np()._call_name(node.func)
                if callee in ("assertEqual", "assertListEqual", "assertSequenceEqual",
                              "assertTupleEqual", "assertDictEqual") and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                elif callee == "assertIs" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertIsNone", "assertIsNotNone") and len(node.args) == 1:
                    if callee == "assertIsNone":
                        record(node.args[0], ast.Constant(value=None), path)
                elif callee == "assertIn" and len(node.args) == 2:
                    pass
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 \
                        and isinstance(node.test.ops[0], ast.Eq) and len(node.test.comparators) == 1:
                    record(node.test.left, node.test.comparators[0], path)
                    record(node.test.comparators[0], node.test.left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
    return examples, issues


# ---------------------------------------------------------------------------
# Types and side effects


def _annotation_names(node) -> set[str]:
    names = set()
    if node is None:
        return names
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            names.add(child.id)
        elif isinstance(child, ast.Attribute):
            names.add(child.attr)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            names.add(child.value)
    return names


def _annotation_kind(node):
    names = _annotation_names(node)
    if not names:
        return None
    wrappers = {"Optional", "Union", "Annotated", "Final", "ClassVar"}
    bare = names - wrappers
    if bare & {"float", "complex", "Decimal", "Fraction"}:
        return "float"
    if "int" in bare:
        if bare - {"int"}:
            return "other"
        return "int"
    if bare & {"str", "bytes", "bytearray"}:
        return "str"
    if bare & {"list", "List", "tuple", "Tuple", "Sequence", "MutableSequence",
               "Iterable", "Collection"}:
        return "list"
    if bare & {"dict", "Dict", "Mapping", "MutableMapping"}:
        return "dict"
    if bare & {"set", "Set", "frozenset"}:
        return "set"
    if bare & {"bool"}:
        return "bool"
    return "other"


def _constant_kind(value):
    if type(value) is int:
        return "int"
    if type(value) is float or type(value) is complex:
        return "float"
    if type(value) is bool:
        return "bool"
    if type(value) in (str, bytes, bytearray):
        return "str"
    if type(value) in (list, tuple):
        return "list"
    if type(value) is dict:
        return "dict"
    if type(value) in (set, frozenset):
        return "set"
    if value is None:
        return "none"
    return "other"


def _static_kind(expr, ann_kinds, local_kinds):
    if isinstance(expr, ast.Constant):
        return _constant_kind(expr.value)
    if isinstance(expr, ast.Name):
        if expr.id in local_kinds:
            return local_kinds[expr.id]
        if expr.id in ann_kinds:
            return ann_kinds[expr.id]
        return None
    if isinstance(expr, ast.UnaryOp):
        if isinstance(expr.op, (ast.USub, ast.UAdd, ast.Invert)):
            return _static_kind(expr.operand, ann_kinds, local_kinds)
        if isinstance(expr.op, ast.Not):
            return "bool"
        return "other"
    if isinstance(expr, ast.BinOp):
        left = _static_kind(expr.left, ann_kinds, local_kinds)
        right = _static_kind(expr.right, ann_kinds, local_kinds)
        if isinstance(expr.op, ast.Div):
            return "float"
        if left == "float" or right == "float":
            return "float"
        if isinstance(expr.op, (ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift)):
            if left == "int" and right == "int":
                return "int"
            return "other"
        if isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod, ast.Pow)):
            if left and right:
                if left == "int" and right == "int":
                    return "int"
                if left == "str" and right == "str":
                    return "str"
                if left == "list" and right == "list":
                    return "list"
                return "other"
        return None
    if isinstance(expr, ast.Call):
        if isinstance(expr.func, ast.Name):
            name = expr.func.id
            if name in ("len", "sum", "abs", "min", "max", "int", "bool"):
                return "int" if name != "bool" else "bool"
            if name in ("float", "round"):
                return "float"
            if name in ("str", "repr", "chr"):
                return "str"
            if name in ("list", "sorted", "tuple"):
                return "list"
            if name == "dict":
                return "dict"
            if name == "set":
                return "set"
        return "other"
    if isinstance(expr, ast.Subscript):
        return None
    if isinstance(expr, ast.Attribute):
        return "other"
    if isinstance(expr, (ast.Compare, ast.BoolOp)):
        return "bool"
    if isinstance(expr, ast.IfExp):
        return None
    return None


def _params_setup(target, examples, params):
    func = target["node"]
    ann_kinds = {}
    for arg in func.args.args:
        if arg.annotation is not None:
            ann_kinds[arg.arg] = _annotation_kind(arg.annotation)
    local_kinds = {}
    for node in _walk_function(func):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            kind = _static_kind(node.value, ann_kinds, local_kinds)
            if kind:
                local_kinds[node.targets[0].id] = kind
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            kind = _annotation_kind(node.annotation) if node.annotation is not None else None
            if kind is None and node.value is not None:
                kind = _static_kind(node.value, ann_kinds, local_kinds)
            if kind:
                local_kinds[node.target.id] = kind
        elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            local_kinds.setdefault(node.target.id, "int")
    test_kinds = {}
    for args, _expected, _source_text in examples.values():
        for idx, value in enumerate(args):
            if idx >= len(params):
                break
            kind = _constant_kind(value)
            test_kinds.setdefault(params[idx], set()).add(kind)
    return ann_kinds, local_kinds, test_kinds


def _kind_issue(kind):
    if kind is None or kind == "int":
        return None
    if kind in ("float",):
        return "float or non-integer comparisons are not safe for an off-by-one change"
    if kind in ("bool", "str", "list", "tuple", "dict", "set", "none", "other"):
        return "types that do not support the comparison"
    return None


def _test_param_issue(name, ann_kinds, local_kinds, test_kinds):
    if name in local_kinds:
        issue = _kind_issue(local_kinds[name])
        if issue:
            return issue
    if name in ann_kinds:
        issue = _kind_issue(ann_kinds[name])
        if issue:
            return issue
    if name in test_kinds:
        kinds = test_kinds[name]
        if "float" in kinds:
            return "float or non-integer comparisons are not safe for an off-by-one change"
        bad = kinds - {"int"}
        if bad:
            return "types that do not support the comparison"
    return None


def _expr_issue(expr, ann_kinds, local_kinds, test_kinds, *, safe_len=True):
    if expr is None:
        return None
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) \
            and expr.func.id == "len" and safe_len and len(expr.args) == 1:
        arg = expr.args[0]
        if isinstance(arg, ast.Name):
            if arg.id in local_kinds:
                kind = local_kinds[arg.id]
                if kind in ("int", "float", "bool", "none"):
                    return "types that do not support the comparison"
            elif arg.id in ann_kinds:
                kind = ann_kinds[arg.id]
                if kind in ("int", "float", "bool", "none", "other"):
                    return "types that do not support the comparison"
        return None
    if isinstance(expr, ast.Name):
        return _test_param_issue(expr.id, ann_kinds, local_kinds, test_kinds)
    if isinstance(expr, ast.Constant):
        kind = _constant_kind(expr.value)
        if kind == "float":
            return "float or non-integer comparisons are not safe for an off-by-one change"
        if kind != "int":
            return "types that do not support the comparison"
        return None
    if isinstance(expr, ast.UnaryOp):
        if isinstance(expr.op, (ast.USub, ast.UAdd)):
            return _expr_issue(expr.operand, ann_kinds, local_kinds, test_kinds, safe_len=safe_len)
        if isinstance(expr.op, ast.Not):
            return "types that do not support the comparison"
        return None
    if isinstance(expr, ast.BinOp):
        if isinstance(expr.op, ast.Div):
            return "float or non-integer comparisons are not safe for an off-by-one change"
        left = _expr_issue(expr.left, ann_kinds, local_kinds, test_kinds, safe_len=safe_len)
        if left:
            return left
        right = _expr_issue(expr.right, ann_kinds, local_kinds, test_kinds, safe_len=safe_len)
        if right:
            return right
        kind = _static_kind(expr, ann_kinds, local_kinds)
        return _kind_issue(kind)
    if isinstance(expr, ast.Call):
        if isinstance(expr.func, ast.Name) and expr.func.id == "len":
            return None
        kind = _static_kind(expr, ann_kinds, local_kinds)
        issue = _kind_issue(kind)
        if issue:
            return issue
        for arg in expr.args:
            issue = _expr_issue(arg, ann_kinds, local_kinds, test_kinds, safe_len=safe_len)
            if issue:
                return issue
        return None
    if isinstance(expr, ast.Attribute):
        return "types that do not support the comparison"
    if isinstance(expr, ast.Subscript):
        return "types that do not support the comparison"
    kind = _static_kind(expr, ann_kinds, local_kinds)
    return _kind_issue(kind)


def _has_side_effect_expr(node) -> bool:
    if node is None:
        return False
    for child in ast.walk(node):
        if isinstance(child, ast.NamedExpr):
            return True
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Name) and func.id in _SAFE_CALLS:
                continue
            return True
    return False


def _offset_one(node):
    """Return (base_node, op_char) when node is base +/- 1."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        if isinstance(node.right, ast.Constant) and type(node.right.value) is int \
                and node.right.value == 1:
            return node.left, "+" if isinstance(node.op, ast.Add) else "-"
        if isinstance(node.left, ast.Constant) and type(node.left.value) is int \
                and node.left.value == 1 and isinstance(node.op, ast.Add):
            return node.right, "+"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) \
            and isinstance(node.operand, ast.Constant) \
            and type(node.operand.value) is int and node.operand.value == 1:
        return None, "-"
    return None


def _offset_base_text(target, node):
    info = _offset_one(node)
    if info is None:
        return None
    base_node, _op = info
    if base_node is None:
        return ""
    return _node_text(target, base_node)


# ---------------------------------------------------------------------------
# Sites and candidates


def _collect_sites(func):
    parents = _parent_map(func)
    sites = []
    compares = []
    conditions = []
    for node in _walk_function(func):
        if isinstance(node, (ast.If, ast.While)):
            conditions.append(node.test)
            if isinstance(node.test, ast.Compare):
                comps = [node.test]
            else:
                comps = [n for n in ast.walk(node.test) if isinstance(n, ast.Compare)]
            for comp in comps:
                compares.append(comp)
                if len(comp.ops) != 1 or len(comp.comparators) != 1:
                    continue
                op = comp.ops[0]
                if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE,
                                       ast.Eq, ast.NotEq)):
                    continue
                if isinstance(node, ast.If):
                    sites.append({
                        "kind": "guard", "stmt": node, "comparison": comp,
                        "op": type(op), "parents": parents,
                    })
                else:
                    sites.append({
                        "kind": "while", "stmt": node, "comparison": comp,
                        "op": type(op), "parents": parents,
                    })
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Compare):
            comp = node.value
            compares.append(comp)
            if len(comp.ops) == 1 and len(comp.comparators) == 1 \
                    and isinstance(comp.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE,
                                                 ast.Eq, ast.NotEq)):
                sites.append({
                    "kind": "return", "stmt": node, "comparison": comp,
                    "op": type(comp.ops[0]), "parents": parents,
                })
        elif isinstance(node, ast.For) and isinstance(node.iter, ast.Call) \
                and isinstance(node.iter.func, ast.Name) and node.iter.func.id == "range":
            sites.append({
                "kind": "range", "stmt": node, "call": node.iter,
                "parents": parents,
            })
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            sites.append({
                "kind": "slice", "node": node, "slice": node.slice,
                "parents": parents,
            })
    return sites, compares, conditions, parents


def _guard_relevant(site):
    stmt = site["stmt"]
    comp = site["comparison"]
    body = list(stmt.body) + list(stmt.orelse)
    subs = []
    for stmt_node in body:
        for child in ast.walk(stmt_node):
            if isinstance(child, ast.Subscript):
                subs.append(child)
    if not subs:
        return False
    operands = [comp.left, comp.comparators[0]]
    has_len = any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "len"
        for operand in operands for n in ast.walk(operand)
    )
    if has_len:
        return True
    sub_texts = []
    for sub in subs:
        if isinstance(sub.slice, ast.Slice):
            sub_texts.append(ast.unparse(sub.slice))
            sub_texts.append(ast.unparse(sub.value))
        else:
            sub_texts.append(ast.unparse(sub.slice))
            sub_texts.append(ast.unparse(sub.value))
    for operand in operands:
        txt = ast.unparse(operand)
        if any(txt == item or txt in item for item in sub_texts):
            return True
    return False


def _while_relevant(site):
    test = site["stmt"].test
    if not isinstance(test, ast.Compare):
        return False
    left = test.left
    if not isinstance(left, ast.Name):
        return False
    changed = False
    for node in _walk_function(site["stmt"]):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == left.id:
            changed = True
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id == left.id:
            changed = True
    return changed or any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "len"
        for n in ast.walk(test)
    )


def _return_relevant(site, target):
    comp = site["comparison"]
    operands = [comp.left, comp.comparators[0]]
    if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "len"
           for operand in operands for n in ast.walk(operand)):
        return True
    names = [operand.id for operand in operands if isinstance(operand, ast.Name)]
    hint = (target["name"] + " " + str(target.get("qualname", ""))).lower()
    if any(word in hint for word in ("index", "idx", "count", "limit", "valid", "bound")):
        return len(names) >= 1
    return False


def _range_args(target, call):
    args = list(call.args)
    if len(args) == 1:
        return None, args[0], None
    if len(args) in (2, 3):
        return args[0], args[1], args[2] if len(args) == 3 else None
    return None, None, None


def _slice_parts(target, sl):
    start = _node_text(target, sl.lower) if sl.lower is not None else ""
    stop = _node_text(target, sl.upper) if sl.upper is not None else ""
    step = _node_text(target, sl.step) if sl.step is not None else ""
    return start, stop, step


def _slice_text(target, sub, start, stop, step=""):
    base = _node_text(target, sub.value)
    text = f"{base}[{start}:{stop}"
    if step:
        text += f":{step}"
    text += "]"
    return text


def _candidate(target, mode, new_func, old_text, new_text, priority=0, extra=None):
    parsed = None
    try:
        parsed = _parse_func(target, new_func) if new_func else None
    except Exception as exc:
        raise CliError(
            "off-by-one repair step candidate-parse failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    return {
        "mode": mode,
        "new_func": new_func,
        "parsed": parsed,
        "from": old_text,
        "to": new_text,
        "priority": priority,
        "extra": extra or {},
    }


def _build_candidates(target, sites, parameters, ann_kinds, local_kinds, test_kinds):
    candidates = []
    for site in sites:
        kind = site["kind"]
        if kind in ("guard", "while", "return"):
            if kind == "guard" and not _guard_relevant(site):
                continue
            if kind == "while" and not _while_relevant(site):
                continue
            if kind == "return" and not _return_relevant(site, target):
                continue
            comp = site["comparison"]
            op = site["op"]
            left_text = _node_text(target, comp.left)
            right_text = _node_text(target, comp.comparators[0])
            old_text = _node_text(target, comp)
            offset_found = False
            for side in (comp.left, comp.comparators[0]):
                info = _offset_one(side)
                if info is None:
                    continue
                base_text = _offset_base_text(target, side)
                if base_text is None:
                    continue
                if side is comp.left:
                    new_cmp = f"{base_text} {_OP_SYM[op]} {right_text}"
                    new_text = base_text
                else:
                    new_cmp = f"{left_text} {_OP_SYM[op]} {base_text}"
                    new_text = base_text
                new_func = _replace_node(target, comp, new_cmp)
                if new_func:
                    candidates.append(_candidate(
                        target, "counter-compare" if kind == "while" else
                        ("guard-boundary" if kind == "guard" else "return-boundary"),
                        new_func, old_text, new_text, priority=0,
                        extra={"site": kind, "from": old_text, "to": new_cmp},
                    ))
                    offset_found = True
            if offset_found:
                continue
            if op in _OP_ALT:
                new_op = _OP_ALT[op]
                new_cmp = f"{left_text} {_OP_SYM[new_op]} {right_text}"
                new_func = _replace_node(target, comp, new_cmp)
                if new_func:
                    mode = {
                        "guard": "guard-boundary",
                        "while": "counter-compare",
                        "return": "return-boundary",
                    }[kind]
                    candidates.append(_candidate(
                        target, mode, new_func, old_text, new_cmp, priority=0,
                        extra={"site": kind, "from": old_text, "to": new_cmp},
                    ))
        elif kind == "range":
            call = site["call"]
            start_node, stop_node, step_node = _range_args(target, call)
            if stop_node is None:
                continue
            old_text = _node_text(target, call)
            start_text = _node_text(target, start_node) if start_node is not None else None
            stop_text = _node_text(target, stop_node)
            step_text = _node_text(target, step_node) if step_node is not None else None

            def make_range(s_text, e_text, st_text):
                parts = []
                if s_text is not None and s_text != "":
                    parts.append(s_text)
                parts.append(e_text)
                if st_text is not None and st_text != "":
                    parts.append(st_text)
                return "range(" + ", ".join(parts) + ")"

            def add_range_candidate(mode, new_start, new_stop, new_step, priority, extra=None):
                new_call_text = make_range(new_start, new_stop, new_step)
                new_func = _replace_node(target, call, new_call_text)
                if new_func:
                    candidates.append(_candidate(
                        target, mode, new_func, old_text, new_call_text,
                        priority=priority, extra=extra or {"site": "range"},
                    ))

            offset = _offset_one(stop_node)
            if offset is not None:
                base = _offset_base_text(target, stop_node)
                if base is not None:
                    add_range_candidate("range-stop", start_text, base, step_text, 0)
            else:
                add_range_candidate(
                    "range-stop", start_text, f"{stop_text} + 1", step_text, 1,
                )
                add_range_candidate(
                    "range-stop", start_text, f"{stop_text} - 1", step_text, 1,
                )
            # Explicit skip-first / skip-last candidates for range loops.
            seq_text = None
            if isinstance(stop_node, ast.Call) and isinstance(stop_node.func, ast.Name) \
                    and stop_node.func.id == "len" and stop_node.args:
                seq_text = _node_text(target, stop_node.args[0])
            elif isinstance(stop_node, ast.BinOp):
                inner = stop_node.left
                if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) \
                        and inner.func.id == "len" and inner.args:
                    seq_text = _node_text(target, inner.args[0])
            if seq_text is not None:
                len_text = f"len({seq_text})"
                if start_text in (None, "", "0"):
                    if stop_text in (len_text, f"{len_text} - 1"):
                        add_range_candidate("skip-first", "1", len_text, step_text, 0,
                                            {"site": "range", "skip": "first"})
                    add_range_candidate("skip-last", None, f"{len_text} - 1", step_text, 0,
                                        {"site": "range", "skip": "last"})
                elif start_text == "1":
                    add_range_candidate("skip-last", None, f"{len_text} - 1", step_text, 0,
                                        {"site": "range", "skip": "last"})
                    add_range_candidate("skip-none", None, len_text, step_text, 0)
        elif kind == "slice":
            sub = site["node"]
            sl = site["slice"]
            old_text = _node_text(target, sub)
            start, stop, step = _slice_parts(target, sl)
            base = _node_text(target, sub.value)
            if sl.upper is None and sl.lower is not None:
                if start == "1" and not step:
                    new_text = _slice_text(target, sub, "", "-1", "")
                    new_func = _replace_node(target, sub, new_text)
                    if new_func:
                        candidates.append(_candidate(
                            target, "skip-last", new_func, old_text, new_text, priority=0,
                            extra={"site": "slice", "skip": "last"},
                        ))
                    new_text = _slice_text(target, sub, "", "", "")
                    new_func = _replace_node(target, sub, new_text)
                    if new_func:
                        candidates.append(_candidate(
                            target, "skip-none", new_func, old_text, new_text, priority=2,
                            extra={"site": "slice"},
                        ))
                continue
            if sl.upper is None:
                continue
            offset = _offset_one(sl.upper)
            if offset is not None:
                base_stop = _offset_base_text(target, sl.upper)
                if base_stop is not None:
                    new_text = _slice_text(target, sub, start, base_stop, step) \
                        if base_stop != "" else f"{base}[{start}:{step if step else ''}]"
                    if base_stop == "":
                        new_text = f"{base}[{start}:{(':' + step) if step else ''}]"
                    new_func = _replace_node(target, sub, new_text)
                    if new_func:
                        candidates.append(_candidate(
                            target, "slice-end", new_func, old_text, new_text, priority=0,
                            extra={"site": "slice"},
                        ))
                        len_minus_one = (
                            isinstance(sl.upper, ast.BinOp)
                            and isinstance(sl.upper.op, ast.Sub)
                            and isinstance(sl.upper.left, ast.Call)
                            and isinstance(sl.upper.left.func, ast.Name)
                            and sl.upper.left.func.id == "len"
                            and isinstance(sl.upper.right, ast.Constant)
                            and sl.upper.right.value == 1
                        )
                        if (isinstance(sl.upper, ast.UnaryOp) or len_minus_one) \
                                and start in ("", "0") and not step:
                            skip_text = _slice_text(target, sub, "1", "", "")
                            skip_func = _replace_node(target, sub, skip_text)
                            if skip_func:
                                candidates.append(_candidate(
                                    target, "skip-first", skip_func, old_text, skip_text,
                                    priority=0,
                                    extra={"site": "slice", "skip": "first"},
                                ))
            else:
                if stop:
                    new_text = _slice_text(target, sub, start, f"{stop} + 1", step)
                    new_func = _replace_node(target, sub, new_text)
                    if new_func:
                        candidates.append(_candidate(
                            target, "slice-end", new_func, old_text, new_text, priority=1,
                            extra={"site": "slice"},
                        ))
                    new_text = _slice_text(target, sub, start, f"{stop} - 1", step)
                    new_func = _replace_node(target, sub, new_text)
                    if new_func:
                        candidates.append(_candidate(
                            target, "slice-end", new_func, old_text, new_text, priority=1,
                            extra={"site": "slice"},
                        ))
                if start in ("", "0") and stop in ("-1",) or (
                        start in ("", "0") and isinstance(sl.upper, ast.BinOp)
                        and isinstance(sl.upper.op, ast.Sub)
                        and isinstance(sl.upper.left, ast.Call)
                        and isinstance(sl.upper.left.func, ast.Name)
                        and sl.upper.left.func.id == "len"):
                    skip_text = _slice_text(target, sub, "1", "", step)
                    skip_func = _replace_node(target, sub, skip_text)
                    if skip_func:
                        candidates.append(_candidate(
                            target, "skip-first", skip_func, old_text, skip_text,
                            priority=0, extra={"site": "slice", "skip": "first"},
                        ))
                if start == "1" and not stop and not step:
                    skip_text = _slice_text(target, sub, "", "-1", "")
                    skip_func = _replace_node(target, sub, skip_text)
                    if skip_func:
                        candidates.append(_candidate(
                            target, "skip-last", skip_func, old_text, skip_text,
                            priority=0, extra={"site": "slice", "skip": "last"},
                        ))
    # Deduplicate identical edits.
    seen = set()
    unique = []
    for cand in candidates:
        if cand["new_func"] in seen:
            continue
        seen.add(cand["new_func"])
        unique.append(cand)
    return unique


# ---------------------------------------------------------------------------
# Analysis, planning, discovery


def _analyze_target(target, files, task, *, test_command, work, explicit):
    np = _np()
    node = target["node"]
    if target.get("is_async") or isinstance(node, ast.AsyncFunctionDef):
        return {"action": "refused", "reason": _refusal("function is async or not a plain function")}
    if not isinstance(node, ast.FunctionDef):
        return {"action": "refused", "reason": _refusal("function is not a plain function")}
    if target.get("is_method"):
        return {"action": "refused", "reason": _refusal("class methods are outside the off-by-one subset")}
    if node.decorator_list:
        return {"action": "refused", "reason": _refusal("function is decorated")}
    for child in _walk_function(node):
        if child is not node and isinstance(child, (ast.Lambda,)):
            return {"action": "refused", "reason": _refusal("function contains nested definitions")}
    params, defaults = _simple_params_ext(node)
    if params is None:
        return {"action": "refused", "reason": _refusal("function needs simple positional parameters")}
    examples, issues = _examples_for(target, params, defaults, files, test_command, work)
    if issues:
        return {"action": "refused", "reason": _refusal("unknown or ambiguous intent: " + issues[0])}
    sites, compares, conditions, _parents = _collect_sites(node)
    # Refusal: condition with side effects.
    for condition in conditions:
        if _has_side_effect_expr(condition):
            return {"action": "refused", "reason": _refusal("a condition with side effects")}
    for site in sites:
        if site["kind"] == "range":
            if any(_has_side_effect_expr(arg) for arg in site["call"].args):
                return {"action": "refused", "reason": _refusal("a condition with side effects")}
        elif site["kind"] == "slice":
            if _has_side_effect_expr(site["slice"].upper) \
                    or _has_side_effect_expr(site["slice"].lower):
                return {"action": "refused", "reason": _refusal("a condition with side effects")}
        elif site["kind"] == "return":
            if _has_side_effect_expr(site["comparison"]):
                return {"action": "refused", "reason": _refusal("a condition with side effects")}
    # Refusal: == / != conditions are not boundary slips.
    adjacent_sites = [s for s in sites if s["kind"] in
                      ("guard", "while", "return", "range", "slice")]
    eq_compares = [c for c in compares if c.ops and isinstance(c.ops[0], (ast.Eq, ast.NotEq))]
    if not adjacent_sites and eq_compares:
        return {"action": "refused", "reason": _refusal(
            "== / != conditions, which are not boundary slips")}
    if not sites and eq_compares:
        return {"action": "refused", "reason": _refusal(
            "== / != conditions, which are not boundary slips")}
    # Refusal: float/non-integer comparisons and unsupported operand types.
    ann_kinds, local_kinds, test_kinds = _params_setup(target, examples, params)
    type_issues = []
    for comp in compares:
        if len(comp.ops) == 1 and len(comp.comparators) == 1:
            for operand in (comp.left, comp.comparators[0]):
                issue = _expr_issue(operand, ann_kinds, local_kinds, test_kinds)
                if issue and issue not in type_issues:
                    type_issues.append(issue)
    for site in sites:
        if site["kind"] == "range":
            start_node, stop_node, step_node = _range_args(target, site["call"])
            for arg in (start_node, stop_node, step_node):
                issue = _expr_issue(arg, ann_kinds, local_kinds, test_kinds)
                if issue and issue not in type_issues:
                    type_issues.append(issue)
        elif site["kind"] == "slice":
            for bound in (site["slice"].lower, site["slice"].upper, site["slice"].step):
                issue = _expr_issue(bound, ann_kinds, local_kinds, test_kinds)
                if issue and issue not in type_issues:
                    type_issues.append(issue)
    if type_issues:
        float_issue = next((x for x in type_issues if "float" in x), None)
        return {"action": "refused", "reason": _refusal(float_issue or type_issues[0])}
    if eq_compares:
        return {"action": "refused", "reason": _refusal(
            "== / != conditions, which are not boundary slips")}
    # Filter to relevant sites.
    relevant = []
    for site in sites:
        if site["kind"] == "guard" and not _guard_relevant(site):
            continue
        if site["kind"] == "while" and not _while_relevant(site):
            continue
        if site["kind"] == "return" and not _return_relevant(site, target):
            continue
        relevant.append(site)
    if not relevant:
        return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
    candidates = _build_candidates(
        target, relevant, params, ann_kinds, local_kinds, test_kinds,
    )
    if not candidates:
        if not examples:
            return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
        return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
    if not examples:
        return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
    # Evaluate base and candidates against literal test examples.
    base_results = {}
    for key, (args, expected, _source_text) in examples.items():
        ok, value = _mr._execute(node, list(args))
        base_results[key] = _mr._matches(ok, value, expected)
    base_failures = [k for k, ok in base_results.items() if not ok]
    if not base_failures:
        return {"action": "refused", "reason": _refusal("a boundary that is already correct")}
    clean = []
    altered = []
    for cand in candidates:
        if cand["new_func"] is None or cand["parsed"] is None:
            continue
        outcomes = {}
        for key, (args, expected, _source_text) in examples.items():
            ok, value = _mr._execute(cand["parsed"], list(args))
            outcomes[key] = _mr._matches(ok, value, expected)
        pass_all = all(outcomes.values())
        fixes_failing = all(outcomes[k] for k in base_failures)
        alters_passing = any(not outcomes[k] for k, base_ok in base_results.items() if base_ok)
        if pass_all:
            clean.append(cand)
        elif fixes_failing and alters_passing:
            altered.append(cand)
    if len(clean) == 1:
        chosen = clean[0]
    elif len(clean) > 1:
        # One distinct edit can pass via several equivalent candidate routes.
        top = min(c["priority"] for c in clean)
        top_clean = [c for c in clean if c["priority"] == top]
        if len({c["new_func"] for c in top_clean}) == 1:
            chosen = top_clean[0]
        else:
            return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
    elif altered:
        return {"action": "refused", "reason": _refusal(
            "a change that alters behavior beyond the boundary")}
    else:
        return {"action": "refused", "reason": _refusal("unknown or ambiguous intent")}
    edit = _edit_from_func(target, chosen["new_func"])
    if edit is None:
        return {"action": "refused", "reason": _refusal("could not build a one-step off-by-one edit")}
    evidence = {
        "from": chosen["from"],
        "to": chosen["to"],
        "replacement": chosen["to"],
        "kind": chosen["mode"],
        "mode": chosen["mode"],
        "path": target["path"],
        "verified": True,
    }
    if chosen.get("extra"):
        for key, value in chosen["extra"].items():
            if key not in ("from", "to"):
                evidence[key] = value
        evidence["from"] = chosen["extra"].get("from", chosen["from"])
        evidence["to"] = chosen["extra"].get("to", chosen["to"])
    example_rows = [
        {"args": list(args), "expected": expected, "source": source}
        for args, expected, source in list(examples.values())[:20]
    ]
    return {
        "action": "planned", "edit": edit, "evidence": evidence,
        "mode": chosen["mode"],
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
    selected = _extract_targets(task, targets, files)

    def refuse(detail, path=None):
        result = _summary_base(step_budget, retry_budget)
        result["evidence"] = {"steps_scanned": len(files), "scan": scan,
                              "refusal_kind": _REFUSAL_KIND}
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail
            + ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if "unknown or ambiguous intent" in detail and "intent cannot be shown" not in detail:
            result["summary"] += " intent cannot be shown: expected boundary is not clear."
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": path,
                  "status": "unsupported", "reason": detail[:300]})
        return result

    if np._task_negates_repair(task):
        return refuse(_refusal("task wording negates the requested repair"))
    if not selected:
        with_sites = [
            t for t in targets
            if not t.get("is_async") and not t.get("is_method")
            and _collect_sites(t["node"])[0]
        ]
        if len(with_sites) == 1:
            selected = with_sites
        elif len(with_sites) > 1:
            return refuse(_refusal("unknown or ambiguous intent: several functions could match off-by-one repair"))
        else:
            return refuse(_refusal("unknown or ambiguous intent"))
    if len(selected) > 1:
        return refuse(
            _refusal("unknown or ambiguous intent: several functions could match off-by-one repair")
        )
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
    result["evidence"]["off_by_one"] = evidence
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target['qualname']} in {target['path']} "
            "with off-by-one."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "off-by-one",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "off-by-one"})
    return result


# ---------------------------------------------------------------------------
# Discovery


def _request_defect(task, files, targets, *, norm, line_number, requested,
                    named_files, test_command, work):
    np = _np()
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:off-by-one-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "off-by-one",
        "task": task,
        "request_path": norm,
    }
    selected = _extract_targets(task, targets, files)
    if not selected and requested:
        selected = [t for t in targets if t["qualname"] in requested or t["name"] in requested]
    if not selected:
        with_sites = [
            t for t in targets
            if not t.get("is_async") and not t.get("is_method")
            and _collect_sites(t["node"])[0]
        ]
        if len(with_sites) == 1:
            selected = with_sites
    if len(selected) != 1:
        detail = "unknown or ambiguous intent: off-by-one request must name exactly one function"
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": _refusal(detail)})
        return base
    target = selected[0]
    params, _defaults = _simple_params_ext(target["node"])
    inventory = target["data"].get("inventory") or {}
    test_entries, test_files, test_dirs = _test_files(files, test_command, work)
    base.update({
        "function": target["qualname"],
        "path": target["path"],
        "params": list(params or []),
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
        "example_count": len(evaluated.get("examples") or {}),
        "examples": list(evaluated.get("example_rows") or []),
        "observed": (
            f"single {evidence.get('mode')} change {evidence.get('from')} -> "
            f"{evidence.get('to')} passes off-by-one evidence"
        ),
        "off_by_one": evidence,
    })
    return base


def _discover_request_defects(work, files, targets, *, test_command=None):
    np = _np()
    try:
        raw = np.repo.git(work, "ls-files", "-z", "--", *_TASK_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "off-by-one repair step request-list failed for "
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
                "off-by-one repair step request-read failed for "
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
        selected = _extract_targets(task, targets, files)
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
        if target.get("is_async") or target.get("is_method"):
            continue
        if np._is_test_file(target["path"], test_files, test_dirs):
            continue
        if (target["path"], target["qualname"]) in request_keys:
            continue
        if any(d.get("path") == target["path"]
               and d.get("function") in (target["name"], target["qualname"])
               for d in defects):
            continue
        if not _collect_sites(target["node"])[0]:
            continue
        evaluated = _analyze_target(
            target, files, "", test_command=test_command, work=work, explicit=False)
        if evaluated["action"] != "planned":
            continue
        evidence = evaluated["evidence"]
        inventory = target["data"].get("inventory") or {}
        task = (
            f"Fix the off-by-one boundary in {target['qualname']}() "
            f"so it uses {evidence['to']}."
        )
        defects.append({
            "id": f"{target['path']}:{target['node'].lineno}:{target['qualname']}",
            "function": target["qualname"],
            "path": target["path"],
            "line": target["node"].lineno,
            "params": list((_simple_params_ext(target["node"])[0] or [])),
            "current_expression": evidence.get("from", ""),
            "selected_tests": np._related_tests(
                files, target["name"], target["path"], test_files, test_dirs),
            "source_sha256": inventory.get("sha256"),
            "example_count": len(evaluated.get("examples") or {}),
            "examples": list(evaluated.get("example_rows") or []),
            "evidence_kind": "off-by-one",
            "task": task,
            "observed": (
                f"single {evidence.get('mode')} change {evidence.get('from')} -> "
                f"{evidence.get('to')} passes off-by-one evidence"
            ),
            "off_by_one": evidence,
        })
    result["defects"] = defects
    return result
