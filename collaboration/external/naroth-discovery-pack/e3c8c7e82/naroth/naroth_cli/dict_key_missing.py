"""Bounded dict-key-missing repair planner.

Repairs one direct ``mapping[key]`` read when the default is known from local
code: a membership guard with a constant/parameter fallback, a loop accumulator
default of 0, a ``default`` parameter, or the same patterns inside a locked
cache-class method.  Refusals use ``dict-key-missing-refused``.  Repository code
is never executed; plain functions are checked with a bounded AST interpreter.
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
    r"\bdict[- ]key[- ]missing\b|\bmissing\s+(?:dict\s+)?keys?\b"
    r"|\bdict\s+keys?\b|\bdict\s+read\b|\bkey\s+missing\b"
    r"|\bmissing\s+dict\s+entry\b|\bmissing\s+entry\b|\bKeyError\b"
    r"|\bkey\s+error\b|\babsent\s+keys?\b|\bdictionary\s+keys?\b"
    r"|\bkey\s+(?:access|lookup|read)\b|\bdict\s+access\b"
    r"|\bunsafe\s+dict\b|\bmissing\s+dict\s+lookup\b",
    re.I,
)
_REFUSAL_KIND = "dict-key-missing-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")
_DICT_NAMES = {"dict", "Dict", "Mapping", "MutableMapping", "Any", "object", "Optional", "Union"}


def request(task: str) -> bool:
    text = str(task or "")
    if re.search(r"\bdict[- ]get[- ]default\b|\bget\s+default\b", text, re.I):
        return False
    return bool(_TASK_RE.search(text))


def _np():
    from . import native_planner
    return native_planner


def _refusal(reason: str) -> str:
    return reason + "; refusing dict-key-missing repair"


def _source(target: dict, node) -> str:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = np._byte_offsets(text, node)
    return raw[start:end].decode("utf-8")


def _func_source(target: dict) -> str:
    return _source(target, target["node"])


def _stmt_indent(target: dict, node) -> str:
    line = target["data"]["text"].splitlines()[node.lineno - 1]
    return line[: len(line) - len(line.lstrip(" \t"))]


def _parse_func(target: dict, new_func: str):
    text = new_func
    if target.get("is_method"):
        text = textwrap.dedent(text)
    else:
        text = textwrap.dedent(text)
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


def _replace_read(target: dict, read, new_expr: str):
    return _replace_region(target, read, read, new_expr)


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
# Target and type helpers


def _simple_params_ext(node):
    """Positional names, allowing simple defaults, excluding self for methods."""
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return None, None
    names = [arg.arg for arg in args.args]
    defaults = [None] * (len(names) - len(args.defaults)) + list(args.defaults)
    if not names:
        return None, None
    if names and names[0] in ("self", "cls") and isinstance(node, ast.FunctionDef):
        # Methods are flagged separately by the caller; this fallback allows self.
        pass
    return names, defaults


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


def _function_getitem_default(method: ast.FunctionDef) -> bool:
    body = method.body
    for node in ast.walk(method):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            return True
        if isinstance(node, ast.Try):
            return True
        if isinstance(node, ast.If):
            # An explicit fallback branch is a default of its own.
            for branch in (node.body, node.orelse):
                if any(isinstance(item, ast.Return) for item in branch):
                    return True
    returns = [n for n in ast.walk(method) if isinstance(n, ast.Return)]
    if len(returns) > 1:
        return True
    for ret in returns:
        if ret.value is None or isinstance(ret.value, (ast.Constant, ast.IfExp,
                                                       ast.List, ast.Dict, ast.Tuple)):
            return True
    return False


def _class_info(files):
    classes = {}
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            getitem = None
            for stmt in node.body:
                if isinstance(stmt, ast.FunctionDef) and stmt.name == "__getitem__":
                    getitem = stmt
                    break
            bases = []
            for base in node.bases:
                if isinstance(base, ast.Name):
                    bases.append(base.id)
                elif isinstance(base, ast.Attribute):
                    bases.append(base.attr)
            info = {
                "name": node.name,
                "path": path,
                "node": node,
                "is_dict_subclass": any(base in ("dict", "Dict", "OrderedDict", "defaultdict") for base in bases),
                "has_getitem": getitem is not None,
                "getitem_default": bool(getitem is not None and _function_getitem_default(getitem)),
            }
            classes.setdefault(node.name, []).append(info)
    return classes


def _all_targets(files, classes_by_path=None):
    np = _np()
    targets = []
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for stmt in tree.body:
            if isinstance(stmt, ast.FunctionDef):
                targets.append({
                    "path": path, "node": stmt, "data": data, "name": stmt.name,
                    "qualname": stmt.name, "is_method": False, "class_node": None,
                })
            elif isinstance(stmt, ast.AsyncFunctionDef):
                targets.append({
                    "path": path, "node": stmt, "data": data, "name": stmt.name,
                    "qualname": stmt.name, "is_method": False, "class_node": None,
                    "is_async": True,
                })
            elif isinstance(stmt, ast.ClassDef):
                for child in stmt.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        targets.append({
                            "path": path, "node": child, "data": data, "name": child.name,
                            "qualname": f"{stmt.name}.{child.name}",
                            "is_method": True, "class_node": stmt,
                            "is_async": isinstance(child, ast.AsyncFunctionDef),
                        })
    return targets


def _extract_targets(task: str, targets, files) -> tuple[list[dict], str]:
    matched = []
    qualnames = [t["qualname"] for t in targets if "." in t["qualname"]]
    for target in targets:
        q = target["qualname"]
        name = target["name"]
        hit = False
        if "." in q:
            if re.search(rf"(?<![A-Za-z0-9_.]){re.escape(q)}(?![A-Za-z0-9_])", task):
                hit = True
                # A qualified mention should not also select the same bare name.
            if not hit and re.search(
                    rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(", task):
                # Only accept the bare method name if no other qualified target uses it.
                same_name = [t for t in targets if t["name"] == name]
                if len(same_name) == 1 and not any(
                        re.search(rf"(?<![A-Za-z0-9_.]){re.escape(qual)}(?![A-Za-z0-9_])", task)
                        for qual in qualnames if qual != q):
                    hit = True
        else:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(", task):
                hit = True
            elif re.search(
                    rf"\b(?:def|function|func|method)\s+{re.escape(name)}\b", task, re.I):
                hit = True
            elif re.search(
                    rf"\b(?:fix|repair|correct|update|change|edit|make)\s+(?:the\s+)?{re.escape(name)}\b",
                    task, re.I):
                hit = True
        if hit:
            matched.append(target)
    # Deduplicate by qualname
    seen = set()
    unique = []
    for item in matched:
        if item["qualname"] in seen:
            continue
        seen.add(item["qualname"])
        unique.append(item)
    if len(unique) > 1:
        # If a qualified target is selected, drop bare-method duplicates of it.
        qualified = [t for t in unique if "." in t["qualname"]]
        if qualified:
            quals = {t["qualname"] for t in qualified}
            unique = [t for t in unique if "." in t["qualname"] or all(
                t["name"] != q.split(".")[-1] for q in quals)]
    return unique, ""


def _target_reads(node):
    reads = []

    def walk(n):
        if n is not node and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load):
            reads.append(n)
        for child in ast.iter_child_nodes(n):
            walk(child)

    walk(node)
    return reads


def _parent_map(node):
    parents = {}
    for parent in ast.walk(node):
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


def _stmt_ancestor(node, parents):
    parent = parents.get(node)
    while parent is not None:
        if isinstance(parent, ast.stmt):
            return parent
        parent = parents.get(parent)
    return None


def _assignment_target_names(node):
    names = set()
    if isinstance(node, ast.Assign):
        for target in node.targets:
            for child in ast.walk(target):
                if isinstance(child, ast.Name):
                    names.add(child.id)
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        for child in ast.walk(node.target):
            if isinstance(child, ast.Name):
                names.add(child.id)
    elif isinstance(node, ast.For):
        for child in ast.walk(node.target):
            if isinstance(child, ast.Name):
                names.add(child.id)
    return names


def _assigned_after(node, position):
    after = set()
    target_node = node

    def walk(n):
        if n is not target_node and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For)):
            if (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)) > position:
                after.update(_assignment_target_names(n))
        for child in ast.iter_child_nodes(n):
            walk(child)

    walk(node)
    return after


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


def _target_in_test_call(call: ast.Call, target: dict):
    func = call.func
    if target["is_method"]:
        return isinstance(func, ast.Attribute) and func.attr == target["name"]
    return isinstance(func, ast.Name) and func.id == target["name"]


def _test_var_class_types(test_entries, class_map):
    types = {}
    for _path, data in test_entries:
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                value = node.value
                if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in class_map:
                    types[node.targets[0].id] = value.func.id
    return types


def _arg_class_name(arg, test_var_types, class_map):
    if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name):
        return arg.func.id if arg.func.id in class_map else "__custom__"
    if isinstance(arg, ast.Name) and arg.id in test_var_types:
        return test_var_types[arg.id]
    if isinstance(arg, ast.Name) and arg.id in ("True", "False", "None"):
        return None
    return None


def _mapping_type(target, mapping_node, files, class_map, test_entries, params, defaults):
    """Return (kind, class_info_or_name). kind in dict/custom/override/dictish."""
    np = _np()
    func = target["node"]
    args = func.args.args
    ann_by_name = {}

    def collect_args(fn_node):
        arg_nodes = list(getattr(fn_node.args, "args", []))
        # Defaults belong to the trailing args.
        for idx, arg in enumerate(arg_nodes):
            if arg.annotation is not None:
                ann_by_name[arg.arg] = arg.annotation

    collect_args(func)
    mapping_name = mapping_node.id if isinstance(mapping_node, ast.Name) else None
    attr_name = mapping_node.attr if isinstance(mapping_node, ast.Attribute) else None

    # Annotation evidence.
    if mapping_name and mapping_name in ann_by_name:
        ann_names = _annotation_names(ann_by_name[mapping_name])
        class_hits = [class_map[n] for n in ann_names if n in class_map]
        if class_hits:
            info = class_hits[0][0]
            if info["getitem_default"]:
                return "override", info
            return "custom", info
        if ann_names and not (ann_names & _DICT_NAMES):
            return "custom", {"name": "annotation:" + ",".join(sorted(ann_names))}
        return "dict", None

    # Direct self mapping in a class that overrides __getitem__.
    if mapping_name == "self" and target.get("class_node") is not None:
        cname = target["class_node"].name
        if cname in class_map:
            info = class_map[cname][0]
            if info["has_getitem"]:
                return ("override" if info["getitem_default"] else "custom"), info

    # Local assignment to the mapping variable.
    if mapping_name:
        local_assign = None
        for node in ast.walk(func):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                names = _assignment_target_names(node)
                if mapping_name in names:
                    local_assign = node
        if local_assign is not None:
            rhs = local_assign.value if hasattr(local_assign, "value") else None
            if isinstance(rhs, ast.Dict) or (
                    isinstance(rhs, ast.Call) and isinstance(rhs.func, ast.Name)
                    and rhs.func.id in ("dict", "defaultdict")):
                return "dict", None
            if isinstance(rhs, ast.Call) and isinstance(rhs.func, ast.Name):
                cname = rhs.func.id
                if cname in class_map:
                    info = class_map[cname][0]
                    if info["getitem_default"]:
                        return "override", info
                    return "custom", info
                if cname != "dict":
                    return "custom", {"name": cname}
            if isinstance(rhs, ast.Subscript):
                return "custom", {"name": "subscript-expression"}
            if isinstance(rhs, ast.Name) and rhs.id in ann_by_name:
                pass
            elif rhs is not None and not isinstance(rhs, ast.Dict):
                # A name that is another parameter or a computed value: keep
                # checking parameter/test evidence before giving up.
                pass
        if local_assign is None and mapping_name not in [a.arg for a in args]:
            # Local mapping not built in this function: only accept a clear
            # test evidence or a previous parameter alias.
            pass

    # Attribute in a class: inspect assignments and annotations in the class.
    if attr_name and target.get("class_node") is not None:
        cls = target["class_node"]
        found_assign = False
        for node in ast.walk(cls):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if (isinstance(t, ast.Attribute) and t.attr == attr_name
                            and isinstance(t.value, ast.Name) and t.value.id == "self"):
                        found_assign = True
                        rhs = node.value
                        if isinstance(rhs, ast.Dict) or (
                                isinstance(rhs, ast.Call) and isinstance(rhs.func, ast.Name)
                                and rhs.func.id in ("dict", "defaultdict")):
                            return "dict", None
                        if isinstance(rhs, ast.Call) and isinstance(rhs.func, ast.Name):
                            cname = rhs.func.id
                            if cname in class_map:
                                info = class_map[cname][0]
                                if info["getitem_default"]:
                                    return "override", info
                                return "custom", info
                            if cname != "dict":
                                return "custom", {"name": cname}
                        if isinstance(rhs, ast.Name) and rhs.id in class_map:
                            info = class_map[rhs.id][0]
                            if info["getitem_default"]:
                                return "override", info
                            return "custom", info
            elif isinstance(node, ast.AnnAssign):
                t = node.target
                if (isinstance(t, ast.Attribute) and t.attr == attr_name
                        and isinstance(t.value, ast.Name) and t.value.id == "self"):
                    found_assign = True
                    ann = _annotation_names(node.annotation)
                    class_hits = [class_map[n] for n in ann if n in class_map]
                    if class_hits:
                        info = class_hits[0][0]
                        if info["getitem_default"]:
                            return "override", info
                        return "custom", info
                    if ann and not (ann & _DICT_NAMES):
                        return "custom", {"name": "annotation:" + ",".join(sorted(ann))}
                    return "dict", None
        # No explicit init assignment: still dict-ish unless class overrides self.
        return "dict", None

    # Test call argument evidence.
    test_vars = _test_var_class_types(test_entries, class_map)
    call_params = params
    if target["is_method"]:
        # Method parameters exclude self.
        call_params = params[1:] if params and params[0] in ("self", "cls") else params
    try:
        param_index = call_params.index(mapping_name) if mapping_name in call_params else None
    except ValueError:
        param_index = None
    if param_index is not None:
        for _path, data in test_entries:
            tree = data.get("tree")
            if tree is None:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not _target_in_test_call(node, target):
                    continue
                if node.keywords:
                    continue
                args = list(node.args)
                if target["is_method"] and len(args) == len(call_params) + 1:
                    # Possibly unbound Class.method(instance, key).
                    args = args[1:]
                if param_index >= len(args):
                    continue
                arg = args[param_index]
                if not isinstance(arg, ast.Starred):
                    if isinstance(arg, ast.Dict) and mapping_name is not None:
                        return "dict", None
                cname = _arg_class_name(arg, test_vars, class_map)
                if cname == "__custom__":
                    return "custom", {"name": "test-argument"}
                if cname and cname in class_map:
                    info = class_map[cname][0]
                    if info["getitem_default"]:
                        return "override", info
                    return "custom", info

    return "dict", None


# ---------------------------------------------------------------------------
# Test examples


def _literal_value(node, source="<unknown>"):
    try:
        value = ast.literal_eval(node)
        _mr._bounded(value)
        return value
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError) as exc:
        probe_skips.record("dict-key literal", source, node, exc)
        return _UNSET_VALUE


_UNSET_VALUE = object()


def _examples_for(target, params, defaults, files, test_command, work, issues):
    np = _np()
    test_entries, test_files, test_dirs = _test_files(files, test_command, work)
    examples = {}
    call_params = params[1:] if target["is_method"] and params and params[0] in ("self", "cls") else params
    default_nodes = defaults[1:] if target["is_method"] and defaults else defaults
    default_values = []
    for node in default_nodes:
        if node is None:
            default_values.append(_mr._literal_ast(None))  # placeholder sentinel
            default_values[-1] = ("required", None)
        else:
            try:
                default_values.append(("value", ast.literal_eval(node)))
            except Exception as exc:
                raise CliError(
                    "dict-key-missing repair step default-parse failed for "
                    f"{target.get('path')}: {type(exc).__name__}: {exc}"
                ) from exc

    def match_call(call_node, path):
        if not isinstance(call_node, ast.Call):
            return None
        if target["is_method"]:
            if not (isinstance(call_node.func, ast.Attribute) and call_node.func.attr == target["name"]):
                return None
        else:
            if not (isinstance(call_node.func, ast.Name) and call_node.func.id == target["name"]):
                return None
        if call_node.keywords:
            return None
        args = list(call_node.args)
        if target["is_method"] and len(args) == len(call_params) + 1:
            # Treat unbound Class.method(obj, key, ...) calls.
            first = args[0]
            if isinstance(first, ast.Name) and first.id in ("self", "cls", "cache", "obj", "mapping"):
                args = args[1:]
        if len(args) > len(call_params):
            return None
        values = []
        for idx, arg in enumerate(args):
            if isinstance(arg, ast.Starred):
                return None
            val = _literal_value(arg, path)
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

    def store_example(args, expected, source):
        clean_args = tuple(args)
        for existing_args, existing_expected, _existing_source in examples.values():
            if existing_args == clean_args:
                if existing_expected != expected:
                    return
                return
        if len(examples) >= 20:
            return
        key = (repr(clean_args), repr(expected))
        examples[key] = (clean_args, expected, source)

    def record(call_node, expected_node, path):
        args = match_call(call_node, path)
        if args is None:
            return
        expected = _literal_value(expected_node, path)
        if expected is _UNSET_VALUE:
            return
        store_example(args, expected, f"repository:{path}")

    for path, data in test_entries:
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and not node.keywords:
                callee = np._call_name(node.func)
                if callee == "assertEqual" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                elif callee in ("assertIs", "assertIsNone", "assertIsNotNone"):
                    if callee == "assertIs" and len(node.args) == 2:
                        record(node.args[0], node.args[1], path)
                        record(node.args[1], node.args[0], path)
                    elif callee in ("assertIsNone", "assertIsNotNone") and len(node.args) == 1:
                        value = None if callee == "assertIsNone" else object()
                        if callee == "assertIsNone":
                            record(node.args[0], ast.Constant(value=None), path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 \
                        and isinstance(node.test.ops[0], ast.Eq):
                    record(node.test.left, node.test.comparators[0], path)
                    record(node.test.comparators[0], node.test.left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
    return examples, test_entries


def _test_expects_keyerror(files, test_command, work, target) -> bool:
    for _path, text in _test_source_texts(files, test_command, work, target["name"]):
        if "KeyError" not in text:
            continue
        if target["name"] not in text:
            continue
        lines = text.splitlines()
        for idx, line in enumerate(lines):
            if "KeyError" in line and ("assertRaises" in line or "assertRaisesRegex" in line):
                window = "\n".join(lines[max(0, idx - 1): idx + 4])
                if target["name"] in window or "assertRaises" in line and target["name"] in line:
                    return True
            if "with self.assertRaises(KeyError" in line or "with self.assertRaises(KeyError" in line.replace(" ", ""):
                window = "\n".join(lines[idx: idx + 4])
                if target["name"] in window:
                    return True
    return False


def _call_builtin_keyerror_in_tests(files, test_command, work, target) -> bool:
    test_entries, _tf, _td = _test_files(files, test_command, work)
    for _path, data in test_entries:
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            callee = _np()._call_name(node.func)
            if callee not in ("assertRaises", "assertRaisesRegex"):
                continue
            args = list(node.args)
            if not args:
                continue
            if isinstance(args[0], ast.Name) and args[0].id == "KeyError":
                rest = args[1:]
                if rest and isinstance(rest[0], ast.Name) and rest[0].id == target["name"]:
                    return True
                if rest and isinstance(rest[0], ast.Attribute) and rest[0].attr == target["name"]:
                    return True
            # with self.assertRaises(KeyError): target(...)
            if isinstance(args[0], ast.Call):
                pass
        for node in ast.walk(tree):
            if isinstance(node, ast.With):
                for item in node.items:
                    expr = item.context_expr
                    if isinstance(expr, ast.Call) and _np()._call_name(expr.func) in (
                            "assertRaises", "assertRaisesRegex"):
                        if expr.args and isinstance(expr.args[0], ast.Name) and expr.args[0].id == "KeyError":
                            for child in ast.walk(node):
                                if isinstance(child, ast.Call) and _target_in_test_call(child, target):
                                    return True
    return False


# ---------------------------------------------------------------------------
# Pattern helpers


def _membership_condition(test, key_text, base_text):
    """Return 'in'/'not-in' when test compares key_text in/not in base_text."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = _membership_condition(test.operand, key_text, base_text)
        if inner == "in":
            return "not-in"
        if inner == "not-in":
            return "in"
        return None
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        op = test.ops[0]
        if not isinstance(op, (ast.In, ast.NotIn)):
            return None
        left = ast.unparse(test.left)
        right = ast.unparse(test.comparators[0])
        if left == key_text and right == base_text:
            return "in" if isinstance(op, ast.In) else "not-in"
    return None


def _expr_text(target, node):
    return _source(target, node).strip()


def _simple_default_allowed(node, params, param_defaults):
    """Classify a default expression and report refusal reason if unsafe."""
    if isinstance(node, ast.Constant):
        return "constant"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        if isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float):
            return "constant"
        return "unsafe"
    if isinstance(node, ast.Tuple) and all(isinstance(e, ast.Constant) for e in node.elts):
        return "constant"
    if isinstance(node, ast.Name) and node.id in params:
        if node.id == "default":
            # A mutable/callable default parameter is computed once at def time.
            default_node = param_defaults.get(node.id)
            if default_node is not None:
                if isinstance(default_node, (ast.List, ast.Dict, ast.Set, ast.Call,
                                              ast.ListComp, ast.SetComp, ast.DictComp,
                                              ast.GeneratorExp, ast.Lambda)):
                    return "param_unsafe"
            return "parameter"
        return "name"
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.Call, ast.JoinedStr,
                         ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
                         ast.Lambda, ast.BinOp, ast.Subscript, ast.Attribute)):
        return "unsafe"
    return "name" if isinstance(node, ast.Name) else "unsafe"


def _read_key_base(target, read):
    base_node = read.value
    key_node = read.slice
    if isinstance(key_node, ast.Slice):
        return None, None, None, None
    base_text = _expr_text(target, base_node)
    key_text = _expr_text(target, key_node)
    return base_node, key_node, base_text, key_text


def _validate_key_is_plain(target, read, func, params):
    base_node, key_node, _bt, _kt = _read_key_base(target, read)
    if base_node is None:
        return _refusal("key slice reads are not supported")
    if not isinstance(key_node, (ast.Name, ast.Constant)):
        return _refusal("the key is built from user input and the miss must raise")
    if isinstance(key_node, ast.Name) and key_node.id not in params:
        # Local key assigned in the function: must be a simple parameter/constant alias.
        assigned = None
        for node in ast.walk(func):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                names = _assignment_target_names(node)
                if key_node.id in names:
                    assigned = node
        if assigned is not None:
            rhs = assigned.value if hasattr(assigned, "value") else None
            if isinstance(rhs, ast.Name) and rhs.id in params:
                pass
            elif isinstance(rhs, ast.Constant):
                pass
            else:
                return _refusal("the key is built from user input and the miss must raise")
    return None


def _explicit_guard_present(func, params):
    """True when a prior key-not-in guard raises before a direct read."""
    for stmt in func.body:
        if not isinstance(stmt, ast.If):
            continue
        if not isinstance(stmt.test, ast.Compare):
            continue
        if len(stmt.test.ops) != 1 or len(stmt.test.comparators) != 1:
            continue
        op = stmt.test.ops[0]
        if not isinstance(op, ast.NotIn):
            continue
        if not any(isinstance(node, ast.Raise) for node in ast.walk(stmt)):
            continue
        return True
    # Also handle `if key in d: ... else: raise`
    for stmt in func.body:
        if isinstance(stmt, ast.If) and stmt.orelse:
            if any(isinstance(node, ast.Raise) for node in ast.walk(stmt)):
                return True
    return False


def _find_loop_context(func, read, parents):
    parent = parents.get(read)
    loop = None
    while parent is not None:
        if isinstance(parent, (ast.For, ast.While)):
            loop = parent
            break
        parent = parents.get(parent)
    if loop is None:
        return None
    # Find an accumulator assigned sequentially in the loop body and initialized to 0.
    acc_names = set()
    for node in ast.walk(loop):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            acc_names.add(node.target.id)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if any(isinstance(n, ast.Subscript) for n in ast.walk(node.value)):
                acc_names.add(node.targets[0].id)
    init_zero = set()
    for stmt in func.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if isinstance(stmt.value, ast.Constant) and stmt.value.value == 0:
                init_zero.add(stmt.targets[0].id)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            if isinstance(stmt.value, ast.Constant) and stmt.value.value == 0:
                init_zero.add(stmt.target.id)
    common = acc_names & init_zero
    if common:
        return {"loop": loop, "acc": sorted(common)[0]}
    return {"loop": loop, "acc": None}


def _find_with_context(read, parents):
    parent = parents.get(read)
    withs = []
    while parent is not None:
        if isinstance(parent, ast.With):
            withs.append(parent)
        parent = parents.get(parent)
    return withs[-1] if withs else None


def _block_contains_read(block, read):
    for stmt in block:
        for n in ast.walk(stmt):
            if n is read:
                return True
    return False


def _default_from_fallback(target, fallback_node, params, param_defaults):
    if fallback_node is None:
        return None, _refusal("default value cannot be shown from the code")
    cls = _simple_default_allowed(fallback_node, params, param_defaults)
    if cls in ("constant", "parameter"):
        return _expr_text(target, fallback_node), cls
    if cls == "param_unsafe" or cls == "unsafe":
        return None, _refusal("the default value would be computed once instead of per call")
    return None, _refusal("default value cannot be shown from the code")


def _candidate(target, mode, new_func, old_read, new_expr, default_text, default_source, extra=None):
    parsed = None
    try:
        parsed = _parse_func(target, new_func) if new_func else None
    except Exception as exc:
        raise CliError(
            "dict-key-missing repair step candidate-parse failed for "
            f"{target.get('path')}: {type(exc).__name__}: {exc}"
        ) from exc
    return {
        "mode": mode,
        "new_func": new_func,
        "parsed": parsed,
        "old_read": old_read,
        "new_expr": new_expr,
        "default": default_text,
        "default_source": default_source,
        "extra": extra or {},
    }


def _build_pattern_candidates(target, func, params, param_defaults, files, test_command,
                              work, class_map, test_entries):
    """Return (candidates, refusal_reason_or_None)."""
    np = _np()
    reads = _target_reads(func)
    if not reads:
        return [], None
    read = reads[0]
    base_node, key_node, base_text, key_text = _read_key_base(target, read)
    if base_node is None:
        return [], None
    parents = _parent_map(func)
    all_read_text = _expr_text(target, read)
    loop_ctx = _find_loop_context(func, read, parents)
    with_ctx = _find_with_context(read, parents)
    method = bool(target.get("is_method"))
    read_stmt = _stmt_ancestor(read, parents)
    # Choose the block containing the statement with the read.
    parent_stmt = parents.get(read_stmt) if read_stmt is not None else None
    block = None
    if parent_stmt is not None:
        for field in ("body", "orelse", "finalbody"):
            value = getattr(parent_stmt, field, None)
            if isinstance(value, list) and read_stmt in value:
                block = value

    def block_for_stmt(stmt):
        p = parents.get(stmt)
        if p is None:
            return func.body
        for field in ("body", "orelse", "finalbody"):
            value = getattr(p, field, None)
            if isinstance(value, list) and stmt in value:
                return value
        return func.body

    def statement_index(block_list, stmt):
        try:
            return block_list.index(stmt)
        except Exception as exc:
            raise CliError(
                "dict-key-missing repair step statement-index failed for "
                f"{target.get('path')}: {type(exc).__name__}: {exc}"
            ) from exc

    candidates = []
    refused = None
    param_defaults_by_name = {name: param_defaults[idx] for idx, name in enumerate(params)}
    # Look for simple guard patterns in the block, and one level inside With.
    candidate_blocks = [func.body]
    if read_stmt is not None:
        block = block_for_stmt(read_stmt)
        candidate_blocks.append(block)
        # Include blocks that contain an ancestor statement (guards, loops).
        ancestor = read_stmt
        while ancestor is not None:
            parent_stmt2 = parents.get(ancestor)
            if parent_stmt2 is None:
                break
            for field in ("body", "orelse", "finalbody"):
                value = getattr(parent_stmt2, field, None)
                if isinstance(value, list) and ancestor in value:
                    candidate_blocks.append(value)
            ancestor = parent_stmt2
    if with_ctx is not None:
        candidate_blocks.append(with_ctx.body)
    seen_blocks = set()
    unique_blocks = []
    for b in candidate_blocks:
        if id(b) not in seen_blocks:
            seen_blocks.add(id(b))
            unique_blocks.append(b)

    for block_list in unique_blocks:
        for idx, stmt in enumerate(block_list):
            if isinstance(stmt, ast.If):
                cond_kind = _membership_condition(stmt.test, key_text, base_text)
                # Determine the read inside/near this guard.
                guard_read = None
                for n in ast.walk(stmt):
                    if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load):
                        bt = _expr_text(target, n.value)
                        kt = _expr_text(target, n.slice)
                        if bt == base_text and kt == key_text:
                            guard_read = n
                            break
                # P2: guard-before-read
                if cond_kind == "in" and guard_read is not None and len(stmt.body) == 1:
                    body_stmt = stmt.body[0]
                    # if key in d: return d[key] [else/next return const]
                    if isinstance(body_stmt, ast.Return) and isinstance(body_stmt.value, ast.Subscript):
                        fallback_node = None
                        fallback_stmt = None
                        if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.Return):
                            fallback_node = stmt.orelse[0].value
                            fallback_stmt = stmt.orelse[0]
                        elif idx + 1 < len(block_list) and isinstance(block_list[idx + 1], ast.Return):
                            fallback_node = block_list[idx + 1].value
                            fallback_stmt = block_list[idx + 1]
                        if fallback_node is not None:
                            default_text, dsrc = _default_from_fallback(
                                target, fallback_node, params, param_defaults_by_name)
                            if default_text is None:
                                refused = dsrc
                                continue
                            new_expr = f"{base_text}.get({key_text}, {default_text})"
                            replacement = f"return {new_expr}"
                            new_func = _replace_region(target, stmt, fallback_stmt, replacement)
                            if new_func:
                                candidates.append(_candidate(
                                    target, "guard-return-fold", new_func, all_read_text,
                                    new_expr, default_text, dsrc,
                                    {"with_lock": with_ctx is not None},
                                ))
                    # if key in d: value = d[key]\nelse: value = const
                    elif isinstance(body_stmt, ast.Assign) and len(body_stmt.targets) == 1 \
                            and isinstance(body_stmt.targets[0], ast.Name) \
                            and isinstance(body_stmt.value, ast.Subscript):
                        var = body_stmt.targets[0].id
                        fallback_node = None
                        if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.Assign) \
                                and len(stmt.orelse[0].targets) == 1 \
                                and isinstance(stmt.orelse[0].targets[0], ast.Name) \
                                and stmt.orelse[0].targets[0].id == var:
                            fallback_node = stmt.orelse[0].value
                        elif idx + 1 < len(block_list) and isinstance(block_list[idx + 1], ast.Assign) \
                                and len(block_list[idx + 1].targets) == 1 \
                                and isinstance(block_list[idx + 1].targets[0], ast.Name) \
                                and block_list[idx + 1].targets[0].id == var:
                            fallback_node = block_list[idx + 1].value
                        if fallback_node is not None:
                            default_text, dsrc = _default_from_fallback(
                                target, fallback_node, params, param_defaults_by_name)
                            if default_text is None:
                                refused = dsrc
                                continue
                            new_expr = f"{base_text}.get({key_text}, {default_text})"
                            last_stmt = stmt
                            if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.Assign):
                                last_stmt = stmt.orelse[0]
                            elif idx + 1 < len(block_list) and isinstance(block_list[idx + 1], ast.Assign):
                                last_stmt = block_list[idx + 1]
                            new_func = _replace_region(target, stmt, last_stmt,
                                                       f"{var} = {new_expr}")
                            if new_func:
                                candidates.append(_candidate(
                                    target, "guard-assign-fold", new_func, all_read_text,
                                    new_expr, default_text, dsrc,
                                    {"var": var, "with_lock": with_ctx is not None},
                                ))
                    # loop guard: if key in item: total += item[key]
                    elif isinstance(body_stmt, ast.AugAssign) and isinstance(body_stmt.target, ast.Name) \
                            and isinstance(body_stmt.value, ast.Subscript):
                        if loop_ctx is not None:
                            default_text = "0"
                            new_expr = f"{base_text}.get({key_text}, 0)"
                            stmt_src = f"{body_stmt.target.id} {ast.unparse(body_stmt.op)} {new_expr}"
                            new_func = _replace_region(target, stmt, stmt, stmt_src)
                            if new_func:
                                candidates.append(_candidate(
                                    target, "loop-guard-fold", new_func, all_read_text,
                                    new_expr, default_text, "loop-accumulator",
                                ))
                    # read-before-guard inside/no inside membership:
                # P1: read-before-guard in this block
                if cond_kind == "in" and idx > 0:
                    prev = block_list[idx - 1]
                    prev_var = None
                    if isinstance(prev, ast.Assign) and len(prev.targets) == 1 \
                            and isinstance(prev.targets[0], ast.Name) \
                            and isinstance(prev.value, ast.Subscript):
                        bt = _expr_text(target, prev.value.value)
                        kt = _expr_text(target, prev.value.slice)
                        if bt == base_text and kt == key_text:
                            prev_var = prev.targets[0].id
                    if prev_var is not None:
                        body_uses = (
                            len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Return)
                            and isinstance(stmt.body[0].value, ast.Name)
                            and stmt.body[0].value.id == prev_var
                        )
                        if body_uses:
                            fallback_node = None
                            fallback_stmt = None
                            if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.Return):
                                fallback_node = stmt.orelse[0].value
                                fallback_stmt = stmt.orelse[0]
                            elif idx + 1 < len(block_list) and isinstance(block_list[idx + 1], ast.Return):
                                fallback_node = block_list[idx + 1].value
                                fallback_stmt = block_list[idx + 1]
                            if fallback_node is not None:
                                default_text, dsrc = _default_from_fallback(
                                    target, fallback_node, params, param_defaults_by_name)
                                if default_text is None:
                                    refused = dsrc
                                    continue
                                new_expr = f"{base_text}.get({key_text}, {default_text})"
                                new_func = _replace_region(
                                    target, prev, fallback_stmt, f"return {new_expr}")
                                if new_func:
                                    candidates.append(_candidate(
                                        target, "read-before-guard-fold", new_func,
                                        all_read_text, new_expr, default_text, dsrc,
                                        {"with_lock": with_ctx is not None},
                                    ))
                # `if key not in d: return default` followed by read return
                if cond_kind == "not-in" and idx + 1 < len(block_list):
                    fallback_stmt = block_list[idx + 1]
                    if len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Return) \
                            and isinstance(fallback_stmt, ast.Return) \
                            and isinstance(fallback_stmt.value, ast.Subscript):
                        fallback_node = stmt.body[0].value
                        default_text, dsrc = _default_from_fallback(
                            target, fallback_node, params, param_defaults_by_name)
                        if default_text is None:
                            refused = dsrc
                            continue
                        new_expr = f"{base_text}.get({key_text}, {default_text})"
                        new_func = _replace_region(target, stmt, fallback_stmt,
                                                   f"return {new_expr}")
                        if new_func:
                            candidates.append(_candidate(
                                target, "not-in-guard-fold", new_func, all_read_text,
                                new_expr, default_text, dsrc,
                            ))
    # P0: direct read with `default` parameter
    if "default" in params and read_stmt is not None:
        default_node = param_defaults_by_name.get("default")
        cls = "parameter"
        if default_node is not None and isinstance(
                default_node, (ast.List, ast.Dict, ast.Set, ast.Call, ast.ListComp,
                               ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Lambda)):
            refused = _refusal("the default value would be computed once instead of per call")
        else:
            new_expr = f"{base_text}.get({key_text}, default)"
            new_func = _replace_read(target, read, new_expr)
            if new_func:
                candidates.append(_candidate(
                    target, "default-parameter", new_func, all_read_text,
                    new_expr, "default", cls,
                    {"with_lock": with_ctx is not None},
                ))
    # P3: loop accumulator direct read with default 0
    if loop_ctx and loop_ctx.get("acc"):
        new_expr = f"{base_text}.get({key_text}, 0)"
        new_func = _replace_read(target, read, new_expr)
        if new_func:
            candidates.append(_candidate(
                target, "loop-accumulator", new_func, all_read_text,
                new_expr, "0", "loop-accumulator",
            ))
    # P4: read inside With lock and guard fallback after the With
    if with_ctx is not None:
        parent_with = parents.get(with_ctx)
        with_block = _func_block_containing(func, with_ctx, parents)
        if with_block is not None:
            widx = statement_index(with_block, with_ctx)
            # With body has an If guard at end with no fallback, next statement fallback
            if with_ctx.body and isinstance(with_ctx.body[-1], ast.If) \
                    and widx >= 0 and widx + 1 < len(with_block) \
                    and isinstance(with_block[widx + 1], ast.Return):
                guard = with_ctx.body[-1]
                cond_kind = _membership_condition(guard.test, key_text, base_text)
                fallback = with_block[widx + 1]
                direct_guard = (guard.body and isinstance(guard.body[0], ast.Return)
                                and isinstance(guard.body[0].value, ast.Subscript))
                if cond_kind == "in" and direct_guard:
                    default_text, dsrc = _default_from_fallback(
                        target, fallback.value, params, param_defaults_by_name)
                    if default_text is None:
                        refused = dsrc
                    else:
                        # Fold the With + trailing fallback into one With return.
                        indent = _stmt_indent(target, with_ctx.body[0])
                        header = _source(target, with_ctx).splitlines()[0]
                        new_expr = f"{base_text}.get({key_text}, {default_text})"
                        replacement = f"{header}\n{indent}return {new_expr}"
                        new_func = _replace_region(target, with_ctx, fallback, replacement)
                        if new_func:
                            candidates.append(_candidate(
                                target, "with-guard-fold", new_func, all_read_text,
                                new_expr, default_text, dsrc,
                                {"with_lock": True},
                            ))
            # With body read-before-guard without fallback, fallback after With
            if len(with_ctx.body) >= 2 and isinstance(with_ctx.body[-1], ast.If) \
                    and widx >= 0 and widx + 1 < len(with_block) \
                    and isinstance(with_block[widx + 1], ast.Return):
                prev = with_ctx.body[-2]
                guard = with_ctx.body[-1]
                if isinstance(prev, ast.Assign) and len(prev.targets) == 1 \
                        and isinstance(prev.targets[0], ast.Name) \
                        and isinstance(prev.value, ast.Subscript) \
                        and guard.body and isinstance(guard.body[0], ast.Return) \
                        and isinstance(guard.body[0].value, ast.Name) \
                        and guard.body[0].value.id == prev.targets[0].id:
                    fallback = with_block[widx + 1]
                    default_text, dsrc = _default_from_fallback(
                        target, fallback.value, params, param_defaults_by_name)
                    if default_text is None:
                        refused = dsrc
                    else:
                        indent = _stmt_indent(target, with_ctx.body[0])
                        header = _source(target, with_ctx).splitlines()[0]
                        new_expr = f"{base_text}.get({key_text}, {default_text})"
                        replacement = f"{header}\n{indent}return {new_expr}"
                        new_func = _replace_region(target, with_ctx, fallback, replacement)
                        if new_func:
                            candidates.append(_candidate(
                                target, "with-read-before-guard-fold", new_func,
                                all_read_text, new_expr, default_text, dsrc,
                                {"with_lock": True},
                            ))
    return candidates, refused


def _func_block_containing(func, target, parents):
    p = parents.get(target)
    if p is None:
        return func.body if target in func.body else None
    for field in ("body", "orelse", "finalbody"):
        value = getattr(p, field, None)
        if isinstance(value, list) and target in value:
            return value
    return None


# ---------------------------------------------------------------------------
# Analysis / planning


def _analyze_target(target, files, task, *, test_command, work, explicit):
    np = _np()
    node = target["node"]
    if target.get("is_async") or isinstance(node, ast.AsyncFunctionDef):
        return {"action": "refused", "reason": _refusal("function is async or not a plain function")}
    if not isinstance(node, ast.FunctionDef):
        return {"action": "refused", "reason": _refusal("function is not a plain function")}
    if node.decorator_list:
        return {"action": "refused", "reason": _refusal("function is decorated")}
    # Nested definitions are outside the one-step subset.
    for child in ast.walk(node):
        if child is not node and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return {"action": "refused", "reason": _refusal("function contains nested definitions")}
    params, defaults = _simple_params_ext(node)
    if params is None:
        return {"action": "refused", "reason": _refusal("function needs simple positional parameters")}
    if target.get("is_method") and params and params[0] in ("self", "cls"):
        pass
    reads = _target_reads(node)
    if not reads:
        return {"action": "delegate"}
    parents = _parent_map(node)
    # Refusal 2: two keys / chained reads / tuple read.
    stmt_groups = {}
    for read in reads:
        stmt = _stmt_ancestor(read, parents)
        stmt_groups.setdefault(id(stmt), []).append(read)
        if isinstance(read.value, ast.Subscript):
            return {"action": "refused", "reason": _refusal(
                "two keys are read in the same statement (chained or tuple), "
                "so one .get changes evaluation order")}
    if len(reads) > 1:
        if any(len(group) > 1 for group in stmt_groups.values()):
            return {"action": "refused", "reason": _refusal(
                "two keys are read in the same statement (chained or tuple), "
                "so one .get changes evaluation order")}
        return {"action": "refused", "reason": _refusal(
            "two keys are read in the same function, so one .get changes evaluation order")}
    read = reads[0]
    # Refusal 5: comprehension read.
    comp = _comp_ancestor(read, parents)
    if comp is not None:
        has_call = any(isinstance(n, ast.Call) for n in ast.walk(comp))
        if has_call:
            return {"action": "refused", "reason": _refusal(
                "the read sits inside a comprehension with a side-effect call in the value")}
        return {"action": "refused", "reason": _refusal(
            "the read sits inside a comprehension; refusing comprehension read")}
    base_node, key_node, base_text, key_text = _read_key_base(target, read)
    if base_node is None:
        return {"action": "refused", "reason": _refusal("slice reads are not supported")}
    class_map = _class_info(files)
    test_entries, _tf, _td = _test_files(files, test_command, work)
    map_kind, class_detail = _mapping_type(
        target, base_node, files, class_map, test_entries, params, defaults)
    if map_kind == "override":
        return {"action": "refused", "reason": _refusal(
            "__getitem__ is overridden with a default of its own")}
    if map_kind == "custom":
        return {"action": "refused", "reason": _refusal(
            "the mapping is a custom class, not a dict")}
    # Refusal 4: variable reassigned later.
    assigned_after = _assigned_after(node, (read.lineno, read.col_offset))
    watched = set()
    if isinstance(base_node, ast.Name):
        watched.add(base_node.id)
    elif isinstance(base_node, ast.Attribute) and isinstance(base_node.value, ast.Name):
        watched.add(base_node.value.id)
    if isinstance(key_node, ast.Name):
        watched.add(key_node.id)
    if "default" in params:
        watched.add("default")
    if watched & assigned_after:
        return {"action": "refused", "reason": _refusal(
            "the variable is reassigned later in the function")}
    # Explicit guard keeps raise, no .get.
    if _explicit_guard_present(node, params):
        return {"action": "refused", "reason": _refusal(
            "the previous line checks key not in the mapping and raises a specific error; "
            "keep the raise, no .get")}
    # Refusal 1: key built from user input / miss must raise.
    key_problem = _validate_key_is_plain(target, read, node, params)
    if key_problem:
        return {"action": "refused", "reason": key_problem}
    has_input = any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "input"
        for n in ast.walk(node)
    )
    expects_keyerror = _test_expects_keyerror(files, test_command, work, target) or \
        _call_builtin_keyerror_in_tests(files, test_command, work, target)
    if has_input or expects_keyerror:
        return {"action": "refused", "reason": _refusal(
            "the key is built from user input and the miss must raise")}
    # Generate pattern candidates.
    candidates, refused = _build_pattern_candidates(
        target, node, params, defaults, files, test_command, work,
        class_map, test_entries)
    if refused:
        return {"action": "refused", "reason": refused}
    if not candidates:
        return {"action": "refused", "reason": _refusal(
            "default value cannot be shown from the code")}
    examples, _te = _examples_for(target, params, defaults, files, test_command, work, [])
    # Choose a candidate that matches literal examples when examples exist.
    good = []
    base_failed = False
    for cand in candidates:
        if cand["new_func"] is None or cand["parsed"] is None:
            continue
        if not target["is_method"] and examples:
            cases = [(args, expected) for args, expected, _source in examples.values()]
            all_ok = True
            for args, expected in cases:
                ok, value = _mr._execute(cand["parsed"], list(args))
                if not _mr._matches(ok, value, expected):
                    all_ok = False
                    break
            if not all_ok:
                continue
            for args, expected in cases:
                ok, value = _mr._execute(node, list(args))
                if not _mr._matches(ok, value, expected):
                    base_failed = True
                    break
        good.append(cand)
        # Prefer guard folds over direct parameter/loop reads when both exist.
        if cand["mode"] in ("guard-return-fold", "read-before-guard-fold",
                            "guard-assign-fold", "not-in-guard-fold",
                            "with-guard-fold", "with-read-before-guard-fold",
                            "loop-guard-fold"):
            break
    if not good:
        return {"action": "refused", "reason": _refusal(
            "default value cannot be shown from the code or tests do not pass with the known default")}
    cand = good[0]
    if not target["is_method"] and examples and not base_failed and not explicit:
        # Normal discovery only reports a reproducible failing read.
        return {"action": "not-applicable"}
    if target["is_method"] and examples and not explicit:
        # Method discovery still requires the test suite to reference the method.
        if not _test_source_texts(files, test_command, work, target["name"]):
            return {"action": "not-applicable"}
    edit = _edit_from_func(target, cand["new_func"])
    if edit is None:
        return {"action": "refused", "reason": _refusal("could not build a one-step dict read edit")}
    evidence = {
        "from": cand["old_read"],
        "to": cand["new_expr"],
        "replacement": cand["new_expr"],
        "kind": cand["mode"],
        "default": cand["default"],
        "default_source": cand["default_source"],
        "base": base_text,
        "key": key_text,
        "path": target["path"],
        "verified": True,
    }
    if target.get("is_method"):
        evidence["method"] = target["name"]
        evidence["class"] = target["class_node"].name if target.get("class_node") else ""
        evidence["lock_guarded"] = bool(cand["extra"].get("with_lock"))
    example_rows = [
        {"args": list(args), "expected": expected, "source": source}
        for args, expected, source in list(examples.values())[:20]
    ]
    return {
        "action": "planned", "edit": edit, "evidence": evidence,
        "mode": cand["mode"], "expression": f"{cand['old_read']} -> {cand['new_expr']}",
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
    selected, _ = _extract_targets(task, targets, files)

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
    if not selected:
        # Fallback: one function with a dict read.
        with_reads = [t for t in targets if _target_reads(t["node"])
                      and not t.get("is_async")]
        if len(with_reads) == 1:
            selected = with_reads
        elif len(with_reads) > 1:
            return refuse(_refusal("several functions could match dict-key-missing repair"))
        else:
            return None
    if len(selected) > 1:
        return refuse(
            "several functions could match dict-key-missing repair: "
            + ", ".join(t["qualname"] for t in selected)
        )
    target = selected[0]
    evaluated = _analyze_target(
        target, files, task, test_command=test_command, work=work, explicit=True)
    if evaluated["action"] == "delegate":
        return None
    if evaluated["action"] == "refused":
        return refuse(evaluated["reason"], path=target["path"])
    if evaluated["action"] != "planned":
        return refuse(_refusal("no one-step dict-key-missing repair was found"),
                      path=target["path"])
    result = _summary_base(step_budget, retry_budget)
    result["evidence"] = {"steps_scanned": len(files), "scan": scan}
    evidence = evaluated["evidence"]
    result["target"] = {"function": target["qualname"], "path": target["path"],
                        "line": target["node"].lineno}
    result["attempts"] = 1
    result["steps"] = 1
    result["evidence"]["expression"] = evaluated["expression"]
    result["evidence"]["dict_key_missing"] = evidence
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target['qualname']} in {target['path']} "
            "with dict-key-missing."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "dict-key-missing",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "dict-key-missing"})
    return result


# ---------------------------------------------------------------------------
# Discovery


def _request_defect(task, files, targets, *, norm, line_number, requested,
                    named_files, test_command, work):
    np = _np()
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:dict-key-missing-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "dict-key-missing",
        "task": task,
        "request_path": norm,
    }
    selected, _ = _extract_targets(task, targets, files)
    if not selected and requested:
        selected = [t for t in targets if t["qualname"] in requested or t["name"] in requested]
    if len(selected) != 1:
        base.update({"refusal_kind": _REFUSAL_KIND,
                     "observed": _refusal("dict-key-missing request must name exactly one function or method")})
        return base
    target = selected[0]
    params, _defaults = _simple_params_ext(target["node"])
    inventory = target["data"].get("inventory") or {}
    test_entries, test_files, test_dirs = _test_files(files, test_command, work)
    base.update({
        "function": target["qualname"],
        "path": target["path"],
        "params": list(params or []),
        "selected_tests": np._related_tests(files, target["name"], target["path"], test_files, test_dirs),
        "source_sha256": inventory.get("sha256"),
    })
    evaluated = _analyze_target(
        target, files, task, test_command=test_command, work=work, explicit=True)
    if evaluated["action"] == "delegate":
        base.update({"refusal_kind": _REFUSAL_KIND,
                     "observed": _refusal("no direct dict key read was found")})
        return base
    if evaluated["action"] == "refused":
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": evaluated["reason"]})
        return base
    if evaluated["action"] != "planned":
        base.update({"refusal_kind": _REFUSAL_KIND,
                     "observed": _refusal("no one-step dict-key-missing repair was found")})
        return base
    evidence = evaluated["evidence"]
    base.update({
        "current_expression": evidence.get("from", ""),
        "example_count": len(evaluated.get("examples") or {}),
        "examples": list(evaluated.get("example_rows") or []),
        "observed": (
            f"single {evidence.get('kind')} change {evidence.get('from')} -> "
            f"{evidence.get('to')} passes dict-key-missing evidence"
        ),
        "dict_key_missing": evidence,
    })
    return base


def _discover_request_defects(work, files, targets, *, test_command=None):
    np = _np()
    try:
        raw = np.repo.git(work, "ls-files", "-z", "--", *_TASK_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "dict-key-missing repair step request-list failed for "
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
                "dict-key-missing repair step request-read failed for "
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
        selected, _ = _extract_targets(task, targets, files)
        requested = [t["qualname"] for t in selected]
        if not requested:
            # Fallback exactly like plan: one target with a read.
            with_reads = [t for t in targets if _target_reads(t["node"]) and not t.get("is_async")]
            if len(with_reads) == 1:
                requested = [with_reads[0]["qualname"]]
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
        # Preserve old dict-get-default discovery results.
        if defect.get("evidence_kind") == "dict-get-default":
            defects.append(defect)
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
        if target.get("is_async"):
            continue
        if np._is_test_file(target["path"], test_files, test_dirs):
            continue
        if (target["path"], target["qualname"]) in request_keys:
            continue
        if not _target_reads(target["node"]):
            continue
        evaluated = _analyze_target(
            target, files, "", test_command=test_command, work=work, explicit=False)
        if evaluated["action"] != "planned":
            continue
        evidence = evaluated["evidence"]
        inventory = target["data"].get("inventory") or {}
        # Do not override an existing different-kind defect on the same target.
        if any(d.get("path") == target["path"]
               and d.get("function") in (target["name"], target["qualname"])
               and d.get("evidence_kind") not in ("dict-key-missing",) for d in defects):
            continue
        if any(d.get("path") == target["path"]
               and d.get("function") in (target["name"], target["qualname"])
               and d.get("evidence_kind") == "dict-key-missing" for d in defects):
            continue
        task = (
            f"Fix the missing dict key in {target['qualname']}() "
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
            "evidence_kind": "dict-key-missing",
            "task": task,
            "observed": (
                f"single {evidence.get('kind')} change {evidence.get('from')} -> "
                f"{evidence.get('to')} passes dict-key-missing evidence"
            ),
            "dict_key_missing": evidence,
        })
    result["defects"] = defects
    return result
