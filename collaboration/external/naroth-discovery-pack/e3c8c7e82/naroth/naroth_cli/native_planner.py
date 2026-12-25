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
import builtins
import copy
import io
import keyword
import math
from pathlib import Path
import re
import tokenize

import code_gate69
import project_structure
import synthesis65

from . import probe_skips, repo
from .config import CliError

MODULES = ("project_structure", "code_gate69", "synthesis65")
MAX_SCAN_FILES = 80
MAX_EXAMPLES = 24
_UNSET = object()
_IMPORT_SOURCES = {"e": "math", "pi": "math", "tau": "math"}
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_NUMBER_EXTRA_WORDS = {
    "zero", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
    "thousand", "million", "billion", "trillion", "dozen", "score", "half",
    "halves", "quarter", "quarters", "point", "couple", "few", "several",
}
_NUMBER_WORD_BY_VALUE = {value: word for word, value in _NUMBER_WORDS.items()}
_NUMBER_WORDS_ALL = tuple(sorted(set(_NUMBER_WORDS) | _NUMBER_EXTRA_WORDS, key=len, reverse=True))
_NUMBER_TOKEN_RE = re.compile(r"\b(?:" + "|".join(_NUMBER_WORDS_ALL) + r"|\d+)\b", re.I)
_SYMBOLIC_HEADS = (
    "sum", "total", "count", "multiply", "product of",
    "collect", "return", "list",
)
_SYMBOLIC_MAPS = (
    "", "squares of", "doubles of", "absolute values of",
    "negations of", "increments of",
)
_SYMBOLIC_FILTERS = ("", "even", "odd", "positive", "negative", "nonzero")
_NEGATION_RE = re.compile(
    r"\b(?:not|never|without|cannot|can't|won't|don't|doesn't|isn't|aren't|"
    r"mustn't|shouldn't|no\s+need\s+to)\b",
    re.I,
)
_NEGATION_POST_RE = re.compile(r"\bnot\s+(?:allowed|permitted)\b", re.I)
_REPAIR_WORD_RE = re.compile(
    r"\b(?:import(?:ing|s|ed)?|helper|guard|add(?:ing|s)?|fix(?:ing)?|"
    r"repair(?:ing)?|correct(?:ing)?|renam(?:e|es|ing|ed))\b",
    re.I,
)
_RENAME_REQUEST_RE = re.compile(
    r"\brename\s+(?:the\s+)?(?:function\s+|def\s+)?`?([A-Za-z_][A-Za-z0-9_]*)`?"
    r"\s*(?:\(\s*\))?\s+(?:to|as)\s+`?([A-Za-z_][A-Za-z0-9_]*)`?(?:\s*\(\s*\))?",
    re.I,
)
_RENAME_WORD_RE = re.compile(r"\brenam(?:e|es|ing|ed)\b", re.I)
_TASK_REQUEST_FILES = ("TASK.md", "TASK.txt")
_TEST_ONLY_TASK_RE = re.compile(
    r"(?:\b(?:add|write|create|extend|include|make)\s+"
    r"(?:(?:a|an|the|new|more|some)\s+)*(?:unit\s+)?tests?\b"
    r"|\b(?:update|edit|change|modify)\s+(?:the\s+)?(?:test[_\w]*\.py|tests?\b)"
    r"|\b(?:fix|repair)\s+(?:the\s+)?(?:failing\s+)?tests?\b)",
    re.I,
)
_SKIP_DECORATORS = {"skip", "skipIf", "skipUnless", "expectedFailure"}

NATIVE_NOTE = (
    "Deterministic Naroth planner. It uses project_structure, code_gate69, and synthesis65. "
    "It has no external service, network call, or model dependency. It handles simple "
    "single-return function repairs from task/repository examples, missing-return repairs "
    "with test-pinned return values, synthesis65 list wording, and one deterministic fallback "
    "pass for clear two-argument operator wording. Use --task-file PLAN.json for anything else."
)

_SUMMARY_UNSUPPORTED = (
    "Naroth native planner cannot plan this task yet. It supports narrow cases: a single-return "
    "Python function matched to task examples, a missing final return with a test-pinned return "
    "value, repository assertions, synthesis65 list wording, or a clear two-argument operator "
    "request. Use --task-file PLAN.json for an explicit edit plan."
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


def _scan_unanalyzable_reason(exc: Exception) -> str | None:
    if isinstance(exc, UnicodeError):
        return f"not valid UTF-8: {type(exc).__name__}: {exc}"
    if isinstance(exc, FileNotFoundError):
        return f"file deleted before read: {type(exc).__name__}: {exc}"
    if isinstance(exc, OSError):
        return f"read failed: {type(exc).__name__}: {exc}"
    if isinstance(exc, ValueError) and str(exc) == "binary file":
        return "binary file"
    if isinstance(exc, ValueError) and str(exc) == "oversized file":
        return f"over the size cap: more than {repo.MAX_FILE} bytes"
    if isinstance(exc, ValueError) and str(exc) == "not a regular file":
        return "file deleted before read: not a regular file"
    if isinstance(exc, ValueError) and str(exc) == "symlink access refused":
        return "symlink refused"
    if isinstance(exc, ValueError):
        return f"cannot read file: ValueError: {exc}"
    return None


def _scan(work) -> tuple[dict, dict, dict]:
    """Read tracked Python files and build a top-level function index."""
    raw = repo.git(work, "ls-files", "-z", "--", "*.py")
    paths = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    files = {}
    unanalyzable: list[dict] = []
    failed: list[dict] = []
    cap_skipped: list[str] = []
    for index, name in enumerate(paths):
        if len(files) >= MAX_SCAN_FILES:
            cap_skipped = paths[index:]
            break
        norm = name
        try:
            norm = repo.relpath(name).as_posix()
            file_path = repo.safe_path(work, norm)
            if file_path.is_symlink():
                continue
            raw_bytes, text = repo.read_text(file_path)
        except (OSError, ValueError, UnicodeError) as exc:
            reason = _scan_unanalyzable_reason(exc)
            if reason is not None:
                unanalyzable.append({
                    "path": norm,
                    "reason": reason,
                    "outcome": "unanalyzable",
                })
            continue
        try:
            inventory = project_structure.inventory(raw_bytes, norm)
        except Exception as exc:
            failed.append({
                "path": norm,
                "reason": f"analysis failed: {type(exc).__name__}: {exc}",
                "outcome": "failed",
            })
            continue
        if inventory.get("status") != "ok":
            unanalyzable.append({
                "path": norm,
                "reason": f"parser rejected: {inventory.get('status')}: {inventory.get('message') or ''}",
                "outcome": "unanalyzable",
            })
            continue
        try:
            tree = ast.parse(text, filename=norm)
        except (SyntaxError, ValueError, RecursionError) as exc:
            unanalyzable.append({
                "path": norm,
                "reason": f"parser rejected: {type(exc).__name__}: {exc}",
                "outcome": "unanalyzable",
            })
            continue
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
    scan = {
        "cap": MAX_SCAN_FILES,
        "scanned_files": len(files),
        "analyzable": len(files),
        "unanalyzable": len(unanalyzable),
        "failed": len(failed),
        "incomplete": bool(unanalyzable or failed or cap_skipped),
        "unanalyzable_files": unanalyzable,
        "failed_files": failed,
        "truncated": bool(cap_skipped),
        "skipped_count": len(cap_skipped),
        "skipped_files": list(cap_skipped),
    }
    return files, functions, scan


def _symbolic_normalized(task: str) -> str:
    return re.sub(
        r"\b(sum|total|count)\s+of\s+(?:the\s+)?", lambda match: match.group(1) + " ",
        task, flags=re.I,
    )


def _find_target_from_failure(functions: dict, failure_context: dict | None) -> tuple[str | None, str, str | None]:
    """Pick one top-level target from traceback frames or the failing test call.

    The deepest source frame wins. A test import path disambiguates a function
    name that exists in more than one module.
    """
    if not isinstance(failure_context, dict):
        return None, "no failing test context", None
    for item in failure_context.get("target_candidates") or []:
        if not isinstance(item, dict):
            continue
        function = item.get("function")
        path = item.get("path")
        if not isinstance(function, str) or not isinstance(path, str):
            continue
        entries = [entry for entry in functions.get(function) or [] if entry.get("path") == path]
        if len(entries) == 1:
            return function, "", path
    ambiguous = []
    candidates = []
    example = failure_context.get("example")
    if isinstance(example, dict):
        candidates.append(example)
    candidates.extend(
        item for item in failure_context.get("assertion_calls") or []
        if isinstance(item, dict)
    )
    for item in candidates:
        function = item.get("function")
        if not isinstance(function, str) or function not in functions:
            continue
        entries = functions[function]
        module_path = item.get("module_path")
        if isinstance(module_path, str) and module_path:
            matching = [entry for entry in entries if entry.get("path") == module_path]
            if len(matching) == 1:
                return function, "", module_path
        if len(entries) == 1:
            return function, "", entries[0]["path"]
        if function not in ambiguous:
            ambiguous.append(function)
    if len(ambiguous) == 1:
        return None, f"function {ambiguous[0]} is defined more than once and the failing test import does not name one path", None
    if ambiguous:
        return None, "failing test matches more than one repository function: " + ", ".join(sorted(ambiguous)), None
    return None, "could not match a failing test frame or assertion call to a top-level Python function", None


def _failure_examples(failure_context: dict | None, name: str, params: list[str],
                      issues: list[str] | None = None) -> dict:
    store = {}
    if not isinstance(failure_context, dict):
        return store
    example = failure_context.get("example")
    if not isinstance(example, dict) or example.get("function") != name:
        return store
    args = example.get("args")
    if not isinstance(args, list) or len(args) != len(params):
        return store
    expected = example.get("expected")
    if not _bounded_literal_shape(expected) or not all(_bounded_literal_shape(arg) for arg in args):
        return store
    source = str(example.get("source") or "failure")
    _add_example(store, tuple(args), expected, source, params, issues)
    return store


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


def _literal(node, *, bound: bool = True, source: str = "<unknown>"):
    try:
        value = ast.literal_eval(node)
        return code_gate69.bounded(value) if bound else value
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError) as exc:
        probe_skips.record("native-planner literal", source, node, exc)
        return _UNSET


def _bounded_literal_shape(value) -> bool:
    """Whether the general bounded evaluator owns this literal's type."""
    if type(value) in (bool, int, str):
        return True
    if type(value) in (list, tuple):
        return all(_bounded_literal_shape(item) for item in value)
    return False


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
    except ValueError as exc:
        raise CliError(
            "native-planner example step bounded-value failed for "
            f"{source} {args!r} -> {expected!r}: {type(exc).__name__}: {exc}"
        ) from exc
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
        except OSError as exc:
            raise CliError(
                "native-planner test-targets step work-resolve failed for "
                f"{work}: {type(exc).__name__}: {exc}"
            ) from exc
    skip = {"python", "python3", "unittest", "pytest", "discover"}
    for token in test_command:
        if not isinstance(token, str) or not token or token.startswith("-"):
            continue
        norm = token.replace("\\", "/")
        if Path(token).is_absolute() and work_resolved is not None:
            if Path(token).name in skip:
                continue
            try:
                norm = Path(token).resolve().relative_to(work_resolved).as_posix()
            except (OSError, ValueError) as exc:
                raise CliError(
                    "native-planner test-targets step absolute-resolve failed for "
                    f"{token}: {type(exc).__name__}: {exc}"
                ) from exc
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
        args = [_literal(arg, bound=False, source=path) for arg in call_node.args]
        expected = _literal(expected_node, bound=False, source=path)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        if not all(_bounded_literal_shape(value) for value in (*args, expected)):
            return
        _add_example(store, args, expected, f"repository:{path}", params, issues)

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data["tree"]
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and not node.keywords:
                callee = _call_name(node.func)
                if any(isinstance(arg, ast.Starred) for arg in node.args):
                    continue
                if callee == "assertEqual" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                if callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                if callee == "assertIs" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left, right = node.test.left, node.test.comparators[0]
                        record(left, right, path)
                        record(right, left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
                elif (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                      and isinstance(node.test.operand, ast.Call)):
                    record(node.test.operand, ast.Constant(value=False), path)
    return store


def _byte_offsets(text: str, node) -> tuple[int, int]:
    lines = text.encode("utf-8").splitlines(keepends=True)
    start = sum(len(line) for line in lines[: node.lineno - 1]) + node.col_offset
    end = sum(len(line) for line in lines[: node.end_lineno - 1]) + node.end_col_offset
    return start, end


def _try_import_repair(name: str, target: dict, task: str, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "import-repair", "steps": 0, "reason": ""}
    params, expr = _simple_return(target)
    if params is None:
        info["reason"] = "import repair needs a simple single-return function"
        return None, info
    symbol = _import_request(task)
    if symbol is None:
        info["reason"] = "task does not explicitly name a symbol to import"
        return None, info
    if symbol in params:
        info["reason"] = "requested import name is already a parameter"
        return None, info
    module = _IMPORT_SOURCES.get(symbol)
    if module is None:
        info["reason"] = "requested import is outside the bounded stdlib constant allowlist"
        return None, info
    bound = _top_level_bound_names(target["data"].get("tree"))
    if "*" in bound or symbol in bound:
        info["reason"] = "requested import name is already bound or the module imports with a wildcard"
        return None, info
    uses_symbol = any(
        isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id == symbol
        for node in ast.walk(expr)
    )
    if not uses_symbol:
        info["reason"] = "target return expression does not use the requested import"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    raw = target["data"]["raw"]
    start, end = _byte_offsets(target["data"]["text"], target["node"])
    old_func = raw[start:end].decode("utf-8")
    new_func = f"from {module} import {symbol}\n\n{old_func}"
    edit = _replace_function_edit(target, new_func)
    if edit is None:
        info["reason"] = "could not build a unique import edit"
        return None, info
    info["edit"] = edit
    info["import"] = {"module": module, "symbol": symbol}
    info["reason"] = f"explicit import request matched stdlib allowlist entry {module}.{symbol}"
    return edit, info


def _try_helper_repair(name: str, target: dict, task: str, examples: dict, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "helper-repair", "steps": 0, "reason": ""}
    params, expr = _simple_return(target)
    if params is None:
        info["reason"] = "helper repair needs a simple single-return function"
        return None, info
    delta = _helper_add_delta(task)
    if delta is None:
        info["reason"] = "task does not explicitly request a helper that adds a small positive constant"
        return None, info
    call = _undefined_helper_calls(target, params, expr)
    if call is None:
        info["reason"] = "target expression does not call exactly one undefined single-argument helper"
        return None, info
    helper_name, arg_name = call
    if not examples:
        info["reason"] = "no gathered examples are available to verify the new helper"
        return None, info
    cases = [(args, expected) for args, expected, _source in examples.values()]
    current_source = _verify_source(name, params, ast.unparse(expr))
    if code_gate69.verify(current_source, name, params, cases):
        info["reason"] = "current function already satisfies the available examples"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    transformed = _replace_helper_calls(expr, helper_name, arg_name, delta)
    try:
        code_gate69.validate_expression(transformed, set(params))
        helper_expr = ast.parse(f"{arg_name} + {delta}", mode="eval").body
        code_gate69.validate_expression(helper_expr, {arg_name})
    except (SyntaxError, ValueError, TypeError):
        info["reason"] = "helper candidate failed bounded expression validation"
        return None, info
    candidate_source = _verify_source(name, params, ast.unparse(transformed))
    if not code_gate69.verify(candidate_source, name, params, cases):
        info["reason"] = "helper candidate did not satisfy all gathered examples"
        return None, info
    raw = target["data"]["raw"]
    start, end = _byte_offsets(target["data"]["text"], target["node"])
    old_func = raw[start:end].decode("utf-8")
    helper_source = f"def {helper_name}({arg_name}):\n    return {arg_name} + {delta}"
    new_func = old_func.rstrip("\n") + "\n\n\n" + helper_source
    edit = _replace_function_edit(target, new_func)
    if edit is None:
        info["reason"] = "could not build a unique helper edit"
        return None, info
    info["edit"] = edit
    info["helper"] = {"name": helper_name, "parameter": arg_name, "delta": delta}
    info["reason"] = "explicit helper request matched one undefined helper call and passed gathered examples"
    return edit, info


def _try_guard_repair(name: str, target: dict, task: str, files: dict, *,
                      test_command=None, work=None, budget: int = 0) -> tuple[dict | None, dict]:
    info = {"strategy": "guard-repair", "steps": 0, "reason": ""}
    params, expr = _simple_return(target)
    if params is None or len(params) != 1:
        info["reason"] = "guard repair needs a simple one-argument single-return function"
        return None, info
    if not _wants_zero_guard(task):
        info["reason"] = "task does not explicitly request a ValueError guard for zero"
        return None, info
    raises = _repo_exception_cases(files, name, params, test_command=test_command, work=work)
    if not any(exc == "ValueError" and values == (0,) for exc, values, _src in raises):
        info["reason"] = "no repository assertRaises evidence for ValueError with argument 0"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    raw = target["data"]["raw"]
    start, end = _byte_offsets(target["data"]["text"], target["node"])
    old_func = raw[start:end].decode("utf-8")
    lines = old_func.splitlines(keepends=True)
    return_index = target["node"].body[0].lineno - target["node"].lineno
    if return_index < 1 or return_index >= len(lines):
        info["reason"] = "could not locate the target return line for the guard edit"
        return None, info
    indent = re.match(r"[ \t]*", lines[return_index]).group(0)
    guard = (
        f"{indent}if {params[0]} == 0:\n"
        f"{indent}    raise ValueError(\"zero is not allowed\")\n"
    )
    new_func = "".join(lines[:return_index]) + guard + "".join(lines[return_index:])
    edit = _replace_function_edit(target, new_func)
    if edit is None:
        info["reason"] = "could not build a unique guard edit"
        return None, info
    info["edit"] = edit
    info["guard"] = {"parameter": params[0], "value": 0, "exception": "ValueError"}
    info["reason"] = "explicit guard request matched assertRaises evidence and one-argument target"
    return edit, info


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


def _bind_target_names(node, names: set[str]) -> None:
    if isinstance(node, ast.Name):
        names.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for element in node.elts:
            _bind_target_names(element, names)
    elif isinstance(node, ast.Starred):
        _bind_target_names(node.value, names)


def _collect_named_exprs(node, names: set[str]) -> None:
    if isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
        names.add(node.target.id)
        _collect_named_exprs(node.value, names)
        return
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
        return
    for _field, value in ast.iter_fields(node):
        if isinstance(value, ast.AST):
            _collect_named_exprs(value, names)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, ast.AST):
                    _collect_named_exprs(item, names)


def _module_bound_names(statements, names: set[str]) -> None:
    for node in statements:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            continue
        _collect_named_exprs(node, names)
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _bind_target_names(target, names)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            _bind_target_names(node.target, names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add("*" if alias.name == "*" else (alias.asname or alias.name))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            _bind_target_names(node.target, names)
            _module_bound_names(node.body, names)
            _module_bound_names(node.orelse, names)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    _bind_target_names(item.optional_vars, names)
            _module_bound_names(node.body, names)
        elif isinstance(node, (ast.If, ast.While)):
            _module_bound_names(node.body, names)
            _module_bound_names(node.orelse, names)
        elif isinstance(node, ast.Try):
            _module_bound_names(node.body, names)
            _module_bound_names(node.orelse, names)
            _module_bound_names(node.finalbody, names)
            for handler in node.handlers:
                if handler.name:
                    names.add(handler.name)
                _module_bound_names(handler.body, names)
        elif hasattr(ast, "Match") and isinstance(node, ast.Match):
            for case in node.cases:
                for sub in ast.walk(case.pattern):
                    if isinstance(sub, (ast.MatchAs, ast.MatchStar)) and sub.name:
                        names.add(sub.name)
                    elif isinstance(sub, ast.MatchMapping) and sub.rest:
                        names.add(sub.rest)
                _module_bound_names(case.body, names)


def _top_level_bound_names(tree) -> set[str]:
    names: set[str] = set()
    if tree is None:
        return names
    _module_bound_names(tree.body, names)
    return names


def _negates_keyword(task: str, pattern: str) -> bool:
    text = str(task)
    for match in _NEGATION_RE.finditer(text):
        if re.search(pattern, text[match.end():match.end() + 80], re.I):
            return True
    for match in _NEGATION_POST_RE.finditer(text):
        start = max(0, match.start() - 80)
        if re.search(pattern, text[start:match.start()], re.I):
            return True
    return False


def _task_negates_repair(task: str) -> bool:
    return _negates_keyword(task, _REPAIR_WORD_RE.pattern)


def _import_request(task: str) -> str | None:
    if _negates_keyword(task, r"\bimport(?:ing|s|ed)?\b"):
        return None
    match = re.search(r"\bimport(?:ing|s|ed)?\s+(?:the\s+)?([A-Za-z_][A-Za-z0-9_]*)\b", str(task), re.I)
    return match.group(1) if match else None


def _helper_add_delta(task: str) -> int | None:
    text = str(task)
    if not re.search(r"\bhelper\b", text, re.I):
        return None
    if _negates_keyword(task, r"\b(?:helper|add(?:s|ing)?)\b"):
        return None
    deltas = []
    for match in re.finditer(r"\badds?\b", text, re.I):
        tail = text[match.end():]
        word = re.match(
            r"\s+(?:(?:a|an|the)\s+)?([A-Za-z]+|[0-9]+)(?![A-Za-z0-9_])", tail, re.I,
        )
        if not word:
            continue
        token = word.group(1).lower()
        if not token.isdigit() and token not in _NUMBER_WORDS:
            continue
        after = tail[word.end():]
        if re.match(r"^\.\d", after):
            return None
        clause_rest = re.split(r"[.;!?]", after, maxsplit=1)[0]
        if _NUMBER_TOKEN_RE.search(clause_rest):
            return None
        delta = int(token) if token.isdigit() else _NUMBER_WORDS[token]
        if not 1 <= delta <= 10:
            return None
        deltas.append(delta)
    if len(set(deltas)) == 1:
        return deltas[0]
    return None


def _wants_zero_guard(task: str) -> bool:
    text = str(task)
    if _negates_keyword(task, r"\b(?:guard|add(?:s|ing)?|raise|raises)\b"):
        return False
    return bool(
        re.search(r"\bguard\b", text, re.I)
        and re.search(r"\bValueError\b", text)
        and re.search(r"\b(?:zero|0)\b", text, re.I)
    )


def _safe_helper_name(name: str) -> bool:
    return bool(
        isinstance(name, str) and name.isidentifier()
        and not keyword.iskeyword(name)
        and not (name.startswith("__") and name.endswith("__"))
        and not hasattr(builtins, name)
        and name not in code_gate69.FUN
    )


def _undefined_helper_calls(target: dict, params: list[str], expr) -> tuple[str, str] | None:
    bound = _top_level_bound_names(target["data"].get("tree"))
    if "*" in bound:
        return None
    calls = []
    for node in ast.walk(expr):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.keywords or len(node.args) != 1:
            continue
        callee = node.func.id
        argument = node.args[0]
        if callee in params:
            continue
        if not _safe_helper_name(callee) or callee in bound:
            return None
        if isinstance(argument, ast.Name) and argument.id in params:
            calls.append((callee, argument.id))
    names = {callee for callee, _arg in calls}
    if len(names) != 1 or len(calls) != 1:
        return None
    return calls[0]


def _replace_helper_calls(expr, helper_name: str, arg_name: str, delta: int):
    class _Replace(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if (isinstance(node.func, ast.Name) and node.func.id == helper_name
                    and not node.keywords and len(node.args) == 1
                    and isinstance(node.args[0], ast.Name) and node.args[0].id == arg_name):
                return ast.BinOp(
                    left=ast.Name(id=arg_name, ctx=ast.Load()),
                    op=ast.Add(),
                    right=ast.Constant(value=delta),
                )
            return node
    return _Replace().visit(copy.deepcopy(expr))


def _configured_test_match(path: str, test_files: set[str], test_dirs: set[str]) -> bool:
    norm = path.replace("\\", "/").lstrip("./").lower()
    for name in test_files:
        if norm == str(name).replace("\\", "/").lstrip("./").lower():
            return True
    for directory in test_dirs:
        target = str(directory).replace("\\", "/").lower().strip("/")
        if target and (norm == target or norm.startswith(target + "/")):
            return True
    return False


def _is_skipped_test_node(node) -> bool:
    for decorator in getattr(node, "decorator_list", ()) or ():
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Attribute):
            name = target.attr
        elif isinstance(target, ast.Name):
            name = target.id
        else:
            name = ""
        if name in _SKIP_DECORATORS:
            return True
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for child in ast.walk(node):
            if isinstance(child, ast.Call) and _call_name(child.func) == "skipTest":
                return True
    return False


def _iter_unskipped_nodes(tree):
    def walk(node):
        if _is_skipped_test_node(node):
            return
        yield node
        for _field, value in ast.iter_fields(node):
            if isinstance(value, ast.AST):
                yield from walk(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        yield from walk(item)

    yield from walk(tree)


def _test_reference_evidence(files: dict, name: str, *,
                             test_command=None, work=None) -> str | None:
    """Return a configured test source that calls or imports the function."""
    test_files, test_dirs = _configured_test_targets(test_command, work)
    configured = bool(test_files or test_dirs)
    for path, data in files.items():
        if configured:
            if not _configured_test_match(path, test_files, test_dirs):
                continue
        elif not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data["tree"]
        if tree is None:
            continue
        for node in _iter_unskipped_nodes(tree):
            if isinstance(node, ast.Call) and _call_name(node.func) == name:
                return f"repository:{path}"
            if isinstance(node, ast.ImportFrom) and any(
                (alias.asname or alias.name) == name for alias in node.names
            ):
                return f"repository:{path}"
    return None


def _rename_request(task: str) -> tuple[str, str] | None:
    text = str(task)
    if _negates_keyword(task, r"\brenam(?:e|es|ing|ed)\b"):
        return None
    matches = list(_RENAME_REQUEST_RE.finditer(text))
    if len(matches) != 1:
        return None
    return matches[0].group(1), matches[0].group(2)


def _rename_name_problem(name: str, role: str) -> str | None:
    if not isinstance(name, str) or not name.isidentifier():
        return f"{role} name is not a valid identifier"
    if keyword.iskeyword(name):
        return f"{role} name {name} is a Python keyword"
    if name.startswith("__") and name.endswith("__"):
        return f"{role} name {name} is a dunder name"
    if hasattr(builtins, name):
        return f"{role} name {name} is a builtin"
    if name in code_gate69.FUN:
        return f"{role} name {name} is reserved by the bounded verifier"
    return None


def _rename_names_problem(old: str, new: str) -> str | None:
    if old == new:
        return "new name must differ from old name"
    return (
        _rename_name_problem(old, "source function")
        or _rename_name_problem(new, "new function")
    )


def _binding_counts(tree) -> dict[str, int]:
    counts: dict[str, int] = {}

    def add(name: str) -> None:
        counts[name] = counts.get(name, 0) + 1

    if tree is None:
        return counts
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            add(node.id)
        elif isinstance(node, ast.arg):
            add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    add(alias.asname or alias.name)
        elif hasattr(ast, "MatchAs") and isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            add(node.name)
        elif hasattr(ast, "MatchMapping") and isinstance(node, ast.MatchMapping) and node.rest:
            add(node.rest)
    return counts


def _all_bound_names(tree) -> set[str]:
    names = set(_binding_counts(tree))
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
                names.add("*")
    return names


def _module_matches_target(module: str | None, target_path: str) -> bool:
    if not module:
        return False
    path = target_path.replace("\\", "/")
    if path.endswith(".py"):
        path = path[:-3]
    candidates = {path.split("/")[-1], path.replace("/", ".")}
    return module in candidates or any(
        "." in candidate and module.endswith("." + candidate) for candidate in candidates
    )


def _rename_reference_problem(tree, old: str) -> str | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
            return "module has a wildcard import that could hide callers"
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == old:
            return f"source function {old} is referenced as an attribute"
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, str) and old in value:
                return f"source function {old} is referenced in a string literal"
            if isinstance(value, bytes) and old.encode("utf-8") in value:
                return f"source function {old} is referenced in a bytes literal"
    call_names = {
        id(node.func) for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == old
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == old:
            if id(node) in call_names and isinstance(node.ctx, ast.Load):
                continue
            if isinstance(node.ctx, ast.Store):
                return f"source function {old} is rebound or redefined"
            return f"source function {old} is referenced outside a plain call"
    return None


def _rename_test_evidence(files: dict, target: dict, old: str, new: str,
                          *, test_command=None, work=None) -> tuple[dict | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    configured = bool(test_files or test_dirs)
    test_paths = []
    for path, data in files.items():
        if path == target["path"] or data.get("tree") is None:
            continue
        if configured:
            if _configured_test_match(path, test_files, test_dirs):
                test_paths.append(path)
        elif _is_test_file(path, test_files, test_dirs):
            test_paths.append(path)
    if not test_paths:
        return None, "no configured test file was found for rename coverage"
    target_tree = target["data"].get("tree")
    functions_by_name = {
        stmt.name: stmt for stmt in target_tree.body if isinstance(stmt, ast.FunctionDef)
    } if target_tree is not None else {}
    graph: dict[str, set[str]] = {}
    for name, node in functions_by_name.items():
        called = set()
        for sub in ast.walk(node):
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                    and sub.func.id in functions_by_name):
                called.add(sub.func.id)
        graph[name] = called

    def reaches_old(start: str) -> bool:
        seen = set()
        stack = [start]
        while stack:
            current = stack.pop()
            if current == old:
                return True
            if current in seen:
                continue
            seen.add(current)
            stack.extend(graph.get(current, ()))
        return False

    direct_old: list[str] = []
    forward_tests: set[str] = set()
    callers: set[str] = set()
    for path in sorted(set(test_paths)):
        tree = files[path]["tree"]
        aliases = set()
        wildcard = False
        imported_target_names = set()
        loaded = set()
        for node in _iter_unskipped_nodes(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if _module_matches_target(alias.name, target["path"]):
                        aliases.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and _module_matches_target(node.module, target["path"]):
                for alias in node.names:
                    if alias.name == "*":
                        wildcard = True
                    else:
                        imported_target_names.add(alias.asname or alias.name)
                        if alias.name == old:
                            direct_old.append(path)
                        if alias.name == new:
                            forward_tests.add(path)
        for node in _iter_unskipped_nodes(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
            elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                  and node.value.id in aliases):
                imported_target_names.add(node.attr)
                if node.attr == old:
                    direct_old.append(path)
                if node.attr == new:
                    forward_tests.add(path)
        if old in loaded:
            direct_old.append(path)
        if new in loaded and (wildcard or new in imported_target_names):
            forward_tests.add(path)
        for name in imported_target_names | (loaded if wildcard else set()):
            if name in functions_by_name and name != old:
                callers.add(name)
    if direct_old:
        return None, f"configured tests reference {old} directly; a single-file rename would break them"
    covered_callers = sorted(name for name in callers if reaches_old(name))
    if covered_callers:
        return {
            "mode": "internal",
            "callers": covered_callers,
            "tests": sorted(set(test_paths)),
        }, ""
    if forward_tests:
        return {"mode": "forward", "callers": [], "tests": sorted(forward_tests)}, ""
    return None, f"configured tests do not cover calling {old} or fail on missing new name {new}"


def _rename_edit(target: dict, old: str, new: str) -> tuple[dict | None, list[int] | None]:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    node = target["node"]
    start, end = _byte_offsets(text, node)
    function_text = raw[start:end].decode("utf-8")
    match = re.match(r"def\s+(" + re.escape(old) + r")\b", function_text)
    if not match:
        return None, None
    definition = [start + match.start(1), start + match.end(1)]
    spans = {(definition[0], definition[1])}
    for sub in ast.walk(target["data"].get("tree")):
        if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                and sub.func.id == old):
            cstart, cend = _byte_offsets(text, sub.func)
            if raw[cstart:cend].decode("utf-8") != old:
                return None, None
            spans.add((cstart, cend))
    new_raw = bytearray(raw)
    for s, e in sorted(spans, reverse=True):
        new_raw[s:e] = new.encode("utf-8")
    try:
        new_text = new_raw.decode("utf-8")
        ast.parse(new_text, filename=target["path"])
    except (SyntaxError, UnicodeError, ValueError):
        return None, None
    if new_text == text:
        return None, None
    return {"path": target["path"], "old": text, "new": new_text}, definition


def _rename_target(files: dict, functions: dict, old: str) -> tuple[dict | None, str]:
    entries = functions.get(old, [])
    if len(entries) > 1:
        return None, f"function {old} is defined more than once; ambiguous rename target"
    if len(entries) == 1:
        return entries[0], ""
    found = []
    for path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == old:
                return None, f"rename target {old} is async; refusing"
            if isinstance(node, ast.FunctionDef) and node.name == old:
                found.append((path, node))
    for _path, node in found:
        if node.decorator_list:
            return None, f"rename target {old} is decorated; refusing"
    if found:
        return None, f"rename target {old} is nested or not a top-level function; refusing"
    return None, f"could not match rename source function {old} in repository"


def _try_rename_repair(name: str, target: dict, old: str, new: str, files: dict, *,
                       test_command=None, work=None, budget: int = 0) -> tuple[dict | None, dict]:
    info = {"strategy": "rename-function", "steps": 0, "reason": ""}
    problem = _rename_names_problem(old, new)
    if problem:
        info["reason"] = problem
        return None, info
    if name != old:
        info["reason"] = "rename target does not match the requested source function"
        return None, info
    tree = target["data"].get("tree")
    node = target.get("node")
    if tree is None or not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        info["reason"] = "rename needs a plain top-level Python function definition"
        return None, info
    if node.decorator_list:
        info["reason"] = f"rename target {old} is decorated; refusing"
        return None, info
    if not any(stmt is node for stmt in tree.body):
        info["reason"] = f"rename target {old} is nested; refusing"
        return None, info
    counts = _binding_counts(tree)
    if counts.get(old, 0) != 1:
        info["reason"] = f"rename target {old} is redefined or rebound in the module"
        return None, info
    all_bound = _all_bound_names(tree)
    if new in all_bound:
        info["reason"] = f"new name {new} already exists or is bound in the module"
        return None, info
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Name) and sub.id == new:
            info["reason"] = f"new name {new} already appears in the module"
            return None, info
        if isinstance(sub, ast.Attribute) and sub.attr == new:
            info["reason"] = f"new name {new} already appears as an attribute in the module"
            return None, info
    problem = _rename_reference_problem(tree, old)
    if problem:
        info["reason"] = problem
        return None, info
    evidence, reason = _rename_test_evidence(
        files, target, old, new, test_command=test_command, work=work,
    )
    if evidence is None:
        info["reason"] = reason
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    edit, definition = _rename_edit(target, old, new)
    if edit is None or definition is None:
        info["reason"] = "could not build a unique rename edit"
        return None, info
    call_sites = 0
    for sub in ast.walk(tree):
        if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                and sub.func.id == old):
            call_sites += 1
    info["edit"] = edit
    info["rename"] = {
        "old": old,
        "new": new,
        "path": target["path"],
        "definition": definition,
        "call_sites": call_sites,
        "test_mode": evidence["mode"],
        "callers": evidence.get("callers", []),
        "tests": evidence.get("tests", []),
    }
    info["reason"] = (
        f"single-file rename from {old} to {new} passed reference checks and configured test evidence"
    )
    return edit, info


def _missing_test_names(files: dict, target_path: str, *, test_command=None, work=None) -> dict[str, set[str]]:
    data = files.get(target_path) or {}
    tree = data.get("tree")
    if tree is None:
        return {}
    module_bound = _all_bound_names(tree)
    test_files, test_dirs = _configured_test_targets(test_command, work)
    configured = bool(test_files or test_dirs)
    missing: dict[str, set[str]] = {}
    for path, test_data in files.items():
        if path == target_path or test_data.get("tree") is None:
            continue
        if configured:
            if not _configured_test_match(path, test_files, test_dirs):
                continue
        elif not _is_test_file(path, test_files, test_dirs):
            continue
        test_tree = test_data["tree"]
        test_bound = _all_bound_names(test_tree)
        aliases = set()
        wildcard = False
        for node in _iter_unskipped_nodes(test_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if _module_matches_target(alias.name, target_path):
                        aliases.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and _module_matches_target(node.module, target_path):
                for alias in node.names:
                    if alias.name == "*":
                        wildcard = True
                    elif alias.name not in module_bound:
                        missing.setdefault(alias.name, set()).add(path)
        for node in _iter_unskipped_nodes(test_tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id in aliases):
                if not node.attr.startswith("__") and node.attr not in module_bound:
                    missing.setdefault(node.attr, set()).add(path)
            elif (wildcard and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)):
                name = node.id
                if (not name.startswith("__") and name not in module_bound
                        and name not in test_bound and not keyword.iskeyword(name)
                        and not hasattr(builtins, name) and name not in ("self", "cls")):
                    missing.setdefault(name, set()).add(path)
    return missing


def _discover_rename_defects(files: dict, functions: dict, *, test_command=None, work=None) -> list[dict]:
    by_path: dict[str, list[str]] = {}
    for name, entries in functions.items():
        for entry in entries:
            by_path.setdefault(entry["path"], []).append(name)
    defects = []
    for path in sorted(by_path):
        data = files.get(path) or {}
        tree = data.get("tree")
        if tree is None:
            continue
        top_functions = [stmt for stmt in tree.body if isinstance(stmt, ast.FunctionDef)]
        if len(top_functions) != 1:
            continue
        old = top_functions[0].name
        if old not in by_path[path] or len(functions.get(old, [])) != 1:
            continue
        target = functions[old][0]
        if _is_test_file(path, *_configured_test_targets(test_command, work)):
            continue
        for new, test_paths in sorted(_missing_test_names(
                files, path, test_command=test_command, work=work).items()):
            if new == old:
                continue
            edit, info = _try_rename_repair(
                old, target, old, new, files,
                test_command=test_command, work=work, budget=1,
            )
            if edit is None or info.get("rename", {}).get("test_mode") != "forward":
                continue
            params, expr = _simple_return(target)
            inventory = data.get("inventory") or {}
            related = _related_tests(
                files, old, path, *_configured_test_targets(test_command, work),
            )
            defects.append({
                "id": f"{path}:{target['node'].lineno}:{old}",
                "function": old,
                "path": path,
                "line": target["node"].lineno,
                "params": list(params or []),
                "current_expression": ast.unparse(expr) if expr is not None else "",
                "selected_tests": sorted(set(related) | set(test_paths)),
                "source_sha256": inventory.get("sha256"),
                "example_count": len(test_paths),
                "examples": [],
                "evidence_kind": "rename",
                "task": f"Rename {old}() to {new}().",
                "rename": info.get("rename"),
                "observed": "configured test references a missing name that matches a unique top-level function rename evidence",
            })
    return defects


def _is_test_only_request(task: str) -> bool:
    return bool(_TEST_ONLY_TASK_RE.search(str(task)))


def _named_python_files(task: str, files: dict) -> list[str]:
    paths = set()
    for token in re.findall(
        r"(?<![A-Za-z0-9_./-])((?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py)(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_])",
        str(task),
    ):
        norm = token.replace("\\", "/").lstrip("./")
        if norm in files:
            paths.add(norm)
            continue
        matches = [path for path in files if path.rsplit("/", 1)[-1] == norm]
        if len(matches) == 1:
            paths.add(matches[0])
    return sorted(paths)


def _requested_functions(task: str, functions: dict) -> list[str]:
    names = []
    for name, entries in functions.items():
        if len(entries) != 1:
            continue
        pattern = (
            rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(|"
            rf"\b(?:fix|repair|correct|update|change|edit)\s+(?:the\s+)?{re.escape(name)}\b"
        )
        if re.search(pattern, str(task), re.I):
            names.append(name)
    return sorted(names)


def _request_task_shape(task: str, files: dict, functions: dict) -> tuple[str | None, str]:
    text = str(task)
    if _is_test_only_request(text):
        return (
            "test-only-change",
            "test-only request needs a test change, which is not an allowed repair kind",
        )
    named_files = _named_python_files(text, files)
    if len(named_files) >= 2:
        return "multi-file-change", "fix spans more than one file; refusing a multi-file edit"
    referenced_paths = set()
    for name in _requested_functions(text, functions):
        for entry in functions.get(name, []):
            referenced_paths.add(entry["path"])
    if len(referenced_paths) >= 2:
        return "multi-file-change", "fix spans more than one file; refusing a multi-file edit"
    return None, ""


def _discover_request_defects(work, files: dict, functions: dict, *, test_command=None) -> list[dict]:
    try:
        raw = repo.git(work, "ls-files", "-z", "--", *_TASK_REQUEST_FILES)
    except (ValueError, OSError) as exc:
        raise CliError(
            "native-planner repair step request-list failed for "
            f"{work}: {type(exc).__name__}: {exc}"
        ) from exc
    names = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    test_files, test_dirs = _configured_test_targets(test_command, work)
    defects = []
    for name in names:
        norm = None
        try:
            norm = repo.relpath(name).as_posix()
            if norm not in _TASK_REQUEST_FILES:
                continue
            path = repo.safe_path(work, norm)
            if path.is_symlink() or not path.is_file():
                continue
            raw_bytes, text = repo.read_text(path)
        except (OSError, ValueError, UnicodeError) as exc:
            raise CliError(
                "native-planner repair step request-read failed for "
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
        if not task or len(task) > 4000:
            continue
        kind, reason = _request_task_shape(task, files, functions)
        if kind is None and not _membership_negation_request(task) and not _sort_reverse_request(task) and not _string_case_request(task) and not _dict_get_default_request(task) and not _boolean_operator_request(task) and not _comparison_swap_request(task) and not _comparison_boundary_request(task):
            continue
        named_files = _named_python_files(task, files)
        requested = _requested_functions(task, functions)
        if kind is None:
            if _membership_negation_request(task):
                defect = _membership_negation_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _sort_reverse_request(task):
                defect = _sort_reverse_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _string_case_request(task):
                defect = _string_case_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _dict_get_default_request(task):
                defect = _dict_get_default_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _boolean_operator_request(task):
                defect = _boolean_operator_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _comparison_swap_request(task):
                defect = _comparison_swap_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            elif _comparison_boundary_request(task):
                defect = _comparison_boundary_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            else:
                defect = _comparison_swap_request_defect(
                    task, files, functions, norm=norm, line_number=line_number,
                    requested=requested, named_files=named_files,
                    test_command=test_command, work=work,
                )
            if defect is not None:
                defects.append(defect)
            continue
        function_label = ", ".join(requested) if requested else (
            named_files[0] if named_files else Path(norm).stem
        )
        target_path = named_files[0] if named_files else norm
        selected_tests = [
            item for item in named_files if _is_test_file(item, test_files, test_dirs)
        ]
        for name_value in requested:
            for entry in functions.get(name_value, []):
                selected_tests.extend(_related_tests(
                    files, name_value, entry["path"], test_files, test_dirs,
                ))
        inventory = (files.get(target_path) or {}).get("inventory") or {}
        defects.append({
            "id": f"{norm}:{line_number}:{kind}",
            "function": function_label,
            "path": target_path,
            "line": line_number,
            "params": [],
            "current_expression": "",
            "selected_tests": sorted(set(selected_tests)),
            "source_sha256": inventory.get("sha256"),
            "example_count": len(requested) or len(named_files) or 1,
            "examples": [],
            "evidence_kind": "test-only-request" if kind == "test-only-change" else "multi-file-request",
            "refusal_kind": kind,
            "task": task,
            "request_path": norm,
            "observed": f"tracked request file {norm} has task shape {kind}: {reason}",
        })
    return defects


def _missing_import_symbol(target: dict, params: list[str], expr) -> str | None:
    bound = _top_level_bound_names(target["data"].get("tree"))
    if "*" in bound:
        return None
    unknown = set()
    for node in ast.walk(expr):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in params or node.id in bound or node.id in code_gate69.FUN:
                continue
            unknown.add(node.id)
    if len(unknown) != 1:
        return None
    symbol = next(iter(unknown))
    if symbol in _IMPORT_SOURCES and not keyword.iskeyword(symbol) and not hasattr(builtins, symbol):
        return symbol
    return None


def _infer_helper_delta(name: str, params: list[str], expr, helper_name: str,
                        arg_name: str, examples: dict) -> int | None:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return None
    matches = []
    for delta in sorted(_NUMBER_WORD_BY_VALUE):
        transformed = _replace_helper_calls(expr, helper_name, arg_name, delta)
        try:
            code_gate69.validate_expression(transformed, set(params))
        except (SyntaxError, ValueError, TypeError):
            continue
        source = _verify_source(name, params, ast.unparse(transformed))
        if code_gate69.verify(source, name, params, cases):
            matches.append(delta)
    return matches[0] if len(matches) == 1 else None


def _expression_repair_available(name: str, params: list[str], expr, examples: dict) -> bool:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    expected_values = []
    for _args, expected, _source in examples.values():
        if expected not in expected_values:
            expected_values.append(expected)
    for candidate in _expression_candidates(expr, params, expected_values, expanded=True):
        source = _verify_source(name, params, ast.unparse(candidate))
        if code_gate69.verify(source, name, params, cases):
            return True
    return False


def _symbolic_task_for_examples(name: str, params: list[str], examples: dict) -> str | None:
    if len(params) != 1 or not examples:
        return None
    arg = params[0]
    matches = []
    for head in _SYMBOLIC_HEADS:
        for map_word in _SYMBOLIC_MAPS:
            for filt in _SYMBOLIC_FILTERS:
                parts = [head]
                if map_word:
                    parts.append(map_word)
                if filt:
                    parts.append(filt)
                parts.append("integers in " + arg)
                description = " ".join(parts)
                candidate = synthesis65.describe(description, name)
                if not candidate or not isinstance(candidate.get("program"), list):
                    continue
                verified, _reason = _verify_symbolic_examples(candidate["program"], examples)
                if verified:
                    matches.append((len(candidate["program"]), description, tuple(candidate["program"])))
    if not matches:
        return None
    shortest = min(item[0] for item in matches)
    programs = {item[2] for item in matches if item[0] == shortest}
    if len(programs) != 1:
        return None
    description = sorted(item[1] for item in matches if item[0] == shortest)[0]
    return f"Fix {name}({arg}) so {description}."


def _repo_exception_cases(files: dict, name: str, params: list[str], *,
                          test_command=None, work=None) -> list[tuple[str, tuple, str]]:
    """Gather assertRaises expectations from configured, non-skipped tests only."""
    test_files, test_dirs = _configured_test_targets(test_command, work)
    configured = bool(test_files or test_dirs)
    cases = []
    seen = set()
    for path, data in files.items():
        if configured:
            if not _configured_test_match(path, test_files, test_dirs):
                continue
        elif not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data["tree"]
        if tree is None:
            continue
        for node in _iter_unskipped_nodes(tree):
            if not isinstance(node, ast.Call) or _call_name(node.func) != "assertRaises":
                continue
            if node.keywords or len(node.args) < 2:
                continue
            exception = node.args[0]
            function = node.args[1]
            if not isinstance(exception, ast.Name) or not isinstance(function, ast.Name):
                continue
            if function.id != name:
                continue
            if any(isinstance(arg, ast.Starred) for arg in node.args[2:]):
                continue
            values = [_literal(arg, bound=False, source=path) for arg in node.args[2:]]
            if len(values) != len(params) or any(value is _UNSET for value in values):
                continue
            try:
                clean = tuple(code_gate69.bounded(value) for value in values)
            except ValueError as exc:
                raise CliError(
                    "native-planner guard-example step bounded-value failed for "
                    f"{path}:{node.lineno} {name}: {type(exc).__name__}: {exc}"
                ) from exc
            key = (exception.id, repr(clean))
            if key in seen:
                continue
            seen.add(key)
            cases.append((exception.id, clean, f"repository:{path}"))
    return cases


def _find_evidence_target(functions: dict, files: dict, task: str, *,
                          test_command=None, work=None) -> tuple[str | None, str]:
    matches = []
    if _wants_zero_guard(task):
        for name in sorted(functions):
            entries = functions[name]
            if len(entries) != 1:
                continue
            target = entries[0]
            params, expr = _simple_return(target)
            if params is None or expr is None or len(params) != 1 or not params:
                continue
            if _is_test_file(target["path"], *_configured_test_targets(test_command, work)):
                continue
            raises = _repo_exception_cases(
                files, name, params, test_command=test_command, work=work,
            )
            if any(exc == "ValueError" and values == (0,) for exc, values, _src in raises):
                matches.append(name)
    if _helper_add_delta(task) is not None:
        for name in sorted(functions):
            entries = functions[name]
            if len(entries) != 1:
                continue
            target = entries[0]
            params, expr = _simple_return(target)
            if params is None or expr is None:
                continue
            if _is_test_file(target["path"], *_configured_test_targets(test_command, work)):
                continue
            if _undefined_helper_calls(target, params, expr) is not None:
                matches.append(name)
    unique = sorted(set(matches))
    if len(unique) == 1:
        return unique[0], ""
    if len(unique) > 1:
        return None, "task matches more than one repository function by evidence: " + ", ".join(unique)
    return None, ""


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


def _literal_ast(value):
    if type(value) is bool:
        return ast.Constant(value=value)
    if type(value) is int and abs(value) <= code_gate69.MAX_INT:
        return ast.Constant(value=value)
    if type(value) is str and len(value) <= 200:
        return ast.Constant(value=value)
    if type(value) in (list, tuple) and len(value) <= 16:
        items = [_literal_ast(item) for item in value]
        if any(item is None for item in items):
            return None
        if type(value) is list:
            return ast.List(elts=items, ctx=ast.Load())
        return ast.Tuple(elts=items, ctx=ast.Load())
    return None


def _has_symbolic_wording(task: str) -> bool:
    return any(True for _ in synthesis65.GRAMMAR.finditer(_symbolic_normalized(str(task))))


_MISSING_RETURN_TASK_RE = re.compile(
    r"\b(?:missing\s+return|add\s+(?:a\s+)?return|restore\s+(?:the\s+)?return|"
    r"falls?\s+off\s+the\s+end|no\s+return|returns?|returning)\b",
    re.I,
)
_RETURN_EXPR_RE = re.compile(
    r"\b(?:returns|returning)\s+(?P<expr>[^.;!?]+?)(?=\s+(?:and\s+)?(?:returns|returning)\b|[.;!?]|$)",
    re.I,
)
_LEADING_EXPR_RE = re.compile(
    r"^\s*(?:the\s+(?:value|number|constant|literal)\s+)?"
    r"(?P<expr>-?\d+|True|False|None|'[^']*'|\"[^\"]*\"|"
    r"[A-Za-z_][A-Za-z0-9_]*(?:\s*\([^)]*\))?"
    r"(?:\s*[+\-*/%]\s*[A-Za-z_0-9]+)*)"
)


def _missing_return_request(task: str) -> bool:
    return bool(_MISSING_RETURN_TASK_RE.search(str(task)))


def _task_return_expression(task: str, params: list[str] | None):
    text = str(task)
    matches = list(_RETURN_EXPR_RE.finditer(text))
    if not matches:
        return None, "", ""
    parsed = []
    for match in matches:
        raw = match.group("expr").strip()
        raw = re.sub(r"^the\s+(?:value|number|constant|literal)\s+", "", raw, flags=re.I)
        node = None
        try:
            node = ast.parse(raw, mode="eval").body
        except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
            leading = _LEADING_EXPR_RE.match(raw)
            if leading:
                try:
                    node = ast.parse(leading.group("expr"), mode="eval").body
                except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
                    node = None
        if node is None:
            return None, "", "task return expression is not a plain supported expression"
        parsed.append(node)
    keys = {ast.dump(node, include_attributes=False) for node in parsed}
    if len(keys) > 1:
        return None, "", "task names more than one return value; ambiguous expected return value"
    node = parsed[0]
    if params is not None:
        try:
            code_gate69.validate_expression(node, set(params))
        except (SyntaxError, ValueError, TypeError):
            return None, "", "task return expression is not a plain supported expression"
    return node, ast.unparse(node), ""


def _function_def_count(tree, name: str) -> int:
    if tree is None:
        return 0
    return sum(
        1 for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    )


def _task_function_names(task: str, files: dict) -> list[str]:
    names = set()
    for data in files.values():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(node.name)
    matches = []
    text = str(task)
    for name in sorted(names):
        pattern = (
            rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\(|"
            rf"\b(?:def|function|func|method)\s+{re.escape(name)}\b|"
            rf"\b(?:fix|repair|correct|make|change|update|edit)\s+(?:the\s+)?{re.escape(name)}\b|"
            rf"\b{re.escape(name)}\s+function\b"
        )
        if re.search(pattern, text, re.I):
            matches.append(name)
    return matches


def _missing_return_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing missing-return repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing missing-return repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing missing-return repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing missing-return repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing missing-return repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    for node in found:
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing missing-return repair"
    if found:
        return None, f"function {name} is nested; refusing missing-return repair"
    return None, f"could not match missing-return target function {name} in repository"


def _returns_on_all_paths(body) -> bool:
    def stmt_returns_all(stmt) -> bool:
        if isinstance(stmt, ast.Return):
            return True
        if isinstance(stmt, ast.If):
            return (
                bool(stmt.orelse)
                and all(stmt_returns_all(item) for item in stmt.body)
                and all(stmt_returns_all(item) for item in stmt.orelse)
            )
        if isinstance(stmt, ast.Try):
            if stmt.finalbody and all(stmt_returns_all(item) for item in stmt.finalbody):
                return True
            if (stmt.handlers and all(stmt_returns_all(item) for item in stmt.body)
                    and all(stmt_returns_all(item) for handler in stmt.handlers for item in handler.body)):
                return not stmt.orelse or all(stmt_returns_all(item) for item in stmt.orelse)
            return False
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            return bool(stmt.body) and all(stmt_returns_all(item) for item in stmt.body)
        return False

    return any(stmt_returns_all(stmt) for stmt in body)


def _control_flow_problem(body) -> str | None:
    control_nodes = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Raise, ast.Assert)
    nested_nodes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                    ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if hasattr(ast, "Match"):
        control_nodes = control_nodes + (ast.Match,)
    for stmt in body:
        for node in ast.walk(stmt):
            if isinstance(node, control_nodes):
                return "function control flow is nested or has loops or try/except"
            if isinstance(node, nested_nodes):
                return "function body contains nested definitions or loops"
    return None


def _missing_return_shape(target: dict) -> list[str] | None:
    node = target.get("node")
    tree = target["data"].get("tree")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return None
    if node.decorator_list:
        return None
    if tree is None or not any(stmt is node for stmt in tree.body):
        return None
    params = _simple_params(node)
    if params is None:
        return None
    if _returns_on_all_paths(node.body) or _control_flow_problem(node.body) is not None:
        return None
    return params


def _looks_like_missing_return(target: dict) -> bool:
    node = target.get("node")
    tree = target["data"].get("tree")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return False
    if node.decorator_list:
        return False
    if tree is None or not any(stmt is node for stmt in tree.body):
        return False
    if _simple_params(node) is None:
        return False
    return not _returns_on_all_paths(node.body)


def _candidate_matches_examples(candidate, params: list[str], cases) -> bool:
    try:
        code_gate69.validate_expression(candidate, set(params))
    except (SyntaxError, ValueError, TypeError):
        return False
    for args, expected in cases:
        try:
            actual = code_gate69.evaluate(candidate, dict(zip(params, args)), [code_gate69.MAX_FUEL])
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return False
        if not code_gate69.exact(actual, expected):
            return False
    return True


def _infer_missing_return_expression(name: str, params: list[str], body, examples: dict,
                                    task_expr=None) -> tuple[ast.AST | None, str]:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if len(cases) < 2:
        return None, "only one example exists; refusing missing-return repair"

    def unique_candidates(candidates):
        seen = set()
        matches = []
        for candidate in candidates:
            try:
                key = ast.dump(candidate, include_attributes=False)
            except (TypeError, ValueError):
                continue
            if key in seen:
                continue
            seen.add(key)
            if _candidate_matches_examples(candidate, params, cases):
                matches.append(candidate)
        return matches

    if task_expr is not None:
        matches = unique_candidates([task_expr])
        if len(matches) == 1:
            return matches[0], ""
        return None, f"task return expression {ast.unparse(task_expr)} does not match repository examples"

    body_candidates = []
    for stmt in body:
        if isinstance(stmt, ast.Expr) and not (isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)):
            body_candidates.append(copy.deepcopy(stmt.value))
        elif isinstance(stmt, ast.Assign):
            body_candidates.append(copy.deepcopy(stmt.value))
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            body_candidates.append(copy.deepcopy(stmt.value))
    matches = unique_candidates(body_candidates)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, (
            "ambiguous expected return value: multiple safe expressions match repository examples: "
            + ", ".join(ast.unparse(item) for item in matches[:3])
        )

    tier2 = []
    expected_values = []
    for _args, expected, _source in examples.values():
        if expected not in expected_values:
            expected_values.append(expected)
    if len(expected_values) == 1:
        literal = _literal_ast(expected_values[0])
        if literal is not None:
            tier2.append(literal)
    for param in params:
        tier2.append(ast.Name(id=param, ctx=ast.Load()))
    ops = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    for index, left in enumerate(params):
        for other_index, right in enumerate(params):
            if index == other_index:
                continue
            for op_type in ops:
                if op_type in (ast.Add, ast.Mult) and other_index < index:
                    continue
                tier2.append(ast.BinOp(
                    left=ast.Name(id=left, ctx=ast.Load()), op=op_type(),
                    right=ast.Name(id=right, ctx=ast.Load()),
                ))
    for param in params:
        for constant in (1, 2, -1, -2):
            for op_type in (ast.Add, ast.Sub):
                tier2.append(ast.BinOp(
                    left=ast.Name(id=param, ctx=ast.Load()), op=op_type(),
                    right=ast.Constant(value=constant),
                ))
        for constant in (2, -1, -2):
            tier2.append(ast.BinOp(
                left=ast.Name(id=param, ctx=ast.Load()), op=ast.Mult(),
                right=ast.Constant(value=constant),
            ))
    matches = unique_candidates(tier2)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, (
            "ambiguous expected return value: multiple safe expressions match repository examples: "
            + ", ".join(ast.unparse(item) for item in matches[:3])
        )

    tier3 = []
    for param in params:
        for builtin in ("sum", "sorted", "len", "bool", "abs", "min", "max", "all", "any"):
            tier3.append(ast.Call(
                func=ast.Name(id=builtin, ctx=ast.Load()),
                args=[ast.Name(id=param, ctx=ast.Load())], keywords=[],
            ))
        tier3.append(ast.Call(
            func=ast.Attribute(value=ast.Name(id=param, ctx=ast.Load()), attr="strip", ctx=ast.Load()),
            args=[], keywords=[],
        ))
        tier3.append(ast.Subscript(
            value=ast.Name(id=param, ctx=ast.Load()),
            slice=ast.Slice(
                lower=None, upper=None,
                step=ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=1)),
            ),
            ctx=ast.Load(),
        ))
    matches = unique_candidates(tier3)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, (
            "ambiguous expected return value: multiple safe expressions match repository examples: "
            + ", ".join(ast.unparse(item) for item in matches[:3])
        )
    return None, "no plain safe return expression matched all repository examples"


def _append_return_edit(target: dict, expr_text: str) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    node = target["node"]
    start, end = _byte_offsets(text, node)
    old_func = raw[start:end].decode("utf-8")
    if not old_func or text.count(old_func) != 1:
        return None
    if node.body and node.body[0].lineno == node.lineno:
        new_func = old_func.rstrip() + f"; return {expr_text}"
    else:
        lines = text.splitlines()
        first = node.body[0]
        indent = re.match(r"[ \t]*", lines[first.lineno - 1]).group(0) if lines else "    "
        new_func = old_func.rstrip("\n") + f"\n{indent}return {expr_text}"
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _find_missing_return_evidence_target(files: dict, functions: dict, task: str, *,
                                         test_command=None, work=None) -> tuple[str | None, str]:
    task_expr, _task_text, task_problem = _task_return_expression(task, None)
    if task_problem:
        return None, task_problem
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    saw_valid_expression = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        params = _missing_return_shape(target)
        if params is None:
            continue
        saw_candidate = True
        if task_expr is not None:
            try:
                code_gate69.validate_expression(task_expr, set(params))
            except (SyntaxError, ValueError, TypeError):
                continue
            saw_valid_expression = True
        issues: list[str] = []
        examples = _repo_examples(
            files, name, params, test_command=test_command, work=work, issues=issues,
        )
        if issues or len(examples) < 2:
            continue
        expr, _reason = _infer_missing_return_expression(
            name, params, target["node"].body, examples, task_expr,
        )
        if expr is None:
            continue
        matches.append(name)
    if task_expr is not None and saw_candidate and not saw_valid_expression:
        return None, "task return expression is not a plain supported expression"
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match missing-return repair: " + ", ".join(sorted(matches))
    return None, ""


def _try_missing_return(name: str, target: dict, task: str, examples: dict, budget: int) -> tuple[dict | None, dict]:
    info = {"strategy": "missing-return", "steps": 0, "reason": ""}
    node = target.get("node")
    tree = target["data"].get("tree")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        info["reason"] = f"function {name} is async or not a plain function; refusing missing-return repair"
        return None, info
    if node.decorator_list:
        info["reason"] = f"function {name} is decorated; refusing missing-return repair"
        return None, info
    if tree is None or not any(stmt is node for stmt in tree.body):
        info["reason"] = f"function {name} is nested; refusing missing-return repair"
        return None, info
    if _function_def_count(tree, name) != 1:
        info["reason"] = f"function {name} is redefined or defined more than once; refusing missing-return repair"
        return None, info
    params = _simple_params(node)
    if params is None:
        info["reason"] = f"function {name} is not a supported simple function; refusing missing-return repair"
        return None, info
    if _returns_on_all_paths(node.body):
        info["reason"] = f"function {name} already returns on every path; refusing missing-return repair"
        return None, info
    problem = _control_flow_problem(node.body)
    if problem:
        info["reason"] = problem + "; refusing missing-return repair"
        return None, info
    if not examples:
        info["reason"] = "configured tests do not cover the new return value with literal assertions; refusing missing-return repair"
        return None, info
    if len(examples) < 2:
        info["reason"] = "only one example exists; refusing missing-return repair"
        return None, info
    task_expr, _task_text, task_problem = _task_return_expression(task, params)
    if task_problem:
        info["reason"] = task_problem + "; refusing missing-return repair"
        return None, info
    expr, reason = _infer_missing_return_expression(name, params, node.body, examples, task_expr)
    if expr is None:
        info["reason"] = reason + "; refusing missing-return repair"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    info["steps"] += 1
    expr_text = ast.unparse(expr)
    edit = _append_return_edit(target, expr_text)
    if edit is None:
        info["reason"] = "could not build a unique missing-return edit"
        return None, info
    info["edit"] = edit
    info["expression"] = expr_text
    info["missing_return"] = {
        "expression": expr_text,
        "examples": len(examples),
        "path": target["path"],
        "verified": True,
    }
    info["reason"] = f"appended return {expr_text} after repository examples pinned the missing return value"
    return edit, info


_COMPARISON_BOUNDARY_TASK_RE = re.compile(
    r"\b(?:comparison|compare|boundary|off[- ]by[- ]one|threshold)\b", re.I,
)
_COMPARISON_OP_SYMBOLS = {
    ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=",
    ast.Eq: "==", ast.NotEq: "!=",
}
_COMPARISON_BOUNDARY_ALT = {
    ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Lt: ast.LtE, ast.LtE: ast.Lt,
}
_COMPARISON_ASSERT_RAISES = ("__comparison_assert_raises__",)
_COMPARISON_ASSERT_PASSES = ("__comparison_assert_passes__",)
_COMPARISON_ASSERT_NONE = ("__comparison_assert_none__",)


class _ComparisonAssertionFailure(Exception):
    pass
_COMPARISON_ALL_OPS = (ast.Eq, ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE)


def _comparison_boundary_request(task: str) -> bool:
    return bool(_COMPARISON_BOUNDARY_TASK_RE.search(str(task)))


def _comparison_boundary_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                        line_number: int, requested: list[str], named_files: list[str],
                                        test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:comparison-boundary-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "comparison-boundary",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "comparison-boundary-refused",
            "observed": "comparison-boundary request must name exactly one function; refusing comparison-boundary repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _comparison_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "comparison-boundary-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    structure = _comparison_boundary_structure(target)
    if structure["status"] != "ok":
        reason = structure.get("reason") or (
            "no single comparison boundary in target function; refusing comparison-boundary repair"
        )
        base.update({"refusal_kind": "comparison-boundary-refused", "observed": reason})
        return base
    issues: list[str] = []
    examples = _comparison_boundary_examples(
        files, target_name, structure["params"], kind=structure["kind"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        base.update({
            "refusal_kind": "comparison-boundary-refused",
            "observed": "; ".join(issues[:3]),
        })
        return base
    result = _comparison_boundary_evaluate(structure, examples, explicit=True)
    if result["status"] != "accepted":
        base.update({"refusal_kind": "comparison-boundary-refused", "observed": result["reason"]})
        return base
    base.update({
        "current_expression": ast.unparse(structure["compare"]),
        "example_count": result["examples"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single {result['kind']} comparison {result['from']} -> {result['to']} "
            f"passes literal boundary evidence"
        ),
        "comparison": {
            "kind": result["kind"], "from": result["from"], "to": result["to"],
            "boundary": result["boundary"],
        },
    })
    return base


def _comparison_operand_issue(item) -> str | None:
    if isinstance(item, ast.Name):
        return None
    if isinstance(item, ast.Constant):
        if type(item.value) is float:
            return ("float operands are not supported; comparison operands must be plain "
                    "integers; refusing comparison-boundary repair")
        if type(item.value) is not int:
            return "comparison operands are not integers; refusing comparison-boundary repair"
        return None
    if isinstance(item, ast.Call):
        if not isinstance(item.func, ast.Name) or item.keywords:
            return ("operand is a function call with side effects (side-effect call); "
                    "refusing comparison-boundary repair")
        fname = item.func.id
        if fname == "len":
            if len(item.args) == 1 and isinstance(item.args[0], ast.Name):
                return None
            if len(item.args) == 1 and isinstance(item.args[0], ast.Constant):
                issue = _comparison_operand_issue(item.args[0])
                if issue and "float" in issue:
                    return issue
            return ("operand call must be len(name) or an int(...) cast of a plain integer "
                    "form; refusing comparison-boundary repair")
        if fname == "int":
            if len(item.args) != 1:
                return ("operand int(...) call must have one plain integer argument; "
                        "refusing comparison-boundary repair")
            return _comparison_operand_issue(item.args[0])
        if fname == "abs":
            if len(item.args) == 1 and isinstance(item.args[0], (ast.Name, ast.Constant)):
                return _comparison_operand_issue(item.args[0])
            return ("operand abs(...) call must use a plain integer argument; "
                    "refusing comparison-boundary repair")
        return ("operand is a function call with side effects (side-effect call); "
                "refusing comparison-boundary repair")
    return ("comparison operands must be a name, an int literal, len(name), or an int-cast "
            "call; refusing comparison-boundary repair")


def _comparison_loop_unsafe(node, comp, op_type) -> bool:
    if not isinstance(node, ast.While) or node.test is not comp:
        return False
    left, right = comp.left, comp.comparators[0]
    var = None
    side = None
    if isinstance(left, ast.Name) and isinstance(right, ast.Constant) and type(right.value) is int:
        var, side = left.id, "left"
    elif isinstance(right, ast.Name) and isinstance(left, ast.Constant) and type(left.value) is int:
        var, side = right.id, "right"
    else:
        return False
    if side == "left":
        toward = "inc" if op_type in (ast.Lt, ast.LtE) else "dec"
    else:
        toward = "dec" if op_type in (ast.Lt, ast.LtE) else "inc"
    directions = []
    has_return = False
    for stmt in ast.walk(node):
        if isinstance(stmt, ast.Return):
            has_return = True
        if (isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name)
                and stmt.target.id == var):
            if isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is int:
                delta = stmt.value.value
                if delta == 0:
                    directions.append("same")
                elif isinstance(stmt.op, ast.Add):
                    directions.append("inc" if delta > 0 else "dec")
                elif isinstance(stmt.op, ast.Sub):
                    directions.append("dec" if delta > 0 else "inc")
                else:
                    directions.append("unknown")
            else:
                directions.append("unknown")
        if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id == var):
            value = stmt.value
            direction = "unknown"
            if (isinstance(value, ast.BinOp) and isinstance(value.left, ast.Name)
                    and value.left.id == var and isinstance(value.right, ast.Constant)
                    and type(value.right.value) is int):
                delta = value.right.value
                if isinstance(value.op, ast.Add):
                    direction = "inc" if delta > 0 else ("dec" if delta < 0 else "same")
                elif isinstance(value.op, ast.Sub):
                    direction = "dec" if delta > 0 else ("inc" if delta < 0 else "same")
            directions.append(direction)
    if not directions:
        return not has_return
    return any(direction != toward for direction in directions)


def _comparison_boundary_structure(target: dict) -> dict:
    node = target.get("node")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing comparison-boundary repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing comparison-boundary repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing comparison-boundary repair"}
    params = _simple_params(node)
    if params is None:
        return {"status": "not-applicable", "reason": "target function is not a supported simple function"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p

    def ancestors(item):
        out = []
        cur = parent.get(item)
        while cur is not None:
            out.append(cur)
            if cur is node:
                break
            cur = parent.get(cur)
        return out

    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

    def scoped_walk(item):
        for child in ast.iter_child_nodes(item):
            if isinstance(child, scope_skip):
                continue
            yield child
            yield from scoped_walk(child)

    compare_nodes = [n for n in scoped_walk(node) if isinstance(n, ast.Compare)]
    if not compare_nodes:
        return {"status": "not-comparison"}
    nested_defs = [
        n for n in ast.walk(node)
        if n is not node and isinstance(n, scope_skip)
    ]
    if nested_defs:
        return {"status": "refused", "reason": "function body contains nested definitions; refusing comparison-boundary repair"}
    for comp in compare_nodes:
        if any(isinstance(anc, ast.BinOp) for anc in ancestors(comp)):
            return {"status": "refused", "reason": "comparison operator inside an arithmetic expression is not supported; refusing comparison-boundary repair"}
    for comp in compare_nodes:
        if any(isinstance(anc, ast.UnaryOp) and isinstance(anc.op, ast.Not)
               for anc in ancestors(comp)):
            return {"status": "refused", "reason": "negated comparison is not supported; refusing comparison-boundary repair"}
        if any(isinstance(anc, ast.Compare) for anc in ancestors(comp)):
            return {"status": "refused", "reason": "nested comparison is not supported; refusing comparison-boundary repair"}
    for comp in compare_nodes:
        if any(isinstance(op, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for op in comp.ops):
            return {"status": "refused", "reason": "`is`/`in` comparison is not supported; refusing comparison-boundary repair"}
    for comp in compare_nodes:
        if len(comp.ops) != 1:
            return {"status": "refused", "reason": "chained comparison is not supported; refusing comparison-boundary repair"}
    control_nodes = [n for n in ast.walk(node) if isinstance(n, (ast.If, ast.While))]
    assert_nodes = [n for n in scoped_walk(node) if isinstance(n, ast.Assert)]
    for ctrl in control_nodes:
        if any(isinstance(anc, (ast.If, ast.While)) for anc in ancestors(ctrl)):
            return {"status": "refused", "reason": "nested control flow is not supported; refusing comparison-boundary repair"}
    unsupported = (ast.For, ast.AsyncFor, ast.Try, ast.With, ast.AsyncWith, ast.Raise)
    if hasattr(ast, "Match"):
        unsupported = unsupported + (ast.Match,)
    if any(isinstance(n, unsupported) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing comparison-boundary repair"}
    total_ops = sum(len(comp.ops) for comp in compare_nodes)
    if total_ops > 1:
        return {"status": "refused", "reason": "more than one candidate comparison operator (more than one boundary in the function); refusing comparison-boundary repair"}
    if len(control_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate comparison boundary control structure; refusing comparison-boundary repair"}
    comp = compare_nodes[0]
    parent_node = parent.get(comp)
    kind = None
    if isinstance(parent_node, ast.Assert) and parent_node.test is comp:
        if (len(assert_nodes) != 1 or parent.get(parent_node) is not node
                or control_nodes or any(isinstance(n, unsupported) for n in ast.walk(node))):
            return {"status": "refused", "reason": "nested or unsupported control flow around assert comparison; refusing comparison-boundary repair"}
        kind = "assert"
    elif isinstance(parent_node, ast.Return) and parent_node.value is comp:
        if control_nodes or assert_nodes or any(isinstance(n, unsupported) for n in ast.walk(node)):
            return {"status": "refused", "reason": "nested control flow around return comparison; refusing comparison-boundary repair"}
        kind = "return"
    elif isinstance(parent_node, ast.If) and parent_node.test is comp:
        if assert_nodes:
            return {"status": "refused", "reason": "nested or unsupported control flow around if comparison; refusing comparison-boundary repair"}
        kind = "if"
    elif isinstance(parent_node, ast.While) and parent_node.test is comp:
        if parent_node.orelse:
            return {"status": "refused", "reason": "nested or unsupported while-else control flow is not supported; refusing comparison-boundary repair"}
        if assert_nodes:
            return {"status": "refused", "reason": "nested or unsupported control flow around while comparison; refusing comparison-boundary repair"}
        kind = "while"
    else:
        return {"status": "refused", "reason": "nested comparison or condition is not supported; refusing comparison-boundary repair"}
    if kind == "if":
        if_stmt = parent_node
        if if_stmt.orelse:
            other_stmts = if_stmt.orelse
        else:
            other_stmts = []
            holder = parent.get(if_stmt)
            if isinstance(holder, (ast.FunctionDef, ast.AsyncFunctionDef)) and holder is node:
                for index, item in enumerate(holder.body):
                    if item is if_stmt:
                        other_stmts = holder.body[index + 1:]
                        break
        if (if_stmt.body and [ast.dump(s) for s in if_stmt.body]
                == [ast.dump(s) for s in other_stmts]):
            return {"status": "refused", "reason": "both branches behave the same (identical behavior on both sides); refusing comparison-boundary repair"}
    if kind == "while" and _comparison_loop_unsafe(parent_node, comp, type(comp.ops[0])):
        return {"status": "refused", "reason": "loop change cannot terminate or turns into an infinite loop; refusing comparison-boundary repair"}
    for stmt in ast.walk(node):
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return {"status": "refused", "reason": "nested or unsupported assignment is not supported; refusing comparison-boundary repair"}
        if isinstance(stmt, ast.AugAssign):
            if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
                return {"status": "refused", "reason": "nested or unsupported assignment is not supported; refusing comparison-boundary repair"}
        if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Delete, ast.Global, ast.Nonlocal,
                             ast.Break, ast.Continue)):
            return {"status": "refused", "reason": "nested or unsupported statement is not supported; refusing comparison-boundary repair"}
    op_type = type(comp.ops[0])
    if op_type not in _COMPARISON_BOUNDARY_ALT:
        symbol = _COMPARISON_OP_SYMBOLS.get(op_type, "?")
        return {"status": "not-applicable", "reason": f"comparison operator {symbol} is not a boundary operator; ==/!= tests are another kind; refusing comparison-boundary repair"}
    for operand in (comp.left, comp.comparators[0]):
        issue = _comparison_operand_issue(operand)
        if issue:
            return {"status": "refused", "reason": issue}
    alt_type = _COMPARISON_BOUNDARY_ALT[op_type]
    return {
        "status": "ok", "kind": kind, "compare": comp, "op": op_type, "alt": alt_type,
        "current_symbol": _COMPARISON_OP_SYMBOLS[op_type],
        "alt_symbol": _COMPARISON_OP_SYMBOLS[alt_type],
        "params": params, "node": node,
    }


def _comparison_eval_operand(node, env, fuel):
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "int" and len(node.args) == 1 and not node.keywords):
        value = _comparison_eval_operand(node.args[0], env, fuel)
        if type(value) not in (int, bool):
            raise ValueError("non-integer")
        return int(value)
    return code_gate69.evaluate(node, env, fuel)


def _comparison_eval_compare(comp, env, op_type, fuel, trace):
    left = _comparison_eval_operand(comp.left, env, fuel)
    right = _comparison_eval_operand(comp.comparators[0], env, fuel)
    if trace is not None:
        trace.append((left, right))
    return bool(code_gate69.CMP[op_type](left, right))


def _comparison_execute_block(stmts, env, comp, op_type, fuel, trace, loop_depth=0):
    for stmt in stmts:
        fuel[0] -= 1
        if fuel[0] < 0:
            raise ValueError("budget")
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                return True, None
            if stmt.value is comp:
                value = _comparison_eval_compare(comp, env, op_type, fuel, trace)
            else:
                value = code_gate69.evaluate(stmt.value, env, fuel)
            return True, value
        if isinstance(stmt, ast.Assert):
            if stmt.test is comp:
                cond = _comparison_eval_compare(comp, env, op_type, fuel, trace)
            else:
                cond = code_gate69.evaluate(stmt.test, env, fuel)
            if not cond:
                raise _ComparisonAssertionFailure()
            continue
        if isinstance(stmt, ast.Assign):
            value = code_gate69.evaluate(stmt.value, env, fuel)
            env[stmt.targets[0].id] = value
            continue
        if isinstance(stmt, ast.AugAssign):
            if stmt.target.id not in env:
                raise ValueError("unknown name")
            left = env[stmt.target.id]
            right = code_gate69.evaluate(stmt.value, env, fuel)
            if type(left) not in (int, bool) or type(right) not in (int, bool):
                raise ValueError("non-integer")
            env[stmt.target.id] = code_gate69.bounded(
                code_gate69.BIN[type(stmt.op)](left, right)
            )
            continue
        if isinstance(stmt, ast.If):
            if stmt.test is comp:
                cond = _comparison_eval_compare(comp, env, op_type, fuel, trace)
            else:
                cond = code_gate69.evaluate(stmt.test, env, fuel)
            branch = stmt.body if cond else stmt.orelse
            returned, value = _comparison_execute_block(
                branch, env, comp, op_type, fuel, trace, loop_depth,
            )
            if returned:
                return True, value
            continue
        if isinstance(stmt, ast.While):
            if loop_depth > 0:
                raise ValueError("nested loop")
            iterations = 0
            while True:
                fuel[0] -= 1
                if fuel[0] < 0:
                    raise ValueError("budget")
                if stmt.test is comp:
                    cond = _comparison_eval_compare(comp, env, op_type, fuel, trace)
                else:
                    cond = code_gate69.evaluate(stmt.test, env, fuel)
                if not cond:
                    break
                iterations += 1
                if iterations > 64:
                    raise ValueError("loop bound")
                returned, value = _comparison_execute_block(
                    stmt.body, env, comp, op_type, fuel, trace, loop_depth + 1,
                )
                if returned:
                    return True, value
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        raise ValueError("unsupported statement")
    return False, None


def _comparison_run(structure, args, op_type, trace=None):
    params = structure["params"]
    env = dict(zip(params, args))
    fuel = [code_gate69.MAX_FUEL]
    returned, value = _comparison_execute_block(
        structure["node"].body, env, structure["compare"], op_type, fuel, trace, 0,
    )
    return value if returned else None


def _comparison_outcome(structure, args, op_type, trace=None):
    try:
        value = _comparison_run(structure, args, op_type, trace)
    except _ComparisonAssertionFailure:
        return ("raises", None)
    return ("value", value)


def _comparison_matches(outcome, expected) -> bool:
    status, value = outcome
    if expected == _COMPARISON_ASSERT_RAISES:
        return status == "raises"
    if expected == _COMPARISON_ASSERT_PASSES:
        return status == "value"
    if expected == _COMPARISON_ASSERT_NONE:
        return status == "value" and value is None
    if status != "value":
        return False
    if expected is None:
        return value is None
    return code_gate69.exact(value, expected)


def _comparison_outcome_equal(left, right) -> bool:
    if left[0] != right[0]:
        return False
    if left[0] == "raises":
        return True
    if left[1] is None or right[1] is None:
        return left[1] is None and right[1] is None
    return code_gate69.exact(left[1], right[1])


_COMPARISON_LOOP_REASON = (
    "loop change cannot terminate or turns into an infinite loop; "
    "refusing comparison-boundary repair"
)


def _comparison_boundary_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin exact boundary value and neighbor; evidence does not distinguish the two branches; refusing comparison-boundary repair"}
    base_outcomes = []
    base_results = []
    for args, expected in cases:
        try:
            outcome = _comparison_outcome(structure, args, structure["op"])
        except ValueError as exc:
            if "loop bound" in str(exc):
                return {"status": "refused", "reason": _COMPARISON_LOOP_REASON}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing comparison-boundary repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing comparison-boundary repair"}
        base_outcomes.append(outcome)
        base_results.append(_comparison_matches(outcome, expected))
    alt_outcomes = []
    alt_results = []
    for args, expected in cases:
        try:
            outcome = _comparison_outcome(structure, args, structure["alt"])
        except ValueError as exc:
            if "loop bound" in str(exc):
                return {"status": "refused", "reason": _COMPARISON_LOOP_REASON}
            outcome = None
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            outcome = None
        alt_outcomes.append(outcome)
        alt_results.append(outcome is not None and _comparison_matches(outcome, expected))
    if all(outcome is not None and _comparison_outcome_equal(base, outcome)
           for base, outcome in zip(base_outcomes, alt_outcomes)):
        return {"status": "refused", "reason": "both sides behave the same (identical behavior on both sides); refusing comparison-boundary repair"}
    if all(base_results):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing comparison-boundary repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not all(alt_results):
        if explicit:
            return {"status": "refused", "reason": "tests do not pass with exactly one adjacent comparison-boundary operator change; refusing comparison-boundary repair"}
        return {"status": "not-applicable", "reason": "no adjacent comparison-boundary change fits repository tests"}
    other_symbols = []
    for op_type in _COMPARISON_ALL_OPS:
        if op_type in (structure["op"], structure["alt"]):
            continue
        passed = []
        for args, expected in cases:
            try:
                outcome = _comparison_outcome(structure, args, op_type)
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
                passed.append(False)
                continue
            passed.append(_comparison_matches(outcome, expected))
        if all(passed):
            other_symbols.append(_COMPARISON_OP_SYMBOLS[op_type])
    if other_symbols:
        return {"status": "refused", "reason": "another repair could also work (comparison operator " + ", ".join(other_symbols) + " also passes tests); refusing comparison-boundary repair"}
    trace = []
    for args, _expected in cases:
        try:
            _comparison_run(structure, args, structure["op"], trace)
        except _ComparisonAssertionFailure:
            continue
        except ValueError as exc:
            if "loop bound" in str(exc):
                return {"status": "refused", "reason": _COMPARISON_LOOP_REASON}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing comparison-boundary repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing comparison-boundary repair"}
    pairs = [(left, right) for left, right in trace if type(left) in (int, bool) and type(right) in (int, bool)]
    if not pairs:
        return {"status": "refused", "reason": "comparison operands are not integers; refusing comparison-boundary repair"}
    if any(type(left) is not int or type(right) is not int for left, right in pairs):
        return {"status": "refused", "reason": "comparison operands are not integers; refusing comparison-boundary repair"}
    boundary_pairs = [(left, right) for left, right in pairs if left == right]
    neighbor_pairs = [(left, right) for left, right in pairs if abs(left - right) == 1]
    if not boundary_pairs or not neighbor_pairs:
        return {"status": "refused", "reason": "tests do not pin exact boundary value and neighbor; evidence does not distinguish the two branches; refusing comparison-boundary repair"}
    return {
        "status": "accepted", "kind": structure["kind"],
        "from": structure["current_symbol"], "to": structure["alt_symbol"],
        "examples": len(cases), "boundary": boundary_pairs[0][0],
        "neighbors": len(neighbor_pairs),
    }


def _comparison_boundary_examples(files: dict, name: str, params: list[str], *, kind=None,
                                  test_command=None, work=None,
                                  issues: list[str] | None = None) -> dict:
    store = _repo_examples(
        files, name, params, test_command=test_command, work=work, issues=issues,
    )
    if kind != "assert":
        return store
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords or len(call_node.args) != len(params):
            return
        if any(isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_literal(arg, source=path) for arg in call_node.args]
        if any(value is _UNSET for value in args):
            return
        _add_example(store, args, expected, f"repository:{path}", params, issues)

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        nodes = list(_iter_unskipped_nodes(tree))
        raise_calls = set()
        for node in nodes:
            if not isinstance(node, ast.With):
                continue
            for item in node.items:
                ctx = item.context_expr
                if not (isinstance(ctx, ast.Call) and _call_name(ctx.func) == "assertRaises"
                        and len(ctx.args) == 1):
                    continue
                exc = ctx.args[0]
                if not (isinstance(exc, ast.Name) and exc.id == "AssertionError"):
                    continue
                for stmt in node.body:
                    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                        raise_calls.add(id(stmt.value))
        for node in nodes:
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertRaises" and len(node.args) >= 2:
                    exception = node.args[0]
                    function = node.args[1]
                    if (isinstance(exception, ast.Name) and exception.id == "AssertionError"
                            and isinstance(function, ast.Name)):
                        call = ast.Call(func=function, args=list(node.args[2:]), keywords=[])
                        record(call, _COMPARISON_ASSERT_RAISES, path)
                elif callee == "assertIsNone" and len(node.args) == 1:
                    record(node.args[0], _COMPARISON_ASSERT_NONE, path)
            if isinstance(node, ast.With):
                for item in node.items:
                    ctx = item.context_expr
                    if not (isinstance(ctx, ast.Call) and _call_name(ctx.func) == "assertRaises"
                            and len(ctx.args) == 1):
                        continue
                    exc = ctx.args[0]
                    if not (isinstance(exc, ast.Name) and exc.id == "AssertionError"):
                        continue
                    for stmt in node.body:
                        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                            record(stmt.value, _COMPARISON_ASSERT_RAISES, path)
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                    and id(node.value) not in raise_calls):
                record(node.value, _COMPARISON_ASSERT_PASSES, path)
    return store


def _comparison_boundary_edit(target: dict, structure: dict) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    comp = structure["compare"]
    start, end = _byte_offsets(text, comp)
    segment = raw[start:end].decode("utf-8")
    patterns = {
        ">": r"(?<![<>=!])>(?!=)", ">=": r">=",
        "<": r"(?<![<>=!])<(?!=)", "<=": r"<=",
    }
    match = re.search(patterns[structure["current_symbol"]], segment)
    if match is None:
        return None
    new_segment = segment[:match.start()] + structure["alt_symbol"] + segment[match.end():]
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_segment
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _comparison_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing comparison-boundary repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing comparison-boundary repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing comparison-boundary repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing comparison-boundary repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing comparison-boundary repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing comparison-boundary repair"
    return None, f"could not match comparison-boundary target function {name} in repository"


def _find_comparison_boundary_evidence_target(files: dict, functions: dict, task: str, *,
                                             test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _comparison_boundary_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _comparison_boundary_examples(
            files, name, structure["params"], kind=structure["kind"],
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _comparison_boundary_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match comparison-boundary repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one off-by-one comparison pinned by boundary and neighbor tests"
    return None, ""


_BOOLEAN_OPERATOR_TASK_RE = re.compile(
    r"\b(?:boolean|bool|logical)\b"
    r"|\b(?:and|or)\b\s*(?:->|to|instead of|should be|vs\.?)\s*\b(?:and|or)\b",
    re.I,
)
_BOOLEAN_OP_SYMBOLS = {ast.And: "and", ast.Or: "or"}
_BOOLEAN_OPERATOR_ALT = {ast.And: ast.Or, ast.Or: ast.And}
_BOOLEAN_ASSERT_RAISES = ("__boolean_assert_raises__",)
_BOOLEAN_ASSERT_PASSES = ("__boolean_assert_passes__",)
_BOOLEAN_ASSERT_NONE = ("__boolean_assert_none__",)


class _BooleanAssertionFailure(Exception):
    pass


def _boolean_operator_request(task: str) -> bool:
    return bool(_BOOLEAN_OPERATOR_TASK_RE.search(str(task)))


def _boolean_operator_structure(target: dict) -> dict:
    node = target.get("node")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing boolean-operator repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing boolean-operator repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing boolean-operator repair"}
    params = _simple_params(node)
    if params is None:
        return {"status": "not-applicable", "reason": "target function is not a supported simple function"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p

    def ancestors(item):
        out = []
        cur = parent.get(item)
        while cur is not None:
            out.append(cur)
            if cur is node:
                break
            cur = parent.get(cur)
        return out

    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

    def scoped_walk(item):
        for child in ast.iter_child_nodes(item):
            if isinstance(child, scope_skip):
                continue
            yield child
            yield from scoped_walk(child)

    bool_nodes = [n for n in scoped_walk(node) if isinstance(n, ast.BoolOp)]
    if not bool_nodes:
        return {"status": "not-boolean"}
    nested_defs = [
        n for n in ast.walk(node)
        if n is not node and isinstance(n, scope_skip)
    ]
    if nested_defs:
        return {"status": "refused", "reason": "function body contains nested definitions; refusing boolean-operator repair"}
    scoped_nodes = list(scoped_walk(node))
    for item in scoped_nodes:
        if isinstance(item, ast.Compare) and any(
            isinstance(op, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for op in item.ops
        ):
            return {"status": "refused", "reason": "`is`/`in` comparison is not supported; refusing boolean-operator repair"}
    for item in scoped_nodes:
        if isinstance(item, ast.UnaryOp) and isinstance(item.op, ast.Not):
            return {"status": "refused", "reason": "negated boolean expression (not applied to a join or operand) is not supported; refusing boolean-operator repair"}
    for item in scoped_nodes:
        if isinstance(item, ast.Compare) and len(item.ops) != 1:
            return {"status": "refused", "reason": "chained comparison is not supported; refusing boolean-operator repair"}
    for item in bool_nodes:
        if any(isinstance(anc, ast.BoolOp) for anc in ancestors(item)):
            return {"status": "refused", "reason": "nested or mixed boolean expression (nested join) is not supported; refusing boolean-operator repair"}
        if len(item.values) != 2:
            return {"status": "refused", "reason": "chained boolean expression is not supported; refusing boolean-operator repair"}
    control_nodes = [n for n in ast.walk(node) if isinstance(n, (ast.If, ast.While))]
    assert_nodes = [n for n in scoped_nodes if isinstance(n, ast.Assert)]
    for ctrl in control_nodes:
        if any(isinstance(anc, (ast.If, ast.While)) for anc in ancestors(ctrl)):
            return {"status": "refused", "reason": "nested control flow is not supported; refusing boolean-operator repair"}
    unsupported = (ast.For, ast.AsyncFor, ast.Try, ast.With, ast.AsyncWith, ast.Raise)
    if hasattr(ast, "Match"):
        unsupported = unsupported + (ast.Match,)
    if any(isinstance(n, unsupported) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing boolean-operator repair"}
    if len(bool_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate boolean operator; refusing boolean-operator repair"}
    if len(control_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate boolean operator control structure; refusing boolean-operator repair"}
    bnode = bool_nodes[0]
    parent_node = parent.get(bnode)
    kind = None
    if isinstance(parent_node, ast.Assert) and parent_node.test is bnode:
        if (len(assert_nodes) != 1 or parent.get(parent_node) is not node
                or control_nodes or any(isinstance(n, unsupported) for n in ast.walk(node))):
            return {"status": "refused", "reason": "nested or unsupported control flow around assert boolean expression; refusing boolean-operator repair"}
        kind = "assert"
    elif isinstance(parent_node, ast.Return) and parent_node.value is bnode:
        if control_nodes or assert_nodes or any(isinstance(n, unsupported) for n in ast.walk(node)):
            return {"status": "refused", "reason": "nested control flow around return boolean expression; refusing boolean-operator repair"}
        kind = "return"
    elif isinstance(parent_node, ast.If) and parent_node.test is bnode:
        if assert_nodes:
            return {"status": "refused", "reason": "nested or unsupported control flow around if boolean expression; refusing boolean-operator repair"}
        kind = "if"
    elif isinstance(parent_node, ast.While) and parent_node.test is bnode:
        if parent_node.orelse:
            return {"status": "refused", "reason": "nested or unsupported while-else control flow is not supported; refusing boolean-operator repair"}
        if assert_nodes:
            return {"status": "refused", "reason": "nested or unsupported control flow around while boolean expression; refusing boolean-operator repair"}
        kind = "while"
    else:
        return {"status": "refused", "reason": "nested boolean expression or condition is not supported; refusing boolean-operator repair"}
    if any(isinstance(n, ast.Call) for n in ast.walk(bnode)):
        return {"status": "refused", "reason": "join with a call in the condition is not supported; refusing boolean-operator repair"}
    if kind == "if":
        if_stmt = parent_node
        if if_stmt.orelse:
            other_stmts = if_stmt.orelse
        else:
            other_stmts = []
            holder = parent.get(if_stmt)
            if isinstance(holder, (ast.FunctionDef, ast.AsyncFunctionDef)) and holder is node:
                for index, item in enumerate(holder.body):
                    if item is if_stmt:
                        other_stmts = holder.body[index + 1:]
                        break
        if (if_stmt.body and [ast.dump(s) for s in if_stmt.body]
                == [ast.dump(s) for s in other_stmts]):
            return {"status": "refused", "reason": "both branches behave the same; refusing boolean-operator repair"}

    def plain_scalar(item):
        if isinstance(item, (ast.Name, ast.Constant)):
            return True
        if (isinstance(item, ast.UnaryOp) and isinstance(item.op, (ast.UAdd, ast.USub))
                and isinstance(item.operand, ast.Constant)):
            return True
        return False

    def plain_operand(item):
        if isinstance(item, (ast.Name, ast.Constant)):
            return True
        if isinstance(item, ast.Compare):
            if len(item.ops) != 1:
                return False
            return plain_scalar(item.left) and all(
                plain_scalar(part) for part in item.comparators
            )
        return False

    if not all(plain_operand(value) for value in bnode.values):
        return {"status": "refused", "reason": "boolean operands must be plain names, literals, or simple comparisons; refusing boolean-operator repair"}
    if all(isinstance(value, ast.Constant) and type(value.value) is bool for value in bnode.values):
        left, right = bnode.values
        if bool(left.value and right.value) == bool(left.value or right.value):
            return {"status": "refused", "reason": "swap is behaviourally identical because the operands are known constants; refusing boolean-operator repair"}
    if any(isinstance(value, ast.Constant) and type(value.value) is bool and value.value is False
           for value in bnode.values):
        return {"status": "refused", "reason": "boolean expression always has one side false, so the swap is behaviourally identical or not distinct; refusing boolean-operator repair"}
    for stmt in ast.walk(node):
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return {"status": "refused", "reason": "nested or unsupported assignment is not supported; refusing boolean-operator repair"}
        if isinstance(stmt, ast.AugAssign):
            if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
                return {"status": "refused", "reason": "nested or unsupported assignment is not supported; refusing boolean-operator repair"}
        if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Delete, ast.Global, ast.Nonlocal,
                             ast.Break, ast.Continue)):
            return {"status": "refused", "reason": "nested or unsupported statement is not supported; refusing boolean-operator repair"}
    op_type = type(bnode.op)
    if op_type not in _BOOLEAN_OPERATOR_ALT:
        return {"status": "not-applicable", "reason": "boolean operator is not and/or"}
    alt_type = _BOOLEAN_OPERATOR_ALT[op_type]
    return {
        "status": "ok", "kind": kind, "boolop": bnode, "op": op_type, "alt": alt_type,
        "current_symbol": _BOOLEAN_OP_SYMBOLS[op_type],
        "alt_symbol": _BOOLEAN_OP_SYMBOLS[alt_type],
        "params": params, "node": node,
    }


def _boolean_eval_boolop(bnode, env, op_type, fuel, trace):
    if op_type is ast.And:
        value = True
        for child in bnode.values:
            value = code_gate69.evaluate(child, env, fuel)
            if type(value) is not bool:
                raise ValueError("non-boolean operand")
            if not value:
                break
    else:
        value = False
        for child in bnode.values:
            value = code_gate69.evaluate(child, env, fuel)
            if type(value) is not bool:
                raise ValueError("non-boolean operand")
            if value:
                break
    if trace is not None:
        trace.append(bool(value))
    return bool(value)


def _boolean_execute_block(stmts, env, bnode, op_type, fuel, trace, loop_depth=0):
    for stmt in stmts:
        fuel[0] -= 1
        if fuel[0] < 0:
            raise ValueError("budget")
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                return True, None
            if stmt.value is bnode:
                value = _boolean_eval_boolop(bnode, env, op_type, fuel, trace)
            else:
                value = code_gate69.evaluate(stmt.value, env, fuel)
            return True, value
        if isinstance(stmt, ast.Assert):
            if stmt.test is bnode:
                cond = _boolean_eval_boolop(bnode, env, op_type, fuel, trace)
            else:
                cond = code_gate69.evaluate(stmt.test, env, fuel)
            if not cond:
                raise _BooleanAssertionFailure()
            continue
        if isinstance(stmt, ast.Assign):
            value = code_gate69.evaluate(stmt.value, env, fuel)
            env[stmt.targets[0].id] = value
            continue
        if isinstance(stmt, ast.AugAssign):
            if stmt.target.id not in env:
                raise ValueError("unknown name")
            left = env[stmt.target.id]
            right = code_gate69.evaluate(stmt.value, env, fuel)
            if type(left) not in (int, bool) or type(right) not in (int, bool):
                raise ValueError("non-integer")
            env[stmt.target.id] = code_gate69.bounded(
                code_gate69.BIN[type(stmt.op)](left, right)
            )
            continue
        if isinstance(stmt, ast.If):
            if stmt.test is bnode:
                cond = _boolean_eval_boolop(bnode, env, op_type, fuel, trace)
            else:
                cond = code_gate69.evaluate(stmt.test, env, fuel)
            branch = stmt.body if cond else stmt.orelse
            returned, value = _boolean_execute_block(
                branch, env, bnode, op_type, fuel, trace, loop_depth,
            )
            if returned:
                return True, value
            continue
        if isinstance(stmt, ast.While):
            if loop_depth > 0:
                raise ValueError("nested loop")
            iterations = 0
            while True:
                fuel[0] -= 1
                if fuel[0] < 0:
                    raise ValueError("budget")
                if stmt.test is bnode:
                    cond = _boolean_eval_boolop(bnode, env, op_type, fuel, trace)
                else:
                    cond = code_gate69.evaluate(stmt.test, env, fuel)
                if not cond:
                    break
                iterations += 1
                if iterations > 64:
                    raise ValueError("loop bound")
                returned, value = _boolean_execute_block(
                    stmt.body, env, bnode, op_type, fuel, trace, loop_depth + 1,
                )
                if returned:
                    return True, value
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        raise ValueError("unsupported statement")
    return False, None


def _boolean_run(structure, args, op_type, trace=None):
    env = dict(zip(structure["params"], args))
    fuel = [code_gate69.MAX_FUEL]
    returned, value = _boolean_execute_block(
        structure["node"].body, env, structure["boolop"], op_type, fuel, trace, 0,
    )
    return value if returned else None


def _boolean_outcome(structure, args, op_type, trace=None):
    try:
        value = _boolean_run(structure, args, op_type, trace)
    except _BooleanAssertionFailure:
        return ("raises", None)
    return ("value", value)


def _boolean_matches(outcome, expected) -> bool:
    status, value = outcome
    if expected == _BOOLEAN_ASSERT_RAISES:
        return status == "raises"
    if expected == _BOOLEAN_ASSERT_PASSES:
        return status == "value"
    if expected == _BOOLEAN_ASSERT_NONE:
        return status == "value" and value is None
    if status != "value":
        return False
    if expected is None:
        return value is None
    return code_gate69.exact(value, expected)


def _boolean_outcome_equal(left, right) -> bool:
    if left[0] != right[0]:
        return False
    if left[0] == "raises":
        return True
    if left[1] is None or right[1] is None:
        return left[1] is None and right[1] is None
    return code_gate69.exact(left[1], right[1])


def _boolean_candidate_passes(structure, new_boolop, op_type, cases) -> bool:
    new_node = copy.deepcopy(structure["node"])
    copied = [n for n in ast.walk(new_node) if isinstance(n, ast.BoolOp)]
    if len(copied) != 1:
        return False
    target_boolop = copied[0]
    target_boolop.values = [copy.deepcopy(value) for value in new_boolop.values]
    target_boolop.op = copy.deepcopy(new_boolop.op)
    trial = dict(structure, node=new_node, boolop=target_boolop)
    for args, expected in cases:
        try:
            outcome = _boolean_outcome(trial, args, op_type)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return False
        if not _boolean_matches(outcome, expected):
            return False
    return True


def _boolean_other_repairs(structure: dict, cases) -> list[str]:
    bnode = structure["boolop"]
    expected_values = []
    for _args, expected in cases:
        if expected not in expected_values:
            expected_values.append(expected)
    others = []
    for index, operand in enumerate(bnode.values):
        for candidate in _expression_candidates(
            operand, structure["params"], expected_values, expanded=True,
        ):
            if not isinstance(candidate, (ast.Compare, ast.BinOp, ast.Constant)):
                continue
            new_boolop = copy.deepcopy(bnode)
            new_boolop.values[index] = copy.deepcopy(candidate)
            if _boolean_candidate_passes(structure, new_boolop, structure["op"], cases):
                others.append(ast.unparse(candidate))
                break
    return others


def _boolean_operator_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin both true and false branches; evidence does not distinguish the two branches; refusing boolean-operator repair"}
    base_outcomes = []
    base_results = []
    for args, expected in cases:
        try:
            outcome = _boolean_outcome(structure, args, structure["op"])
        except ValueError as exc:
            if "non-boolean operand" in str(exc):
                return {"status": "refused", "reason": "boolean operands are not booleans; refusing boolean-operator repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing boolean-operator repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing boolean-operator repair"}
        base_outcomes.append(outcome)
        base_results.append(_boolean_matches(outcome, expected))
    alt_outcomes = []
    alt_results = []
    for args, expected in cases:
        try:
            outcome = _boolean_outcome(structure, args, structure["alt"])
        except ValueError as exc:
            if "non-boolean operand" in str(exc):
                return {"status": "refused", "reason": "boolean operands are not booleans; refusing boolean-operator repair"}
            outcome = None
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            outcome = None
        alt_outcomes.append(outcome)
        alt_results.append(outcome is not None and _boolean_matches(outcome, expected))
    if all(outcome is not None and _boolean_outcome_equal(base, outcome)
           for base, outcome in zip(base_outcomes, alt_outcomes)):
        return {"status": "refused", "reason": "swap is behaviourally identical (behaviorally identical) because the operands are known constants or one side is always false; refusing boolean-operator repair"}
    if all(base_results):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing boolean-operator repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not all(alt_results):
        if explicit:
            return {"status": "refused", "reason": "tests do not pass with exactly one boolean-operator change; refusing boolean-operator repair"}
        return {"status": "not-applicable", "reason": "no single boolean-operator change fits repository tests"}
    others = _boolean_other_repairs(structure, cases)
    if others:
        return {"status": "refused", "reason": "another repair could also work (expression " + ", ".join(others[:3]) + " also passes tests); refusing boolean-operator repair"}
    trace = []
    for args, _expected in cases:
        try:
            _boolean_outcome(structure, args, structure["alt"], trace)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing boolean-operator repair"}
    has_true = any(value is True for value in trace)
    has_false = any(value is False for value in trace)
    if structure["kind"] == "return":
        has_true = has_true or any(expected is True for _args, expected in cases)
        has_false = has_false or any(expected is False for _args, expected in cases)
    if structure["kind"] == "assert":
        has_true = has_true or any(
            expected in (_BOOLEAN_ASSERT_PASSES, _BOOLEAN_ASSERT_NONE)
            for _args, expected in cases
        )
        has_false = has_false or any(
            expected == _BOOLEAN_ASSERT_RAISES for _args, expected in cases
        )
    if not (has_true and has_false):
        return {"status": "refused", "reason": "tests do not pin both true and false branches; evidence does not distinguish the two branches; refusing boolean-operator repair"}
    return {
        "status": "accepted", "kind": structure["kind"],
        "from": structure["current_symbol"], "to": structure["alt_symbol"],
        "examples": len(cases), "branches": {"true": True, "false": True},
    }


def _boolean_operator_edit(target: dict, structure: dict) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    bnode = structure["boolop"]
    start, end = _byte_offsets(text, bnode)
    segment = raw[start:end].decode("utf-8")
    match = re.search(rf"\b{re.escape(structure['current_symbol'])}\b", segment)
    if match is None:
        return None
    new_segment = segment[:match.start()] + structure["alt_symbol"] + segment[match.end():]
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_segment
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _boolean_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing boolean-operator repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing boolean-operator repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing boolean-operator repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing boolean-operator repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing boolean-operator repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing boolean-operator repair"
    return None, f"could not match boolean-operator target function {name} in repository"


def _boolean_operator_examples(files: dict, name: str, params: list[str], *, kind=None,
                               test_command=None, work=None,
                               issues: list[str] | None = None) -> dict:
    store = _repo_examples(
        files, name, params, test_command=test_command, work=work, issues=issues,
    )
    if kind != "assert":
        return store
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords or len(call_node.args) != len(params):
            return
        if any(isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_literal(arg, source=path) for arg in call_node.args]
        if any(value is _UNSET for value in args):
            return
        _add_example(store, args, expected, f"repository:{path}", params, issues)

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        nodes = list(_iter_unskipped_nodes(tree))
        raise_calls = set()
        for node in nodes:
            if not isinstance(node, ast.With):
                continue
            for item in node.items:
                ctx = item.context_expr
                if not (isinstance(ctx, ast.Call) and _call_name(ctx.func) == "assertRaises"
                        and len(ctx.args) == 1):
                    continue
                exc = ctx.args[0]
                if not (isinstance(exc, ast.Name) and exc.id == "AssertionError"):
                    continue
                for stmt in node.body:
                    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                        raise_calls.add(id(stmt.value))
        for node in nodes:
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertRaises" and len(node.args) >= 2:
                    exception = node.args[0]
                    function = node.args[1]
                    if (isinstance(exception, ast.Name) and exception.id == "AssertionError"
                            and isinstance(function, ast.Name)):
                        call = ast.Call(func=function, args=list(node.args[2:]), keywords=[])
                        record(call, _BOOLEAN_ASSERT_RAISES, path)
                elif callee == "assertIsNone" and len(node.args) == 1:
                    record(node.args[0], _BOOLEAN_ASSERT_NONE, path)
            if isinstance(node, ast.With):
                for item in node.items:
                    ctx = item.context_expr
                    if not (isinstance(ctx, ast.Call) and _call_name(ctx.func) == "assertRaises"
                            and len(ctx.args) == 1):
                        continue
                    exc = ctx.args[0]
                    if not (isinstance(exc, ast.Name) and exc.id == "AssertionError"):
                        continue
                    for stmt in node.body:
                        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                            record(stmt.value, _BOOLEAN_ASSERT_RAISES, path)
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                    and id(node.value) not in raise_calls):
                record(node.value, _BOOLEAN_ASSERT_PASSES, path)
    return store


def _find_boolean_operator_evidence_target(files: dict, functions: dict, task: str, *,
                                           test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _boolean_operator_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _boolean_operator_examples(
            files, name, structure["params"], kind=structure["kind"],
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _boolean_operator_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match boolean-operator repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one boolean operator pinned by true and false branch tests"
    return None, ""


def _boolean_operator_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                    line_number: int, requested: list[str], named_files: list[str],
                                    test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:boolean-operator-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "boolean-operator",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "boolean-operator-refused",
            "observed": "boolean-operator request must name exactly one function; refusing boolean-operator repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _boolean_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "boolean-operator-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    structure = _boolean_operator_structure(target)
    if structure["status"] != "ok":
        reason = structure.get("reason") or (
            "no single boolean operator in target function; refusing boolean-operator repair"
        )
        base.update({"refusal_kind": "boolean-operator-refused", "observed": reason})
        return base
    issues: list[str] = []
    examples = _boolean_operator_examples(
        files, target_name, structure["params"], kind=structure["kind"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        base.update({
            "refusal_kind": "boolean-operator-refused",
            "observed": "; ".join(issues[:3]),
        })
        return base
    result = _boolean_operator_evaluate(structure, examples, explicit=True)
    if result["status"] != "accepted":
        base.update({"refusal_kind": "boolean-operator-refused", "observed": result["reason"]})
        return base
    base.update({
        "current_expression": ast.unparse(structure["boolop"]),
        "example_count": result["examples"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single {result['kind']} boolean operator {result['from']} -> {result['to']} "
            f"passes literal repository assertions"
        ),
        "boolean": {
            "kind": result["kind"], "from": result["from"], "to": result["to"],
        },
    })
    return base


_RANGE_BOUNDARY_TASK_RE = re.compile(
    r"\brange\b|\bendpoint\b|\binclusive\b|\bexclusive\b", re.I,
)


def _range_boundary_request(task: str) -> bool:
    return bool(_RANGE_BOUNDARY_TASK_RE.search(str(task)))


def _range_statement_problem(stmt, loop_target: str) -> str | None:
    if isinstance(stmt, ast.Pass):
        return None
    if isinstance(stmt, ast.Assign):
        if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            return "nested or unsupported assignment is not supported; refusing range-boundary repair"
        if stmt.targets[0].id == loop_target:
            return "assignment to loop target is not supported; refusing range-boundary repair"
        return None
    if isinstance(stmt, ast.AugAssign):
        if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
            return "nested or unsupported assignment is not supported; refusing range-boundary repair"
        if stmt.target.id == loop_target:
            return "assignment to loop target is not supported; refusing range-boundary repair"
        return None
    if isinstance(stmt, (ast.Break, ast.Continue)):
        return "break/continue inside loop is not supported; refusing range-boundary repair"
    if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Delete, ast.Global, ast.Nonlocal)):
        return "nested or unsupported statement is not supported; refusing range-boundary repair"
    if isinstance(stmt, ast.Expr):
        return "unsupported expression statement is not supported; refusing range-boundary repair"
    return "nested or unsupported statement is not supported; refusing range-boundary repair"


def _range_boundary_structure(target: dict) -> dict:
    node = target.get("node")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        if node is not None and any(isinstance(n, (ast.For, ast.AsyncFor)) for n in ast.walk(node)):
            return {"status": "refused", "reason": "function is async or not a plain function; refusing range-boundary repair"}
        return {"status": "not-applicable", "reason": "no for loop in target function"}
    for_nodes = [n for n in ast.walk(node) if isinstance(n, (ast.For, ast.AsyncFor))]
    if not for_nodes:
        return {"status": "not-applicable", "reason": "no for loop in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing range-boundary repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing range-boundary repair"}
    params = _simple_params(node)
    if params is None or len(params) != 1:
        return {"status": "refused", "reason": "target function needs exactly one simple positional parameter; refusing range-boundary repair"}
    param = params[0]
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing range-boundary repair"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p
    if len(for_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate loop; refusing range-boundary repair"}
    if any(isinstance(n, ast.AsyncFor) for n in for_nodes):
        return {"status": "refused", "reason": "async for loop is not supported; refusing range-boundary repair"}
    for_node = for_nodes[0]
    if parent.get(for_node) is not node:
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing range-boundary repair"}
    control_types = (ast.If, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        control_types = control_types + (ast.Match,)
    if any(isinstance(n, control_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing range-boundary repair"}
    if for_node.orelse:
        return {"status": "refused", "reason": "range-else control flow is not supported; refusing range-boundary repair"}
    if not isinstance(for_node.target, ast.Name):
        return {"status": "refused", "reason": "loop target must be a simple name; refusing range-boundary repair"}
    if for_node.target.id == param:
        return {"status": "refused", "reason": "loop target must not be a parameter; refusing range-boundary repair"}
    range_call = for_node.iter
    if (not isinstance(range_call, ast.Call) or not isinstance(range_call.func, ast.Name)
            or range_call.func.id != "range" or range_call.keywords or len(range_call.args) != 1):
        return {"status": "refused", "reason": "loop must use single-argument range; refusing range-boundary repair"}
    range_calls = [
        n for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "range"
    ]
    if len(range_calls) > 1:
        return {"status": "refused", "reason": "more than one candidate range call; refusing range-boundary repair"}
    bound_arg = range_call.args[0]
    if isinstance(bound_arg, ast.Name) and bound_arg.id == param and isinstance(bound_arg.ctx, ast.Load):
        kind = "plain"
    elif (isinstance(bound_arg, ast.BinOp) and isinstance(bound_arg.op, ast.Add)
          and isinstance(bound_arg.left, ast.Name) and bound_arg.left.id == param
          and isinstance(bound_arg.right, ast.Constant)
          and type(bound_arg.right.value) is int and bound_arg.right.value == 1):
        kind = "plus_one"
    else:
        return {"status": "refused", "reason": "range bound is not the parameter or parameter plus one; refusing range-boundary repair"}
    return_index = None
    for index, stmt in enumerate(node.body):
        if (index == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                and type(stmt.value.value) is str):
            continue
        if isinstance(stmt, ast.For):
            if stmt is not for_node:
                return {"status": "refused", "reason": "more than one candidate loop; refusing range-boundary repair"}
            for inner in stmt.body:
                if isinstance(inner, ast.Return):
                    return {"status": "refused", "reason": "return inside loop is not supported; refusing range-boundary repair"}
                problem = _range_statement_problem(inner, for_node.target.id)
                if problem:
                    return {"status": "refused", "reason": problem}
            continue
        if isinstance(stmt, ast.Return):
            if index != len(node.body) - 1:
                return {"status": "refused", "reason": "return must be the last statement in the function; refusing range-boundary repair"}
            if stmt.value is None:
                return {"status": "refused", "reason": "return without a value is not supported; refusing range-boundary repair"}
            return_index = index
            continue
        problem = _range_statement_problem(stmt, for_node.target.id)
        if problem:
            return {"status": "refused", "reason": problem}
    if return_index is None:
        return {"status": "refused", "reason": "function has no return value after the loop; refusing range-boundary repair"}
    from_text = f"range({param})" if kind == "plain" else f"range({param} + 1)"
    to_text = f"range({param} + 1)" if kind == "plain" else f"range({param})"
    return {
        "status": "ok", "node": node, "for_node": for_node, "range_call": range_call,
        "range_arg": bound_arg, "kind": kind, "is_plus_one": kind == "plus_one",
        "param": param, "params": params, "loop_target": for_node.target.id,
        "from": from_text, "to": to_text,
    }


def _range_run_simple(stmt, env: dict, fuel: list[int]) -> None:
    if isinstance(stmt, ast.Pass):
        return
    if isinstance(stmt, ast.Assign):
        if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            raise ValueError("unsupported assignment")
        env[stmt.targets[0].id] = code_gate69.evaluate(stmt.value, env, fuel)
        return
    if isinstance(stmt, ast.AugAssign):
        if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
            raise ValueError("unsupported assignment")
        if stmt.target.id not in env:
            raise ValueError("unknown name")
        left = env[stmt.target.id]
        right = code_gate69.evaluate(stmt.value, env, fuel)
        if type(left) not in (int, bool) or type(right) not in (int, bool):
            raise ValueError("non-integer accumulator")
        env[stmt.target.id] = code_gate69.bounded(code_gate69.BIN[type(stmt.op)](left, right))
        return
    raise ValueError("unsupported statement")


def _range_run(structure: dict, args: tuple, extra: bool) -> tuple[object, dict]:
    if len(args) != 1:
        raise ValueError("loop argument count")
    arg = args[0]
    if type(arg) is not int:
        raise ValueError("loop argument is not an integer")
    param = structure["param"]
    env = {param: arg}
    fuel = [code_gate69.MAX_FUEL]
    if extra:
        bound_node = ast.BinOp(left=ast.Name(id=param, ctx=ast.Load()), op=ast.Add(),
                               right=ast.Constant(value=1))
    else:
        bound_node = ast.Name(id=param, ctx=ast.Load())
    bound = code_gate69.evaluate(bound_node, env, fuel)
    if type(bound) is not int:
        raise ValueError("range bound is not an integer")
    if bound < 0 or bound > 64:
        raise ValueError("range bound is negative or too large")
    trace = {"bound": bound, "iterations": 0}
    for stmt in structure["node"].body:
        if isinstance(stmt, ast.Expr):
            continue
        if isinstance(stmt, ast.For):
            for value in range(bound):
                env[structure["loop_target"]] = value
                trace["iterations"] += 1
                for inner in stmt.body:
                    _range_run_simple(inner, env, fuel)
            continue
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                raise ValueError("return without value")
            result = code_gate69.evaluate(stmt.value, env, fuel)
            return result, trace
        _range_run_simple(stmt, env, fuel)
    raise ValueError("function did not return")


def _range_boundary_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin boundary and control examples; refusing range-boundary repair"}
    if len(cases) < 2 or len({repr(args) for args, _expected in cases}) < 2:
        if explicit:
            return {"status": "refused", "reason": "tests do not pin boundary and control examples; refusing range-boundary repair"}
        return {"status": "not-applicable", "reason": "fewer than two distinct examples"}
    for args, _expected in cases:
        if len(args) != 1 or type(args[0]) is not int:
            return {"status": "refused", "reason": "loop argument is not an integer; refusing range-boundary repair"}
    current_extra = structure["is_plus_one"]
    rows = []
    for args, expected in cases:
        try:
            base_value, base_trace = _range_run(structure, args, current_extra)
        except ValueError as exc:
            text = str(exc)
            if "loop argument" in text or "range bound" in text:
                return {"status": "refused", "reason": "loop argument or range bound is outside the supported bounds; refusing range-boundary repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing range-boundary repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing range-boundary repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "base_matches": code_gate69.exact(base_value, expected),
            "base_trace": base_trace,
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing range-boundary repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any(row["base_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pin a control example where base passes; refusing range-boundary repair"}
    for row in rows:
        try:
            alt_value, alt_trace = _range_run(structure, row["args"], not current_extra)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "tests do not pass with exactly one range-boundary change; refusing range-boundary repair"}
        row["alt"] = alt_value
        row["alt_trace"] = alt_trace
        row["alt_matches"] = code_gate69.exact(alt_value, row["expected"])
    if not all(row["alt_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pass with exactly one range-boundary change; refusing range-boundary repair"}
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": row["alt"],
        "base_iterations": row["base_trace"]["iterations"],
        "alt_iterations": row["alt_trace"]["iterations"],
        "control": bool(row["base_matches"]),
    } for row in rows]
    return {
        "status": "accepted", "from": structure["from"], "to": structure["to"],
        "kind": structure["kind"], "parameter": structure["param"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _range_boundary_edit(target: dict, structure: dict) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, structure["range_arg"])
    param = structure["param"]
    if structure["is_plus_one"]:
        new_node = ast.Name(id=param, ctx=ast.Load())
    else:
        new_node = ast.BinOp(left=ast.Name(id=param, ctx=ast.Load()), op=ast.Add(),
                             right=ast.Constant(value=1))
    new_text = ast.unparse(new_node)
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_text
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _range_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing range-boundary repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing range-boundary repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing range-boundary repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing range-boundary repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing range-boundary repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing range-boundary repair"
    return None, f"could not match range-boundary target function {name} in repository"


def _find_range_boundary_evidence_target(files: dict, functions: dict, task: str, *,
                                         test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        structure = _range_boundary_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _repo_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _range_boundary_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match range-boundary repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one range loop pinned by boundary and control tests"
    return None, ""


_ACCUMULATOR_TASK_RE = re.compile(
    r"\baccumulat(?:or|e|ing|ion)\b|\baugmented\s+assignment\b|"
    r"\bfrom\s*[+-]=\s*to\s*[+-]=", re.I,
)
_ACCUMULATOR_OP_TEXT = {ast.Add: ("+=", "-="), ast.Sub: ("-=", "+=")}


def _accumulator_operator_request(task: str) -> bool:
    return bool(_ACCUMULATOR_TASK_RE.search(str(task)))


def _accumulator_operator_structure(target: dict) -> dict:
    node = target.get("node")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        if node is not None and any(isinstance(n, (ast.For, ast.AsyncFor)) for n in ast.walk(node)):
            return {"status": "refused", "reason": "function is async or not a plain function; refusing accumulator-operator repair"}
        return {"status": "not-applicable", "reason": "no for loop in target function"}
    for_nodes = [n for n in ast.walk(node) if isinstance(n, (ast.For, ast.AsyncFor))]
    if not for_nodes:
        return {"status": "not-applicable", "reason": "no for loop in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing accumulator-operator repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing accumulator-operator repair"}
    params = _simple_params(node)
    if params is None or len(params) != 1:
        return {"status": "refused", "reason": "target function needs exactly one simple positional parameter; refusing accumulator-operator repair"}
    param = params[0]
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing accumulator-operator repair"}
    if len(for_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate loop; refusing accumulator-operator repair"}
    if any(isinstance(n, ast.AsyncFor) for n in for_nodes):
        return {"status": "refused", "reason": "async for loop is not supported; refusing accumulator-operator repair"}
    for_node = for_nodes[0]
    control_types = (ast.If, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        control_types = control_types + (ast.Match,)
    if any(isinstance(n, control_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing accumulator-operator repair"}
    if for_node.orelse:
        return {"status": "refused", "reason": "loop-else control flow is not supported; refusing accumulator-operator repair"}
    if not isinstance(for_node.target, ast.Name):
        return {"status": "refused", "reason": "loop target must be a simple name; refusing accumulator-operator repair"}
    loop_target = for_node.target.id
    if loop_target == param:
        return {"status": "refused", "reason": "loop target must not be a parameter; refusing accumulator-operator repair"}
    if (not isinstance(for_node.iter, ast.Name) or for_node.iter.id != param
            or not isinstance(for_node.iter.ctx, ast.Load)):
        return {"status": "refused", "reason": "loop must iterate directly over the parameter; refusing accumulator-operator repair"}
    if len(for_node.body) != 1 or not isinstance(for_node.body[0], ast.AugAssign):
        return {"status": "refused", "reason": "loop body must contain exactly one augmented assignment; refusing accumulator-operator repair"}
    aug = for_node.body[0]
    if not isinstance(aug.target, ast.Name):
        return {"status": "refused", "reason": "accumulator target must be a simple name; refusing accumulator-operator repair"}
    acc_name = aug.target.id
    if acc_name == param or acc_name == loop_target:
        return {"status": "refused", "reason": "accumulator target must not be a parameter or loop target; refusing accumulator-operator repair"}
    if type(aug.op) not in _ACCUMULATOR_OP_TEXT:
        return {"status": "refused", "reason": "augmented assignment operator must be += or -=; refusing accumulator-operator repair"}
    operand = aug.value
    if isinstance(operand, ast.Name):
        if operand.id != loop_target or not isinstance(operand.ctx, ast.Load):
            return {"status": "refused", "reason": "accumulator operand must be the loop target or an integer literal; refusing accumulator-operator repair"}
    elif not (isinstance(operand, ast.Constant) and type(operand.value) is int):
        return {"status": "refused", "reason": "accumulator operand must be the loop target or an integer literal; refusing accumulator-operator repair"}
    from_text, to_text = _ACCUMULATOR_OP_TEXT[type(aug.op)]
    seen_loop = False
    initialized = False
    return_index = None
    for index, stmt in enumerate(node.body):
        if (index == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                and type(stmt.value.value) is str):
            continue
        if isinstance(stmt, ast.For):
            if stmt is not for_node:
                return {"status": "refused", "reason": "more than one candidate loop; refusing accumulator-operator repair"}
            seen_loop = True
            continue
        if isinstance(stmt, ast.Return):
            if index != len(node.body) - 1:
                return {"status": "refused", "reason": "return must be the last statement in the function; refusing accumulator-operator repair"}
            if stmt.value is None:
                return {"status": "refused", "reason": "return without a value is not supported; refusing accumulator-operator repair"}
            if not isinstance(stmt.value, ast.Name) or stmt.value.id != acc_name:
                return {"status": "refused", "reason": "return must return the accumulator name; refusing accumulator-operator repair"}
            return_index = index
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return {"status": "refused", "reason": "nested or unsupported assignment is not supported; refusing accumulator-operator repair"}
            target_name = stmt.targets[0].id
            if target_name == loop_target:
                return {"status": "refused", "reason": "assignment to loop target is not supported; refusing accumulator-operator repair"}
            if not seen_loop and target_name == acc_name:
                initialized = True
            if seen_loop and target_name == acc_name:
                return {"status": "refused", "reason": "accumulator is reassigned after the loop; refusing accumulator-operator repair"}
            continue
        if isinstance(stmt, ast.AugAssign):
            return {"status": "refused", "reason": "augmented assignment outside the loop is not supported; refusing accumulator-operator repair"}
        if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Delete, ast.Global, ast.Nonlocal, ast.Break, ast.Continue)):
            return {"status": "refused", "reason": "nested or unsupported statement is not supported; refusing accumulator-operator repair"}
        if isinstance(stmt, ast.Expr):
            return {"status": "refused", "reason": "unsupported expression statement is not supported; refusing accumulator-operator repair"}
        return {"status": "refused", "reason": "nested or unsupported statement is not supported; refusing accumulator-operator repair"}
    if return_index is None:
        return {"status": "refused", "reason": "function has no return value after the loop; refusing accumulator-operator repair"}
    if not initialized:
        return {"status": "refused", "reason": "accumulator is not initialized before the loop; refusing accumulator-operator repair"}
    return {
        "status": "ok", "node": node, "for_node": for_node, "aug_node": aug,
        "op": type(aug.op), "kind": "add" if type(aug.op) is ast.Add else "sub",
        "from": from_text, "to": to_text, "acc_name": acc_name,
        "param": param, "params": params, "loop_target": loop_target,
    }


def _accumulator_run(structure: dict, args: tuple, add: bool) -> tuple[object, dict]:
    if len(args) != 1:
        raise ValueError("loop argument count")
    values = args[0]
    if type(values) is not list:
        raise ValueError("loop argument is not a list of integers")
    if len(values) > 64:
        raise ValueError("loop argument is not a bounded list of integers")
    for item in values:
        if type(item) is not int or abs(item) > 1000:
            raise ValueError("loop argument is not a bounded list of integers")
    param = structure["param"]
    env = {param: list(values)}
    fuel = [code_gate69.MAX_FUEL]
    trace = {"iterations": 0, "effective_operations": 0}
    acc_name = structure["acc_name"]
    loop_target = structure["loop_target"]
    aug = structure["aug_node"]
    for stmt in structure["node"].body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is str:
            continue
        if isinstance(stmt, ast.For):
            for value in values:
                env[loop_target] = value
                trace["iterations"] += 1
                if acc_name not in env:
                    raise ValueError("unknown name")
                left = env[acc_name]
                right = code_gate69.evaluate(aug.value, env, fuel)
                if type(left) is not int or type(right) is not int:
                    raise ValueError("non-integer accumulator")
                op = ast.Add if add else ast.Sub
                env[acc_name] = code_gate69.bounded(code_gate69.BIN[op](left, right))
                if right != 0:
                    trace["effective_operations"] += 1
            continue
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                raise ValueError("return without value")
            result = code_gate69.evaluate(stmt.value, env, fuel)
            return result, trace
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                raise ValueError("unsupported assignment")
            env[stmt.targets[0].id] = code_gate69.bounded(
                code_gate69.evaluate(stmt.value, env, fuel)
            )
            continue
        raise ValueError("unsupported statement")
    raise ValueError("function did not return")


def _accumulator_operator_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin accumulator and control examples; refusing accumulator-operator repair"}
    if len(cases) < 2 or len({repr(args) for args, _expected in cases}) < 2:
        if explicit:
            return {"status": "refused", "reason": "tests do not pin accumulator and control examples; refusing accumulator-operator repair"}
        return {"status": "not-applicable", "reason": "fewer than two distinct examples"}
    for args, _expected in cases:
        if len(args) != 1 or type(args[0]) is not list:
            return {"status": "refused", "reason": "loop argument is not a list of integers; refusing accumulator-operator repair"}
        values = args[0]
        if len(values) > 64 or any(type(item) is not int or abs(item) > 1000 for item in values):
            return {"status": "refused", "reason": "loop argument is not a bounded list of integers; refusing accumulator-operator repair"}
    current_add = structure["op"] is ast.Add
    rows = []
    for args, expected in cases:
        try:
            base_value, base_trace = _accumulator_run(structure, args, current_add)
        except ValueError as exc:
            if "non-integer accumulator" in str(exc):
                return {"status": "refused", "reason": "accumulator is not an integer; refusing accumulator-operator repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing accumulator-operator repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing accumulator-operator repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "base_matches": code_gate69.exact(base_value, expected),
            "base_trace": base_trace,
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing accumulator-operator repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any(row["base_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pin a control example where base passes; refusing accumulator-operator repair"}
    for row in rows:
        try:
            alt_value, alt_trace = _accumulator_run(structure, row["args"], not current_add)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "tests do not pass with exactly one accumulator-operator change; refusing accumulator-operator repair"}
        row["alt"] = alt_value
        row["alt_trace"] = alt_trace
        row["alt_matches"] = code_gate69.exact(alt_value, row["expected"])
    if not all(row["alt_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pass with exactly one accumulator-operator change; refusing accumulator-operator repair"}
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": row["alt"],
        "base_iterations": row["base_trace"]["iterations"],
        "alt_iterations": row["alt_trace"]["iterations"],
        "effective_operations": row["alt_trace"]["effective_operations"],
        "control": bool(row["base_matches"]),
    } for row in rows]
    return {
        "status": "accepted", "from": structure["from"], "to": structure["to"],
        "kind": structure["kind"], "accumulator": structure["acc_name"],
        "loop_target": structure["loop_target"], "parameter": structure["param"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _accumulator_operator_edit(target: dict, structure: dict) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    aug = structure["aug_node"]
    _target_start, target_end = _byte_offsets(text, aug.target)
    _aug_start, aug_end = _byte_offsets(text, aug)
    from_bytes = structure["from"].encode("utf-8")
    offset = raw[target_end:aug_end].find(from_bytes)
    if offset < 0:
        return None
    start = target_end + offset
    end = start + len(from_bytes)
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + structure["to"]
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _accumulator_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing accumulator-operator repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing accumulator-operator repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing accumulator-operator repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing accumulator-operator repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing accumulator-operator repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing accumulator-operator repair"
    return None, f"could not match accumulator-operator target function {name} in repository"


def _find_accumulator_operator_evidence_target(files: dict, functions: dict, task: str, *,
                                              test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        structure = _accumulator_operator_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _repo_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _accumulator_operator_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match accumulator-operator repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one accumulator loop pinned by accumulator and control tests"
    return None, ""


_SLICE_BOUNDARY_TASK_RE = re.compile(r"\bslice\b", re.I)


def _slice_boundary_request(task: str) -> bool:
    return bool(_SLICE_BOUNDARY_TASK_RE.search(str(task)))


def _slice_bound_text(param: str, offset: int) -> str:
    if offset == 0:
        return param
    if offset == 1:
        return f"{param} + 1"
    return f"{param} - 1"


def _slice_bound_node(param: str, offset: int):
    if offset == 0:
        return ast.Name(id=param, ctx=ast.Load())
    op = ast.Add() if offset == 1 else ast.Sub()
    return ast.BinOp(left=ast.Name(id=param, ctx=ast.Load()), op=op,
                     right=ast.Constant(value=1))


def _slice_text(kind: str, seq_param: str, bound_param: str, offset: int) -> str:
    bound = _slice_bound_text(bound_param, offset)
    if kind == "prefix":
        return f"{seq_param}[:{bound}]"
    return f"{seq_param}[{bound}:]"


def _slice_boundary_structure(target: dict) -> dict:
    node = target.get("node")
    slice_nodes = []
    if node is not None:
        slice_nodes = [
            n for n in ast.walk(node)
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice)
        ]
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        if slice_nodes:
            return {"status": "refused", "reason": "function is async or not a plain function; refusing slice-boundary repair"}
        return {"status": "not-applicable", "reason": "no slice expression in target function"}
    if not slice_nodes:
        return {"status": "not-applicable", "reason": "no slice expression in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing slice-boundary repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing slice-boundary repair"}
    params = _simple_params(node)
    if params is None or len(params) != 2:
        return {"status": "refused", "reason": "target function needs exactly two simple positional parameters; refusing slice-boundary repair"}
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing slice-boundary repair"}
    control_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                     ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        control_types = control_types + (ast.Match,)
    if any(isinstance(n, control_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing slice-boundary repair"}
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return {"status": "refused", "reason": "function body must be one return statement; refusing slice-boundary repair"}
    ret = body[0]
    expr = ret.value
    if not isinstance(expr, ast.Subscript) or not isinstance(expr.slice, ast.Slice):
        return {"status": "refused", "reason": "return expression must be one slice expression; refusing slice-boundary repair"}
    if len(slice_nodes) > 1:
        return {"status": "refused", "reason": "more than one candidate slice expression; refusing slice-boundary repair"}
    if not isinstance(expr.value, ast.Name) or expr.value.id not in params or not isinstance(expr.value.ctx, ast.Load):
        return {"status": "refused", "reason": "slice must apply to a parameter name; refusing slice-boundary repair"}
    if expr.value.id != params[0]:
        return {"status": "refused", "reason": "slice sequence parameter must come first and the integer parameter second; refusing slice-boundary repair"}
    seq_param = expr.value.id
    bound_param = params[1]
    sl = expr.slice
    if sl.step is not None:
        return {"status": "refused", "reason": "slice step is not supported; refusing slice-boundary repair"}
    if sl.lower is not None and sl.upper is not None:
        return {"status": "refused", "reason": "slice with both start and stop bounds is not supported; refusing slice-boundary repair"}
    if sl.lower is None and sl.upper is None:
        return {"status": "refused", "reason": "slice without a bound is not supported; refusing slice-boundary repair"}
    kind = "prefix" if sl.lower is None else "suffix"
    bound_node = sl.upper if kind == "prefix" else sl.lower
    if (isinstance(bound_node, ast.Name) and bound_node.id == bound_param
            and isinstance(bound_node.ctx, ast.Load)):
        offset = 0
    elif (isinstance(bound_node, ast.BinOp) and isinstance(bound_node.op, (ast.Add, ast.Sub))
          and isinstance(bound_node.left, ast.Name) and bound_node.left.id == bound_param
          and isinstance(bound_node.left.ctx, ast.Load)
          and isinstance(bound_node.right, ast.Constant)
          and type(bound_node.right.value) is int and bound_node.right.value == 1):
        offset = 1 if isinstance(bound_node.op, ast.Add) else -1
    else:
        return {"status": "refused", "reason": "slice bound must be the integer parameter or the integer parameter plus or minus one; refusing slice-boundary repair"}
    return {
        "status": "ok", "node": node, "expr": expr, "slice": sl,
        "bound_node": bound_node, "kind": kind, "offset": offset,
        "params": params, "seq_param": seq_param, "bound_param": bound_param,
        "from": _slice_text(kind, seq_param, bound_param, offset),
    }


def _slice_candidate_expression(structure: dict, offset: int):
    base = ast.Name(id=structure["seq_param"], ctx=ast.Load())
    bound = _slice_bound_node(structure["bound_param"], offset)
    if structure["kind"] == "prefix":
        sl = ast.Slice(lower=None, upper=bound, step=None)
    else:
        sl = ast.Slice(lower=bound, upper=None, step=None)
    return ast.Subscript(value=base, slice=sl, ctx=ast.Load())


def _slice_run(structure: dict, args: tuple, expr) -> object:
    if len(args) != len(structure["params"]):
        raise ValueError("slice argument count")
    env = {}
    for param, value in zip(structure["params"], args):
        if param == structure["seq_param"]:
            if type(value) is not list:
                raise ValueError("slice argument is not a bounded list of integers")
            if len(value) > 64 or any(type(item) is not int or abs(item) > 1000 for item in value):
                raise ValueError("slice argument is not a bounded list of integers")
            env[param] = list(value)
        elif param == structure["bound_param"]:
            if type(value) is not int or abs(value) > 64:
                raise ValueError("slice index is not a bounded integer")
            env[param] = value
        else:
            raise ValueError("slice argument count")
    fuel = [code_gate69.MAX_FUEL]
    return code_gate69.evaluate(expr, env, fuel)


def _slice_boundary_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin slice boundary and control examples; refusing slice-boundary repair"}
    if len(cases) < 2 or len({repr(args) for args, _expected in cases}) < 2:
        if explicit:
            return {"status": "refused", "reason": "tests do not pin slice boundary and control examples; refusing slice-boundary repair"}
        return {"status": "not-applicable", "reason": "fewer than two distinct examples"}
    rows = []
    for args, expected in cases:
        try:
            base_value = _slice_run(structure, args, structure["expr"])
        except ValueError as exc:
            text = str(exc)
            if text.startswith("slice argument") or text.startswith("slice index"):
                return {"status": "refused", "reason": text + "; refusing slice-boundary repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing slice-boundary repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing slice-boundary repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "base_matches": code_gate69.exact(base_value, expected),
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing slice-boundary repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any(row["base_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pin a control example where base passes; refusing slice-boundary repair"}
    passing = []
    for alt_offset in (0, 1, -1):
        if abs(alt_offset - structure["offset"]) != 1:
            continue
        candidate = _slice_candidate_expression(structure, alt_offset)
        try:
            code_gate69.validate_expression(candidate, set(structure["params"]))
        except (SyntaxError, ValueError, TypeError):
            continue
        values = []
        ok = True
        for row in rows:
            try:
                value = _slice_run(structure, row["args"], candidate)
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
                ok = False
                break
            if not code_gate69.exact(value, row["expected"]):
                ok = False
                break
            values.append(value)
        if ok:
            passing.append((alt_offset, values))
    if not passing:
        return {"status": "refused", "reason": "tests do not pass with exactly one adjacent slice-boundary change; refusing slice-boundary repair"}
    if len(passing) > 1:
        return {"status": "refused", "reason": "several adjacent slice-boundary changes pass tests; refusing slice-boundary repair"}
    alt_offset, alt_values = passing[0]
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": alt_values[index],
        "control": bool(row["base_matches"]),
    } for index, row in enumerate(rows)]
    return {
        "status": "accepted", "from": structure["from"],
        "to": _slice_text(structure["kind"], structure["seq_param"],
                          structure["bound_param"], alt_offset),
        "kind": structure["kind"], "offset": structure["offset"],
        "to_offset": alt_offset, "sequence_parameter": structure["seq_param"],
        "parameter": structure["bound_param"], "examples": example_rows,
        "example_count": len(example_rows),
    }


def _slice_boundary_edit(target: dict, structure: dict, to_offset: int) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, structure["bound_node"])
    new_bound = _slice_bound_text(structure["bound_param"], to_offset)
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_bound
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _slice_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing slice-boundary repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing slice-boundary repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing slice-boundary repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing slice-boundary repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing slice-boundary repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing slice-boundary repair"
    return None, f"could not match slice-boundary target function {name} in repository"


def _find_slice_boundary_evidence_target(files: dict, functions: dict, task: str, *,
                                         test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        structure = _slice_boundary_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _repo_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _slice_boundary_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match slice-boundary repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one slice expression pinned by boundary and control tests"
    return None, ""


_STRING_METHOD_TASK_RE = re.compile(r"\bstring\s+method\b|\bstrip\s+method\b", re.I)
_STRING_METHODS = ("strip", "lstrip", "rstrip")
_STRING_METHOD_APPLY = {"strip": str.strip, "lstrip": str.lstrip, "rstrip": str.rstrip}


def _string_method_request(task: str) -> bool:
    return bool(_STRING_METHOD_TASK_RE.search(str(task)))


def _string_method_text(method: str) -> str:
    return f"{method}()"


def _string_method_structure(target: dict) -> dict:
    node = target.get("node")
    method_calls = []
    if node is not None:
        method_calls = [
            n for n in ast.walk(node)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        ]
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        if method_calls:
            return {"status": "refused", "reason": "function is async or not a plain function; refusing string-method repair"}
        return {"status": "not-applicable", "reason": "no method call in target function"}
    if not method_calls:
        return {"status": "not-applicable", "reason": "no method call in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing string-method repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing string-method repair"}
    params = _simple_params(node)
    if params is None or len(params) != 1:
        return {"status": "refused", "reason": "target function needs exactly one simple positional parameter; refusing string-method repair"}
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing string-method repair"}
    control_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                     ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        control_types = control_types + (ast.Match,)
    if any(isinstance(n, control_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing string-method repair"}
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return {"status": "refused", "reason": "function body must be one return statement; refusing string-method repair"}
    expr = body[0].value
    if not isinstance(expr, ast.Call):
        return {"status": "refused", "reason": "return expression must be one string method call; refusing string-method repair"}
    if len(method_calls) > 1:
        return {"status": "refused", "reason": "more than one candidate method call; refusing string-method repair"}
    if not isinstance(expr.func, ast.Attribute):
        return {"status": "refused", "reason": "return expression must be one string method call; refusing string-method repair"}
    if not isinstance(expr.func.value, ast.Name) or expr.func.value.id not in params or not isinstance(expr.func.value.ctx, ast.Load):
        return {"status": "refused", "reason": "string method must apply to the parameter name; refusing string-method repair"}
    if expr.args or expr.keywords:
        return {"status": "refused", "reason": "string method must take no arguments; refusing string-method repair"}
    method = expr.func.attr
    if method not in _STRING_METHODS:
        return {"status": "refused", "reason": "only strip, lstrip, and rstrip are supported; refusing string-method repair"}
    param = expr.func.value.id
    return {
        "status": "ok", "node": node, "expr": expr, "call": expr,
        "method": method, "param": param, "params": params,
        "from": _string_method_text(method),
    }


def _string_method_run(structure: dict, args: tuple, method: str) -> str:
    if len(args) != 1:
        raise ValueError("string argument count")
    value = args[0]
    if type(value) is not str or len(value) > 64:
        raise ValueError("string argument is not a bounded string")
    return _STRING_METHOD_APPLY[method](value)


def _string_method_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin string method and control examples; refusing string-method repair"}
    if len(cases) < 2 or len({repr(args) for args, _expected in cases}) < 2:
        if explicit:
            return {"status": "refused", "reason": "tests do not pin string method and control examples; refusing string-method repair"}
        return {"status": "not-applicable", "reason": "fewer than two distinct examples"}
    rows = []
    for args, expected in cases:
        try:
            base_value = _string_method_run(structure, args, structure["method"])
        except ValueError as exc:
            text = str(exc)
            if text.startswith("string argument"):
                return {"status": "refused", "reason": text + "; refusing string-method repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing string-method repair"}
        except (TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing string-method repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "base_matches": code_gate69.exact(base_value, expected),
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing string-method repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any(row["base_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pin a control example where base passes; refusing string-method repair"}
    passing = []
    for alt_method in _STRING_METHODS:
        if alt_method == structure["method"]:
            continue
        values = []
        ok = True
        for row in rows:
            try:
                value = _string_method_run(structure, row["args"], alt_method)
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
                ok = False
                break
            if not code_gate69.exact(value, row["expected"]):
                ok = False
                break
            values.append(value)
        if ok:
            passing.append((alt_method, values))
    if not passing:
        return {"status": "refused", "reason": "tests do not pass with exactly one supported string-method change; refusing string-method repair"}
    if len(passing) > 1:
        return {"status": "refused", "reason": "several string-method changes pass tests; refusing string-method repair"}
    alt_method, alt_values = passing[0]
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": alt_values[index],
        "control": bool(row["base_matches"]),
    } for index, row in enumerate(rows)]
    return {
        "status": "accepted", "from": structure["from"],
        "to": _string_method_text(alt_method), "method": structure["method"],
        "to_method": alt_method, "parameter": structure["param"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _string_method_edit(target: dict, structure: dict, to_method: str) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    attr = structure["call"].func
    start, end = _byte_offsets(text, attr)
    segment = raw[start:end].decode("utf-8")
    if not segment.endswith(structure["method"]):
        return None
    new_attr = segment[:-len(structure["method"])] + to_method
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_attr
        + raw[end:func_end].decode("utf-8")
    )
    return _replace_function_edit(target, new_func)


def _string_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing string-method repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing string-method repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing string-method repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing string-method repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing string-method repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing string-method repair"
    return None, f"could not match string-method target function {name} in repository"


def _find_string_method_evidence_target(files: dict, functions: dict, task: str, *,
                                        test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        structure = _string_method_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _repo_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _string_method_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match string-method repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one strip method pinned by string method and control tests"
    return None, ""


_ARGUMENT_DEFAULT_TASK_RE = re.compile(
    r"\b(?:argument\s+default|default(?:\s+(?:argument|value|parameter))?)\b", re.I,
)
_ARGUMENT_DEFAULT_ALLOWED_CALLS = ("str", "int", "float", "bool", "abs", "len")
_ARGUMENT_DEFAULT_STRING_METHODS = ("strip", "lower", "upper")
_ARGUMENT_DEFAULT_MAX_FLOAT = 1_000_000_000.0
_ARGUMENT_DEFAULT_MAX_TEXT = 64
_ARGUMENT_DEFAULT_MAX_NODES = 256
_ARGUMENT_DEFAULT_MAX_FUEL = 512


def _argument_default_request(task: str) -> bool:
    return bool(_ARGUMENT_DEFAULT_TASK_RE.search(str(task)))


def _argument_default_kind(value) -> str | None:
    if value is None:
        return "none"
    if type(value) is bool:
        return "bool"
    if type(value) is int:
        return "int"
    if type(value) is float:
        return "float"
    if type(value) is str:
        return "str"
    return None


def _argument_default_bounded(value):
    kind = _argument_default_kind(value)
    if kind is None:
        raise ValueError("value is outside supported default types")
    if kind == "int" and abs(value) > code_gate69.MAX_INT:
        raise ValueError("integer value is outside supported bounds")
    if kind == "float" and (not math.isfinite(value) or abs(value) > _ARGUMENT_DEFAULT_MAX_FLOAT):
        raise ValueError("float value is outside supported bounds")
    if kind == "str" and len(value) > _ARGUMENT_DEFAULT_MAX_TEXT:
        raise ValueError("string value is outside supported bounds")
    return value


def _argument_default_text(value) -> str:
    return repr(value)


def _argument_default_literal_node(node) -> tuple[object | None, str]:
    if isinstance(node, ast.Constant):
        value = node.value
        if _argument_default_kind(value) is None:
            return None, "default literal type is not supported; only int, float, str, bool, and None are supported"
        try:
            return _argument_default_bounded(value), ""
        except ValueError:
            return None, "default literal is outside supported bounds"
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float)):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        try:
            return _argument_default_bounded(value), ""
        except ValueError:
            return None, "default literal is outside supported bounds"
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp)):
        return None, "mutable literal default is not supported"
    if isinstance(node, ast.Tuple):
        return None, "tuple default literal is not supported; only int, float, str, bool, and None are supported"
    if isinstance(node, ast.Call):
        return None, "call default is not supported"
    if isinstance(node, ast.Name):
        return None, "name default is not supported"
    return None, "default must be a simple literal, not an expression"


def _argument_default_validate(node, scope: set[str]) -> None:
    if isinstance(node, ast.Constant):
        if _argument_default_kind(node.value) is None:
            raise ValueError("unsupported constant")
        _argument_default_bounded(node.value)
        return
    if isinstance(node, ast.Name):
        if node.id not in scope or not isinstance(node.ctx, ast.Load):
            raise ValueError("unknown name")
        return
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)):
        _argument_default_validate(node.left, scope)
        _argument_default_validate(node.right, scope)
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub, ast.Not)):
        _argument_default_validate(node.operand, scope)
        return
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        for value in node.values:
            _argument_default_validate(value, scope)
        return
    if isinstance(node, ast.IfExp):
        for value in (node.test, node.body, node.orelse):
            _argument_default_validate(value, scope)
        return
    if isinstance(node, ast.Compare) and all(
            isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot, ast.In, ast.NotIn))
            for op in node.ops):
        _argument_default_validate(node.left, scope)
        for value in node.comparators:
            _argument_default_validate(value, scope)
        return
    if isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1:
        if (isinstance(node.func, ast.Name) and node.func.id in _ARGUMENT_DEFAULT_ALLOWED_CALLS
                and node.func.id not in scope):
            _argument_default_validate(node.args[0], scope)
            return
    if (isinstance(node, ast.Call) and not node.args and not node.keywords
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _ARGUMENT_DEFAULT_STRING_METHODS):
        _argument_default_validate(node.func.value, scope)
        return
    raise ValueError("unsupported expression structure")


def _argument_default_eval(node, env: dict, fuel: list[int]):
    fuel[0] -= 1
    if fuel[0] < 0:
        raise ValueError("budget")

    def ev(value):
        return _argument_default_eval(value, env, fuel)

    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError("unknown name")
        return env[node.id]
    if isinstance(node, ast.Constant):
        return _argument_default_bounded(node.value)
    if isinstance(node, ast.BinOp):
        left, right = ev(node.left), ev(node.right)
        numeric = type(left) in (int, float, bool) and type(right) in (int, float, bool)
        if isinstance(node.op, ast.Add):
            if numeric:
                return _argument_default_bounded(left + right)
            if type(left) is str and type(right) is str:
                return _argument_default_bounded(left + right)
            raise ValueError("unsupported addition")
        if not numeric:
            raise ValueError("non-numeric arithmetic")
        if isinstance(node.op, ast.Sub):
            return _argument_default_bounded(left - right)
        if isinstance(node.op, ast.Mult):
            return _argument_default_bounded(left * right)
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left / right)
        if isinstance(node.op, ast.FloorDiv):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left // right)
        if isinstance(node.op, ast.Mod):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left % right)
        raise ValueError("unsupported arithmetic")
    if isinstance(node, ast.UnaryOp):
        value = ev(node.operand)
        if isinstance(node.op, ast.Not):
            return not value
        if type(value) not in (int, float, bool):
            raise ValueError("non-numeric unary operation")
        if isinstance(node.op, ast.USub):
            return _argument_default_bounded(-value)
        if isinstance(node.op, ast.UAdd):
            return _argument_default_bounded(+value)
        raise ValueError("unsupported unary operation")
    if isinstance(node, ast.BoolOp):
        value = None
        for item in node.values:
            value = ev(item)
            if isinstance(node.op, ast.And) and not value:
                return value
            if isinstance(node.op, ast.Or) and value:
                return value
        return value
    if isinstance(node, ast.IfExp):
        return ev(node.body if ev(node.test) else node.orelse)
    if isinstance(node, ast.Compare):
        left = ev(node.left)
        for op, comparator in zip(node.ops, node.comparators):
            right = ev(comparator)
            try:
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
                    raise ValueError("unsupported comparison")
            except TypeError as exc:
                raise ValueError("unsupported comparison") from exc
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.Call) and not node.keywords:
        if (len(node.args) == 1 and isinstance(node.func, ast.Name)
                and node.func.id in _ARGUMENT_DEFAULT_ALLOWED_CALLS and node.func.id not in env):
            value = ev(node.args[0])
            name = node.func.id
            if name == "str":
                if _argument_default_kind(value) is None:
                    raise ValueError("unsupported str argument")
                result = str(value)
            elif name == "int":
                if type(value) not in (int, float, bool):
                    raise ValueError("unsupported int argument")
                result = int(value)
            elif name == "float":
                if type(value) not in (int, float, bool):
                    raise ValueError("unsupported float argument")
                result = float(value)
            elif name == "bool":
                result = bool(value)
            elif name == "abs":
                if type(value) not in (int, float, bool):
                    raise ValueError("unsupported abs argument")
                result = abs(value)
            else:
                if type(value) is str:
                    result = len(value)
                else:
                    raise ValueError("unsupported len argument")
            return _argument_default_bounded(result)
        if (not node.args and isinstance(node.func, ast.Attribute)
                and node.func.attr in _ARGUMENT_DEFAULT_STRING_METHODS):
            value = ev(node.func.value)
            if type(value) is not str:
                raise ValueError("unsupported string method")
            return _argument_default_bounded(getattr(value, node.func.attr)())
    raise ValueError("unsupported expression")


def _argument_default_exact(actual, expected) -> bool:
    return type(actual) is type(expected) and actual == expected


def _argument_default_literal_value(node, source: str = "<unknown>"):
    if isinstance(node, ast.Constant):
        value = node.value
    elif (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
          and isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float)):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
    else:
        return _UNSET
    try:
        return _argument_default_bounded(value)
    except ValueError as exc:
        probe_skips.record("argument-default literal", source, node, exc)
        return _UNSET


def _argument_default_add_example(store: dict, args: tuple, expected, source: str,
                                  params: list[str], min_args: int,
                                  issues: list[str] | None = None) -> None:
    if not min_args <= len(args) <= len(params):
        return
    for existing_args, existing_expected, _existing_source in store.values():
        same_args = len(existing_args) == len(args) and all(
            type(left) is type(right) and left == right
            for left, right in zip(existing_args, args)
        )
        if same_args and not _argument_default_exact(existing_expected, expected):
            if issues is not None:
                message = (
                    f"conflicting examples for arguments {args!r}: "
                    f"{existing_expected!r} and {expected!r}"
                )
                if message not in issues:
                    issues.append(message)
            return
    key = (repr(args), repr(expected))
    if key in store:
        return
    if len(store) >= MAX_EXAMPLES:
        if issues is not None:
            message = f"more than {MAX_EXAMPLES} gathered examples; refusing to guess"
            if message not in issues:
                issues.append(message)
        return
    store[key] = (args, expected, source)


def _argument_default_examples(files: dict, name: str, params: list[str], default_count: int,
                              *, test_command=None, work=None,
                              issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)
    min_args = max(0, len(params) - default_count)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if any(isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        if not min_args <= len(call_node.args) <= len(params):
            return
        args = [_argument_default_literal_value(arg, path) for arg in call_node.args]
        expected = _argument_default_literal_value(expected_node, path)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, min_args, issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertEqual" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                elif callee == "assertIs" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee == "assertIsNone" and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=None), path)
                elif callee == "assertAlmostEqual" and len(node.args) >= 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left, right = node.test.left, node.test.comparators[0]
                        record(left, right, path)
                        record(right, left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
                elif (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                      and isinstance(node.test.operand, ast.Call)):
                    record(node.test.operand, ast.Constant(value=False), path)
    return store


def _argument_default_candidates(default: dict, examples: dict) -> list:
    current = default["value"]
    kind = default["kind"]
    candidates = []
    seen = set()

    def add(value):
        try:
            value = _argument_default_bounded(value)
        except (ValueError, TypeError):
            return
        if type(value) is type(current) and value == current:
            return
        key = (type(value).__name__, repr(value))
        if key in seen:
            return
        seen.add(key)
        candidates.append(value)

    if kind == "int":
        for delta in (-1, 1, -2, 2):
            add(current + delta)
        for value in (0, 1, 2, -1):
            add(value)
    elif kind == "float":
        for delta in (-1.0, 1.0, -0.5, 0.5, -2.0, 2.0):
            add(current + delta)
        if current != 0:
            add(current * 2.0)
            add(current / 2.0)
        for value in (0.0, 1.0, -1.0, 2.0, 0.5, -0.5):
            add(value)
    elif kind == "bool":
        add(not current)
    if kind in ("int", "float", "str"):
        add(None)
    if kind in ("none", "str"):
        for value in (
            False, True, 0, 1, -1, 2, -2, 0.0, 1.0, -1.0, 2.0, 0.5,
            "", " ", "!", "?", ".", "-", "_", "x", "y", "a", "b",
        ):
            add(value)
    strings = []
    for args, expected, _source in examples.values():
        for value in list(args) + [expected]:
            value_kind = _argument_default_kind(value)
            if value_kind == kind:
                add(value)
            if type(value) is str:
                strings.append(value)
    if kind in ("str", "none"):
        for value in strings:
            if not value:
                continue
            for size in range(1, min(len(value), 16) + 1):
                add(value[:size])
                add(value[-size:])
        for args, expected, _source in examples.values():
            if type(expected) is not str:
                continue
            for arg in args:
                if type(arg) is str and arg and arg in expected:
                    pos = expected.find(arg)
                    add(expected[:pos])
                    add(expected[pos + len(arg):])
    return candidates[:160]


def _argument_default_structure(target: dict) -> dict:
    node = target.get("node")
    if isinstance(node, ast.AsyncFunctionDef):
        if node.args.defaults or any(value is not None for value in node.args.kw_defaults):
            return {"status": "refused", "reason": "function is async or not a plain function; refusing argument-default repair"}
        return {"status": "not-applicable", "reason": "no positional default argument in target function"}
    if not isinstance(node, ast.FunctionDef):
        return {"status": "not-applicable", "reason": "no positional default argument in target function"}
    args = node.args
    has_kw_default = any(value is not None for value in args.kw_defaults)
    if has_kw_default:
        return {"status": "refused", "reason": "keyword-only defaults are not supported in this shape; refusing argument-default repair"}
    if not args.defaults:
        return {"status": "not-applicable", "reason": "no positional default argument in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing argument-default repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing argument-default repair"}
    if args.posonlyargs:
        return {"status": "refused", "reason": "positional-only parameters are not supported; refusing argument-default repair"}
    if args.kwonlyargs:
        return {"status": "refused", "reason": "keyword-only parameters are not supported; refusing argument-default repair"}
    if args.vararg or args.kwarg:
        return {"status": "refused", "reason": "vararg or keyword parameters are not supported; refusing argument-default repair"}
    params = [arg.arg for arg in args.args]
    default_start = len(params) - len(args.defaults)
    defaults = []
    for offset, default_node in enumerate(args.defaults):
        value, problem = _argument_default_literal_node(default_node)
        if problem:
            return {"status": "refused", "reason": problem + "; refusing argument-default repair"}
        defaults.append({
            "parameter": params[default_start + offset],
            "index": default_start + offset,
            "value": value,
            "kind": _argument_default_kind(value),
            "node": default_node,
        })
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing argument-default repair"}
    control_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                     ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        control_types = control_types + (ast.Match,)
    if any(isinstance(n, control_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "nested or unsupported control flow is not supported; refusing argument-default repair"}
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], ast.Return) or body[0].value is None:
        return {"status": "refused", "reason": "function body must be one return statement; refusing argument-default repair"}
    expr = body[0].value
    try:
        if sum(1 for _ in ast.walk(expr)) > _ARGUMENT_DEFAULT_MAX_NODES:
            raise ValueError("expression node bound")
        _argument_default_validate(expr, set(params))
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return {"status": "refused", "reason": "function body is not supported by bounded evaluation; refusing argument-default repair"}
    return {
        "status": "ok", "node": node, "expr": expr, "params": params,
        "defaults": defaults, "default_start": default_start,
    }


def _argument_default_run(structure: dict, args: tuple, defaults: dict):
    params = structure["params"]
    if not isinstance(args, tuple) or len(args) > len(params):
        raise ValueError("argument-default argument count")
    env = {}
    for index, param in enumerate(params):
        if index < len(args):
            value = args[index]
        elif param in defaults:
            value = defaults[param]
        else:
            raise ValueError("argument-default missing required argument")
        env[param] = _argument_default_bounded(value)
    return _argument_default_eval(structure["expr"], env, [_ARGUMENT_DEFAULT_MAX_FUEL])


def _argument_default_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    params = structure["params"]
    cases = [(args, expected) for args, expected, _source in examples.values()]
    sources = [source for _args, _expected, source in examples.values()]
    if not cases:
        if explicit:
            return {"status": "refused", "reason": "tests do not pin literal defaulted calls; refusing argument-default repair"}
        return {"status": "not-applicable", "reason": "no literal defaulted calls"}
    if not any(len(args) < len(params) for args, _expected in cases):
        reason = "tests do not omit a default argument; refusing argument-default repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    base_defaults = {item["parameter"]: item["value"] for item in structure["defaults"]}
    rows = []
    for case_index, (args, expected) in enumerate(cases):
        try:
            base_value = _argument_default_run(structure, args, base_defaults)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing argument-default repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "source": sources[case_index],
            "base_matches": _argument_default_exact(base_value, expected),
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; refusing argument-default repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any((not row["base_matches"]) and len(row["args"]) < len(params) for row in rows):
        return {"status": "refused", "reason": "tests do not fail on a defaulted call; function body also needs a change; refusing argument-default repair"}
    passing = []
    for item in structure["defaults"]:
        for candidate in _argument_default_candidates(item, examples):
            candidate_defaults = dict(base_defaults)
            candidate_defaults[item["parameter"]] = candidate
            values = []
            ok = True
            for row in rows:
                try:
                    value = _argument_default_run(structure, row["args"], candidate_defaults)
                except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError) as exc:
                    probe_skips.record_example(
                        "argument-default candidate", row["source"], row["args"],
                        row["expected"], exc, subject=structure["node"].name,
                    )
                    ok = False
                    break
                if not _argument_default_exact(value, row["expected"]):
                    ok = False
                    break
                values.append(value)
            if ok:
                passing.append((item, candidate, values))
    if not passing:
        return {"status": "refused", "reason": "tests do not pass with one default change; function body also needs a change or the default is outside supported candidates; refusing argument-default repair"}
    if len(passing) > 1:
        parameters = {item["parameter"] for item, _candidate, _values in passing}
        if len(parameters) > 1:
            return {"status": "refused", "reason": "more than one default could explain the failure; refusing argument-default repair"}
        return {"status": "refused", "reason": "several default values could explain the failure; refusing argument-default repair"}
    item, candidate, alt_values = passing[0]
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": alt_values[index],
        "control": bool(row["base_matches"]),
        "default_used": len(row["args"]) < len(params),
    } for index, row in enumerate(rows)]
    return {
        "status": "accepted", "from": _argument_default_text(item["value"]),
        "to": _argument_default_text(candidate), "parameter": item["parameter"],
        "kind": item["kind"], "to_kind": _argument_default_kind(candidate),
        "from_value": item["value"], "to_value": candidate,
        "examples": example_rows, "example_count": len(example_rows),
    }


def _argument_default_edit(target: dict, structure: dict, parameter: str, new_value) -> dict | None:
    item = next((value for value in structure["defaults"] if value["parameter"] == parameter), None)
    if item is None:
        return None
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, item["node"])
    new_text = _argument_default_text(new_value)
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_text
        + raw[end:func_end].decode("utf-8")
    )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _argument_default_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing argument-default repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing argument-default repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing argument-default repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing argument-default repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing argument-default repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing argument-default repair"
    return None, f"could not match argument-default target function {name} in repository"


def _find_argument_default_evidence_target(files: dict, functions: dict, task: str, *,
                                          test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        structure = _argument_default_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _argument_default_examples(
            files, name, structure["params"], len(structure["defaults"]),
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _argument_default_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match argument-default repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one literal default pinned by failing examples"
    return None, ""


def _argument_default_shape_hint(target: dict):
    node = target.get("node")
    tree = target["data"].get("tree")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return None
    if node.decorator_list:
        return None
    if tree is None or not any(stmt is node for stmt in tree.body):
        return None
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return None
    if any(value is not None for value in args.kw_defaults) or not args.defaults:
        return None
    return [arg.arg for arg in args.args], len(args.defaults)


def _argument_default_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                             test_command=None, work=None) -> dict:
    structure = _argument_default_structure(target)
    if structure["status"] != "ok":
        if structure["status"] == "refused" or explicit:
            detail = (structure["reason"] if structure["status"] == "refused"
                      else "no single supported default argument in target function; refusing argument-default repair")
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure["reason"], "structure": structure}
    issues: list[str] = []
    examples = _argument_default_examples(
        files, name, structure["params"], len(structure["defaults"]),
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing argument-default repair",
                "structure": structure, "examples": examples}
    result = _argument_default_evaluate(structure, examples, explicit=explicit)
    if result["status"] == "accepted":
        edit = _argument_default_edit(target, structure, result["parameter"], result["to_value"])
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique argument-default edit; refusing argument-default repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = (result["reason"] if result["status"] == "refused"
                  else "no single supported default argument in target function; refusing argument-default repair")
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _argument_default_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "parameter": result["parameter"],
        "from": result["from"],
        "to": result["to"],
        "kind": result["kind"],
        "to_kind": result["to_kind"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["control"]),
        "path": target["path"],
        "verified": True,
    }


_DICT_GET_DEFAULT_TASK_RE = re.compile(
    r"\bdict[- ]get[- ]default\b"
    r"|\b(?:dict\s+)?get\s+default\b"
    r"|\bdefault\b[^\n]*\bget\s*\("
    r"|\bget\s*\([^)]*\)[^\n]*\bdefault\b"
    r"|\b(?:wrong|missing|add|fix)\s+(?:a\s+)?default\b[^\n]*\bget\b"
    r"|\bdefault\b[^.\n]*\bget_[A-Za-z0-9_]+\b",
    re.I,
)
_DICT_GET_DEFAULT_PLACEHOLDER = "__dict_get_default_value__"
_DICT_GET_DEFAULT_MISSING = object()
_DICT_GET_DEFAULT_MAX_ITEMS = 32
_DICT_GET_DEFAULT_MAX_NODES = _ARGUMENT_DEFAULT_MAX_NODES
_DICT_GET_DEFAULT_MAX_TEXT = _ARGUMENT_DEFAULT_MAX_TEXT
_DICT_GET_DEFAULT_MAX_FUEL = _ARGUMENT_DEFAULT_MAX_FUEL


def _dict_get_default_request(task: str) -> bool:
    return bool(_DICT_GET_DEFAULT_TASK_RE.search(str(task)))


def _dict_get_default_kind(value) -> str | None:
    if value is None:
        return "none"
    if type(value) is bool:
        return "bool"
    if type(value) is int:
        return "int"
    if type(value) is str:
        return "str"
    if type(value) is list and not value:
        return "list"
    if type(value) is tuple and not value:
        return "tuple"
    return None


def _dict_get_default_bounded(value):
    kind = _dict_get_default_kind(value)
    if kind is None:
        raise ValueError("value is outside supported default types")
    if kind == "int" and abs(value) > code_gate69.MAX_INT:
        raise ValueError("integer value is outside supported bounds")
    if kind == "str" and len(value) > _DICT_GET_DEFAULT_MAX_TEXT:
        raise ValueError("string value is outside supported bounds")
    return value


def _dict_get_default_text(value) -> str:
    if value is _DICT_GET_DEFAULT_MISSING:
        return "missing"
    return repr(value)


def _dict_get_default_literal_node(node) -> tuple[object | None, str]:
    if isinstance(node, ast.Constant):
        value = node.value
        if type(value) is float or type(value) not in (int, str, bool, type(None)):
            return None, (
                "default literal type is not supported; only int, str, bool, None, "
                "and empty tuple/list literals are supported"
            )
        try:
            return _dict_get_default_bounded(value), ""
        except ValueError:
            return None, "default literal is outside supported bounds"
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        try:
            return _dict_get_default_bounded(value), ""
        except ValueError:
            return None, "default literal is outside supported bounds"
    if isinstance(node, ast.List):
        if node.elts:
            return None, "default must be a literal; expressions and calls are not supported"
        return [], ""
    if isinstance(node, ast.Tuple):
        if node.elts:
            return None, "default must be a literal; expressions and calls are not supported"
        return (), ""
    if isinstance(node, (ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp,
                         ast.GeneratorExp, ast.Call, ast.JoinedStr)):
        return None, "default must be a literal; expressions and calls are not supported"
    return None, "default must be a literal; expressions and calls are not supported"


def _dict_get_default_key_value(node):
    if isinstance(node, ast.Constant):
        value = node.value
        if type(value) in (int, str, bool, float, type(None)):
            if type(value) is float and (not math.isfinite(value) or abs(value) > _ARGUMENT_DEFAULT_MAX_FLOAT):
                return _UNSET
            if type(value) is int and abs(value) > code_gate69.MAX_INT:
                return _UNSET
            if type(value) is str and len(value) > _DICT_GET_DEFAULT_MAX_TEXT:
                return _UNSET
            return value
        return _UNSET
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) in (int, float)
            and type(node.operand.value) is not bool):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        if type(value) is int and abs(value) > code_gate69.MAX_INT:
            return _UNSET
        if type(value) is float and (not math.isfinite(value) or abs(value) > _ARGUMENT_DEFAULT_MAX_FLOAT):
            return _UNSET
        return value
    return _UNSET


def _dict_get_default_test_value(node, depth: int = 0, budget=None):
    if budget is None:
        budget = [256]
    budget[0] -= 1
    if budget[0] < 0 or depth > 4:
        return _UNSET
    if isinstance(node, ast.Constant):
        value = node.value
        if value is None:
            return None
        if type(value) is bool:
            return value
        if type(value) is int:
            return value if abs(value) <= code_gate69.MAX_INT else _UNSET
        if type(value) is float:
            if math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
                return value
            return _UNSET
        if type(value) is str:
            return value if len(value) <= _DICT_GET_DEFAULT_MAX_TEXT else _UNSET
        return _UNSET
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) in (int, float)
            and type(node.operand.value) is not bool):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        if type(value) is int and abs(value) <= code_gate69.MAX_INT:
            return value
        if type(value) is float and math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
            return value
        return _UNSET
    if isinstance(node, (ast.List, ast.Tuple)):
        if len(node.elts) > _DICT_GET_DEFAULT_MAX_ITEMS:
            return _UNSET
        values = [_dict_get_default_test_value(item, depth + 1, budget) for item in node.elts]
        if any(value is _UNSET for value in values):
            return _UNSET
        return values if isinstance(node, ast.List) else tuple(values)
    if isinstance(node, ast.Dict):
        if len(node.keys) > _DICT_GET_DEFAULT_MAX_ITEMS:
            return _UNSET
        result = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:
                return _UNSET
            key = _dict_get_default_test_value(key_node, depth + 1, budget)
            value = _dict_get_default_test_value(value_node, depth + 1, budget)
            if key is _UNSET or value is _UNSET or type(key) not in (int, str, bool, float, type(None)):
                return _UNSET
            result[key] = value
        return result
    return _UNSET


def _dict_get_default_examples(files: dict, name: str, params: list[str], *,
                               test_command=None, work=None,
                               issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if len(call_node.args) != len(params) or any(
                isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_dict_get_default_test_value(arg) for arg in call_node.args]
        expected = _dict_get_default_test_value(expected_node)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, len(params), issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertEqual" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                elif callee == "assertIs" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee == "assertIsNone" and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=None), path)
                elif callee == "assertAlmostEqual" and len(node.args) >= 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left, right = node.test.left, node.test.comparators[0]
                        record(left, right, path)
                        record(right, left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
                elif (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                      and isinstance(node.test.operand, ast.Call)):
                    record(node.test.operand, ast.Constant(value=False), path)
    return store


class _DictGetReplacer(ast.NodeTransformer):
    def __init__(self, placeholder: str):
        self.placeholder = placeholder

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            return ast.copy_location(
                ast.Name(id=self.placeholder, ctx=ast.Load()), node,
            )
        return node


def _dict_get_default_structure(target: dict, *, explicit: bool = False) -> dict:
    node = target.get("node")
    if node is None:
        return {"status": "not-get", "reason": "no .get call in target function"}
    all_get_calls = [
        n for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        and n.func.attr == "get"
    ]
    setdefault_calls = [
        n for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        and n.func.attr == "setdefault"
    ]
    defaultdict_refs = [
        n for n in ast.walk(node)
        if (isinstance(n, ast.Name) and n.id == "defaultdict")
        or (isinstance(n, ast.Attribute) and n.attr == "defaultdict")
    ]
    subscript_nodes = [n for n in ast.walk(node) if isinstance(n, ast.Subscript)]
    if not all_get_calls:
        if explicit:
            if setdefault_calls:
                return {"status": "refused", "reason": "setdefault is not supported; refusing dict-get-default repair"}
            if defaultdict_refs:
                return {"status": "refused", "reason": "defaultdict is not supported; refusing dict-get-default repair"}
            if subscript_nodes:
                return {"status": "refused", "reason": "`__getitem__`/subscript variant is not supported; refusing dict-get-default repair"}
        return {"status": "not-get", "reason": "no .get call in target function"}
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing dict-get-default repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing dict-get-default repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing dict-get-default repair"}
    params = _simple_params(node)
    if params is None:
        return {"status": "refused", "reason": "target function needs simple positional parameters; refusing dict-get-default repair"}
    if _DICT_GET_DEFAULT_PLACEHOLDER in params:
        return {"status": "refused", "reason": "reserved placeholder parameter name; refusing dict-get-default repair"}
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions or expressions; refusing dict-get-default repair"}
    if defaultdict_refs:
        return {"status": "refused", "reason": "defaultdict is not supported; refusing dict-get-default repair"}
    if setdefault_calls:
        return {"status": "refused", "reason": "setdefault is not supported; refusing dict-get-default repair"}
    if any(isinstance(n, ast.Attribute) and n.attr == "__getitem__" for n in ast.walk(node)) or subscript_nodes:
        return {"status": "refused", "reason": "`__getitem__`/subscript variant is not supported; refusing dict-get-default repair"}
    mutation_calls = [
        n for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        and n.func.attr in ("update", "clear", "pop", "popitem", "__setitem__")
    ]
    if mutation_calls:
        return {"status": "refused", "reason": "dict is modified inside the function; refusing dict-get-default repair"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p

    def chained_get(call):
        base = call.func.value
        if isinstance(base, ast.Call):
            return True
        pnode = parent.get(call)
        if isinstance(pnode, ast.Attribute):
            return True
        if isinstance(pnode, ast.Call) and (pnode.func is call or (
                isinstance(pnode.func, ast.Attribute) and pnode.func.value is call)):
            return True
        return False

    if any(chained_get(call) for call in all_get_calls):
        return {"status": "refused", "reason": "chained calls are not supported; refusing dict-get-default repair"}
    if len(all_get_calls) > 1:
        return {"status": "refused", "reason": "more than one `.get` call in scope; refusing dict-get-default repair"}
    get_call = all_get_calls[0]
    if get_call.keywords:
        return {"status": "refused", "reason": "dict .get keywords are not supported; refusing dict-get-default repair"}
    if len(get_call.args) not in (1, 2):
        return {"status": "refused", "reason": "dict .get needs one literal key and at most one literal default; refusing dict-get-default repair"}
    base_node = get_call.func.value
    if isinstance(base_node, (ast.Attribute, ast.Subscript)):
        return {"status": "refused", "reason": "chained calls or non-variable dict base are not supported; refusing dict-get-default repair"}
    if not isinstance(base_node, ast.Name):
        return {"status": "refused", "reason": "dict base must be a parameter or local dict; refusing dict-get-default repair"}
    base_name = base_node.id
    key_value = _dict_get_default_key_value(get_call.args[0])
    if key_value is _UNSET:
        return {"status": "refused", "reason": "key must be a literal; non-literal or computed keys are not supported; refusing dict-get-default repair"}
    had_default = len(get_call.args) == 2
    default_node = get_call.args[1] if had_default else None
    if had_default:
        current_default, problem = _dict_get_default_literal_node(default_node)
        if problem:
            return {"status": "refused", "reason": problem + "; refusing dict-get-default repair"}
    else:
        current_default = _DICT_GET_DEFAULT_MISSING
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if not body or not isinstance(body[-1], ast.Return) or body[-1].value is None:
        return {"status": "refused", "reason": "function body must be straight-line assignments ending in one return statement; refusing dict-get-default repair"}
    if any(isinstance(stmt, ast.Return) for stmt in body[:-1]):
        return {"status": "refused", "reason": "function body must end with one return statement; refusing dict-get-default repair"}
    control_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                     ast.AsyncWith, ast.Raise, ast.Assert, ast.Match if hasattr(ast, "Match") else ast.If)
    assignments = []
    assigned_names = set()
    alias_map = {}
    for stmt in body[:-1]:
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return {"status": "refused", "reason": "assignment needs a restructure or new branch; refusing dict-get-default repair"}
            target_name = stmt.targets[0].id
            if target_name in params or target_name in assigned_names:
                return {"status": "refused", "reason": "dicts built or reassigned inside the function; refusing dict-get-default repair"}
            if any(isinstance(n, (ast.Dict, ast.DictComp)) for n in ast.walk(stmt.value)) or any(
                    isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id in ("dict", "defaultdict") for n in ast.walk(stmt.value)):
                return {"status": "refused", "reason": "dicts built or reassigned inside the function; refusing dict-get-default repair"}
            if isinstance(stmt.value, ast.Name) and (stmt.value.id in params or stmt.value.id in alias_map):
                alias_map[target_name] = alias_map.get(stmt.value.id, stmt.value.id)
            else:
                alias_map[target_name] = None
            assigned_names.add(target_name)
            assignments.append(stmt)
        elif isinstance(stmt, control_types):
            return {"status": "refused", "reason": "control flow needs a restructure or new branch; refusing dict-get-default repair"}
        else:
            return {"status": "refused", "reason": "function body needs a straight-line restructure; refusing dict-get-default repair"}
    if base_name in params:
        resolved_base = base_name
    elif base_name in alias_map:
        if alias_map[base_name] is None:
            return {"status": "refused", "reason": "dicts built or reassigned inside the function; refusing dict-get-default repair"}
        resolved_base = alias_map[base_name]
    elif base_name in assigned_names:
        return {"status": "refused", "reason": "dicts built or reassigned inside the function; refusing dict-get-default repair"}
    else:
        return {"status": "refused", "reason": "dict base must be a parameter or local dict; refusing dict-get-default repair"}
    get_stmt_index = len(assignments)
    for index, stmt in enumerate(assignments):
        if any(n is get_call for n in ast.walk(stmt.value)):
            get_stmt_index = index
            break
    else:
        if not any(n is get_call for n in ast.walk(body[-1].value)):
            return {"status": "refused", "reason": "could not locate the .get call in the straight-line body; refusing dict-get-default repair"}
    if base_name in alias_map:
        def_index = next(
            (index for index, stmt in enumerate(assignments)
             if stmt.targets[0].id == base_name), get_stmt_index,
        )
        if def_index >= get_stmt_index:
            return {"status": "refused", "reason": "dict base is not defined before the .get call; refusing dict-get-default repair"}
    scope = set(params)
    scope.add(_DICT_GET_DEFAULT_PLACEHOLDER)
    statements = []
    for index, stmt in enumerate(assignments):
        transformed = _DictGetReplacer(_DICT_GET_DEFAULT_PLACEHOLDER).visit(copy.deepcopy(stmt.value))
        try:
            if sum(1 for _ in ast.walk(transformed)) > _DICT_GET_DEFAULT_MAX_NODES:
                raise ValueError("expression node bound")
            code_gate69.validate_expression(transformed, scope)
        except (SyntaxError, ValueError, TypeError, RecursionError):
            try:
                _argument_default_validate(transformed, scope)
            except (SyntaxError, ValueError, TypeError, RecursionError):
                return {"status": "refused", "reason": "function expression is not supported by bounded evaluation; refusing dict-get-default repair"}
        statements.append({
            "kind": "assign", "target": stmt.targets[0].id, "expr": transformed,
            "has_get": any(n is get_call for n in ast.walk(stmt.value)),
        })
        scope.add(stmt.targets[0].id)
    ret_expr = body[-1].value
    transformed_ret = _DictGetReplacer(_DICT_GET_DEFAULT_PLACEHOLDER).visit(copy.deepcopy(ret_expr))
    try:
        if sum(1 for _ in ast.walk(transformed_ret)) > _DICT_GET_DEFAULT_MAX_NODES:
            raise ValueError("expression node bound")
        code_gate69.validate_expression(transformed_ret, scope)
    except (SyntaxError, ValueError, TypeError, RecursionError):
        try:
            _argument_default_validate(transformed_ret, scope)
        except (SyntaxError, ValueError, TypeError, RecursionError):
            return {"status": "refused", "reason": "function expression is not supported by bounded evaluation; refusing dict-get-default repair"}
    statements.append({
        "kind": "return", "expr": transformed_ret,
        "has_get": any(n is get_call for n in ast.walk(ret_expr)),
    })
    return {
        "status": "ok", "node": node, "params": params, "get_call": get_call,
        "get_base": base_name, "get_base_resolved": resolved_base,
        "get_key": key_value, "get_key_node": get_call.args[0],
        "had_default": had_default, "current_default": current_default,
        "default_node": default_node, "statements": statements,
    }


def _dict_get_default_run(structure: dict, args: tuple, default):
    params = structure["params"]
    if len(args) != len(params):
        raise ValueError("dict-get-default argument count")
    env = dict(zip(params, args))
    used_missing = False
    for stmt in structure["statements"]:
        placeholder_value = _DICT_GET_DEFAULT_MISSING
        if stmt["has_get"]:
            base = env.get(structure["get_base"])
            if type(base) is not dict:
                raise ValueError("dict-get-default base is not a dict")
            key = structure["get_key"]
            used_missing = key not in base
            if default is _DICT_GET_DEFAULT_MISSING:
                placeholder_value = base.get(key)
            else:
                placeholder_value = base.get(key, default)
        env_run = dict(env)
        env_run[_DICT_GET_DEFAULT_PLACEHOLDER] = placeholder_value
        try:
            value = code_gate69.evaluate(stmt["expr"], env_run, [code_gate69.MAX_FUEL])
        except (SyntaxError, ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            value = _argument_default_eval(
                stmt["expr"], env_run, [_DICT_GET_DEFAULT_MAX_FUEL],
            )
        if stmt["kind"] == "assign":
            env[stmt["target"]] = value
        else:
            return value, used_missing
    raise ValueError("dict-get-default no return")


def _dict_get_default_candidates(structure: dict, examples: dict) -> list:
    candidates = []
    seen = set()

    def add(value):
        try:
            value = _dict_get_default_bounded(value)
        except (TypeError, ValueError):
            return
        key = (type(value).__name__, repr(value))
        if key not in seen:
            seen.add(key)
            candidates.append(value)

    for _args, expected, _source in examples.values():
        if _dict_get_default_kind(expected) is not None:
            add(expected)
        if type(expected) is int and type(expected) is not bool:
            add(expected - 1)
            add(expected + 1)
            if expected % 2 == 0:
                add(expected // 2)
    current = structure["current_default"]
    if current is not _DICT_GET_DEFAULT_MISSING:
        add(current)
        if type(current) is int and type(current) is not bool:
            add(current - 1)
            add(current + 1)
        elif type(current) is bool:
            add(not current)
        elif type(current) is str:
            add("")
        elif current is None:
            add(0)
            add("")
            add(False)
            add([])
            add(())
        elif current == []:
            add(())
        elif current == ():
            add([])
    for value in (0, 1, -1, "", False, True, None, [], ()):
        add(value)
    return candidates


def _dict_get_default_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    sources = [source for _args, _expected, source in examples.values()]
    if not cases:
        reason = "tests do not pin literal dict calls with supported assertions; refusing dict-get-default repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    base_default = structure["current_default"]
    rows = []
    for case_index, (args, expected) in enumerate(cases):
        try:
            base_value, used_default = _dict_get_default_run(structure, args, base_default)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing dict-get-default repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "source": sources[case_index],
            "base_matches": code_gate69.exact(base_value, expected),
            "base_default_used": used_default,
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; default may already be correct or failure comes from elsewhere; refusing dict-get-default repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not any((not row["base_matches"]) and row["base_default_used"] for row in rows):
        reason = "tests do not fail on a missing-key .get lookup; failure comes from elsewhere or the default is not used; refusing dict-get-default repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    passing = []
    for candidate in _dict_get_default_candidates(structure, examples):
        values = []
        ok = True
        for row in rows:
            try:
                value, _used = _dict_get_default_run(structure, row["args"], candidate)
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError) as exc:
                probe_skips.record_example(
                    "dict-get-default candidate", row["source"], row["args"],
                    row["expected"], exc, subject=structure["node"].name,
                )
                ok = False
                break
            if not code_gate69.exact(value, row["expected"]):
                ok = False
                break
            values.append(value)
        if ok:
            passing.append((candidate, values))
    if not passing:
        return {"status": "refused", "reason": "tests do not pass with one default change; default may already be correct or failure comes from elsewhere; refusing dict-get-default repair"}
    if len(passing) > 1:
        labels = sorted({_dict_get_default_text(candidate) for candidate, _values in passing})
        return {"status": "refused", "reason": "several default values could explain the failure (" + ", ".join(labels) + "); tests do not pin one default value; refusing dict-get-default repair"}
    candidate, alt_values = passing[0]
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": alt_values[index],
        "control": bool(row["base_matches"]),
        "default_used": bool(row["base_default_used"]),
    } for index, row in enumerate(rows)]
    return {
        "status": "accepted",
        "from": _dict_get_default_text(structure["current_default"]),
        "to": _dict_get_default_text(candidate),
        "to_value": candidate,
        "kind": "missing" if structure["current_default"] is _DICT_GET_DEFAULT_MISSING else _dict_get_default_kind(structure["current_default"]),
        "to_kind": _dict_get_default_kind(candidate),
        "had_default": structure["had_default"],
        "key": structure["get_key"], "key_text": _dict_get_default_text(structure["get_key"]),
        "base": structure["get_base"], "dict_parameter": structure["get_base_resolved"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _dict_get_default_edit(target: dict, structure: dict, new_value) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    func_start, func_end = _byte_offsets(text, target["node"])
    if structure["had_default"]:
        start, end = _byte_offsets(text, structure["default_node"])
        new_func = (
            raw[func_start:start].decode("utf-8") + _dict_get_default_text(new_value)
            + raw[end:func_end].decode("utf-8")
        )
    else:
        start, end = _byte_offsets(text, structure["get_call"])
        segment = raw[start:end].decode("utf-8")
        close = segment.rfind(")")
        if close < 0:
            return None
        new_segment = segment[:close] + ", " + _dict_get_default_text(new_value) + segment[close:]
        new_func = (
            raw[func_start:start].decode("utf-8") + new_segment
            + raw[end:func_end].decode("utf-8")
        )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _dict_get_default_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing dict-get-default repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing dict-get-default repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing dict-get-default repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing dict-get-default repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing dict-get-default repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing dict-get-default repair"
    return None, f"could not match dict-get-default target function {name} in repository"


def _find_dict_get_default_evidence_target(files: dict, functions: dict, task: str, *,
                                           test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _dict_get_default_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _dict_get_default_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _dict_get_default_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match dict-get-default repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one dict .get default pinned by failing literal tests"
    return None, ""


def _dict_get_default_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                              test_command=None, work=None) -> dict:
    structure = _dict_get_default_structure(target, explicit=explicit)
    if structure["status"] != "ok":
        if structure["status"] == "refused":
            return {"status": "refused", "reason": structure["reason"], "structure": structure}
        if explicit:
            detail = structure.get("reason") or "function has no supported .get call"
            if not detail.endswith("dict-get-default repair"):
                detail += "; refusing dict-get-default repair"
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure.get("reason", ""), "structure": structure}
    issues: list[str] = []
    examples = _dict_get_default_examples(
        files, name, structure["params"], test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing dict-get-default repair",
                "structure": structure, "examples": examples}
    result = _dict_get_default_evaluate(structure, examples, explicit=explicit)
    if result["status"] == "accepted":
        edit = _dict_get_default_edit(target, structure, result["to_value"])
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique dict-get-default edit; refusing dict-get-default repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = result["reason"] if result["status"] == "refused" else (
            result.get("reason", "function has no supported dict .get default") + "; refusing dict-get-default repair"
        )
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _dict_get_default_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "from": result["from"],
        "to": result["to"],
        "kind": result["kind"],
        "to_kind": result["to_kind"],
        "key": result["key"],
        "key_text": result["key_text"],
        "base": result["base"],
        "dict_parameter": result["dict_parameter"],
        "had_default": result["had_default"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["control"]),
        "path": target["path"],
        "verified": True,
    }


def _dict_get_default_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                     line_number: int, requested: list[str], named_files: list[str],
                                     test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:dict-get-default-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "dict-get-default",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "dict-get-default-refused",
            "observed": "dict-get-default request must name exactly one function; refusing dict-get-default repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _dict_get_default_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "dict-get-default-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    attempt = _dict_get_default_attempt(
        files, target_name, target, explicit=True, test_command=test_command, work=work,
    )
    if attempt["status"] != "accepted":
        base.update({"refusal_kind": "dict-get-default-refused", "observed": attempt["reason"]})
        return base
    result = attempt["result"]
    base.update({
        "current_expression": ast.unparse(attempt["structure"]["get_call"]),
        "example_count": result["example_count"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(attempt["examples"].values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single dict .get default {result['from']} -> {result['to']} passes literal "
            f"repository assertions for key {result['key_text']}"
        ),
        "dict_get_default": {
            "from": result["from"],
            "to": result["to"],
            "kind": result["kind"],
            "to_kind": result["to_kind"],
            "key": result["key"],
            "key_text": result["key_text"],
            "base": result["base"],
            "dict_parameter": result["dict_parameter"],
            "had_default": result["had_default"],
        },
    })
    return base


_STRING_CASE_TASK_RE = re.compile(
    r"\bstring[- ]case\b"
    r"|\bcase\s+(?:conversion|call|method)\b"
    r"|\b(?:lower|upper|title|capitalize|capitalise)\s+case\b"
    r"|\bcase\b[^\n]*\b(?:lower|upper|title|capitalize|capitalise)\b"
    r"|\b(?:lower|upper|title|capitalize|capitalise)\b[^\n]*\bcase\b"
    r"|\b(?:lower|upper|title|capitalize|capitalise)\s*\(\)",
    re.I,
)
_STRING_CASE_METHODS = ("lower", "upper", "title", "capitalize", "strip", "lstrip", "rstrip")
_STRING_CASE_APPLY = {
    "lower": str.lower, "upper": str.upper, "title": str.title,
    "capitalize": str.capitalize, "strip": str.strip,
    "lstrip": str.lstrip, "rstrip": str.rstrip,
}
_STRING_CASE_PLACEHOLDER = "__string_case_value__"
_STRING_CASE_MAX_TEXT = 64
_STRING_CASE_MAX_FUEL = _ARGUMENT_DEFAULT_MAX_FUEL


def _string_case_request(task: str) -> bool:
    return bool(_STRING_CASE_TASK_RE.search(str(task)))


def _string_case_text(method: str) -> str:
    return f"{method}()"


def _string_case_literal_value(node):
    if isinstance(node, ast.Constant):
        value = node.value
        if type(value) is str:
            return value if len(value) <= _STRING_CASE_MAX_TEXT else _UNSET
        if type(value) is bool:
            return value
        if type(value) is int:
            return value if abs(value) <= code_gate69.MAX_INT else _UNSET
        if type(value) is float:
            if math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
                return value
            return _UNSET
        if value is None:
            return None
        return _UNSET
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) in (int, float)
            and type(node.operand.value) is not bool):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        if type(value) is int and abs(value) <= code_gate69.MAX_INT:
            return value
        if type(value) is float and math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
            return value
        return _UNSET
    return _UNSET


def _string_case_examples(files: dict, name: str, params: list[str], *,
                          test_command=None, work=None,
                          issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if len(call_node.args) != len(params) or any(
                isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        expected = _string_case_literal_value(expected_node)
        if type(expected) is not str:
            return
        args = [_string_case_literal_value(arg) for arg in call_node.args]
        if any(value is _UNSET for value in args):
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, len(params), issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee in ("assertEqual", "assertIs") and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left, right = node.test.left, node.test.comparators[0]
                        record(left, right, path)
                        record(right, left, path)
    return store


class _StringCaseReplacer(ast.NodeTransformer):
    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in _STRING_CASE_METHODS:
            return ast.copy_location(
                ast.Name(id=_STRING_CASE_PLACEHOLDER, ctx=ast.Load()), node,
            )
        return node


def _string_case_structure(target: dict, *, explicit: bool = False) -> dict:
    node = target.get("node")
    if node is None:
        return {"status": "not-applicable", "reason": "no method call in target function"}
    method_calls = [
        n for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
    ]
    if not method_calls:
        return {"status": "not-applicable", "reason": "no method call in target function"}
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing string-case repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing string-case repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing string-case repair"}
    params = _simple_params(node)
    if params is None or not params:
        return {"status": "refused", "reason": "target function needs a simple string parameter; refusing string-case repair"}
    if _STRING_CASE_PLACEHOLDER in params:
        return {"status": "refused", "reason": "reserved placeholder parameter name; refusing string-case repair"}
    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    if any(n is not node and isinstance(n, scope_skip) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions or expressions; refusing string-case repair"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p

    def chained_call(call):
        base = call.func.value
        if isinstance(base, (ast.Call, ast.Subscript)):
            return True
        pnode = parent.get(call)
        if isinstance(pnode, (ast.Attribute, ast.Subscript)):
            return True
        if isinstance(pnode, ast.Call) and (pnode.func is call or (
                isinstance(pnode.func, ast.Attribute) and pnode.func.value is call)):
            return True
        return False

    if any(chained_call(call) for call in method_calls):
        return {"status": "refused", "reason": "calls chained with other methods are not supported; refusing string-case repair"}
    for call in method_calls:
        attr = call.func.attr
        if attr in _STRING_CASE_METHODS:
            if call.args or call.keywords:
                return {"status": "refused", "reason": "string case call must take no arguments; refusing string-case repair"}
            continue
        if attr == "join":
            return {"status": "refused", "reason": "joined values and method calls with arguments are not supported; refusing string-case repair"}
        return {"status": "refused", "reason": f"method call {attr}() with arguments or unsupported method is not supported; refusing string-case repair"}
    supported = [c for c in method_calls if c.func.attr in _STRING_CASE_METHODS]
    if len(supported) > 1:
        return {"status": "refused", "reason": "more than one supported string call in scope; refusing string-case repair"}
    if not supported:
        return {"status": "not-applicable", "reason": "no supported string call in target function"}
    branch_types = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Try,
                    ast.With, ast.AsyncWith, ast.Raise, ast.Assert, ast.BoolOp)
    if hasattr(ast, "Match"):
        branch_types = branch_types + (ast.Match,)
    if any(isinstance(n, branch_types) for n in ast.walk(node)):
        return {"status": "refused", "reason": "function returns a different value in another branch; refusing string-case repair"}
    if any(isinstance(n, (ast.JoinedStr, ast.BinOp)) for n in ast.walk(node)):
        return {"status": "refused", "reason": "f-strings or joined values are not supported; refusing string-case repair"}
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)):
            return {"status": "refused", "reason": "assigned attributes are not supported; refusing string-case repair"}
    call = supported[0]
    base_node = call.func.value
    if not isinstance(base_node, ast.Name):
        if isinstance(base_node, (ast.JoinedStr, ast.BinOp)):
            return {"status": "refused", "reason": "f-strings or joined values are not supported; refusing string-case repair"}
        if isinstance(base_node, ast.Attribute):
            return {"status": "refused", "reason": "assigned attributes or attribute operands are not supported; refusing string-case repair"}
        if isinstance(base_node, ast.Call):
            return {"status": "refused", "reason": "calls chained with other methods are not supported; refusing string-case repair"}
        return {"status": "refused", "reason": "string case call must apply to a string parameter or local string; non-string operands are not supported; refusing string-case repair"}
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if not body or not isinstance(body[-1], ast.Return) or body[-1].value is None:
        return {"status": "refused", "reason": "function body must contain one return without another branch; refusing string-case repair"}
    if any(isinstance(stmt, ast.Return) for stmt in body[:-1]):
        return {"status": "refused", "reason": "function returns a different value in another branch; refusing string-case repair"}
    assignments = []
    assigned_names = set()
    alias_map = {}
    for stmt in body[:-1]:
        if not isinstance(stmt, ast.Assign):
            return {"status": "refused", "reason": "function returns a different value in another branch or has unsupported body; refusing string-case repair"}
        if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            return {"status": "refused", "reason": "assigned attributes or complex assignments are not supported; refusing string-case repair"}
        target_name = stmt.targets[0].id
        if target_name in params or target_name in assigned_names:
            return {"status": "refused", "reason": "local string is reassigned inside the function; refusing string-case repair"}
        if target_name == _STRING_CASE_PLACEHOLDER:
            return {"status": "refused", "reason": "reserved placeholder local name; refusing string-case repair"}
        rhs = stmt.value
        if rhs is call:
            pass
        elif isinstance(rhs, ast.Name) and (rhs.id in params or rhs.id in alias_map):
            alias_map[target_name] = alias_map.get(rhs.id, rhs.id)
        else:
            if isinstance(rhs, (ast.JoinedStr, ast.BinOp)):
                return {"status": "refused", "reason": "f-strings or joined values are not supported; refusing string-case repair"}
            if isinstance(rhs, ast.Attribute):
                return {"status": "refused", "reason": "assigned attributes are not supported; refusing string-case repair"}
            if isinstance(rhs, ast.Call):
                return {"status": "refused", "reason": "calls chained with other methods or non-string operands are not supported; refusing string-case repair"}
            return {"status": "refused", "reason": "local string must be bound from one string parameter; non-string operands are not supported; refusing string-case repair"}
        assigned_names.add(target_name)
        assignments.append(stmt)
    call_stmt_index = len(assignments)
    call_in_assignment = False
    for index, stmt in enumerate(assignments):
        if stmt.value is call:
            call_stmt_index = index
            call_in_assignment = True
            break
    if not call_in_assignment and body[-1].value is not call:
        return {"status": "refused", "reason": "calls chained with other methods, non-string operands, or complex expressions are not supported; refusing string-case repair"}
    base_name = base_node.id
    if base_name in params:
        resolved_base = base_name
    elif base_name in alias_map:
        def_index = next(
            (index for index, stmt in enumerate(assignments)
             if stmt.targets[0].id == base_name), call_stmt_index,
        )
        if def_index >= call_stmt_index:
            return {"status": "refused", "reason": "local string is not defined before the call; refusing string-case repair"}
        resolved_base = alias_map[base_name]
    else:
        return {"status": "refused", "reason": "string case call must apply to a string parameter or local string; non-string operands are not supported; refusing string-case repair"}
    scope = set(params)
    scope.add(_STRING_CASE_PLACEHOLDER)
    statements = []
    for index, stmt in enumerate(assignments):
        transformed = _StringCaseReplacer().visit(copy.deepcopy(stmt.value))
        try:
            if sum(1 for _ in ast.walk(transformed)) > _ARGUMENT_DEFAULT_MAX_NODES:
                raise ValueError("expression node bound")
            code_gate69.validate_expression(transformed, scope)
        except (SyntaxError, ValueError, TypeError, RecursionError):
            try:
                _argument_default_validate(transformed, scope)
            except (SyntaxError, ValueError, TypeError, RecursionError):
                return {"status": "refused", "reason": "function expression is not supported by bounded evaluation; refusing string-case repair"}
        if stmt.value is call and not (
                isinstance(transformed, ast.Name) and transformed.id == _STRING_CASE_PLACEHOLDER):
            return {"status": "refused", "reason": "f-strings or joined values or complex expressions are not supported; refusing string-case repair"}
        statements.append({
            "kind": "assign", "target": stmt.targets[0].id,
            "expr": transformed, "has_call": stmt.value is call,
        })
        scope.add(stmt.targets[0].id)
    ret_expr = body[-1].value
    transformed_ret = _StringCaseReplacer().visit(copy.deepcopy(ret_expr))
    try:
        if sum(1 for _ in ast.walk(transformed_ret)) > _ARGUMENT_DEFAULT_MAX_NODES:
            raise ValueError("expression node bound")
        code_gate69.validate_expression(transformed_ret, scope)
    except (SyntaxError, ValueError, TypeError, RecursionError):
        try:
            _argument_default_validate(transformed_ret, scope)
        except (SyntaxError, ValueError, TypeError, RecursionError):
            return {"status": "refused", "reason": "function expression is not supported by bounded evaluation; refusing string-case repair"}
    if call_in_assignment:
        if not (isinstance(transformed_ret, ast.Name) and transformed_ret.id in assigned_names
                and transformed_ret.id != _STRING_CASE_PLACEHOLDER):
            return {"status": "refused", "reason": "function must return the string call or a local bound from it; refusing string-case repair"}
    elif not (isinstance(transformed_ret, ast.Name) and transformed_ret.id == _STRING_CASE_PLACEHOLDER):
        return {"status": "refused", "reason": "f-strings or joined values or complex expressions are not supported; refusing string-case repair"}
    statements.append({
        "kind": "return", "expr": transformed_ret,
        "has_call": (not call_in_assignment) and body[-1].value is call,
    })
    method = call.func.attr
    return {
        "status": "ok", "node": node, "params": params, "call": call,
        "method": method, "base": base_name,
        "string_parameter": resolved_base, "from": _string_case_text(method),
        "statements": statements,
    }


def _string_case_run(structure: dict, args: tuple, method: str) -> str:
    params = structure["params"]
    if len(args) != len(params):
        raise ValueError("string argument count")
    env = dict(zip(params, args))
    for stmt in structure["statements"]:
        placeholder_value = _UNSET
        if stmt["has_call"]:
            base = env.get(structure["base"])
            if type(base) is not str or len(base) > _STRING_CASE_MAX_TEXT:
                raise ValueError("non-string operand is not supported")
            placeholder_value = _STRING_CASE_APPLY[method](base)
        env_run = dict(env)
        env_run[_STRING_CASE_PLACEHOLDER] = placeholder_value
        try:
            value = _argument_default_eval(stmt["expr"], env_run, [_STRING_CASE_MAX_FUEL])
        except (SyntaxError, ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            raise ValueError("target function is not supported by bounded evaluation")
        if stmt["kind"] == "assign":
            env[stmt["target"]] = value
        else:
            if type(value) is not str or len(value) > _STRING_CASE_MAX_TEXT:
                raise ValueError("non-string operand is not supported")
            return value
    raise ValueError("target function is not supported by bounded evaluation")


def _string_case_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        reason = "tests do not pin exact expected string outputs; refusing string-case repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    rows = []
    for args, expected in cases:
        if type(expected) is not str:
            return {"status": "refused", "reason": "tests do not pin one exact expected string; refusing string-case repair"}
        try:
            base_value = _string_case_run(structure, args, structure["method"])
        except ValueError as exc:
            text = str(exc)
            if text.startswith("non-string operand"):
                return {"status": "refused", "reason": text + "; refusing string-case repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing string-case repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "base_matches": code_gate69.exact(base_value, expected),
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; function may already be correct; refusing string-case repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    passing = []
    for alt_method in _STRING_CASE_METHODS:
        if alt_method == structure["method"]:
            continue
        values = []
        ok = True
        for row in rows:
            try:
                value = _string_case_run(structure, row["args"], alt_method)
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
                ok = False
                break
            if not code_gate69.exact(value, row["expected"]):
                ok = False
                break
            values.append(value)
        if ok:
            passing.append((alt_method, values))
    if not passing:
        return {"status": "refused", "reason": "tests do not pass with one supported string call change; function may already be correct or failure comes from elsewhere; refusing string-case repair"}
    if len(passing) > 1:
        return {"status": "refused", "reason": "several string call changes pass tests; tests do not pin one exact expected string; refusing string-case repair"}
    alt_method, alt_values = passing[0]
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": alt_values[index],
        "control": bool(row["base_matches"]),
    } for index, row in enumerate(rows)]
    return {
        "status": "accepted", "from": structure["from"],
        "to": _string_case_text(alt_method), "method": structure["method"],
        "to_method": alt_method, "parameter": structure["base"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _string_case_edit(target: dict, structure: dict, to_method: str) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    attr = structure["call"].func
    start, end = _byte_offsets(text, attr)
    segment = raw[start:end].decode("utf-8")
    if not segment.endswith(structure["method"]):
        return None
    new_attr = segment[:-len(structure["method"])] + to_method
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_attr
        + raw[end:func_end].decode("utf-8")
    )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _string_case_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing string-case repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing string-case repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing string-case repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing string-case repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing string-case repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing string-case repair"
    return None, f"could not match string-case target function {name} in repository"


def _find_string_case_evidence_target(files: dict, functions: dict, task: str, *,
                                      test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _string_case_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _string_case_examples(
            files, name, structure["params"],
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _string_case_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match string-case repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one string case call pinned by failing literal string tests"
    return None, ""


def _string_case_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                         test_command=None, work=None) -> dict:
    structure = _string_case_structure(target, explicit=explicit)
    if structure["status"] != "ok":
        if structure["status"] == "refused":
            return {"status": "refused", "reason": structure["reason"], "structure": structure}
        if explicit:
            detail = structure.get("reason") or "function has no supported string call"
            if not detail.endswith("string-case repair"):
                detail += "; refusing string-case repair"
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure.get("reason", ""), "structure": structure}
    issues: list[str] = []
    examples = _string_case_examples(
        files, name, structure["params"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing string-case repair",
                "structure": structure, "examples": examples}
    result = _string_case_evaluate(structure, examples, explicit=explicit)
    if result["status"] == "accepted":
        edit = _string_case_edit(target, structure, result["to_method"])
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique string-case edit; refusing string-case repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = result["reason"] if result["status"] == "refused" else (
            result.get("reason", "function has no supported string case call") + "; refusing string-case repair"
        )
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _string_case_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "from": result["from"],
        "to": result["to"],
        "method": result["method"],
        "to_method": result["to_method"],
        "parameter": result["parameter"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["control"]),
        "path": target["path"],
        "verified": True,
    }


def _string_case_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                line_number: int, requested: list[str], named_files: list[str],
                                test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:string-case-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "string-case",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "string-case-refused",
            "observed": "string-case request must name exactly one function; refusing string-case repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _string_case_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "string-case-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    attempt = _string_case_attempt(
        files, target_name, target, explicit=True, test_command=test_command, work=work,
    )
    if attempt["status"] != "accepted":
        base.update({"refusal_kind": "string-case-refused", "observed": attempt["reason"]})
        return base
    result = attempt["result"]
    base.update({
        "current_expression": ast.unparse(attempt["structure"]["call"]),
        "example_count": result["example_count"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(attempt["examples"].values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single string case call {result['from']} -> {result['to']} passes literal "
            f"repository assertions"
        ),
        "string_case": {
            "from": result["from"],
            "to": result["to"],
            "method": result["method"],
            "to_method": result["to_method"],
            "parameter": result["parameter"],
        },
    })
    return base


_SORT_REVERSE_TASK_RE = re.compile(
    r"\bsort[- ]reverse\b"
    r"|\breverse[- ]sort\b"
    r"|\bsorts?\s+(?:in\s+)?reverse(?:\s+order)?\b"
    r"|\breverse\s+(?:order|flag|sorting)\b"
    r"|\bsort\s+(?:flag|order|direction)\b"
    r"|\b(?:ascending|descending)\s+(?:sort|order)\b"
    r"|\bsorts?\s+(?:ascending|descending)\b"
    r"|\breverse\s*=\s*(?:true|false)\b"
    r"|\bsorts?\s+the\s+(?:list|values|sequence)\b",
    re.I,
)
_SORT_REVERSE_MAX_ITEMS = 64
_SORT_REVERSE_MAX_TEXT = 64


def _sort_reverse_request(task: str) -> bool:
    return bool(_SORT_REVERSE_TASK_RE.search(str(task)))


def _sort_reverse_text(value) -> str:
    if value is None:
        return "default"
    return "reverse=True" if value else "reverse=False"


def _sort_reverse_has_comprehension(node) -> bool:
    return any(isinstance(item, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp))
               for item in ast.walk(node))


def _sort_reverse_literal(node, depth: int = 0, budget=None):
    if budget is None:
        budget = [256]
    budget[0] -= 1
    if budget[0] < 0 or depth > 4:
        return _UNSET
    if isinstance(node, ast.Constant):
        value = node.value
        if value is None:
            return None
        if type(value) is bool:
            return value
        if type(value) is int:
            return value if abs(value) <= code_gate69.MAX_INT else _UNSET
        if type(value) is float:
            if math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
                return value
            return _UNSET
        if type(value) is str:
            return value if len(value) <= _SORT_REVERSE_MAX_TEXT else _UNSET
        return _UNSET
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) in (int, float)
            and type(node.operand.value) is not bool):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        if type(value) is int and abs(value) <= code_gate69.MAX_INT:
            return value
        if type(value) is float and math.isfinite(value) and abs(value) <= _ARGUMENT_DEFAULT_MAX_FLOAT:
            return value
        return _UNSET
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        if len(node.elts) > _SORT_REVERSE_MAX_ITEMS:
            return _UNSET
        values = [_sort_reverse_literal(item, depth + 1, budget) for item in node.elts]
        if any(value is _UNSET for value in values):
            return _UNSET
        if isinstance(node, ast.List):
            return values
        if isinstance(node, ast.Tuple):
            return tuple(values)
        try:
            return set(values)
        except TypeError:
            return _UNSET
    if isinstance(node, ast.Dict):
        if len(node.keys) > _SORT_REVERSE_MAX_ITEMS:
            return _UNSET
        result = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:
                return _UNSET
            key = _sort_reverse_literal(key_node, depth + 1, budget)
            value = _sort_reverse_literal(value_node, depth + 1, budget)
            if key is _UNSET or value is _UNSET:
                return _UNSET
            try:
                result[key] = value
            except TypeError:
                return _UNSET
        return result
    return _UNSET


def _sort_reverse_examples(files: dict, name: str, params: list[str], *,
                           test_command=None, work=None,
                           issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def add_issue(message):
        if issues is not None and message not in issues:
            issues.append(message)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if len(call_node.args) != len(params) or any(
                isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        if any(_sort_reverse_has_comprehension(arg) for arg in call_node.args) or \
                _sort_reverse_has_comprehension(expected_node):
            add_issue("generator or comprehension does not pin one exact order; refusing sort-reverse repair")
            return
        args = [_sort_reverse_literal(arg) for arg in call_node.args]
        expected = _sort_reverse_literal(expected_node)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, len(params), issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee in ("assertEqual", "assertListEqual", "assertSequenceEqual") and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left, right = node.test.left, node.test.comparators[0]
                        record(left, right, path)
                        record(right, left, path)
    return store


def _sort_reverse_tuple_ok(value) -> bool:
    if type(value) is not tuple:
        return False
    for item in value:
        if type(item) is str or type(item) is int:
            continue
        if type(item) is tuple and _sort_reverse_tuple_ok(item):
            continue
        return False
    return True


def _sort_reverse_sequence_ok(value) -> bool:
    if type(value) is str:
        return len(value) <= _SORT_REVERSE_MAX_TEXT
    if type(value) in (list, tuple):
        if len(value) > _SORT_REVERSE_MAX_ITEMS:
            return False
        if not value:
            return True
        if all(type(item) is str for item in value):
            return True
        if all(type(item) is int for item in value):
            return True
        if all(_sort_reverse_tuple_ok(item) for item in value):
            return True
        return False
    return False


def _sort_reverse_expected_ok(expected) -> bool:
    if type(expected) is list:
        return len(expected) <= _SORT_REVERSE_MAX_ITEMS
    if type(expected) is tuple:
        return len(expected) <= _SORT_REVERSE_MAX_ITEMS
    if type(expected) is str:
        return len(expected) <= _SORT_REVERSE_MAX_TEXT
    return False


def _sort_reverse_structure(target: dict) -> dict:
    node = target.get("node")
    if node is None:
        return {"status": "not-applicable", "reason": "no sort call in target function"}

    def is_sort_call(call):
        if not isinstance(call, ast.Call):
            return False
        if isinstance(call.func, ast.Name) and call.func.id == "sorted":
            return True
        if isinstance(call.func, ast.Attribute) and call.func.attr == "sort":
            return True
        return False

    sort_calls = [item for item in ast.walk(node)
                  if isinstance(item, ast.Call) and is_sort_call(item)]
    if not sort_calls:
        return {"status": "not-applicable", "reason": "no sort call in target function"}
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing sort-reverse repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing sort-reverse repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing sort-reverse repair"}
    params = _simple_params(node)
    if params is None:
        return {"status": "refused", "reason": "target function needs simple positional parameters; refusing sort-reverse repair"}
    if any(isinstance(item, ast.GeneratorExp) for item in ast.walk(node)):
        return {"status": "refused", "reason": "sorting a generator is not supported; refusing sort-reverse repair"}
    if any(isinstance(item, (ast.ListComp, ast.SetComp, ast.DictComp)) for item in ast.walk(node)):
        return {"status": "refused", "reason": "comprehensions are not supported for sorting; refusing sort-reverse repair"}
    if any(item is not node and isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))
           for item in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing sort-reverse repair"}
    if len(sort_calls) > 1:
        return {"status": "refused", "reason": "more than one sort call in scope; refusing sort-reverse repair"}
    call = sort_calls[0]
    style = "builtin" if isinstance(call.func, ast.Name) else "method"
    for kw in call.keywords:
        if kw.arg is None:
            return {"status": "refused", "reason": "unsupported **kwargs in sort call; refusing sort-reverse repair"}
    if any(kw.arg == "key" for kw in call.keywords):
        return {"status": "refused", "reason": "key= argument is not supported; refusing sort-reverse repair"}
    for kw in call.keywords:
        if kw.arg != "reverse":
            return {"status": "refused", "reason": f"keyword argument {kw.arg}= is not supported; refusing sort-reverse repair"}
    reverse_kw = next((kw for kw in call.keywords if kw.arg == "reverse"), None)
    if reverse_kw is not None:
        value = reverse_kw.value
        if not (isinstance(value, ast.Constant) and type(value.value) is bool):
            return {"status": "refused", "reason": "reverse flag must be a literal True or False; refusing sort-reverse repair"}
        current_value = value.value
    else:
        current_value = None
    if style == "builtin":
        if len(call.args) != 1 or isinstance(call.args[0], ast.Starred):
            return {"status": "refused", "reason": "sorted() must take one plain sequence positional argument; refusing sort-reverse repair"}
        base_node = call.args[0]
        if isinstance(base_node, ast.Attribute):
            return {"status": "refused", "reason": "sorting an attribute is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Dict):
            return {"status": "refused", "reason": "sorting a dict is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Set):
            return {"status": "refused", "reason": "sorting a set is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Call) and isinstance(base_node.func, ast.Name):
            if base_node.func.id == "set":
                return {"status": "refused", "reason": "sorting a set is not supported; refusing sort-reverse repair"}
            if base_node.func.id == "dict":
                return {"status": "refused", "reason": "sorting a dict is not supported; refusing sort-reverse repair"}
            if base_node.func.id in ("iter", "reversed"):
                return {"status": "refused", "reason": "sorting a generator is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, (ast.Call, ast.Subscript)):
            return {"status": "refused", "reason": "chained calls or subscript bases are not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Name):
            base_kind = "name"
            base_literal = _UNSET
        elif isinstance(base_node, (ast.List, ast.Tuple)) or (
                isinstance(base_node, ast.Constant) and type(base_node.value) is str):
            base_literal = _sort_reverse_literal(base_node)
            if base_literal is _UNSET:
                return {"status": "refused", "reason": "sort sequence literal is not supported; refusing sort-reverse repair"}
            base_kind = "literal"
        else:
            return {"status": "refused", "reason": "sorted() must apply to a plain list or sequence of strings, ints, or tuples; refusing sort-reverse repair"}
    else:
        if call.args:
            return {"status": "refused", "reason": "in-place .sort() does not take positional arguments; refusing sort-reverse repair"}
        base_node = call.func.value
        if isinstance(base_node, ast.Attribute):
            return {"status": "refused", "reason": "sorting an attribute is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Dict):
            return {"status": "refused", "reason": "sorting a dict is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Set):
            return {"status": "refused", "reason": "sorting a set is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, ast.Call) and isinstance(base_node.func, ast.Name):
            if base_node.func.id == "set":
                return {"status": "refused", "reason": "sorting a set is not supported; refusing sort-reverse repair"}
            if base_node.func.id == "dict":
                return {"status": "refused", "reason": "sorting a dict is not supported; refusing sort-reverse repair"}
            if base_node.func.id in ("iter", "reversed"):
                return {"status": "refused", "reason": "sorting a generator is not supported; refusing sort-reverse repair"}
        if isinstance(base_node, (ast.Call, ast.Subscript)):
            return {"status": "refused", "reason": "chained calls or subscript bases are not supported; refusing sort-reverse repair"}
        if not isinstance(base_node, ast.Name):
            return {"status": "refused", "reason": "in-place .sort() must apply to a list variable; refusing sort-reverse repair"}
        base_kind = "name"
        base_literal = _UNSET
    parent = {}
    for pnode in ast.walk(node):
        for child in ast.iter_child_nodes(pnode):
            parent[child] = pnode
    pnode = parent.get(call)
    if isinstance(pnode, (ast.Attribute, ast.Subscript)):
        return {"status": "refused", "reason": "calls chained with other methods are not supported; refusing sort-reverse repair"}
    if isinstance(pnode, ast.Call):
        return {"status": "refused", "reason": "calls chained with other methods or wrapped calls are not supported; refusing sort-reverse repair"}
    if style == "method":
        if isinstance(pnode, ast.Assign):
            return {"status": "refused", "reason": "in-place sort result assigned to a name; refusing sort-reverse repair"}
        if isinstance(pnode, ast.Return):
            return {"status": "refused", "reason": "in-place sort result is not returned; return the sorted list instead; refusing sort-reverse repair"}
        if not isinstance(pnode, ast.Expr):
            return {"status": "refused", "reason": "in-place sort result used as a value; refusing sort-reverse repair"}
    else:
        if isinstance(pnode, ast.Expr):
            return {"status": "refused", "reason": "sorted() result is discarded; refusing sort-reverse repair"}
        if not isinstance(pnode, (ast.Return, ast.Assign)):
            return {"status": "refused", "reason": "sorted() call must be returned or assigned to a local name; refusing sort-reverse repair"}
    branch_types = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Try,
                    ast.With, ast.AsyncWith, ast.Raise, ast.Assert, ast.BoolOp)
    if hasattr(ast, "Match"):
        branch_types = branch_types + (ast.Match,)
    if any(isinstance(item, branch_types) for item in ast.walk(node)):
        return {"status": "refused", "reason": "sorts inside branches or loops are not supported; refusing sort-reverse repair"}
    for item in ast.walk(node):
        if isinstance(item, ast.Attribute) and isinstance(item.ctx, (ast.Store, ast.Del)):
            return {"status": "refused", "reason": "assigned attributes are not supported; refusing sort-reverse repair"}
    body = list(node.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str):
        body = body[1:]
    if not body or not isinstance(body[-1], ast.Return) or body[-1].value is None:
        return {"status": "refused", "reason": "function body must end with one return; refusing sort-reverse repair"}
    if any(isinstance(stmt, ast.Return) for stmt in body[:-1]):
        return {"status": "refused", "reason": "sorts inside branches or loops or multiple returns are not supported; refusing sort-reverse repair"}
    statements = []
    root_map = {param: param for param in params}
    literal_values = {}
    sorted_target = None
    has_sort_expr = False
    for stmt in body[:-1]:
        if isinstance(stmt, ast.Expr):
            if stmt.value is call:
                if style == "builtin":
                    return {"status": "refused", "reason": "sorted() result is discarded; refusing sort-reverse repair"}
                if has_sort_expr:
                    return {"status": "refused", "reason": "more than one sort call in scope; refusing sort-reverse repair"}
                has_sort_expr = True
                statements.append({"kind": "sort"})
                continue
            return {"status": "refused", "reason": "unsupported function statement for sort-reverse repair; refusing sort-reverse repair"}
        if not isinstance(stmt, ast.Assign):
            return {"status": "refused", "reason": "sorts inside branches or loops or unsupported body statements are not supported; refusing sort-reverse repair"}
        if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            return {"status": "refused", "reason": "assigned attributes or complex assignments are not supported; refusing sort-reverse repair"}
        target_name = stmt.targets[0].id
        rhs = stmt.value
        if rhs is call:
            if style == "method":
                return {"status": "refused", "reason": "in-place sort result assigned to a name; refusing sort-reverse repair"}
            if sorted_target is not None:
                return {"status": "refused", "reason": "more than one sort call in scope; refusing sort-reverse repair"}
            sorted_target = target_name
            root_map[target_name] = target_name
            statements.append({"kind": "sorted", "target": target_name})
            continue
        if isinstance(rhs, ast.Name):
            if rhs.id not in root_map:
                return {"status": "refused", "reason": "sort must apply to a parameter or local list/sequence; refusing sort-reverse repair"}
            root_map[target_name] = root_map[rhs.id]
            statements.append({"kind": "alias", "target": target_name, "source": rhs.id})
            continue
        if isinstance(rhs, ast.Dict):
            return {"status": "refused", "reason": "sorting a dict is not supported; refusing sort-reverse repair"}
        if isinstance(rhs, ast.Set):
            return {"status": "refused", "reason": "sorting a set is not supported; refusing sort-reverse repair"}
        if isinstance(rhs, (ast.List, ast.Tuple)) or (
                isinstance(rhs, ast.Constant) and type(rhs.value) is str):
            literal = _sort_reverse_literal(rhs)
            if literal is _UNSET:
                return {"status": "refused", "reason": "local sort sequence literal is not supported; refusing sort-reverse repair"}
            root_map[target_name] = target_name
            literal_values[target_name] = literal
            statements.append({"kind": "literal", "target": target_name, "value": literal})
            continue
        if isinstance(rhs, ast.Attribute):
            return {"status": "refused", "reason": "sorting an attribute is not supported; refusing sort-reverse repair"}
        if isinstance(rhs, ast.Call):
            return {"status": "refused", "reason": "chained calls or unsupported assignments are not supported; refusing sort-reverse repair"}
        return {"status": "refused", "reason": "unsupported assignment for sort-reverse repair; refusing sort-reverse repair"}
    return_expr = body[-1].value
    if style == "method":
        base_name = base_node.id
        if base_name not in root_map:
            return {"status": "refused", "reason": "in-place .sort() must apply to a parameter or local list; refusing sort-reverse repair"}
        if not has_sort_expr:
            return {"status": "refused", "reason": "in-place .sort() call must be a statement before return; refusing sort-reverse repair"}
        base_root = root_map[base_name]
        if not isinstance(return_expr, ast.Name):
            return {"status": "refused", "reason": "function must return the sorted list variable; refusing sort-reverse repair"}
        if return_expr.id not in root_map or root_map[return_expr.id] != base_root:
            return {"status": "refused", "reason": "function must return the sorted list variable; refusing sort-reverse repair"}
        return {
            "status": "ok", "node": node, "params": params, "call": call,
            "style": "method", "current_value": current_value,
            "base_kind": "name", "base": base_root, "parameter": base_root,
            "base_literal": _UNSET, "statements": statements,
            "return_name": return_expr.id,
        }
    if sorted_target is not None:
        if not isinstance(return_expr, ast.Name) or root_map.get(return_expr.id) != sorted_target:
            return {"status": "refused", "reason": "function must return the sorted result; refusing sort-reverse repair"}
        return_name = return_expr.id
        call_in_return = False
    else:
        if return_expr is not call:
            return {"status": "refused", "reason": "function must return the sorted result directly; refusing sort-reverse repair"}
        return_name = None
        call_in_return = True
    if call_in_return:
        statements.append({"kind": "sorted", "target": None, "return": True})
    if base_kind == "name":
        base_name = base_node.id
        if base_name not in root_map:
            return {"status": "refused", "reason": "sort must apply to a parameter or local list/sequence; refusing sort-reverse repair"}
        parameter = base_name
    else:
        base_name = None
        parameter = "literal"
    return {
        "status": "ok", "node": node, "params": params, "call": call,
        "style": "builtin", "current_value": current_value,
        "base_kind": base_kind, "base": base_name, "parameter": parameter,
        "base_literal": base_literal, "statements": statements,
        "return_name": return_name,
    }


def _sort_reverse_run(structure: dict, args: tuple, reverse: bool):
    params = structure["params"]
    if len(args) != len(params):
        raise ValueError("argument count")
    env = {}
    for param, arg in zip(params, args):
        try:
            env[param] = copy.deepcopy(arg)
        except (TypeError, ValueError, RecursionError):
            raise ValueError("unsupported argument value")
    for stmt in structure["statements"]:
        kind = stmt["kind"]
        if kind == "alias":
            if stmt["source"] not in env:
                raise ValueError("local alias source is not available")
            env[stmt["target"]] = env[stmt["source"]]
            continue
        if kind == "literal":
            env[stmt["target"]] = copy.deepcopy(stmt["value"])
            continue
        if kind == "sort":
            base = env.get(structure["base"])
            if type(base) is not list:
                if type(base) in (dict, set, frozenset):
                    raise ValueError("sorting a dict, set, generator, or non-sequence value is not supported")
                raise ValueError("in-place .sort() requires a plain list")
            if not _sort_reverse_sequence_ok(base):
                raise ValueError("sequence elements must be strings, ints, or tuples")
            try:
                base.sort(reverse=reverse)
            except TypeError:
                raise ValueError("sequence elements are not comparable")
            continue
        if kind == "sorted":
            if structure["base_kind"] == "literal":
                base = copy.deepcopy(structure["base_literal"])
            else:
                base = env.get(structure["base"])
            if type(base) in (dict, set, frozenset):
                raise ValueError("sorting a dict, set, generator, or non-sequence value is not supported")
            if not _sort_reverse_sequence_ok(base):
                if type(base) not in (list, tuple, str):
                    raise ValueError("sorting a dict, set, generator, or non-sequence value is not supported")
                raise ValueError("sequence elements must be strings, ints, or tuples")
            try:
                result = sorted(base, reverse=reverse)
            except TypeError:
                raise ValueError("sequence elements are not comparable")
            if stmt.get("return"):
                return result
            env[stmt["target"]] = result
            continue
        raise ValueError("target function is not supported by bounded evaluation")
    return env.get(structure["return_name"])


def _sort_reverse_evaluate(structure: dict, examples: dict, *, explicit: bool,
                            task: str = "") -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        reason = "tests do not pin one exact list order; refusing sort-reverse repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    base_reverse = structure["current_value"] is True
    rows = []
    for args, expected in cases:
        if type(expected) in (set, frozenset):
            return {"status": "refused", "reason": "tests only pin a set and not one exact order; refusing sort-reverse repair"}
        if type(expected) is dict:
            return {"status": "refused", "reason": "tests only pin a dict and not one exact order; refusing sort-reverse repair"}
        if not _sort_reverse_expected_ok(expected):
            return {"status": "refused", "reason": "tests do not pin one exact list order; refusing sort-reverse repair"}
        try:
            base_value = _sort_reverse_run(structure, args, base_reverse)
            alt_value = _sort_reverse_run(structure, args, not base_reverse)
        except ValueError as exc:
            text = str(exc)
            if text.startswith(("sorting a dict", "sorting a set", "in-place .sort()",
                                "sequence elements", "unsupported argument")):
                return {"status": "refused", "reason": text + "; refusing sort-reverse repair"}
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing sort-reverse repair"}
        base_matches = code_gate69.exact(base_value, expected)
        alt_matches = code_gate69.exact(alt_value, expected)
        if base_matches and alt_matches:
            return {"status": "refused", "reason": "an example passes with either reverse flag and does not pin one order; refusing sort-reverse repair"}
        rows.append({
            "args": args, "expected": expected, "base": base_value,
            "alt": alt_value, "base_matches": base_matches,
            "alt_matches": alt_matches,
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; function may already be correct; refusing sort-reverse repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not all(row["alt_matches"] for row in rows):
        return {"status": "refused", "reason": "tests do not pass with one reverse flag change; refusing sort-reverse repair"}
    if structure["current_value"] is None:
        target_value = True
        action = "add"
    elif structure["current_value"] is False:
        target_value = True
        action = "flip"
    else:
        if re.search(r"reverse\s*=\s*False|\bflip\b|\bto\s+false\b|\bexplicit\s+false\b",
                     str(task), re.I):
            target_value = False
            action = "flip"
        else:
            target_value = None
            action = "remove"
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": row["alt"],
        "control": bool(row["base_matches"]),
    } for row in rows]
    return {
        "status": "accepted", "from": _sort_reverse_text(structure["current_value"]),
        "to": _sort_reverse_text(target_value),
        "from_value": structure["current_value"], "to_value": target_value,
        "action": action, "style": structure["style"],
        "parameter": structure["parameter"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _sort_reverse_edit(target: dict, structure: dict, result: dict) -> dict | None:
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    call = structure["call"]
    call_start, call_end = _byte_offsets(text, call)
    segment = raw[call_start:call_end].decode("utf-8")
    action = result["action"]
    to_value = result["to_value"]
    if action == "add":
        open_idx = segment.find("(")
        close_idx = segment.rfind(")")
        if open_idx < 0 or close_idx < 0 or close_idx < open_idx:
            return None
        inner = segment[open_idx + 1:close_idx]
        literal = "True" if to_value else "False"
        if inner.strip() == "":
            new_inner = f"reverse={literal}"
        else:
            stripped = inner.rstrip()
            new_inner = stripped + f", reverse={literal}" + inner[len(stripped):]
        new_segment = segment[:open_idx + 1] + new_inner + segment[close_idx:]
    elif action == "remove":
        reverse_kw = next((kw for kw in call.keywords if kw.arg == "reverse"), None)
        if reverse_kw is None:
            return None
        kw_start, kw_end = _byte_offsets(text, reverse_kw)
        local_start = kw_start - call_start
        local_end = kw_end - call_start
        prefix = segment[:local_start]
        suffix = segment[local_end:]
        left = prefix.rstrip(" \t")
        if left.endswith(","):
            left = left[:-1].rstrip(" \t")
        new_segment = left + suffix
    elif action == "flip":
        reverse_kw = next((kw for kw in call.keywords if kw.arg == "reverse"), None)
        if reverse_kw is None:
            return None
        value_start, value_end = _byte_offsets(text, reverse_kw.value)
        local_start = value_start - call_start
        local_end = value_end - call_start
        replacement = "True" if to_value else "False"
        new_segment = segment[:local_start] + replacement + segment[local_end:]
    else:
        return None
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:call_start].decode("utf-8") + new_segment
        + raw[call_end:func_end].decode("utf-8")
    )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _sort_reverse_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing sort-reverse repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing sort-reverse repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing sort-reverse repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing sort-reverse repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing sort-reverse repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing sort-reverse repair"
    return None, f"could not match sort-reverse target function {name} in repository"


def _find_sort_reverse_evidence_target(files: dict, functions: dict, task: str, *,
                                        test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _sort_reverse_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _sort_reverse_examples(
            files, name, structure["params"],
            test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _sort_reverse_evaluate(structure, examples, explicit=False, task=task)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match sort-reverse repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one sort call pinned by literal ordered expectations"
    return None, ""


def _sort_reverse_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                           task: str = "", test_command=None, work=None) -> dict:
    structure = _sort_reverse_structure(target)
    if structure["status"] != "ok":
        if structure["status"] == "refused":
            return {"status": "refused", "reason": structure["reason"], "structure": structure}
        if explicit:
            detail = structure.get("reason") or "function has no supported sort call"
            if not detail.endswith("sort-reverse repair"):
                detail += "; refusing sort-reverse repair"
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure.get("reason", ""), "structure": structure}
    issues: list[str] = []
    examples = _sort_reverse_examples(
        files, name, structure["params"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing sort-reverse repair",
                "structure": structure, "examples": examples}
    result = _sort_reverse_evaluate(structure, examples, explicit=explicit, task=task)
    if result["status"] == "accepted":
        edit = _sort_reverse_edit(target, structure, result)
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique sort-reverse edit; refusing sort-reverse repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = result["reason"] if result["status"] == "refused" else (
            result.get("reason", "function has no supported sort call") + "; refusing sort-reverse repair"
        )
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _sort_reverse_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "from": result["from"],
        "to": result["to"],
        "from_value": result["from_value"],
        "to_value": result["to_value"],
        "style": result["style"],
        "parameter": result["parameter"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["control"]),
        "path": target["path"],
        "verified": True,
    }


def _sort_reverse_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                 line_number: int, requested: list[str], named_files: list[str],
                                 test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:sort-reverse-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "sort-reverse",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "sort-reverse-refused",
            "observed": "sort-reverse request must name exactly one function; refusing sort-reverse repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _sort_reverse_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "sort-reverse-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    attempt = _sort_reverse_attempt(
        files, target_name, target, explicit=True, task=task,
        test_command=test_command, work=work,
    )
    if attempt["status"] != "accepted":
        base.update({"refusal_kind": "sort-reverse-refused", "observed": attempt["reason"]})
        return base
    result = attempt["result"]
    base.update({
        "current_expression": ast.unparse(attempt["structure"]["call"]),
        "example_count": result["example_count"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(attempt["examples"].values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single sort call {result['from']} -> {result['to']} passes literal "
            f"repository ordered assertions"
        ),
        "sort_reverse": {
            "from": result["from"],
            "to": result["to"],
            "from_value": result["from_value"],
            "to_value": result["to_value"],
            "style": result["style"],
            "parameter": result["parameter"],
        },
    })
    return base


_MEMBERSHIP_NEGATION_TASK_RE = re.compile(
    r"\bmembership(?:[- ](?:negation|test|operator|check))?\b"
    r"|\bnot[- ]in\b"
    r"|\bfrom\s+not\s+in\s+to\s+in\b"
    r"|\bfrom\s+in\s+to\s+not\s+in\b"
    r"|\bin[- ]to[- ]not[- ]in\b"
    r"|\bnot[- ]?in[- ]to[- ]in\b"
    r"|\bflip\s+(?:the\s+)?(?:membership|in)\b"
    r"|\b(?:is|are)\s+(?:not\s+)?in\b",
    re.I,
)
_MEMBERSHIP_NEGATION_ASSERT_RAISES = ("__membership_assert_raises__",)


def _membership_negation_request(task: str) -> bool:
    return bool(_MEMBERSHIP_NEGATION_TASK_RE.search(str(task)))


def _membership_negation_literal(node):
    return _sort_reverse_literal(node)


def _membership_negation_literal_node(node) -> bool:
    if isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        return False
    return _membership_negation_literal(node) is not _UNSET


def _membership_negation_same_branches(left, right) -> bool:
    def signature(stmts):
        if len(stmts) == 1 and isinstance(stmts[0], ast.Return):
            value = stmts[0].value
            return ("return", None if value is None else ast.dump(value, include_attributes=False))
        module = ast.Module(body=stmts, type_ignores=[])
        return ("block", ast.dump(module, include_attributes=False))

    return signature(list(left)) == signature(list(right))


def _membership_negation_structure(target: dict) -> dict:
    node = target.get("node")
    if node is None:
        return {"status": "not-applicable", "reason": "no membership test in target function"}
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "not-applicable", "reason": "target function is async or not a plain function"}
    all_compares = [item for item in ast.walk(node) if isinstance(item, ast.Compare)]
    membership = []
    for comp in all_compares:
        for index, op in enumerate(comp.ops):
            if isinstance(op, (ast.In, ast.NotIn)):
                membership.append((comp, index, op))
    if not membership:
        if any(isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq))
               for comp in all_compares for op in comp.ops):
            return {"status": "comparison-only",
                    "reason": "is or == comparisons are not supported; refusing membership-negation repair"}
        return {"status": "not-applicable", "reason": "no membership test in target function"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing membership-negation repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing membership-negation repair"}
    params = _simple_params(node)
    if params is None:
        return {"status": "refused", "reason": "target function needs simple positional parameters; refusing membership-negation repair"}
    if any(item is not node and isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))
           for item in ast.walk(node)):
        return {"status": "refused", "reason": "function body contains nested definitions; refusing membership-negation repair"}
    if any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
           and item.func.id in ("any", "all") for item in ast.walk(node)):
        return {"status": "refused", "reason": "any/all membership tests are not supported; refusing membership-negation repair"}
    if any(isinstance(item, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp))
           for item in ast.walk(node)):
        return {"status": "refused", "reason": "comprehensions are not supported; refusing membership-negation repair"}
    if len(membership) > 1:
        chained_bool = False
        for item in ast.walk(node):
            if isinstance(item, ast.BoolOp) and isinstance(item.op, (ast.And, ast.Or)):
                count = sum(
                    1 for child in ast.walk(item) if isinstance(child, ast.Compare)
                    for op in child.ops if isinstance(op, (ast.In, ast.NotIn))
                )
                if count > 1:
                    chained_bool = True
        if chained_bool:
            return {"status": "refused",
                    "reason": "chained and/or with two membership tests are not supported; refusing membership-negation repair"}
        return {"status": "refused",
                "reason": "more than one membership test in the function; refusing membership-negation repair"}
    comp, index, op = membership[0]
    if len(comp.ops) != 1:
        return {"status": "refused", "reason": "chained comparisons are not supported; refusing membership-negation repair"}
    for other in all_compares:
        if any(isinstance(other_op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)) for other_op in other.ops):
            return {"status": "refused",
                    "reason": "is or == comparisons are not supported; refusing membership-negation repair"}
    if any(isinstance(item, ast.Subscript) for item in ast.walk(node)):
        return {"status": "refused",
                "reason": "dict key use as a value lookup or subscripts are not supported; refusing membership-negation repair"}
    for item in ast.walk(node):
        if isinstance(item, ast.Attribute) and isinstance(item.ctx, (ast.Store, ast.Del)):
            return {"status": "refused", "reason": "assigned attributes are not supported; refusing membership-negation repair"}
    left = comp.left
    right = comp.comparators[0] if comp.comparators else None
    if right is None:
        return {"status": "refused", "reason": "membership comparison is malformed; refusing membership-negation repair"}
    for side in (left, right):
        if isinstance(side, (ast.Attribute, ast.Call)):
            return {"status": "refused",
                    "reason": "membership on an attribute or call result is not supported; refusing membership-negation repair"}
    if not isinstance(left, ast.Name) and not _membership_negation_literal_node(left):
        return {"status": "refused",
                "reason": "membership test left side must be a plain name or literal; refusing membership-negation repair"}
    if isinstance(right, ast.Name):
        right_kind = "name"
    elif isinstance(right, (ast.List, ast.Tuple, ast.Set, ast.Dict)) and _membership_negation_literal(right) is not _UNSET:
        right_kind = "literal"
    else:
        return {"status": "refused",
                "reason": "membership test right side must be a literal list, tuple, set, dict, or a name bound once at the top of the function; refusing membership-negation repair"}
    parent = {}
    for pnode in ast.walk(node):
        for child in ast.iter_child_nodes(pnode):
            parent[child] = pnode
    cur = comp
    context_kind = None
    context_node = None
    while True:
        pnode = parent.get(cur)
        if pnode is None or pnode is node:
            break
        if isinstance(pnode, ast.BoolOp):
            if not isinstance(pnode.op, (ast.And, ast.Or)):
                return {"status": "refused", "reason": "membership test is nested inside an unsupported expression; refusing membership-negation repair"}
            cur = pnode
            continue
        if isinstance(pnode, ast.UnaryOp) and isinstance(pnode.op, ast.Not):
            cur = pnode
            continue
        if isinstance(pnode, ast.If) and pnode.test is cur:
            context_kind = "if"
            context_node = pnode
            break
        if isinstance(pnode, ast.While) and pnode.test is cur:
            context_kind = "while"
            context_node = pnode
            break
        if isinstance(pnode, ast.Assert) and pnode.test is cur:
            context_kind = "assert"
            context_node = pnode
            break
        if isinstance(pnode, ast.Return) and pnode.value is cur:
            context_kind = "return"
            context_node = pnode
            break
        return {"status": "refused",
                "reason": "membership test is nested inside an unsupported expression or control flow; refusing membership-negation repair"}
    if context_kind is None or context_node is None:
        return {"status": "refused",
                "reason": "membership test must be inside a single if, while, assert, or returned comparison; refusing membership-negation repair"}
    top_body = list(node.body)
    context_index = next((idx for idx, stmt in enumerate(top_body) if stmt is context_node), None)
    if context_index is None:
        return {"status": "refused",
                "reason": "membership test is nested inside another control flow; refusing membership-negation repair"}
    if any(isinstance(item, (ast.For, ast.AsyncFor)) for item in ast.walk(node)):
        return {"status": "refused", "reason": "for loops are not supported; refusing membership-negation repair"}
    unsupported = (ast.Try, ast.With, ast.AsyncWith, ast.Raise)
    if hasattr(ast, "Match"):
        unsupported = unsupported + (ast.Match,)
    if any(isinstance(item, unsupported) for item in ast.walk(node)):
        return {"status": "refused",
                "reason": "unsupported control flow needs a restructure or new branch; refusing membership-negation repair"}
    assigned = {}
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
            assigned[item.id] = assigned.get(item.id, 0) + 1
    bound_kinds = {param: "parameter" for param in params}
    for stmt in top_body[:context_index]:
        if not isinstance(stmt, ast.Assign):
            continue
        if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            continue
        name = stmt.targets[0].id
        rhs = stmt.value
        if isinstance(rhs, (ast.List, ast.Tuple, ast.Set, ast.Dict)) and _membership_negation_literal(rhs) is not _UNSET:
            bound_kinds[name] = "literal"
        elif isinstance(rhs, ast.Name) and rhs.id in bound_kinds:
            bound_kinds[name] = "alias"
        else:
            bound_kinds[name] = "unsupported"
    right_name = right.id if right_kind == "name" else None
    if right_name is not None:
        if right_name in params:
            if assigned.get(right_name, 0) > 0:
                return {"status": "refused",
                        "reason": f"right side name {right_name} must be bound once at the top of the function; refusing membership-negation repair"}
        else:
            if assigned.get(right_name, 0) != 1 or bound_kinds.get(right_name) not in ("literal", "alias"):
                return {"status": "refused",
                        "reason": f"right side name {right_name} must be bound once at the top of the function to a literal or parameter; refusing membership-negation repair"}
    if isinstance(left, ast.Name):
        if left.id not in bound_kinds:
            return {"status": "refused",
                    "reason": f"left side name {left.id} must be a parameter or local name bound before the membership test; refusing membership-negation repair"}
    if context_kind == "if" and context_node.orelse:
        if _membership_negation_same_branches(context_node.body, context_node.orelse):
            return {"status": "refused",
                    "reason": "if/else pair branches behave the same; refusing membership-negation repair"}

    def bad_expr(expr) -> str | None:
        if isinstance(expr, ast.Constant):
            return None
        if isinstance(expr, ast.Name):
            return None
        if isinstance(expr, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
            if _membership_negation_literal(expr) is _UNSET:
                return "literal expression is not supported by bounded evaluation; refusing membership-negation repair"
            return None
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub, ast.Not)):
            return bad_expr(expr.operand)
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)):
            return bad_expr(expr.left) or bad_expr(expr.right)
        if isinstance(expr, ast.BoolOp) and isinstance(expr.op, (ast.And, ast.Or)):
            for value in expr.values:
                problem = bad_expr(value)
                if problem:
                    return problem
            return None
        if isinstance(expr, ast.IfExp):
            return bad_expr(expr.test) or bad_expr(expr.body) or bad_expr(expr.orelse)
        if isinstance(expr, ast.Compare):
            if any(isinstance(other_op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)) for other_op in expr.ops):
                return "is or == comparisons are not supported; refusing membership-negation repair"
            if len(expr.ops) != 1:
                return "chained comparisons are not supported; refusing membership-negation repair"
            if not isinstance(expr.ops[0], (ast.In, ast.NotIn, ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                return "comparison operator is not supported; refusing membership-negation repair"
            problem = bad_expr(expr.left)
            if problem:
                return problem
            for value in expr.comparators:
                problem = bad_expr(value)
                if problem:
                    return problem
            return None
        if isinstance(expr, ast.Call) and not expr.keywords and len(expr.args) == 1:
            if (isinstance(expr.func, ast.Name) and expr.func.id in ("len", "str", "int", "float", "bool", "abs")
                    and expr.func.id not in params):
                return bad_expr(expr.args[0])
            return "unsupported call in function body; refusing membership-negation repair"
        if isinstance(expr, ast.Attribute):
            return "attribute expressions are not supported; refusing membership-negation repair"
        if isinstance(expr, ast.Subscript):
            return "dict key use as a value lookup or subscripts are not supported; refusing membership-negation repair"
        return "function expression is not supported by bounded evaluation; refusing membership-negation repair"

    def bad_block(stmts, loop_depth: int = 0) -> str | None:
        for stmt in stmts:
            if isinstance(stmt, ast.Return):
                if stmt.value is not None:
                    problem = bad_expr(stmt.value)
                    if problem:
                        return problem
                continue
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                    return "assigned attributes or complex assignments are not supported; refusing membership-negation repair"
                problem = bad_expr(stmt.value)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.AugAssign):
                if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
                    return "augmented assignment needs a restructure; refusing membership-negation repair"
                problem = bad_expr(stmt.value)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.If):
                problem = bad_expr(stmt.test)
                if problem:
                    return problem
                problem = bad_block(stmt.body, loop_depth) or bad_block(stmt.orelse, loop_depth)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.While):
                if stmt.orelse:
                    return "while-else control flow is not supported; refusing membership-negation repair"
                problem = bad_expr(stmt.test)
                if problem:
                    return problem
                problem = bad_block(stmt.body, loop_depth + 1)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.Assert):
                problem = bad_expr(stmt.test)
                if problem:
                    return problem
                if stmt.msg is not None:
                    problem = bad_expr(stmt.msg)
                    if problem:
                        return problem
                continue
            if isinstance(stmt, (ast.Break, ast.Continue)):
                if loop_depth <= 0:
                    return "break or continue outside a while loop is not supported; refusing membership-negation repair"
                continue
            if isinstance(stmt, ast.Pass):
                continue
            if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                    and type(stmt.value.value) is str):
                continue
            return "unsupported control flow needs a restructure or new branch; refusing membership-negation repair"
        return None

    problem = bad_block(node.body)
    if problem:
        return {"status": "refused", "reason": problem}
    return {
        "status": "ok", "node": node, "params": params, "compare": comp,
        "from": "in" if isinstance(op, ast.In) else "not in",
        "to": "not in" if isinstance(op, ast.In) else "in",
        "context": context_kind, "context_node": context_node,
        "left": left, "right": right,
        "right_kind": "literal" if right_kind == "literal" else (
            "parameter" if right_name in params else "local"
        ),
        "right_name": right_name,
    }


def _membership_negation_eval(node, env: dict, structure: dict, flipped: bool, fuel: list[int]):
    fuel[0] -= 1
    if fuel[0] < 0:
        raise ValueError("budget")
    if isinstance(node, ast.Constant):
        return _argument_default_bounded(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError("unknown name")
        return env[node.id]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        value = _membership_negation_literal(node)
        if value is _UNSET:
            raise ValueError("unsupported literal")
        return copy.deepcopy(value)
    if isinstance(node, ast.UnaryOp):
        value = _membership_negation_eval(node.operand, env, structure, flipped, fuel)
        if isinstance(node.op, ast.Not):
            return not value
        if type(value) not in (int, float, bool):
            raise ValueError("non-numeric unary operation")
        if isinstance(node.op, ast.USub):
            return _argument_default_bounded(-value)
        if isinstance(node.op, ast.UAdd):
            return _argument_default_bounded(+value)
        raise ValueError("unsupported unary operation")
    if isinstance(node, ast.BinOp):
        left = _membership_negation_eval(node.left, env, structure, flipped, fuel)
        right = _membership_negation_eval(node.right, env, structure, flipped, fuel)
        numeric = type(left) in (int, float, bool) and type(right) in (int, float, bool)
        if isinstance(node.op, ast.Add):
            if numeric:
                return _argument_default_bounded(left + right)
            if type(left) is str and type(right) is str:
                return _argument_default_bounded(left + right)
            raise ValueError("unsupported addition")
        if not numeric:
            raise ValueError("non-numeric arithmetic")
        if isinstance(node.op, ast.Sub):
            return _argument_default_bounded(left - right)
        if isinstance(node.op, ast.Mult):
            return _argument_default_bounded(left * right)
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left / right)
        if isinstance(node.op, ast.FloorDiv):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left // right)
        if isinstance(node.op, ast.Mod):
            if right == 0:
                raise ValueError("zero division")
            return _argument_default_bounded(left % right)
        raise ValueError("unsupported arithmetic")
    if isinstance(node, ast.BoolOp):
        value = None
        for item in node.values:
            value = _membership_negation_eval(item, env, structure, flipped, fuel)
            if isinstance(node.op, ast.And) and not value:
                return value
            if isinstance(node.op, ast.Or) and value:
                return value
        return value
    if isinstance(node, ast.IfExp):
        test = _membership_negation_eval(node.test, env, structure, flipped, fuel)
        branch = node.body if test else node.orelse
        return _membership_negation_eval(branch, env, structure, flipped, fuel)
    if isinstance(node, ast.Compare):
        left = _membership_negation_eval(node.left, env, structure, flipped, fuel)
        target = node is structure["compare"]
        for op_index, (op, comparator) in enumerate(zip(node.ops, node.comparators)):
            right = _membership_negation_eval(comparator, env, structure, flipped, fuel)
            if target and flipped:
                op = ast.NotIn() if isinstance(op, ast.In) else ast.In()
            try:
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
                else:
                    raise ValueError("unsupported comparison")
            except TypeError as exc:
                raise ValueError("unsupported comparison") from exc
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1:
        if isinstance(node.func, ast.Name) and node.func.id in ("len", "str", "int", "float", "bool", "abs"):
            value = _membership_negation_eval(node.args[0], env, structure, flipped, fuel)
            name = node.func.id
            if name == "len":
                if type(value) not in (str, list, tuple, dict, set):
                    raise ValueError("unsupported len argument")
                return len(value)
            if name == "str":
                if value is None or type(value) in (int, float, bool, str):
                    return _argument_default_bounded(str(value))
                raise ValueError("unsupported str argument")
            if name == "int":
                if type(value) not in (int, float, bool):
                    raise ValueError("unsupported int argument")
                return int(value)
            if name == "float":
                if type(value) not in (int, float, bool):
                    raise ValueError("unsupported float argument")
                return float(value)
            if name == "bool":
                return bool(value)
            if type(value) not in (int, float, bool):
                raise ValueError("unsupported abs argument")
            return abs(value)
    raise ValueError("unsupported expression")


def _membership_negation_execute(stmts, env: dict, structure: dict, flipped: bool,
                                  fuel: list[int], loop_depth: int = 0):
    for stmt in stmts:
        fuel[0] -= 1
        if fuel[0] < 0:
            raise ValueError("budget")
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                return "return", None
            return "return", _membership_negation_eval(stmt.value, env, structure, flipped, fuel)
        if isinstance(stmt, ast.Assign):
            env[stmt.targets[0].id] = _membership_negation_eval(stmt.value, env, structure, flipped, fuel)
            continue
        if isinstance(stmt, ast.AugAssign):
            if stmt.target.id not in env:
                raise ValueError("unknown name")
            left = env[stmt.target.id]
            right = _membership_negation_eval(stmt.value, env, structure, flipped, fuel)
            numeric = type(left) in (int, float, bool) and type(right) in (int, float, bool)
            if isinstance(stmt.op, ast.Add) and not numeric and type(left) is str and type(right) is str:
                env[stmt.target.id] = _argument_default_bounded(left + right)
                continue
            if not numeric:
                raise ValueError("non-numeric augmented assignment")
            if isinstance(stmt.op, ast.Add):
                value = left + right
            elif isinstance(stmt.op, ast.Sub):
                value = left - right
            elif isinstance(stmt.op, ast.Mult):
                value = left * right
            elif isinstance(stmt.op, ast.Div):
                if right == 0:
                    raise ValueError("zero division")
                value = left / right
            elif isinstance(stmt.op, ast.FloorDiv):
                if right == 0:
                    raise ValueError("zero division")
                value = left // right
            elif isinstance(stmt.op, ast.Mod):
                if right == 0:
                    raise ValueError("zero division")
                value = left % right
            else:
                raise ValueError("unsupported augmented assignment")
            env[stmt.target.id] = _argument_default_bounded(value)
            continue
        if isinstance(stmt, ast.If):
            cond = _membership_negation_eval(stmt.test, env, structure, flipped, fuel)
            branch = stmt.body if cond else stmt.orelse
            status, value = _membership_negation_execute(
                branch, env, structure, flipped, fuel, loop_depth,
            )
            if status != "fall":
                return status, value
            continue
        if isinstance(stmt, ast.While):
            if loop_depth > 0:
                raise ValueError("nested loop")
            iterations = 0
            while True:
                fuel[0] -= 1
                if fuel[0] < 0:
                    raise ValueError("budget")
                if not _membership_negation_eval(stmt.test, env, structure, flipped, fuel):
                    break
                iterations += 1
                if iterations > 64:
                    raise ValueError("loop bound")
                status, value = _membership_negation_execute(
                    stmt.body, env, structure, flipped, fuel, loop_depth + 1,
                )
                if status == "return":
                    return status, value
                if status == "break":
                    break
                if status == "continue":
                    continue
            continue
        if isinstance(stmt, ast.Assert):
            if not _membership_negation_eval(stmt.test, env, structure, flipped, fuel):
                raise AssertionError
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, (ast.Break, ast.Continue)):
            if loop_depth <= 0:
                raise ValueError("break outside loop")
            return ("break" if isinstance(stmt, ast.Break) else "continue"), None
        if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                and type(stmt.value.value) is str):
            continue
        raise ValueError("unsupported statement")
    return "fall", None


def _membership_negation_run(structure: dict, args, flipped: bool):
    env = {}
    for param, arg in zip(structure["params"], args):
        try:
            env[param] = copy.deepcopy(arg)
        except (TypeError, ValueError, RecursionError):
            raise ValueError("unsupported argument")
    fuel = [code_gate69.MAX_FUEL]
    try:
        status, value = _membership_negation_execute(
            structure["node"].body, env, structure, flipped, fuel, 0,
        )
    except AssertionError:
        return "raises", None
    if status == "return":
        return "value", value
    if status == "fall":
        return "value", None
    raise ValueError("unsupported control result")


def _membership_negation_examples(files: dict, name: str, params: list[str], *,
                                  test_command=None, work=None,
                                  issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record_call(call_node, expected, path):
        if expected is _UNSET or not isinstance(call_node, ast.Call):
            return
        if not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if len(call_node.args) != len(params) or any(
                isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_membership_negation_literal(arg) for arg in call_node.args]
        if any(value is _UNSET for value in args):
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, len(params), issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in _iter_unskipped_nodes(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertEqual" and len(node.args) == 2:
                    left = _membership_negation_literal(node.args[0])
                    right = _membership_negation_literal(node.args[1])
                    if right is not _UNSET:
                        record_call(node.args[0], right, path)
                    if left is not _UNSET:
                        record_call(node.args[1], left, path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record_call(node.args[0], callee == "assertTrue", path)
                elif callee == "assertIs" and len(node.args) == 2:
                    left = _membership_negation_literal(node.args[0])
                    right = _membership_negation_literal(node.args[1])
                    if right is not _UNSET:
                        record_call(node.args[0], right, path)
                    if left is not _UNSET:
                        record_call(node.args[1], left, path)
                elif callee == "assertRaises" and len(node.args) >= 2:
                    exception = node.args[0]
                    function = node.args[1]
                    if (isinstance(exception, ast.Name) and exception.id == "AssertionError"
                            and isinstance(function, ast.Name)):
                        call = ast.Call(func=function, args=list(node.args[2:]), keywords=[])
                        record_call(call, _MEMBERSHIP_NEGATION_ASSERT_RAISES, path)
            if isinstance(node, ast.With):
                for item in node.items:
                    ctx = item.context_expr
                    if not (isinstance(ctx, ast.Call) and _call_name(ctx.func) == "assertRaises"
                            and len(ctx.args) == 1):
                        continue
                    exc = ctx.args[0]
                    if not (isinstance(exc, ast.Name) and exc.id == "AssertionError"):
                        continue
                    for stmt in node.body:
                        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                            record_call(stmt.value, _MEMBERSHIP_NEGATION_ASSERT_RAISES, path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        left = _membership_negation_literal(node.test.left)
                        right = _membership_negation_literal(node.test.comparators[0])
                        if right is not _UNSET:
                            record_call(node.test.left, right, path)
                        if left is not _UNSET:
                            record_call(node.test.comparators[0], left, path)
                elif isinstance(node.test, ast.Call):
                    record_call(node.test, True, path)
                elif (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                      and isinstance(node.test.operand, ast.Call)):
                    record_call(node.test.operand, False, path)
    return store


def _membership_negation_matches(actual, expected) -> bool:
    status, value = actual
    if expected == _MEMBERSHIP_NEGATION_ASSERT_RAISES:
        return status == "raises"
    if status != "value":
        return False
    return _argument_default_exact(value, expected)


def _membership_negation_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        reason = "tests do not pin literal membership calls; refusing membership-negation repair"
        return {"status": "refused" if explicit else "not-applicable", "reason": reason}
    rows = []
    for args, expected in cases:
        try:
            base = _membership_negation_run(structure, args, False)
            alt = _membership_negation_run(structure, args, True)
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused",
                    "reason": "target function is not supported by bounded evaluation; refusing membership-negation repair"}
        base_matches = _membership_negation_matches(base, expected)
        alt_matches = _membership_negation_matches(alt, expected)
        if base_matches and alt_matches:
            return {"status": "refused",
                    "reason": "evidence does not distinguish the two membership branches; refusing membership-negation repair"}
        rows.append({
            "args": args, "expected": expected,
            "base": base[1] if base[0] == "value" else "assert_raises",
            "alt": alt[1] if alt[0] == "value" else "assert_raises",
            "base_matches": base_matches, "alt_matches": alt_matches,
        })
    if all(row["base_matches"] for row in rows):
        if explicit:
            return {"status": "refused",
                    "reason": "tests do not fail at base; membership test may already be correct; refusing membership-negation repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    if not all(row["alt_matches"] for row in rows):
        reason = (
            "tests do not pass with one membership negation flip; evidence does not distinguish "
            "the two branches or failure is elsewhere; refusing membership-negation repair"
        )
        if explicit:
            return {"status": "refused", "reason": reason}
        return {"status": "not-applicable", "reason": reason}
    example_rows = [{
        "args": list(row["args"]), "expected": row["expected"],
        "base": row["base"], "alt": row["alt"],
        "control": bool(row["base_matches"]),
    } for row in rows]
    return {
        "status": "accepted", "from": structure["from"], "to": structure["to"],
        "context": structure["context"],
        "left": ast.unparse(structure["left"]), "right": ast.unparse(structure["right"]),
        "right_kind": structure["right_kind"],
        "examples": example_rows, "example_count": len(example_rows),
    }


def _membership_negation_edit(target: dict, structure: dict, result: dict) -> dict | None:
    comp = structure["compare"]
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, comp)
    segment = raw[start:end].decode("utf-8")
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(segment).readline))
    except (tokenize.TokenError, IndentationError):
        return None
    significant_types = (tokenize.NAME, tokenize.OP, tokenize.NUMBER, tokenize.STRING)
    target_span = None
    replacement = result["to"]
    if replacement == "not in":
        for token_index, token in enumerate(tokens):
            if token.type != tokenize.NAME or token.string != "in":
                continue
            previous = None
            for prior in reversed(tokens[:token_index]):
                if prior.type in significant_types:
                    previous = prior
                    break
            if previous is not None and previous.type == tokenize.NAME and previous.string == "not":
                continue
            target_span = (token.start, token.end)
            break
    else:
        for token_index, token in enumerate(tokens):
            if token.type != tokenize.NAME or token.string != "not":
                continue
            following = None
            for later in tokens[token_index + 1:]:
                if later.type in significant_types:
                    following = later
                    break
            if following is not None and following.type == tokenize.NAME and following.string == "in":
                target_span = (token.start, following.end)
                break
    if target_span is None:
        return None
    lines = segment.splitlines(keepends=True)

    def offset(position):
        row, col = position
        if row - 1 >= len(lines):
            return len(segment)
        return sum(len(line) for line in lines[:row - 1]) + col

    token_start = offset(target_span[0])
    token_end = offset(target_span[1])
    new_segment = segment[:token_start] + replacement + segment[token_end:]
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_segment
        + raw[end:func_end].decode("utf-8")
    )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _membership_negation_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing membership-negation repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing membership-negation repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing membership-negation repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing membership-negation repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing membership-negation repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing membership-negation repair"
    return None, f"could not match membership-negation target function {name} in repository"


def _find_membership_negation_evidence_target(files: dict, functions: dict, task: str, *,
                                               test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _membership_negation_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _membership_negation_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _membership_negation_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match membership-negation repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one membership test pinned by failing literal tests"
    return None, ""


def _membership_negation_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                                test_command=None, work=None) -> dict:
    structure = _membership_negation_structure(target)
    if structure["status"] == "refused":
        return {"status": "refused", "reason": structure["reason"], "structure": structure}
    if structure["status"] != "ok":
        if explicit:
            detail = structure.get("reason") or "function has no supported membership test"
            if not detail.endswith("membership-negation repair"):
                detail += "; refusing membership-negation repair"
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure.get("reason", ""), "structure": structure}
    issues: list[str] = []
    examples = _membership_negation_examples(
        files, name, structure["params"], test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing membership-negation repair",
                "structure": structure, "examples": examples}
    result = _membership_negation_evaluate(structure, examples, explicit=explicit)
    if result["status"] == "accepted":
        edit = _membership_negation_edit(target, structure, result)
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique membership-negation edit; refusing membership-negation repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = result["reason"] if result["status"] == "refused" else (
            result.get("reason", "function has no supported membership test") + "; refusing membership-negation repair"
        )
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _membership_negation_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "from": result["from"], "to": result["to"], "context": result["context"],
        "left": result["left"], "right": result["right"],
        "right_kind": result["right_kind"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["control"]),
        "path": target["path"], "verified": True,
    }


def _membership_negation_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                        line_number: int, requested: list[str], named_files: list[str],
                                        test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:membership-negation-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "membership-negation",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "membership-negation-refused",
            "observed": "membership-negation request must name exactly one function; refusing membership-negation repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _membership_negation_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "membership-negation-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    attempt = _membership_negation_attempt(
        files, target_name, target, explicit=True, test_command=test_command, work=work,
    )
    if attempt["status"] != "accepted":
        base.update({"refusal_kind": "membership-negation-refused", "observed": attempt["reason"]})
        return base
    result = attempt["result"]
    base.update({
        "current_expression": ast.unparse(attempt["structure"]["compare"]),
        "example_count": result["example_count"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(attempt["examples"].values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single membership negation {result['from']} -> {result['to']} passes literal "
            f"repository assertions"
        ),
        "membership_negation": {
            "from": result["from"], "to": result["to"],
            "context": result["context"], "left": result["left"], "right": result["right"],
        },
    })
    return base


_COMPARISON_SWAP_TASK_RE = re.compile(
    r"\bcomparison[- ]swap\b"
    r"|\bswap(?:ped|ping)?\s+(?:the\s+)?comparison\b"
    r"|\bswap(?:ped|ping)?\s+(?:the\s+)?(?:comparison\s+)?operator\b"
    r"|\b(?:wrong|swap)\s+comparison(?:\s+operator)?\b"
    r"|\bfrom\s+==\s+to\s+!=|\bfrom\s+!=\s+to\s+=="
    r"|\bfrom\s+<\s+to\s+>|\bfrom\s+>\s+to\s+<"
    r"|\bfrom\s+<\s+to\s+<=|\bfrom\s+<=\s+to\s+<"
    r"|\bfrom\s+>\s+to\s+>=|\bfrom\s+>=\s+to\s+>"
    r"|\bfrom\s+<=\s+to\s+>=|\bfrom\s+>=\s+to\s+<=",
    re.I,
)
_COMPARISON_SWAP_SYMBOLS = {
    ast.Eq: "==", ast.NotEq: "!=", ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=",
}
_COMPARISON_SWAP_BY_SYMBOL = {symbol: op_type for op_type, symbol in _COMPARISON_SWAP_SYMBOLS.items()}


def _comparison_swap_request(task: str) -> bool:
    text = str(task)
    if re.search(r"\bboundary\b", text, re.I):
        return False
    return bool(_COMPARISON_SWAP_TASK_RE.search(text))


def _comparison_swap_literal_ok(node) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Constant):
            if child.value is None or type(child.value) in (int, float):
                continue
            return False
    return True


def _comparison_swap_structure(target: dict) -> dict:
    node = target.get("node")
    if not isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
        return {"status": "refused", "reason": "function is async or not a plain function; refusing comparison-swap repair"}
    if node.decorator_list:
        return {"status": "refused", "reason": "function is decorated; refusing comparison-swap repair"}
    tree = target["data"].get("tree")
    if tree is None or not any(stmt is node for stmt in tree.body):
        return {"status": "refused", "reason": "function is nested; refusing comparison-swap repair"}
    all_compares = [n for n in ast.walk(node) if isinstance(n, ast.Compare)]
    if not all_compares:
        return {"status": "not-comparison"}
    params = _simple_params(node)
    if params is None:
        return {"status": "not-applicable", "reason": "target function is not a supported simple function"}
    parent = {}
    for p in ast.walk(node):
        for c in ast.iter_child_nodes(p):
            parent[c] = p

    def ancestors(item):
        out = []
        cur = parent.get(item)
        while cur is not None:
            out.append(cur)
            if cur is node:
                break
            cur = parent.get(cur)
        return out

    scope_skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

    def scoped_walk(item):
        for child in ast.iter_child_nodes(item):
            if isinstance(child, scope_skip):
                continue
            yield child
            yield from scoped_walk(child)

    compare_nodes = [n for n in scoped_walk(node) if isinstance(n, ast.Compare)]
    if not compare_nodes:
        return {"status": "refused", "reason": "comparison is nested inside an unsupported expression; refusing comparison-swap repair"}
    nested_defs = [
        n for n in ast.walk(node)
        if n is not node and isinstance(n, scope_skip)
    ]
    if nested_defs:
        return {"status": "refused", "reason": "function body contains nested definitions or expressions; refusing comparison-swap repair"}
    for comp in compare_nodes:
        if any(isinstance(anc, ast.UnaryOp) and isinstance(anc.op, ast.Not)
               for anc in ancestors(comp)):
            return {"status": "refused", "reason": "negated comparison is not supported; refusing comparison-swap repair"}
        if any(isinstance(anc, ast.Compare) for anc in ancestors(comp)):
            return {"status": "refused", "reason": "nested comparison is not supported; refusing comparison-swap repair"}
    for comp in compare_nodes:
        if any(isinstance(op, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for op in comp.ops):
            return {"status": "refused", "reason": "`is`/`in` comparison is not supported; refusing comparison-swap repair"}
    for comp in compare_nodes:
        if len(comp.ops) != 1:
            return {"status": "refused", "reason": "chained comparison is not supported; refusing comparison-swap repair"}
    for comp in compare_nodes:
        op_type = type(comp.ops[0])
        if op_type not in _COMPARISON_SWAP_SYMBOLS:
            return {"status": "refused", "reason": "comparison operator is not classified; refusing comparison-swap repair"}
        if not _comparison_swap_literal_ok(comp.left) or not all(
                _comparison_swap_literal_ok(item) for item in comp.comparators):
            return {"status": "refused", "reason": "comparison literal type is not supported; only int, float, and None literals are supported; refusing comparison-swap repair"}
    control_nodes = [n for n in scoped_walk(node) if isinstance(n, (ast.If, ast.While))]
    for ctrl in control_nodes:
        if any(isinstance(anc, (ast.If, ast.While)) for anc in ancestors(ctrl)):
            return {"status": "refused", "reason": "nested control flow is not supported; refusing comparison-swap repair"}
    for ctrl in control_nodes:
        if isinstance(ctrl, ast.While) and ctrl.orelse:
            return {"status": "refused", "reason": "while-else control flow is not supported; refusing comparison-swap repair"}
    unsupported = (ast.For, ast.AsyncFor, ast.Try, ast.With, ast.AsyncWith, ast.Raise, ast.Assert)
    if hasattr(ast, "Match"):
        unsupported = unsupported + (ast.Match,)
    if any(isinstance(n, unsupported) for n in ast.walk(node)):
        return {"status": "refused", "reason": "unsupported control flow needs a restructure or new branch; refusing comparison-swap repair"}

    def validate_expr(expr) -> str | None:
        try:
            _argument_default_validate(expr, set(params))
        except (SyntaxError, ValueError, TypeError, RecursionError):
            return "function expression is not supported by bounded evaluation; refusing comparison-swap repair"
        return None

    def validate_block(stmts) -> str | None:
        for stmt in stmts:
            if isinstance(stmt, ast.Return):
                if stmt.value is not None and not (isinstance(stmt.value, ast.Constant) and stmt.value.value is None):
                    problem = validate_expr(stmt.value)
                    if problem:
                        return problem
                continue
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                    return "assignment would need a restructure; refusing comparison-swap repair"
                problem = validate_expr(stmt.value)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.AugAssign):
                if not isinstance(stmt.target, ast.Name) or type(stmt.op) not in code_gate69.BIN:
                    return "augmented assignment would need a restructure; refusing comparison-swap repair"
                problem = validate_expr(stmt.value)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.If):
                problem = validate_expr(stmt.test)
                if problem:
                    return problem
                for branch in (stmt.body, stmt.orelse):
                    problem = validate_block(branch)
                    if problem:
                        return problem
                continue
            if isinstance(stmt, ast.While):
                problem = validate_expr(stmt.test)
                if problem:
                    return problem
                problem = validate_block(stmt.body)
                if problem:
                    return problem
                continue
            if isinstance(stmt, ast.Pass):
                continue
            if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                    and type(stmt.value.value) is str):
                continue
            return "function body needs a restructure or new branch; refusing comparison-swap repair"
        return None

    problem = validate_block(node.body)
    if problem:
        return {"status": "refused", "reason": problem}
    comparisons = []
    for comp in compare_nodes:
        op_type = type(comp.ops[0])
        pnode = parent.get(comp)
        if isinstance(pnode, ast.Return):
            context = "return"
        elif isinstance(pnode, ast.If) and pnode.test is comp:
            context = "if"
        elif isinstance(pnode, ast.While) and pnode.test is comp:
            context = "while"
        else:
            context = "expression"
        comparisons.append({
            "compare": comp,
            "op": op_type,
            "from": _COMPARISON_SWAP_SYMBOLS[op_type],
            "context": context,
        })
    return {"status": "ok", "node": node, "params": params, "comparisons": comparisons}


def _comparison_swap_eval_expr(node, env: dict, overrides: dict, fuel: list[int]):
    target = node
    if overrides:
        cloned = copy.deepcopy(node)
        for original, clone in zip(ast.walk(node), ast.walk(cloned)):
            if isinstance(original, ast.Compare) and original in overrides:
                clone.ops = [overrides[original]()]
        target = cloned
    return _argument_default_eval(target, env, fuel)


def _comparison_swap_execute_block(stmts, env: dict, overrides: dict, fuel: list[int], loop_depth: int = 0):
    for stmt in stmts:
        fuel[0] -= 1
        if fuel[0] < 0:
            raise ValueError("budget")
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                return True, None
            return True, _comparison_swap_eval_expr(stmt.value, env, overrides, fuel)
        if isinstance(stmt, ast.Assign):
            env[stmt.targets[0].id] = _comparison_swap_eval_expr(stmt.value, env, overrides, fuel)
            continue
        if isinstance(stmt, ast.AugAssign):
            if stmt.target.id not in env:
                raise ValueError("unknown name")
            value = _comparison_swap_eval_expr(
                ast.BinOp(left=ast.Name(id=stmt.target.id, ctx=ast.Load()),
                          op=stmt.op, right=stmt.value),
                env, overrides, fuel,
            )
            env[stmt.target.id] = value
            continue
        if isinstance(stmt, ast.If):
            cond = _comparison_swap_eval_expr(stmt.test, env, overrides, fuel)
            branch = stmt.body if cond else stmt.orelse
            returned, value = _comparison_swap_execute_block(branch, env, overrides, fuel, loop_depth)
            if returned:
                return True, value
            continue
        if isinstance(stmt, ast.While):
            if loop_depth > 0:
                raise ValueError("nested loop")
            iterations = 0
            while True:
                fuel[0] -= 1
                if fuel[0] < 0:
                    raise ValueError("budget")
                if not _comparison_swap_eval_expr(stmt.test, env, overrides, fuel):
                    break
                iterations += 1
                if iterations > 64:
                    raise ValueError("loop bound")
                returned, value = _comparison_swap_execute_block(
                    stmt.body, env, overrides, fuel, loop_depth + 1,
                )
                if returned:
                    return True, value
            continue
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is str:
            continue
        raise ValueError("unsupported statement")
    return False, None


def _comparison_swap_run(structure: dict, args, overrides: dict):
    env = dict(zip(structure["params"], args))
    fuel = [code_gate69.MAX_FUEL]
    returned, value = _comparison_swap_execute_block(
        structure["node"].body, env, overrides, fuel, 0,
    )
    return value if returned else None


def _comparison_swap_examples(files: dict, name: str, params: list[str], *,
                              test_command=None, work=None,
                              issues: list[str] | None = None) -> dict:
    store = {}
    test_files, test_dirs = _configured_test_targets(test_command, work)

    def record(call_node, expected_node, path):
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            return
        if call_node.func.id != name or call_node.keywords:
            return
        if len(call_node.args) != len(params) or any(
                isinstance(arg, ast.Starred) for arg in call_node.args):
            return
        args = [_argument_default_literal_value(arg, path) for arg in call_node.args]
        expected = _argument_default_literal_value(expected_node, path)
        if any(value is _UNSET for value in args) or expected is _UNSET:
            return
        _argument_default_add_example(
            store, tuple(args), expected, f"repository:{path}", params, len(params), issues,
        )

    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = _call_name(node.func)
                if callee == "assertEqual" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
                elif callee in ("assertTrue", "assertFalse") and len(node.args) == 1:
                    record(node.args[0], ast.Constant(value=callee == "assertTrue"), path)
                elif callee == "assertIs" and len(node.args) == 2:
                    record(node.args[0], node.args[1], path)
                    record(node.args[1], node.args[0], path)
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Compare):
                    if len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
                        record(node.test.left, node.test.comparators[0], path)
                        record(node.test.comparators[0], node.test.left, path)
                elif isinstance(node.test, ast.Call):
                    record(node.test, ast.Constant(value=True), path)
                elif (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                      and isinstance(node.test.operand, ast.Call)):
                    record(node.test.operand, ast.Constant(value=False), path)
    return store


def _comparison_swap_kind(current, alt) -> str:
    if current in (ast.Eq, ast.NotEq):
        return "equality"
    if (current, alt) in ((ast.Lt, ast.LtE), (ast.LtE, ast.Lt),
                          (ast.Gt, ast.GtE), (ast.GtE, ast.Gt)):
        return "bound"
    if (current, alt) in ((ast.Lt, ast.Gt), (ast.LtE, ast.GtE),
                          (ast.Gt, ast.Lt), (ast.GtE, ast.LtE)):
        return "direction"
    return "operator"


def _comparison_swap_evaluate(structure: dict, examples: dict, *, explicit: bool) -> dict:
    cases = [(args, expected) for args, expected, _source in examples.values()]
    sources = [source for _args, _expected, source in examples.values()]
    if not cases:
        return {"status": "refused", "reason": "tests do not pin comparison calls with literal assertions; refusing comparison-swap repair"}
    base_rows = []
    for case_index, (args, expected) in enumerate(cases):
        try:
            base = _comparison_swap_run(structure, args, {})
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError):
            return {"status": "refused", "reason": "target function is not supported by bounded evaluation; refusing comparison-swap repair"}
        base_rows.append((args, expected, base))
    if all(_argument_default_exact(base, expected) for _args, expected, base in base_rows):
        if explicit:
            return {"status": "refused", "reason": "tests do not fail at base; comparison operator may already be correct; refusing comparison-swap repair"}
        return {"status": "not-applicable", "reason": "tests do not fail at base"}
    passing = []
    for index, item in enumerate(structure["comparisons"]):
        for alt in _COMPARISON_ALL_OPS:
            if alt is item["op"]:
                continue
            overrides = {item["compare"]: alt}
            values = []
            ok = True
            for case_index, (args, expected, _base) in enumerate(base_rows):
                try:
                    actual = _comparison_swap_run(structure, args, overrides)
                except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, RecursionError) as exc:
                    probe_skips.record_example(
                        "comparison-swap candidate", sources[case_index], args, expected,
                        exc, subject=structure["node"].name,
                    )
                    ok = False
                    break
                if not _argument_default_exact(actual, expected):
                    ok = False
                    break
                values.append(actual)
            if ok:
                passing.append((index, item, alt, values))
    if not passing:
        reason = (
            "no single comparison swap passes repository tests; the operator may already "
            "be correct or the change needs a restructure or new branch; refusing comparison-swap repair"
        )
        if explicit:
            return {"status": "refused", "reason": reason}
        return {"status": "not-applicable", "reason": reason}
    if len(passing) > 1:
        labels = sorted({
            f"{item['from']} -> {_COMPARISON_SWAP_SYMBOLS[alt]}"
            for _index, item, alt, _values in passing
        })
        if len(structure["comparisons"]) > 1:
            reason = (
                "more than one comparison and tests do not single out which one is wrong; "
                "comparison swaps " + ", ".join(labels) + " all pass tests; refusing comparison-swap repair"
            )
        else:
            reason = (
                "more than one comparison swap passes repository tests ("
                + ", ".join(labels) + "); refusing comparison-swap repair"
            )
        return {"status": "refused", "reason": reason}
    index, item, alt, values = passing[0]
    example_rows = []
    for (args, expected, base), alt_value in zip(base_rows, values):
        example_rows.append({
            "args": list(args), "expected": expected, "base": base,
            "alt": alt_value,
            "base_matches": _argument_default_exact(base, expected),
        })
    return {
        "status": "accepted", "kind": item["context"],
        "swap_kind": _comparison_swap_kind(item["op"], alt),
        "from": item["from"], "to": _COMPARISON_SWAP_SYMBOLS[alt],
        "comparison_index": index, "comparison_count": len(structure["comparisons"]),
        "examples": example_rows, "example_count": len(example_rows),
    }


def _comparison_swap_edit(target: dict, structure: dict, result: dict) -> dict | None:
    item = structure["comparisons"][result["comparison_index"]]
    comp = item["compare"]
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    start, end = _byte_offsets(text, comp)
    segment = raw[start:end].decode("utf-8")
    match = None
    try:
        for token in tokenize.generate_tokens(io.StringIO(segment).readline):
            if token.type == tokenize.OP and token.string == item["from"]:
                match = token
                break
    except (tokenize.TokenError, IndentationError):
        return None
    if match is None:
        return None
    lines = segment.splitlines(keepends=True)
    token_start = sum(len(line) for line in lines[:match.start[0] - 1]) + match.start[1]
    token_end = sum(len(line) for line in lines[:match.end[0] - 1]) + match.end[1]
    new_segment = segment[:token_start] + result["to"] + segment[token_end:]
    func_start, func_end = _byte_offsets(text, target["node"])
    new_func = (
        raw[func_start:start].decode("utf-8") + new_segment
        + raw[end:func_end].decode("utf-8")
    )
    try:
        ast.parse(new_func, filename=target["path"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return _replace_function_edit(target, new_func)


def _comparison_swap_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
    entries = functions.get(name, [])
    if len(entries) > 1:
        return None, f"function {name} is redefined or defined more than once; refusing comparison-swap repair"
    if len(entries) == 1:
        target = entries[0]
        node = target["node"]
        tree = target["data"].get("tree")
        if node.decorator_list:
            return None, f"function {name} is decorated; refusing comparison-swap repair"
        if tree is None or not any(stmt is node for stmt in tree.body):
            return None, f"function {name} is nested; refusing comparison-swap repair"
        if _function_def_count(tree, name) != 1:
            return None, f"function {name} is redefined or defined more than once; refusing comparison-swap repair"
        return target, ""
    found = []
    for _path, data in files.items():
        tree = data.get("tree")
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
                return None, f"function {name} is async; refusing comparison-swap repair"
            if isinstance(node, ast.FunctionDef) and node.name == name:
                found.append(node)
    if found:
        return None, f"function {name} is nested; refusing comparison-swap repair"
    return None, f"could not match comparison-swap target function {name} in repository"


def _find_comparison_swap_evidence_target(files: dict, functions: dict, task: str, *,
                                          test_command=None, work=None) -> tuple[str | None, str]:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    matches = []
    saw_candidate = False
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if _simple_params(target["node"]) is None:
            continue
        structure = _comparison_swap_structure(target)
        if structure["status"] != "ok":
            continue
        saw_candidate = True
        issues: list[str] = []
        examples = _comparison_swap_examples(
            files, name, structure["params"], test_command=test_command, work=work, issues=issues,
        )
        if issues:
            continue
        result = _comparison_swap_evaluate(structure, examples, explicit=False)
        if result["status"] == "accepted":
            matches.append(name)
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "several functions could match comparison-swap repair: " + ", ".join(sorted(matches))
    if saw_candidate:
        return None, "no function has one comparison swap pinned by failing literal tests"
    return None, ""


def _comparison_swap_attempt(files: dict, name: str, target: dict, *, explicit: bool,
                             test_command=None, work=None) -> dict:
    structure = _comparison_swap_structure(target)
    if structure["status"] != "ok":
        if structure["status"] == "refused":
            return {"status": "refused", "reason": structure["reason"], "structure": structure}
        if explicit:
            detail = structure.get("reason") or "function has no supported comparison operator"
            if not detail.endswith("comparison-swap repair"):
                detail += "; refusing comparison-swap repair"
            return {"status": "refused", "reason": detail, "structure": structure}
        return {"status": "not-applicable", "reason": structure.get("reason", ""), "structure": structure}
    issues: list[str] = []
    examples = _comparison_swap_examples(
        files, name, structure["params"], test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused", "reason": "; ".join(issues[:3]) + "; refusing comparison-swap repair",
                "structure": structure, "examples": examples}
    result = _comparison_swap_evaluate(structure, examples, explicit=explicit)
    if result["status"] == "accepted":
        edit = _comparison_swap_edit(target, structure, result)
        if edit is None:
            return {"status": "refused", "reason": "could not build a unique comparison-swap edit; refusing comparison-swap repair",
                    "structure": structure, "examples": examples, "result": result}
        return {"status": "accepted", "edit": edit, "structure": structure,
                "examples": examples, "result": result}
    if result["status"] == "refused" or explicit:
        detail = result["reason"] if result["status"] == "refused" else (
            result.get("reason", "function has no supported comparison swap") + "; refusing comparison-swap repair"
        )
        return {"status": "refused", "reason": detail, "structure": structure,
                "examples": examples, "result": result}
    return {"status": "not-applicable", "reason": result.get("reason", ""),
            "structure": structure, "examples": examples, "result": result}


def _comparison_swap_evidence(attempt: dict, target: dict) -> dict:
    result = attempt["result"]
    return {
        "kind": result["kind"],
        "swap_kind": result["swap_kind"],
        "from": result["from"],
        "to": result["to"],
        "comparison_index": result["comparison_index"],
        "comparisons": result["comparison_count"],
        "examples": result["examples"],
        "controls": sum(1 for item in result["examples"] if item["base_matches"]),
        "path": target["path"],
        "verified": True,
    }


def _comparison_swap_discovery_ok(examples: dict) -> bool:
    outcomes = {
        expected for _args, expected, _source in examples.values()
        if type(expected) is bool
    }
    return True in outcomes and False in outcomes


def _comparison_swap_request_defect(task: str, files: dict, functions: dict, *, norm: str,
                                    line_number: int, requested: list[str], named_files: list[str],
                                    test_command=None, work=None) -> dict | None:
    test_files, test_dirs = _configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:comparison-swap-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "comparison-swap",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": "comparison-swap-refused",
            "observed": "comparison-swap request must name exactly one function; refusing comparison-swap repair",
        })
        return base
    target_name = requested[0]
    target, target_reason = _comparison_swap_target(files, functions, target_name)
    if target is None:
        base.update({"refusal_kind": "comparison-swap-refused", "observed": target_reason})
        return base
    inventory = target["data"].get("inventory") or {}
    selected_tests = _related_tests(files, target_name, target["path"], test_files, test_dirs)
    base.update({
        "function": target_name,
        "path": target["path"],
        "params": list(_simple_params(target["node"]) or []),
        "selected_tests": selected_tests,
        "source_sha256": inventory.get("sha256"),
    })
    attempt = _comparison_swap_attempt(
        files, target_name, target, explicit=True, test_command=test_command, work=work,
    )
    if attempt["status"] != "accepted":
        base.update({"refusal_kind": "comparison-swap-refused", "observed": attempt["reason"]})
        return base
    result = attempt["result"]
    item = attempt["structure"]["comparisons"][result["comparison_index"]]
    base.update({
        "current_expression": ast.unparse(item["compare"]),
        "example_count": result["example_count"],
        "examples": [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(attempt["examples"].values())[:MAX_EXAMPLES]
        ],
        "observed": (
            f"single comparison swap {result['from']} -> {result['to']} passes literal "
            f"repository assertions"
        ),
        "comparison_swap": {
            "kind": result["kind"],
            "swap_kind": result["swap_kind"],
            "from": result["from"],
            "to": result["to"],
            "comparisons": result["comparison_count"],
        },
    })
    return base


def _expression_candidates(current: ast.AST, params: list[str], expected_values=(),
                           expanded: bool = True):
    original_key = ast.dump(current, include_attributes=False)
    seen = set()
    paths = list(_paths(current))
    ops = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    compares = (ast.Eq, ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE)

    def fresh(candidate):
        key = ast.dump(candidate, include_attributes=False)
        return key != original_key and key not in seen

    # First try minimal single-node mutations of the existing expression.
    for path, node in paths:
        if expanded and isinstance(node, ast.Constant) and type(node.value) is int:
            value = node.value
            nearby = []
            for replacement in (value - 1, value + 1, 0, 1, 2, -1):
                if replacement != value and abs(replacement) <= code_gate69.MAX_INT and replacement not in nearby:
                    nearby.append(replacement)
            for replacement in nearby:
                candidate = _replace_at(current, path, ast.Constant(value=replacement))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
        if expanded and isinstance(node, ast.Compare) and node.ops and all(type(op) in compares for op in node.ops):
            for op_type in compares:
                if len(node.ops) == 1 and type(node.ops[0]) is op_type:
                    continue
                new_ops = [op_type() if index == 0 else copy.deepcopy(op) for index, op in enumerate(node.ops)]
                candidate = _replace_at(current, path, ast.Compare(
                    left=copy.deepcopy(node.left), ops=new_ops,
                    comparators=[copy.deepcopy(item) for item in node.comparators],
                ))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
        if expanded and isinstance(node, ast.BoolOp) and type(node.op) in (ast.And, ast.Or):
            for op_type in (ast.And, ast.Or):
                if type(node.op) is op_type:
                    continue
                candidate = _replace_at(current, path, ast.BoolOp(
                    op=op_type(), values=[copy.deepcopy(item) for item in node.values]
                ))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            for op_type in ops:
                if type(node.op) is op_type:
                    continue
                candidate = _replace_at(current, path, ast.BinOp(
                    left=copy.deepcopy(node.left), op=op_type(), right=copy.deepcopy(node.right)
                ))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
            if expanded:
                swapped = _replace_at(current, path, ast.BinOp(
                    left=copy.deepcopy(node.right), op=copy.deepcopy(node.op), right=copy.deepcopy(node.left)
                ))
                if fresh(swapped):
                    seen.add(ast.dump(swapped, include_attributes=False))
                    yield swapped
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.USub, ast.UAdd):
            for op_type in (ast.USub, ast.UAdd):
                if type(node.op) is op_type:
                    continue
                candidate = _replace_at(current, path, ast.UnaryOp(op=op_type(), operand=copy.deepcopy(node.operand)))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in params:
            for other in params:
                if other == node.id:
                    continue
                candidate = _replace_at(current, path, ast.Name(id=other, ctx=ast.Load()))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
    # Then try parameter identity, example constants, bounded builtins, and two-parameter arithmetic.
    if expanded:
        for param in params:
            candidate = ast.Name(id=param, ctx=ast.Load())
            if fresh(candidate):
                seen.add(ast.dump(candidate, include_attributes=False))
                yield candidate
        if not params:
            # Only a zero-argument function may return an expected example constant.
            # Parameterized functions need a structure-backed candidate so a single
            # example cannot be satisfied by a hardcoded constant.
            for expected in expected_values[:MAX_EXAMPLES]:
                candidate = _literal_ast(expected)
                if candidate is not None and fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
        for param in params:
            for builtin in ("sum", "sorted", "len", "bool", "abs", "min", "max", "all", "any"):
                candidate = ast.Call(func=ast.Name(id=builtin, ctx=ast.Load()),
                                     args=[ast.Name(id=param, ctx=ast.Load())], keywords=[])
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate
            reversed_candidate = ast.Subscript(
                value=ast.Name(id=param, ctx=ast.Load()),
                slice=ast.Slice(lower=None, upper=None, step=ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=1))),
                ctx=ast.Load(),
            )
            if fresh(reversed_candidate):
                seen.add(ast.dump(reversed_candidate, include_attributes=False))
                yield reversed_candidate
            strip_candidate = ast.Call(
                func=ast.Attribute(value=ast.Name(id=param, ctx=ast.Load()), attr="strip", ctx=ast.Load()),
                args=[], keywords=[],
            )
            if fresh(strip_candidate):
                seen.add(ast.dump(strip_candidate, include_attributes=False))
                yield strip_candidate
    for left in params:
        for right in params:
            for op_type in ops:
                candidate = ast.BinOp(left=ast.Name(id=left, ctx=ast.Load()), op=op_type(),
                                      right=ast.Name(id=right, ctx=ast.Load()))
                if fresh(candidate):
                    seen.add(ast.dump(candidate, include_attributes=False))
                    yield candidate


def _simple_return(target: dict):
    node = target["node"]
    params = _simple_params(node)
    if params is None or len(node.body) != 1 or not isinstance(node.body[0], ast.Return) or node.body[0].value is None:
        return None, None
    return params, node.body[0].value


def _verify_source(name: str, params: list[str], expression: str) -> str:
    return f"def {name}({', '.join(params)}):\n    return {expression}\n"


def _try_empty_input_guard(name: str, target: dict, examples: dict,
                           budget: int) -> tuple[dict | None, dict]:
    """Add an early return for an empty sequence when a two-statement mean divides by len()."""
    info = {"strategy": "empty-input-guard", "steps": 0, "reason": ""}
    node = target["node"]
    params = _simple_params(node)
    if params is None or len(params) != 1:
        info["reason"] = "empty-input guard needs one simple parameter"
        return None, info
    body = node.body
    if len(body) != 2:
        info["reason"] = "empty-input guard needs one assignment and one return"
        return None, info
    first, second = body
    param = params[0]
    if not (isinstance(first, ast.Assign) and len(first.targets) == 1
            and isinstance(first.targets[0], ast.Name)):
        info["reason"] = "empty-input guard needs one simple name assignment"
        return None, info
    accumulator = first.targets[0].id
    value = first.value
    if not (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
            and value.func.id == "sum" and len(value.args) == 1
            and isinstance(value.args[0], ast.Name) and value.args[0].id == param):
        info["reason"] = "empty-input guard needs an assignment of sum(parameter)"
        return None, info
    if not (isinstance(second, ast.Return) and isinstance(second.value, ast.BinOp)
            and isinstance(second.value.op, (ast.Div, ast.FloorDiv))):
        info["reason"] = "empty-input guard needs a division return"
        return None, info
    left, right = second.value.left, second.value.right
    if not (isinstance(left, ast.Name) and left.id == accumulator
            and isinstance(right, ast.Call) and isinstance(right.func, ast.Name)
            and right.func.id == "len" and len(right.args) == 1
            and isinstance(right.args[0], ast.Name) and right.args[0].id == param):
        info["reason"] = "empty-input guard needs a return of the assigned sum divided by len(parameter)"
        return None, info
    cases = [(args, expected) for args, expected, _source in examples.values()]
    if not cases:
        info["reason"] = "empty-input guard needs at least one example"
        return None, info
    empty_expected = None
    for args, expected in cases:
        if len(args) != 1:
            info["reason"] = "empty-input guard needs one-argument examples"
            return None, info
        argument = args[0]
        if isinstance(argument, (list, tuple, str, dict)) and len(argument) == 0:
            if empty_expected is None:
                empty_expected = expected
            elif not _example_value_equal(expected, empty_expected):
                info["reason"] = "conflicting expected values for empty input"
                return None, info
            continue
        if not isinstance(argument, (list, tuple, str)):
            info["reason"] = "empty-input guard needs sequence examples"
            return None, info
        try:
            if isinstance(argument, str):
                total = sum(ord(item) for item in argument)
            else:
                total = sum(argument)
            if isinstance(second.value.op, ast.FloorDiv):
                actual = total // len(argument)
            else:
                actual = total / len(argument)
        except (TypeError, ValueError, ArithmeticError, RecursionError):
            info["reason"] = "empty-input guard could not evaluate a non-empty example"
            return None, info
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            matched = actual == expected
        else:
            matched = _example_value_equal(actual, expected)
        if not matched:
            info["reason"] = "current body does not match non-empty examples; refusing empty-input guard"
            return None, info
    if empty_expected is None:
        info["reason"] = "no empty-sequence example in the failure evidence"
        return None, info
    literal = _literal_ast(empty_expected)
    if literal is None:
        info["reason"] = "empty-input expected value is outside bounded literals"
        return None, info
    if budget <= 0:
        info["reason"] = "planner step budget exhausted"
        return None, info
    raw = target["data"]["raw"]
    start, end = _byte_offsets(target["data"]["text"], node)
    old_func = raw[start:end].decode("utf-8")
    lines = old_func.splitlines(keepends=True)
    insert_at = first.lineno - node.lineno
    if insert_at < 1 or insert_at >= len(lines):
        info["reason"] = "could not locate the target statement for the guard edit"
        return None, info
    indent = re.match(r"[ \t]*", lines[insert_at]).group(0)
    guard = f"{indent}if not {param}:\n{indent}    return {ast.unparse(literal)}\n"
    new_func = "".join(lines[:insert_at]) + guard + "".join(lines[insert_at:])
    edit = _replace_function_edit(target, new_func)
    if edit is None:
        info["reason"] = "could not build a unique empty-input guard edit"
        return None, info
    info["steps"] = 1
    info["edit"] = edit
    info["expression"] = f"if not {param}: return {ast.unparse(literal)}"
    info["guard"] = {"parameter": param, "empty_return": empty_expected, "path": target["path"]}
    info["reason"] = "empty-input guard matched the two-statement sum/len body and all examples"
    return edit, info


def _try_example_repair(name: str, target: dict, examples: dict, budget: int,
                        task: str = "") -> tuple[dict | None, dict]:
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
    expected_values = []
    for _args, expected, _source in examples.values():
        if expected not in expected_values:
            expected_values.append(expected)
    expanded = not _has_symbolic_wording(task)
    for candidate in _expression_candidates(expr, params, expected_values, expanded=expanded):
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
        except (ValueError, TypeError, KeyError) as exc:
            raise CliError(
                "native-planner symbolic step describe failed for "
                f"{target['path']} {description!r}: {type(exc).__name__}: {exc}"
            ) from exc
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


def _related_tests(files: dict, name: str, target_path: str,
                   test_files: set[str], test_dirs: set[str]) -> list[str]:
    """Return configured test files that likely cover the target function."""
    module = Path(target_path).stem
    conventional = {
        f"test_{module.lower()}.py", f"{module.lower()}_test.py",
    }
    related = []
    for path, data in files.items():
        if not _is_test_file(path, test_files, test_dirs):
            continue
        base = Path(path).name.lower()
        hit = base in conventional
        if not hit:
            inventory = data.get("inventory") or {}
            for item in inventory.get("imports", []):
                if item.get("relative_level") != 0:
                    continue
                imported = str(item.get("module") or "")
                member = item.get("member")
                if imported == module or imported.endswith("." + module):
                    if member is None or member == name or item.get("alias") == name:
                        hit = True
                        break
                elif member == name and imported and imported.split(".")[-1] == module:
                    hit = True
                    break
                if str(item.get("alias") or "") == module and member is None:
                    hit = True
                    break
        if hit:
            related.append(path)
    return sorted(set(related))


def discover(work, *, test_command=None) -> dict:
    """Find example-backed simple-function defects without executing repository code.

    Discovery uses project_structure inventory data and literal assertions in
    configured repository test files. code_gate69 checks the current return
    expression against those examples. It reports only reproduced mismatches;
    configured tests are still run later by the CLI before any fix is accepted.
    """
    files, functions, scan = _scan(work)
    test_files, test_dirs = _configured_test_targets(test_command, work)
    rename_defects = _discover_rename_defects(
        files, functions, test_command=test_command, work=work,
    )
    request_defects = _discover_request_defects(
        work, files, functions, test_command=test_command,
    )
    skip_keys = {
        (item["path"], item["function"])
        for item in rename_defects + request_defects
    }
    rename_keys = skip_keys
    defects = []
    for name in sorted(functions):
        entries = functions[name]
        if len(entries) != 1:
            continue
        target = entries[0]
        if _is_test_file(target["path"], test_files, test_dirs):
            continue
        if (target["path"], name) in rename_keys:
            continue
        argument_structure = _argument_default_structure(target)
        if argument_structure["status"] == "ok":
            argument_issues: list[str] = []
            argument_examples = _argument_default_examples(
                files, name, argument_structure["params"], len(argument_structure["defaults"]),
                test_command=test_command, work=work, issues=argument_issues,
            )
            if not argument_issues:
                argument_result = _argument_default_evaluate(
                    argument_structure, argument_examples, explicit=False,
                )
                if argument_result["status"] in ("accepted", "refused"):
                    inventory = target["data"].get("inventory") or {}
                    selected_tests = _related_tests(
                        files, name, target["path"], test_files, test_dirs,
                    )
                    example_list = [
                        {"args": list(args), "expected": expected, "source": source}
                        for args, expected, source in list(argument_examples.values())[:MAX_EXAMPLES]
                    ]
                    defect = {
                        "id": f"{target['path']}:{target['node'].lineno}:{name}",
                        "function": name,
                        "path": target["path"],
                        "line": target["node"].lineno,
                        "params": list(argument_structure["params"]),
                        "current_expression": "",
                        "selected_tests": selected_tests,
                        "source_sha256": inventory.get("sha256"),
                        "example_count": len(argument_examples),
                        "examples": example_list,
                        "evidence_kind": "argument-default",
                    }
                    if argument_result["status"] == "accepted":
                        defect.update({
                            "current_expression": (
                                f"{argument_result['parameter']}={argument_result['from']}"
                            ),
                            "task": (
                                f"Fix the default value of {argument_result['parameter']} "
                                f"in {name}() from {argument_result['from']} "
                                f"to {argument_result['to']}."
                            ),
                            "observed": (
                                f"one literal default {argument_result['parameter']}="
                                f"{argument_result['from']} fails literal repository assertions "
                                f"and changing only that default passes with {argument_result['to']}"
                            ),
                            "argument_default": {
                                "from": argument_result["from"],
                                "to": argument_result["to"],
                                "parameter": argument_result["parameter"],
                                "kind": argument_result["kind"],
                                "to_kind": argument_result["to_kind"],
                            },
                        })
                    else:
                        defect.update({
                            "task": f"Fix the default value in {name}() so it matches repository tests.",
                            "observed": argument_result["reason"],
                            "refusal_kind": "argument-default-refused",
                        })
                    defects.append(defect)
            continue
        if argument_structure["status"] == "refused":
            hint = _argument_default_shape_hint(target)
            if hint is not None:
                hint_params, default_count = hint
                hint_issues: list[str] = []
                hint_examples = _argument_default_examples(
                    files, name, hint_params, default_count,
                    test_command=test_command, work=work, issues=hint_issues,
                )
                if (not hint_issues and hint_examples
                        and any(len(args) < len(hint_params) for args, _expected, _source in hint_examples.values())):
                    inventory = target["data"].get("inventory") or {}
                    selected_tests = _related_tests(
                        files, name, target["path"], test_files, test_dirs,
                    )
                    defects.append({
                        "id": f"{target['path']}:{target['node'].lineno}:{name}",
                        "function": name,
                        "path": target["path"],
                        "line": target["node"].lineno,
                        "params": list(hint_params),
                        "current_expression": "",
                        "selected_tests": selected_tests,
                        "source_sha256": inventory.get("sha256"),
                        "example_count": len(hint_examples),
                        "examples": [
                            {"args": list(args), "expected": expected, "source": source}
                            for args, expected, source in list(hint_examples.values())[:MAX_EXAMPLES]
                        ],
                        "evidence_kind": "argument-default",
                        "refusal_kind": "argument-default-refused",
                        "task": f"Fix the default value in {name}() so it matches repository tests.",
                        "observed": argument_structure["reason"],
                    })
            continue
        missing_params = _missing_return_shape(target)
        if missing_params is not None:
            repo_issues: list[str] = []
            examples = _repo_examples(
                files, name, missing_params, test_command=test_command, work=work,
                issues=repo_issues,
            )
            if not repo_issues:
                expr, _reason = _infer_missing_return_expression(
                    name, missing_params, target["node"].body, examples,
                )
                if expr is not None:
                    expr_text = ast.unparse(expr)
                    inventory = target["data"].get("inventory") or {}
                    selected_tests = _related_tests(
                        files, name, target["path"], test_files, test_dirs,
                    )
                    defects.append({
                        "id": f"{target['path']}:{target['node'].lineno}:{name}",
                        "function": name,
                        "path": target["path"],
                        "line": target["node"].lineno,
                        "params": list(missing_params),
                        "current_expression": "",
                        "selected_tests": selected_tests,
                        "source_sha256": inventory.get("sha256"),
                        "example_count": len(examples),
                        "examples": [
                            {"args": list(args), "expected": expected, "source": source}
                            for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
                        ],
                        "evidence_kind": "missing-return",
                        "task": (
                            f"Add a missing return to {name}({', '.join(missing_params)}) "
                            f"that returns {expr_text}."
                        ),
                        "observed": "top-level function body falls off the end and literal repository assertions pin one return expression",
                    })
                    continue
        if _simple_params(target["node"]) is not None:
            accumulator_structure = _accumulator_operator_structure(target)
            if accumulator_structure["status"] == "ok":
                accumulator_issues: list[str] = []
                accumulator_examples = _repo_examples(
                    files, name, accumulator_structure["params"],
                    test_command=test_command, work=work, issues=accumulator_issues,
                )
                if not accumulator_issues:
                    accumulator_result = _accumulator_operator_evaluate(
                        accumulator_structure, accumulator_examples, explicit=False,
                    )
                    if accumulator_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(accumulator_structure["params"]),
                            "current_expression": ast.unparse(accumulator_structure["aug_node"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(accumulator_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(accumulator_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "accumulator-operator",
                            "task": (
                                f"Fix the accumulator operator in {name}() "
                                f"from {accumulator_result['from']} to {accumulator_result['to']}."
                            ),
                            "observed": (
                                f"single augmented assignment {accumulator_result['from']} "
                                f"fails at base; literal tests pin an accumulator control and "
                                f"effective operation and pass with {accumulator_result['to']}"
                            ),
                            "accumulator": {
                                "from": accumulator_result["from"],
                                "to": accumulator_result["to"],
                                "kind": accumulator_result["kind"],
                                "accumulator": accumulator_result["accumulator"],
                                "loop_target": accumulator_result["loop_target"],
                            },
                        })
                continue
            range_structure = _range_boundary_structure(target)
            if range_structure["status"] == "refused":
                continue
            if range_structure["status"] == "ok":
                range_issues: list[str] = []
                range_examples = _repo_examples(
                    files, name, range_structure["params"],
                    test_command=test_command, work=work, issues=range_issues,
                )
                if not range_issues:
                    range_result = _range_boundary_evaluate(
                        range_structure, range_examples, explicit=False,
                    )
                    if range_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(range_structure["params"]),
                            "current_expression": f"for {range_structure['loop_target']} in {range_result['from']}",
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(range_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(range_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "range-boundary",
                            "task": (
                                f"Fix the range endpoint in {name}() "
                                f"from {range_result['from']} to {range_result['to']}."
                            ),
                            "observed": (
                                f"single for loop uses {range_result['from']} and literal tests pin "
                                f"the boundary and control examples and pass with {range_result['to']}"
                            ),
                            "range_boundary": {
                                "from": range_result["from"], "to": range_result["to"],
                                "kind": range_result["kind"],
                                "parameter": range_result["parameter"],
                            },
                        })
                continue
        if _simple_params(target["node"]) is not None:
            string_structure = _string_method_structure(target)
            if string_structure["status"] == "ok":
                string_issues: list[str] = []
                string_examples = _repo_examples(
                    files, name, string_structure["params"],
                    test_command=test_command, work=work, issues=string_issues,
                )
                if not string_issues:
                    string_result = _string_method_evaluate(
                        string_structure, string_examples, explicit=False,
                    )
                    if string_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(string_structure["params"]),
                            "current_expression": ast.unparse(string_structure["call"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(string_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(string_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "string-method",
                            "task": (
                                f"Fix the string method in {name}() "
                                f"from {string_result['from']} to {string_result['to']}."
                            ),
                            "observed": (
                                f"single string method call {string_result['from']} fails at base; "
                                f"literal tests pin a control example and pass "
                                f"with {string_result['to']}"
                            ),
                            "string_method": {
                                "from": string_result["from"], "to": string_result["to"],
                                "method": string_result["method"],
                                "to_method": string_result["to_method"],
                                "parameter": string_result["parameter"],
                            },
                        })
                continue
        if _simple_params(target["node"]) is not None:
            case_structure = _string_case_structure(target)
            if case_structure["status"] == "ok":
                case_issues: list[str] = []
                case_examples = _string_case_examples(
                    files, name, case_structure["params"],
                    test_command=test_command, work=work, issues=case_issues,
                )
                if not case_issues:
                    case_result = _string_case_evaluate(
                        case_structure, case_examples, explicit=False,
                    )
                    if case_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(case_structure["params"]),
                            "current_expression": ast.unparse(case_structure["call"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(case_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(case_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "string-case",
                            "task": (
                                f"Fix the string case in {name}() "
                                f"from {case_result['from']} to {case_result['to']}."
                            ),
                            "observed": (
                                f"single string case call {case_result['from']} fails at base; "
                                f"literal tests pin exact string outputs and pass "
                                f"with {case_result['to']}"
                            ),
                            "string_case": {
                                "from": case_result["from"], "to": case_result["to"],
                                "method": case_result["method"],
                                "to_method": case_result["to_method"],
                                "parameter": case_result["parameter"],
                            },
                        })
                continue
        if _simple_params(target["node"]) is not None:
            membership_structure = _membership_negation_structure(target)
            if membership_structure["status"] == "ok":
                membership_issues: list[str] = []
                membership_examples = _membership_negation_examples(
                    files, name, membership_structure["params"],
                    test_command=test_command, work=work, issues=membership_issues,
                )
                if not membership_issues:
                    membership_result = _membership_negation_evaluate(
                        membership_structure, membership_examples, explicit=False,
                    )
                    if membership_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(membership_structure["params"]),
                            "current_expression": ast.unparse(membership_structure["compare"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(membership_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(membership_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "membership-negation",
                            "task": (
                                f"Fix the membership negation in {name}() "
                                f"from {membership_result['from']} to {membership_result['to']}."
                            ),
                            "observed": (
                                f"single membership test {membership_result['from']} fails at base; "
                                f"literal tests pin expected branch and pass "
                                f"with {membership_result['to']}"
                            ),
                            "membership_negation": {
                                "from": membership_result["from"],
                                "to": membership_result["to"],
                                "context": membership_result["context"],
                                "left": membership_result["left"],
                                "right": membership_result["right"],
                                "right_kind": membership_result["right_kind"],
                            },
                        })
                continue
            if membership_structure["status"] == "refused":
                continue
        if _simple_params(target["node"]) is not None:
            sort_structure = _sort_reverse_structure(target)
            if sort_structure["status"] == "ok":
                sort_issues: list[str] = []
                sort_examples = _sort_reverse_examples(
                    files, name, sort_structure["params"],
                    test_command=test_command, work=work, issues=sort_issues,
                )
                if not sort_issues:
                    sort_result = _sort_reverse_evaluate(
                        sort_structure, sort_examples, explicit=False,
                    )
                    if sort_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(sort_structure["params"]),
                            "current_expression": ast.unparse(sort_structure["call"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(sort_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(sort_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "sort-reverse",
                            "task": (
                                f"Fix the sort reverse in {name}() "
                                f"from {sort_result['from']} to {sort_result['to']}."
                            ),
                            "observed": (
                                f"single sort call {sort_result['from']} fails at base; "
                                f"literal tests pin one exact order and pass "
                                f"with {sort_result['to']}"
                            ),
                            "sort_reverse": {
                                "from": sort_result["from"], "to": sort_result["to"],
                                "from_value": sort_result["from_value"],
                                "to_value": sort_result["to_value"],
                                "style": sort_result["style"],
                                "parameter": sort_result["parameter"],
                            },
                        })
                continue
            if sort_structure["status"] == "refused":
                continue
        if _simple_params(target["node"]) is not None:
            slice_structure = _slice_boundary_structure(target)
            if slice_structure["status"] == "ok":
                slice_issues: list[str] = []
                slice_examples = _repo_examples(
                    files, name, slice_structure["params"],
                    test_command=test_command, work=work, issues=slice_issues,
                )
                if not slice_issues:
                    slice_result = _slice_boundary_evaluate(
                        slice_structure, slice_examples, explicit=False,
                    )
                    if slice_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(slice_structure["params"]),
                            "current_expression": ast.unparse(slice_structure["expr"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(slice_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(slice_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "slice-boundary",
                            "task": (
                                f"Fix the slice boundary in {name}() "
                                f"from {slice_result['from']} to {slice_result['to']}."
                            ),
                            "observed": (
                                f"single slice expression {slice_result['from']} fails at base; "
                                f"literal tests pin boundary and control examples and pass "
                                f"with {slice_result['to']}"
                            ),
                            "slice_boundary": {
                                "from": slice_result["from"],
                                "to": slice_result["to"],
                                "kind": slice_result["kind"],
                                "offset": slice_result["offset"],
                                "to_offset": slice_result["to_offset"],
                                "sequence_parameter": slice_result["sequence_parameter"],
                                "parameter": slice_result["parameter"],
                            },
                        })
                continue
        if _simple_params(target["node"]) is not None:
            get_structure = _dict_get_default_structure(target)
            if get_structure["status"] != "not-get":
                if get_structure["status"] == "ok":
                    get_issues: list[str] = []
                    get_examples = _dict_get_default_examples(
                        files, name, get_structure["params"],
                        test_command=test_command, work=work, issues=get_issues,
                    )
                    if not get_issues:
                        get_result = _dict_get_default_evaluate(
                            get_structure, get_examples, explicit=False,
                        )
                        if get_result["status"] == "accepted":
                            inventory = target["data"].get("inventory") or {}
                            selected_tests = _related_tests(
                                files, name, target["path"], test_files, test_dirs,
                            )
                            defects.append({
                                "id": f"{target['path']}:{target['node'].lineno}:{name}",
                                "function": name,
                                "path": target["path"],
                                "line": target["node"].lineno,
                                "params": list(get_structure["params"]),
                                "current_expression": ast.unparse(get_structure["get_call"]),
                                "selected_tests": selected_tests,
                                "source_sha256": inventory.get("sha256"),
                                "example_count": len(get_examples),
                                "examples": [
                                    {"args": list(args), "expected": expected, "source": source}
                                    for args, expected, source in list(get_examples.values())[:MAX_EXAMPLES]
                                ],
                                "evidence_kind": "dict-get-default",
                                "task": (
                                    f"Fix the dict get default in {name}() "
                                    f"from {get_result['from']} to {get_result['to']}."
                                ),
                                "observed": (
                                    f"dict .get default {get_result['from']} fails at base; literal tests "
                                    f"pin the missing-key default and pass with {get_result['to']}"
                                ),
                                "dict_get_default": {
                                    "from": get_result["from"],
                                    "to": get_result["to"],
                                    "kind": get_result["kind"],
                                    "to_kind": get_result["to_kind"],
                                    "key": get_result["key"],
                                    "key_text": get_result["key_text"],
                                    "base": get_result["base"],
                                    "dict_parameter": get_result["dict_parameter"],
                                    "had_default": get_result["had_default"],
                                },
                            })
                            continue
                continue
        boolean_domain = False
        boolean_blocked = False
        if _simple_params(target["node"]) is not None:
            boolean_structure = _boolean_operator_structure(target)
            if boolean_structure["status"] == "refused":
                boolean_blocked = True
            elif boolean_structure["status"] == "ok":
                boolean_domain = True
                bool_issues: list[str] = []
                bool_examples = _boolean_operator_examples(
                    files, name, boolean_structure["params"], kind=boolean_structure["kind"],
                    test_command=test_command, work=work, issues=bool_issues,
                )
                if not bool_issues:
                    bool_result = _boolean_operator_evaluate(
                        boolean_structure, bool_examples, explicit=False,
                    )
                    if bool_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(boolean_structure["params"]),
                            "current_expression": ast.unparse(boolean_structure["boolop"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(bool_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(bool_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "boolean-operator",
                            "task": (
                                f"Fix the boolean operator in {name}() "
                                f"from {bool_result['from']} to {bool_result['to']}."
                            ),
                            "observed": (
                                f"single {bool_result['kind']} boolean operator {bool_result['from']} "
                                f"fails at base; literal tests pin true and false branches "
                                f"and pass with {bool_result['to']}"
                            ),
                            "boolean": {
                                "kind": bool_result["kind"],
                                "from": bool_result["from"],
                                "to": bool_result["to"],
                            },
                        })
                        continue
                    if bool_result["status"] == "refused":
                        boolean_blocked = True
        comparison_structure = None
        comparison_blocked = False
        if not boolean_domain and _simple_params(target["node"]) is not None:
            comparison_structure = _comparison_boundary_structure(target)
            if comparison_structure["status"] == "refused":
                comparison_blocked = True
            elif comparison_structure["status"] == "ok":
                comp_issues: list[str] = []
                comp_examples = _comparison_boundary_examples(
                    files, name, comparison_structure["params"],
                    kind=comparison_structure["kind"],
                    test_command=test_command, work=work, issues=comp_issues,
                )
                if not comp_issues:
                    comp_result = _comparison_boundary_evaluate(
                        comparison_structure, comp_examples, explicit=False,
                    )
                    if comp_result["status"] == "accepted":
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(comparison_structure["params"]),
                            "current_expression": ast.unparse(comparison_structure["compare"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(comp_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(comp_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "comparison-boundary",
                            "task": (
                                f"Fix the comparison boundary in {name}() "
                                f"from {comp_result['from']} to {comp_result['to']}."
                            ),
                            "observed": (
                                f"single {comp_result['kind']} comparison {comp_result['from']} "
                                f"fails at base; literal tests pin boundary value and neighbor "
                                f"and pass with {comp_result['to']}"
                            ),
                            "comparison": {
                                "kind": comp_result["kind"],
                                "from": comp_result["from"],
                                "to": comp_result["to"],
                                "boundary": comp_result["boundary"],
                            },
                        })
                        continue
                    if comp_result["status"] == "refused":
                        comparison_blocked = True
        if _simple_params(target["node"]) is not None:
            swap_structure = _comparison_swap_structure(target)
            if (swap_structure["status"] == "ok" and boolean_blocked
                    and len(swap_structure["comparisons"]) == 1):
                comparison_blocked = True
            elif swap_structure["status"] == "ok":
                swap_issues: list[str] = []
                swap_examples = _comparison_swap_examples(
                    files, name, swap_structure["params"],
                    test_command=test_command, work=work, issues=swap_issues,
                )
                if not swap_issues:
                    swap_result = _comparison_swap_evaluate(
                        swap_structure, swap_examples, explicit=False,
                    )
                    if (swap_result["status"] == "accepted"
                            and _comparison_swap_discovery_ok(swap_examples)):
                        inventory = target["data"].get("inventory") or {}
                        selected_tests = _related_tests(
                            files, name, target["path"], test_files, test_dirs,
                        )
                        chosen = swap_structure["comparisons"][swap_result["comparison_index"]]
                        defects.append({
                            "id": f"{target['path']}:{target['node'].lineno}:{name}",
                            "function": name,
                            "path": target["path"],
                            "line": target["node"].lineno,
                            "params": list(swap_structure["params"]),
                            "current_expression": ast.unparse(chosen["compare"]),
                            "selected_tests": selected_tests,
                            "source_sha256": inventory.get("sha256"),
                            "example_count": len(swap_examples),
                            "examples": [
                                {"args": list(args), "expected": expected, "source": source}
                                for args, expected, source in list(swap_examples.values())[:MAX_EXAMPLES]
                            ],
                            "evidence_kind": "comparison-swap",
                            "task": (
                                f"Fix the comparison swap in {name}() "
                                f"from {swap_result['from']} to {swap_result['to']}."
                            ),
                            "observed": (
                                f"comparison {swap_result['from']} fails at base; literal tests "
                                f"pin the direction and pass with {swap_result['to']}"
                            ),
                            "comparison_swap": {
                                "kind": swap_result["kind"],
                                "swap_kind": swap_result["swap_kind"],
                                "from": swap_result["from"],
                                "to": swap_result["to"],
                                "comparisons": swap_result["comparison_count"],
                            },
                        })
                        continue
            elif swap_structure["status"] == "refused":
                comparison_blocked = True
        if comparison_blocked or boolean_blocked:
            continue
        params, expr = _simple_return(target)
        if params is None or expr is None:
            continue
        inventory = target["data"].get("inventory") or {}
        selected_tests = _related_tests(files, name, target["path"], test_files, test_dirs)
        base = {
            "id": f"{target['path']}:{target['node'].lineno}:{name}",
            "function": name,
            "path": target["path"],
            "line": target["node"].lineno,
            "params": list(params),
            "current_expression": ast.unparse(expr),
            "selected_tests": selected_tests,
            "source_sha256": inventory.get("sha256"),
        }
        # Guard evidence comes from a configured, unskipped assertRaises test.
        if len(params) == 1:
            raises = _repo_exception_cases(
                files, name, params, test_command=test_command, work=work,
            )
            if any(exc == "ValueError" and values == (0,) for exc, values, _src in raises):
                defects.append(dict(base, **{
                    "example_count": len(raises),
                    "examples": [],
                    "evidence_kind": "guard",
                    "task": f"Add a guard to {name}() that raises ValueError for zero.",
                    "observed": "configured repository test has assertRaises(ValueError, function, 0) evidence",
                }))
                continue
        repo_issues: list[str] = []
        examples = _repo_examples(
            files, name, params, test_command=test_command, work=work, issues=repo_issues,
        )
        if repo_issues:
            continue
        example_list = [
            {"args": list(args), "expected": expected, "source": source}
            for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
        ]
        # Missing import evidence: one undefined allowlisted name in the return
        # expression, plus a configured test reference or literal examples.
        symbol = _missing_import_symbol(target, params, expr)
        if symbol is not None:
            reference = _test_reference_evidence(
                files, name, test_command=test_command, work=work,
            )
            if examples or reference:
                defects.append(dict(base, **{
                    "example_count": len(examples),
                    "examples": example_list,
                    "evidence_kind": "missing-import",
                    "task": f"Fix {name}({', '.join(params)}) by importing {symbol}.",
                    "import": {"module": _IMPORT_SOURCES[symbol], "symbol": symbol},
                    "reference": reference,
                    "observed": "return expression uses an undefined allowlisted name and a configured test references the function",
                }))
                continue
        # Missing helper evidence: one safe undefined helper call and gathered
        # examples that select exactly one small additive delta.
        call = _undefined_helper_calls(target, params, expr)
        if call is not None and examples:
            helper_name, arg_name = call
            delta = _infer_helper_delta(name, params, expr, helper_name, arg_name, examples)
            if delta is not None:
                defects.append(dict(base, **{
                    "example_count": len(examples),
                    "examples": example_list,
                    "evidence_kind": "helper",
                    "task": f"Add a helper function that adds {_NUMBER_WORD_BY_VALUE.get(delta, str(delta))}.",
                    "helper": {"name": helper_name, "parameter": arg_name, "delta": delta},
                    "observed": "return expression calls one undefined helper and gathered examples select one additive delta",
                }))
                continue
        if not examples:
            continue
        cases = [(args, expected) for args, expected, _source in examples.values()]
        try:
            code_gate69.validate_expression(expr, set(params))
        except (ValueError, TypeError) as exc:
            # The bounded interpreter cannot evaluate this expression, so
            # discovery must not claim it is a reproduced mismatch unless a
            # narrower evidence-backed repair kind handled it above.
            probe_skips.record("native-planner expression", target["path"], expr, exc, subject=name)
            continue
        current_source = _verify_source(name, params, ast.unparse(expr))
        if code_gate69.verify(current_source, name, params, cases):
            continue
        task = None
        evidence_kind = "expression"
        if not _expression_repair_available(name, params, expr, examples):
            task = _symbolic_task_for_examples(name, params, examples)
            if task is not None:
                evidence_kind = "symbolic-list"
        defect = dict(base, **{
            "example_count": len(examples),
            "examples": example_list,
            "evidence_kind": evidence_kind,
            "observed": "current return expression disagrees with literal repository assertions checked by code_gate69",
        })
        if task is not None:
            defect["task"] = task
        defects.append(defect)
    defects.extend(rename_defects)
    defects.extend(request_defects)
    return {
        "format": "naroth-selfdev-discovery-v1",
        "scanned_files": len(files),
        "analyzable": scan["analyzable"],
        "unanalyzable": scan["unanalyzable"],
        "failed": scan["failed"],
        "scan_incomplete": scan["incomplete"],
        "unanalyzable_files": scan["unanalyzable_files"],
        "scan": scan,
        "scan_cap": scan["cap"],
        "scan_truncated": scan["truncated"],
        "scan_skipped_count": scan["skipped_count"],
        "scan_skipped_files": scan["skipped_files"],
        "defects": defects,
    }


def plan(work, task: str, *, step_budget: int = 8, retry_budget: int = 1, emit=None,
         test_command=None, test_failure_context=None) -> dict:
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
    files, functions, scan = _scan(work)
    result["evidence"] = {"steps_scanned": len(files), "scan": scan}
    if _task_negates_repair(task):
        detail = "task wording negates the requested repair"
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": None,
                  "status": "unsupported", "reason": detail})
        return result
    rename = _rename_request(task)
    if rename is not None:
        old, new = rename
        problem = _rename_names_problem(old, new)
        if problem:
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + problem +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": problem[:300]})
            return result
        target, target_reason = _rename_target(files, functions, old)
        if target is None:
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + target_reason +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": target_reason[:300]})
            return result
        result["target"] = {"function": old, "path": target["path"], "line": target["node"].lineno}
        result["attempts"] = 1
        edit, info = _try_rename_repair(
            old, target, old, new, files,
            test_command=test_command, work=work, budget=step_budget,
        )
        result["steps"] = info["steps"]
        if edit is None:
            detail = info["reason"]
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        result["evidence"]["rename"] = info.get("rename")
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {old} in {target['path']} with {info['strategy']}.",
            "plan": {"goal": task, "edits": [edit]},
            "strategy": info["strategy"],
            "steps": info["steps"],
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": edit["path"], "status": "planned",
                  "reason": info["strategy"]})
        return result
    shape_kind, shape_reason = _request_task_shape(task, files, functions)
    if shape_kind is not None:
        result["evidence"]["refusal_kind"] = shape_kind
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + shape_reason +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": None,
                  "status": "unsupported", "reason": shape_reason[:300]})
        return result
    if _RENAME_WORD_RE.search(str(task)):
        detail = "rename task wording could not be parsed as 'Rename old() to new().'"
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": None,
                  "status": "unsupported", "reason": detail})
        return result
    membership_negation_task = _membership_negation_request(task)
    if membership_negation_task:
        def refuse_membership_negation(detail):
            result["evidence"]["refusal_kind"] = "membership-negation-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_membership_negation(
                "several functions could match membership-negation repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _membership_negation_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_membership_negation(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_membership_negation_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_membership_negation(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _membership_negation_target(files, functions, evidence_name)
                if target is None:
                    return refuse_membership_negation(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_membership_negation("could not match membership-negation target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _membership_negation_attempt(
            files, target_name, target, explicit=True,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_membership_negation(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = f"{res['from']} -> {res['to']}"
        result["evidence"]["membership_negation"] = _membership_negation_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with membership-negation.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "membership-negation",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "membership-negation"})
        return result
    sort_reverse_task = _sort_reverse_request(task)
    if sort_reverse_task:
        def refuse_sort_reverse(detail):
            result["evidence"]["refusal_kind"] = "sort-reverse-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_sort_reverse(
                "several functions could match sort-reverse repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _sort_reverse_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_sort_reverse(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_sort_reverse_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_sort_reverse(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _sort_reverse_target(files, functions, evidence_name)
                if target is None:
                    return refuse_sort_reverse(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_sort_reverse("could not match sort-reverse target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _sort_reverse_attempt(
            files, target_name, target, explicit=True, task=task,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_sort_reverse(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = f"{res['from']} -> {res['to']}"
        result["evidence"]["sort_reverse"] = _sort_reverse_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with sort-reverse.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "sort-reverse",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "sort-reverse"})
        return result
    string_case_task = _string_case_request(task)
    if string_case_task:
        def refuse_string_case(detail):
            result["evidence"]["refusal_kind"] = "string-case-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_string_case(
                "several functions could match string-case repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _string_case_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_string_case(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_string_case_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_string_case(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _string_case_target(files, functions, evidence_name)
                if target is None:
                    return refuse_string_case(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_string_case("could not match string-case target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _string_case_attempt(
            files, target_name, target, explicit=True,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_string_case(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = f"{res['from']} -> {res['to']}"
        result["evidence"]["string_case"] = _string_case_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with string-case.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "string-case",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "string-case"})
        return result
    string_task = _string_method_request(task)
    string_target = None
    string_name = None
    if string_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match string-method repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "string-method-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _string_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "string-method-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            string_target = target
            string_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_string_method_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "string-method-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _string_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "string-method-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                string_target = target
                string_name = evidence_name
    argument_default_task = (_argument_default_request(task) and not string_task
                             and not _dict_get_default_request(task))
    if argument_default_task:
        def refuse_argument_default(detail):
            result["evidence"]["refusal_kind"] = "argument-default-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_argument_default(
                "several functions could match argument-default repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _argument_default_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_argument_default(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_argument_default_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_argument_default(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _argument_default_target(files, functions, evidence_name)
                if target is None:
                    return refuse_argument_default(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_argument_default("could not match argument-default target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _argument_default_attempt(
            files, target_name, target, explicit=True,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_argument_default(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = (
            f"{res['parameter']}={res['from']} -> {res['parameter']}={res['to']}"
        )
        result["evidence"]["argument_default"] = _argument_default_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with argument-default.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "argument-default",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "argument-default"})
        return result
    slice_task = _slice_boundary_request(task) and not string_task and not argument_default_task
    slice_target = None
    slice_name = None
    if slice_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match slice-boundary repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "slice-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _slice_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "slice-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            slice_target = target
            slice_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_slice_boundary_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "slice-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _slice_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "slice-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                slice_target = target
                slice_name = evidence_name
    accumulator_task = _accumulator_operator_request(task) and not slice_task and not string_task
    accumulator_target = None
    accumulator_name = None
    if accumulator_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match accumulator-operator repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _accumulator_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            accumulator_target = target
            accumulator_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_accumulator_operator_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _accumulator_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                accumulator_target = target
                accumulator_name = evidence_name
    range_task = _range_boundary_request(task) and not accumulator_task and not slice_task and not string_task
    range_target = None
    range_name = None
    if range_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match range-boundary repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "range-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _range_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "range-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            range_target = target
            range_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_range_boundary_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "range-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _range_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "range-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                range_target = target
                range_name = evidence_name
    dict_get_default_task = (_dict_get_default_request(task) and not range_task
                             and not accumulator_task and not slice_task and not string_task)
    dict_get_default_target = None
    dict_get_default_name = None
    if dict_get_default_task:
        def refuse_dict_get_default(detail):
            result["evidence"]["refusal_kind"] = "dict-get-default-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_dict_get_default(
                "several functions could match dict-get-default repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _dict_get_default_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_dict_get_default(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_dict_get_default_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_dict_get_default(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _dict_get_default_target(files, functions, evidence_name)
                if target is None:
                    return refuse_dict_get_default(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_dict_get_default("could not match dict-get-default target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _dict_get_default_attempt(
            files, target_name, target, explicit=True,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_dict_get_default(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = f"{res['from']} -> {res['to']}"
        result["evidence"]["dict_get_default"] = _dict_get_default_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with dict-get-default.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "dict-get-default",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "dict-get-default"})
        return result
    comparison_swap_task = (_comparison_swap_request(task) and not range_task
                            and not accumulator_task and not slice_task and not string_task
                            and not dict_get_default_task)
    comparison_swap_target = None
    comparison_swap_name = None
    if comparison_swap_task:
        def refuse_comparison_swap(detail):
            result["evidence"]["refusal_kind"] = "comparison-swap-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            return refuse_comparison_swap(
                "several functions could match comparison-swap repair: " + ", ".join(explicit_names)
            )
        target = None
        target_name = None
        if len(explicit_names) == 1:
            target, target_reason = _comparison_swap_target(files, functions, explicit_names[0])
            if target is None:
                return refuse_comparison_swap(target_reason)
            target_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_comparison_swap_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                return refuse_comparison_swap(evidence_reason)
            if evidence_name is not None:
                target, target_reason = _comparison_swap_target(files, functions, evidence_name)
                if target is None:
                    return refuse_comparison_swap(target_reason)
                target_name = evidence_name
        if target is None:
            return refuse_comparison_swap("could not match comparison-swap target function in repository")
        result["target"] = {"function": target_name, "path": target["path"],
                            "line": target["node"].lineno}
        result["attempts"] = 1
        attempt = _comparison_swap_attempt(
            files, target_name, target, explicit=True,
            test_command=test_command, work=work,
        )
        if attempt["status"] != "accepted":
            return refuse_comparison_swap(attempt["reason"])
        res = attempt["result"]
        result["evidence"]["expression"] = f"{res['from']} -> {res['to']}"
        result["evidence"]["comparison_swap"] = _comparison_swap_evidence(attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {target_name} in {target['path']} with comparison-swap.",
            "plan": {"goal": task, "edits": [attempt["edit"]]},
            "strategy": "comparison-swap",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": attempt["edit"]["path"],
                  "status": "planned", "reason": "comparison-swap"})
        return result
    comparison_task = (_comparison_boundary_request(task) and not range_task
                       and not accumulator_task and not slice_task and not string_task
                       and not comparison_swap_task and not dict_get_default_task)
    comparison_target = None
    comparison_name = None
    if comparison_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match comparison-boundary repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _comparison_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            comparison_target = target
            comparison_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_comparison_boundary_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _comparison_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                comparison_target = target
                comparison_name = evidence_name
    boolean_task = (_boolean_operator_request(task) and not accumulator_task
                    and not slice_task and not string_task and not comparison_swap_task
                    and not dict_get_default_task)
    boolean_target = None
    boolean_name = None
    if boolean_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match boolean-operator repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "boolean-operator-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _boolean_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            boolean_target = target
            boolean_name = explicit_names[0]
        else:
            evidence_name, evidence_reason = _find_boolean_operator_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _boolean_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                boolean_target = target
                boolean_name = evidence_name
    missing_return_task = _missing_return_request(task)
    missing_target = None
    if missing_return_task:
        explicit_names = _task_function_names(task, files)
        if len(explicit_names) > 1:
            detail = "several functions could match missing-return repair: " + ", ".join(explicit_names)
            result["evidence"]["refusal_kind"] = "missing-return-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None,
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if len(explicit_names) == 1:
            target, target_reason = _missing_return_target(files, functions, explicit_names[0])
            if target is None:
                result["evidence"]["refusal_kind"] = "missing-return-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + target_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": target_reason[:300]})
                return result
            name = explicit_names[0]
            missing_target = target
        else:
            evidence_name, evidence_reason = _find_missing_return_evidence_target(
                files, functions, task, test_command=test_command, work=work,
            )
            if evidence_name is None and evidence_reason:
                result["evidence"]["refusal_kind"] = "missing-return-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + evidence_reason +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": None,
                          "status": "unsupported", "reason": evidence_reason[:300]})
                return result
            if evidence_name is not None:
                target, target_reason = _missing_return_target(files, functions, evidence_name)
                if target is None:
                    result["evidence"]["refusal_kind"] = "missing-return-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + target_reason +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": None,
                              "status": "unsupported", "reason": target_reason[:300]})
                    return result
                name = evidence_name
                missing_target = target
    failure_target_path = None
    if string_target is not None:
        name = string_name
    elif slice_target is not None:
        name = slice_name
    elif accumulator_target is not None:
        name = accumulator_name
    elif range_target is not None:
        name = range_name
    elif boolean_target is not None:
        name = boolean_name
    elif comparison_target is not None:
        name = comparison_name
    elif missing_target is None:
        name, reason = _find_target(functions, task)
        if name is None:
            if test_failure_context is not None:
                name, reason, failure_target_path = _find_target_from_failure(functions, test_failure_context)
            if name is None:
                evidence_name, evidence_reason = _find_evidence_target(
                    functions, files, task, test_command=test_command, work=work,
                )
                if evidence_name is not None:
                    name, reason = evidence_name, ""
                elif evidence_reason:
                    reason = evidence_reason
        if name is None:
            result["summary"] = "Naroth native planner cannot plan this task yet: " + reason + ". Use --task-file PLAN.json for an explicit edit plan."
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": None, "status": "unsupported",
                      "reason": reason[:300]})
            return result
    fallback_target = functions[name][0]
    if failure_target_path:
        for entry in functions[name]:
            if entry.get("path") == failure_target_path:
                fallback_target = entry
                break
    target = (string_target if string_target is not None
              else (slice_target if slice_target is not None
              else (accumulator_target if accumulator_target is not None
                    else (range_target if range_target is not None
                          else (boolean_target if boolean_target is not None
                                else (comparison_target if comparison_target is not None
                                      else (missing_target if missing_target is not None else fallback_target)))))))
    result["target"] = {"function": name, "path": target["path"], "line": target["node"].lineno}
    result["attempts"] = 1
    dedicated_task = (string_task or slice_task or accumulator_task or range_task
                      or comparison_task or comparison_swap_task or boolean_task or missing_return_task
                      or dict_get_default_task)
    if dedicated_task:
        default_attempt = {"status": "not-applicable", "reason": "dedicated task kind"}
    else:
        default_attempt = _argument_default_attempt(
            files, name, target, explicit=False,
            test_command=test_command, work=work,
        )
    if default_attempt["status"] == "accepted":
        res = default_attempt["result"]
        result["evidence"]["expression"] = (
            f"{res['parameter']}={res['from']} -> {res['parameter']}={res['to']}"
        )
        result["evidence"]["argument_default"] = _argument_default_evidence(default_attempt, target)
        result.update({
            "status": "planned",
            "summary": f"Naroth native planner matched function {name} in {target['path']} with argument-default.",
            "plan": {"goal": task, "edits": [default_attempt["edit"]]},
            "strategy": "argument-default",
            "steps": 1,
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": default_attempt["edit"]["path"],
                  "status": "planned", "reason": "argument-default"})
        return result
    if default_attempt["status"] == "refused":
        detail = default_attempt["reason"]
        result["evidence"]["refusal_kind"] = "argument-default-refused"
        result["summary"] = (
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": target["path"],
                  "status": "unsupported", "reason": detail[:300]})
        return result
    params = _simple_params(target["node"])
    if params is None:
        if string_task or string_target is not None:
            result["evidence"]["refusal_kind"] = "string-method-refused"
        if slice_task or slice_target is not None:
            result["evidence"]["refusal_kind"] = "slice-boundary-refused"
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
    if _boolean_operator_request(task) or (
            isinstance(target.get("node"), ast.FunctionDef)
            and any(isinstance(n, ast.Assert) for n in ast.walk(target["node"]))):
        probe = _boolean_operator_structure(target)
        if probe.get("status") == "ok" and probe.get("kind") == "assert":
            repo_examples = _boolean_operator_examples(
                files, name, params, kind="assert",
                test_command=test_command, work=work, issues=repo_issues,
            )
    if _comparison_boundary_request(task) or (
            isinstance(target.get("node"), ast.FunctionDef)
            and any(isinstance(n, ast.Assert) for n in ast.walk(target["node"]))):
        probe = _comparison_boundary_structure(target)
        if probe.get("status") == "ok" and probe.get("kind") == "assert":
            repo_examples = _comparison_boundary_examples(
                files, name, params, kind="assert",
                test_command=test_command, work=work, issues=repo_issues,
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
    failure_examples = _failure_examples(test_failure_context, name, params, issues)
    for args, expected, source in failure_examples.values():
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
        if key not in examples and len(examples) < MAX_EXAMPLES:
            examples[key] = (args, expected, source)
    result["evidence"] = {
        "task_examples": len(task_examples),
        "repository_examples": len(repo_examples),
        "failure_examples": len(failure_examples),
        "steps_scanned": len(files),
        "scan": scan,
    }
    if isinstance(test_failure_context, dict):
        result["evidence"]["failure"] = {
            "test_id": test_failure_context.get("test_id"),
            "failing_assertion": test_failure_context.get("failing_assertion"),
            "error_line": test_failure_context.get("error_line"),
            "example": test_failure_context.get("example"),
        }
    if issues:
        result["evidence"]["example_issues"] = issues[:10]
        if missing_return_task:
            result["evidence"]["refusal_kind"] = "missing-return-refused"
        elif string_task or string_target is not None:
            result["evidence"]["refusal_kind"] = "string-method-refused"
        elif slice_task or slice_target is not None:
            result["evidence"]["refusal_kind"] = "slice-boundary-refused"
        elif accumulator_task or accumulator_target is not None:
            result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
        elif range_task or range_target is not None:
            result["evidence"]["refusal_kind"] = "range-boundary-refused"
        elif dict_get_default_task or dict_get_default_target is not None:
            result["evidence"]["refusal_kind"] = "dict-get-default-refused"
        elif comparison_swap_task or comparison_swap_target is not None:
            result["evidence"]["refusal_kind"] = "comparison-swap-refused"
        elif comparison_task or comparison_target is not None:
            result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
        elif boolean_task or boolean_target is not None:
            result["evidence"]["refusal_kind"] = "boolean-operator-refused"
        detail = "; ".join(issues[:3])
        if missing_return_task and any("conflicting examples" in item for item in issues):
            detail = "ambiguous expected return value: " + detail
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
    string_edit = None
    string_structure = None
    string_info = None
    string_domain = False
    slice_edit = None
    slice_structure = None
    slice_info = None
    slice_domain = False
    accumulator_edit = None
    accumulator_structure = None
    accumulator_info = None
    accumulator_domain = False
    range_edit = None
    range_structure = None
    range_info = None
    range_overlap = missing_return_task or missing_target is not None or _looks_like_missing_return(target)
    if params is not None and (string_task or (
            not slice_task and not accumulator_task and not boolean_task and not comparison_task and not range_task and not range_overlap)):
        string_structure = _string_method_structure(target)
        if string_task and string_structure["status"] != "ok":
            detail = (string_structure["reason"] if string_structure["status"] == "refused"
                      else "no single supported string method call in target function; refusing string-method repair")
            result["evidence"]["refusal_kind"] = "string-method-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if string_structure["status"] == "ok":
            string_domain = True
            string_info = _string_method_evaluate(string_structure, examples, explicit=string_task)
            if string_info["status"] == "refused":
                detail = string_info["reason"]
                result["evidence"]["refusal_kind"] = "string-method-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if string_info["status"] == "accepted":
                string_edit = _string_method_edit(target, string_structure, string_info["to_method"])
                if string_edit is None:
                    detail = "could not build a unique string-method edit; refusing string-method repair"
                    result["evidence"]["refusal_kind"] = "string-method-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
    if params is not None and not string_domain and (slice_task or (
            not accumulator_task and not boolean_task and not comparison_task and not range_task and not range_overlap)):
        slice_structure = _slice_boundary_structure(target)
        if slice_task and slice_structure["status"] != "ok":
            detail = (slice_structure["reason"] if slice_structure["status"] == "refused"
                      else "no single supported slice expression in target function; refusing slice-boundary repair")
            result["evidence"]["refusal_kind"] = "slice-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if slice_structure["status"] == "ok":
            slice_domain = True
            slice_info = _slice_boundary_evaluate(slice_structure, examples, explicit=slice_task)
            if slice_info["status"] == "refused":
                detail = slice_info["reason"]
                result["evidence"]["refusal_kind"] = "slice-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if slice_info["status"] == "accepted":
                slice_edit = _slice_boundary_edit(target, slice_structure, slice_info["to_offset"])
                if slice_edit is None:
                    detail = "could not build a unique slice-boundary edit; refusing slice-boundary repair"
                    result["evidence"]["refusal_kind"] = "slice-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
    if params is not None and not string_domain and not slice_domain and (accumulator_task or (
            not boolean_task and not comparison_task and not range_task and not range_overlap)):
        accumulator_structure = _accumulator_operator_structure(target)
        if accumulator_task and accumulator_structure["status"] != "ok":
            detail = (accumulator_structure["reason"] if accumulator_structure["status"] == "refused"
                      else "no single supported accumulator loop in target function; refusing accumulator-operator repair")
            result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if accumulator_structure["status"] == "ok":
            accumulator_domain = True
            accumulator_info = _accumulator_operator_evaluate(
                accumulator_structure, examples, explicit=accumulator_task,
            )
            if accumulator_info["status"] == "refused":
                detail = accumulator_info["reason"]
                result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if accumulator_info["status"] == "accepted":
                accumulator_edit = _accumulator_operator_edit(target, accumulator_structure)
                if accumulator_edit is None:
                    detail = "could not build a unique accumulator-operator edit; refusing accumulator-operator repair"
                    result["evidence"]["refusal_kind"] = "accumulator-operator-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
    if params is not None and not string_domain and not slice_domain and not accumulator_domain and (range_task or (
            not boolean_task and not comparison_task and not range_overlap)):
        range_structure = _range_boundary_structure(target)
        if range_task and range_structure["status"] != "ok":
            detail = (range_structure["reason"] if range_structure["status"] == "refused"
                      else "no single supported range loop in target function; refusing range-boundary repair")
            result["evidence"]["refusal_kind"] = "range-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if range_structure["status"] == "refused":
            detail = range_structure["reason"]
            result["evidence"]["refusal_kind"] = "range-boundary-refused"
            result["summary"] = (
                "Naroth native planner cannot plan this task yet: " + detail +
                ". Use --task-file PLAN.json for an explicit edit plan."
            )
            if emit:
                emit({"round": 1, "tool": "native_planner", "path": target["path"],
                      "status": "unsupported", "reason": detail[:300]})
            return result
        if range_structure["status"] == "ok":
            range_info = _range_boundary_evaluate(range_structure, examples, explicit=range_task)
            if range_info["status"] == "refused":
                detail = range_info["reason"]
                result["evidence"]["refusal_kind"] = "range-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if range_info["status"] == "accepted":
                range_edit = _range_boundary_edit(target, range_structure)
                if range_edit is None:
                    detail = "could not build a unique range-boundary edit; refusing range-boundary repair"
                    result["evidence"]["refusal_kind"] = "range-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
    range_domain = range_edit is not None or (
        range_structure is not None and range_structure["status"] == "ok"
    )
    boolean_edit = None
    boolean_structure = None
    boolean_info = None
    comparison_edit = None
    comparison_structure = None
    comparison_info = None
    if params is not None and not string_domain and not slice_domain and not accumulator_domain and not range_domain and (boolean_task or comparison_task or not _looks_like_missing_return(target)):
        boolean_domain = False
        if not comparison_task:
            boolean_structure = _boolean_operator_structure(target)
            if boolean_structure["status"] == "refused":
                detail = boolean_structure["reason"]
                result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if boolean_task and boolean_structure["status"] != "ok":
                detail = "no single boolean operator in target function; refusing boolean-operator repair"
                result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if boolean_structure["status"] == "ok":
                boolean_domain = True
                boolean_info = _boolean_operator_evaluate(
                    boolean_structure, examples, explicit=boolean_task,
                )
                if boolean_info["status"] == "refused":
                    detail = boolean_info["reason"]
                    result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
                if boolean_info["status"] == "accepted":
                    boolean_edit = _boolean_operator_edit(target, boolean_structure)
                    if boolean_edit is None:
                        detail = "could not build a unique boolean-operator edit; refusing boolean-operator repair"
                        result["evidence"]["refusal_kind"] = "boolean-operator-refused"
                        result["summary"] = (
                            "Naroth native planner cannot plan this task yet: " + detail +
                            ". Use --task-file PLAN.json for an explicit edit plan."
                        )
                        if emit:
                            emit({"round": 1, "tool": "native_planner", "path": target["path"],
                                  "status": "unsupported", "reason": detail[:300]})
                        return result
        if comparison_task or (not boolean_domain and (boolean_structure is None or boolean_structure["status"] == "not-boolean")):
            comparison_structure = _comparison_boundary_structure(target)
            if comparison_structure["status"] == "refused":
                detail = comparison_structure["reason"]
                result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if comparison_task and comparison_structure["status"] != "ok":
                detail = comparison_structure.get("reason") or (
                    "no single comparison boundary in target function; refusing comparison-boundary repair"
                )
                result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                result["summary"] = (
                    "Naroth native planner cannot plan this task yet: " + detail +
                    ". Use --task-file PLAN.json for an explicit edit plan."
                )
                if emit:
                    emit({"round": 1, "tool": "native_planner", "path": target["path"],
                          "status": "unsupported", "reason": detail[:300]})
                return result
            if comparison_structure["status"] == "ok":
                comparison_info = _comparison_boundary_evaluate(
                    comparison_structure, examples, explicit=comparison_task,
                )
                if comparison_info["status"] == "refused":
                    detail = comparison_info["reason"]
                    result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
                    result["summary"] = (
                        "Naroth native planner cannot plan this task yet: " + detail +
                        ". Use --task-file PLAN.json for an explicit edit plan."
                    )
                    if emit:
                        emit({"round": 1, "tool": "native_planner", "path": target["path"],
                              "status": "unsupported", "reason": detail[:300]})
                    return result
                if comparison_info["status"] == "accepted":
                    comparison_edit = _comparison_boundary_edit(target, comparison_structure)
                    if comparison_edit is None:
                        detail = "could not build a unique comparison-boundary edit; refusing comparison-boundary repair"
                        result["evidence"]["refusal_kind"] = "comparison-boundary-refused"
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
    if string_edit is not None:
        edit = string_edit
        strategy = "string-method"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{string_info['from']} -> {string_info['to']}"
        )
        result["evidence"]["string_method"] = {
            "from": string_info["from"],
            "to": string_info["to"],
            "method": string_info["method"],
            "to_method": string_info["to_method"],
            "parameter": string_info["parameter"],
            "examples": string_info["examples"],
            "controls": sum(1 for item in string_info["examples"] if item["control"]),
            "path": target["path"],
            "verified": True,
        }
    if edit is None and slice_edit is not None:
        edit = slice_edit
        strategy = "slice-boundary"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{slice_info['from']} -> {slice_info['to']}"
        )
        result["evidence"]["slice_boundary"] = {
            "kind": slice_info["kind"],
            "from": slice_info["from"],
            "to": slice_info["to"],
            "offset": slice_info["offset"],
            "to_offset": slice_info["to_offset"],
            "sequence_parameter": slice_info["sequence_parameter"],
            "parameter": slice_info["parameter"],
            "examples": slice_info["examples"],
            "controls": sum(1 for item in slice_info["examples"] if item["control"]),
            "path": target["path"],
            "verified": True,
        }
    if edit is None and accumulator_edit is not None:
        edit = accumulator_edit
        strategy = "accumulator-operator"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{accumulator_info['from']} -> {accumulator_info['to']}"
        )
        result["evidence"]["accumulator"] = {
            "from": accumulator_info["from"],
            "to": accumulator_info["to"],
            "kind": accumulator_info["kind"],
            "accumulator": accumulator_info["accumulator"],
            "loop_target": accumulator_info["loop_target"],
            "parameter": accumulator_info["parameter"],
            "examples": accumulator_info["examples"],
            "controls": sum(1 for item in accumulator_info["examples"] if item["control"]),
            "path": target["path"],
            "verified": True,
        }
    if edit is None and range_edit is not None:
        edit = range_edit
        strategy = "range-boundary"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{range_info['from']} -> {range_info['to']}"
        )
        result["evidence"]["range_boundary"] = {
            "kind": range_info["kind"],
            "from": range_info["from"],
            "to": range_info["to"],
            "parameter": range_info["parameter"],
            "examples": range_info["examples"],
            "controls": sum(1 for item in range_info["examples"] if item["control"]),
            "path": target["path"],
            "verified": True,
        }
    if edit is None and boolean_edit is not None:
        edit = boolean_edit
        strategy = "boolean-operator"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{boolean_info['from']} -> {boolean_info['to']}"
        )
        result["evidence"]["boolean"] = {
            "kind": boolean_info["kind"],
            "from": boolean_info["from"],
            "to": boolean_info["to"],
            "examples": boolean_info["examples"],
            "branches": boolean_info["branches"],
            "path": target["path"],
            "verified": True,
        }
    if edit is None and comparison_edit is not None:
        edit = comparison_edit
        strategy = "comparison-boundary"
        spent = 1
        result["steps"] = spent
        result["evidence"]["expression"] = (
            f"{comparison_info['from']} -> {comparison_info['to']}"
        )
        result["evidence"]["comparison"] = {
            "kind": comparison_info["kind"],
            "from": comparison_info["from"],
            "to": comparison_info["to"],
            "boundary": comparison_info["boundary"],
            "examples": comparison_info["examples"],
            "neighbors": comparison_info["neighbors"],
            "path": target["path"],
            "verified": True,
        }
    if edit is None and _import_request(task) is not None:
        edit, info = _try_import_repair(name, target, task, max(0, step_budget - spent))
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["import"] = info.get("import")
    if edit is None and _helper_add_delta(task) is not None:
        edit, info = _try_helper_repair(name, target, task, examples, max(0, step_budget - spent))
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["helper"] = info.get("helper")
            result["evidence"]["examples"] = [
                {"args": list(args), "expected": expected, "source": source}
                for args, expected, source in list(examples.values())[:MAX_EXAMPLES]
            ]
    missing_return_attempted = False
    if edit is None and _wants_zero_guard(task):
        edit, info = _try_guard_repair(
            name, target, task, files,
            test_command=test_command, work=work, budget=max(0, step_budget - spent),
        )
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["guard"] = info.get("guard")
    if edit is None and (missing_return_task or _looks_like_missing_return(target)):
        missing_return_attempted = True
        edit, info = _try_missing_return(
            name, target, task, examples, max(0, step_budget - spent),
        )
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["expression"] = info.get("expression")
            result["evidence"]["missing_return"] = info.get("missing_return")
    if edit is None and examples and _simple_return(target)[0] is None:
        edit, info = _try_empty_input_guard(name, target, examples, max(0, step_budget - spent))
        spent = min(step_budget, spent + info["steps"])
        reasons.append(info["reason"])
        result["steps"] = spent
        if edit is not None:
            strategy = info["strategy"]
            result["evidence"]["expression"] = info.get("expression")
            result["evidence"]["empty_input_guard"] = info.get("guard")
    if edit is None and examples:
        edit, info = _try_example_repair(name, target, examples, max(0, step_budget - spent), task)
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
        if missing_return_attempted:
            result["evidence"]["refusal_kind"] = "missing-return-refused"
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


# Negative-index-slice pass: wrap public entry points at module end so earlier
# planner source lines and their mutation cells remain unchanged.
from . import negative_index_slice as _negative_index_slice

_original_plan = plan
_original_discover = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _negative_index_slice.request(task):
        return _negative_index_slice.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
    return _original_plan(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    return _negative_index_slice.discover(work, test_command=test_command)


# String-prefix-suffix pass: wrap public entry points at module end so earlier
# planner source lines and their mutation cells remain unchanged.
from . import string_prefix_suffix as _string_prefix_suffix

_previous_plan_sp = plan
_previous_discover_sp = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _string_prefix_suffix.request(task):
        return _string_prefix_suffix.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
    return _previous_plan_sp(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    base = _previous_discover_sp(work, test_command=test_command)
    return _string_prefix_suffix.discover(
        work, test_command=test_command, result=base,
    )


# Missing-return pass: wrap public entry points at module end so earlier
# planner source lines and their mutation cells remain unchanged.
from . import missing_return_repair as _missing_return_repair

_previous_plan_mr = plan
_previous_discover_mr = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _missing_return_repair.request(task):
        outcome = _missing_return_repair.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
        if outcome is not None:
            return outcome
        result = _previous_plan_mr(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command, test_failure_context=test_failure_context,
        )
        if (isinstance(result, dict) and result.get("status") == "unsupported"
                and isinstance(result.get("evidence"), dict)
                and result["evidence"].get("refusal_kind") == "missing-return-refused"
                and "intent cannot be shown" not in str(result.get("summary", ""))):
            result["summary"] = (
                str(result.get("summary", ""))
                + " intent cannot be shown: expected return value is not clear."
            )
        return result
    return _previous_plan_mr(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    base = _previous_discover_mr(work, test_command=test_command)
    return _missing_return_repair.discover(
        work, test_command=test_command, result=base,
    )


# Dict-key-missing pass: wrap public entry points at module end so earlier
# planner source lines and their mutation cells remain unchanged.
from . import dict_key_missing as _dict_key_missing

_previous_plan_dk = plan
_previous_discover_dk = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _dict_key_missing.request(task):
        outcome = _dict_key_missing.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
        if outcome is not None:
            return outcome
        result = _previous_plan_dk(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command, test_failure_context=test_failure_context,
        )
        if (isinstance(result, dict) and result.get("status") == "unsupported"
                and isinstance(result.get("evidence"), dict)
                and result["evidence"].get("refusal_kind") == "dict-key-missing-refused"
                and "intent cannot be shown" not in str(result.get("summary", ""))):
            result["summary"] = (
                str(result.get("summary", ""))
                + " intent cannot be shown: expected default value is not clear."
            )
        return result
    return _previous_plan_dk(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    base = _previous_discover_dk(work, test_command=test_command)
    return _dict_key_missing.discover(
        work, test_command=test_command, result=base,
    )


# Off-by-one pass: wrap public entry points at module end so earlier planner
# source lines and their mutation cells remain unchanged.
from . import off_by_one as _off_by_one

_previous_plan_oo = plan
_previous_discover_oo = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _off_by_one.request(task):
        outcome = _off_by_one.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
        if outcome is not None:
            return outcome
        result = _previous_plan_oo(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command, test_failure_context=test_failure_context,
        )
        if (isinstance(result, dict) and result.get("status") == "unsupported"
                and isinstance(result.get("evidence"), dict)
                and result["evidence"].get("refusal_kind") == "off-by-one-refused"
                and "intent cannot be shown" not in str(result.get("summary", ""))):
            result["summary"] = (
                str(result.get("summary", ""))
                + " intent cannot be shown: expected boundary is not clear."
            )
        return result
    return _previous_plan_oo(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    base = _previous_discover_oo(work, test_command=test_command)
    return _off_by_one.discover(
        work, test_command=test_command, result=base,
    )


# Mutable-default-argument pass: route only tasks that name a mutable default
# or a default parameter; old default-value tasks stay with the earlier slice,
# and earlier source lines and their mutation cells remain unchanged.
from . import mutable_default_argument as _mutable_default

_previous_plan_md = plan
_previous_discover_md = discover


def plan(work, task, *, step_budget=8, retry_budget=1, emit=None, test_command=None,
         test_failure_context=None):
    if _mutable_default.request(task):
        outcome = _mutable_default.plan(
            work, task, step_budget=step_budget, retry_budget=retry_budget,
            emit=emit, test_command=test_command,
        )
        if outcome is not None:
            if (isinstance(outcome, dict) and outcome.get("status") == "unsupported"
                    and isinstance(outcome.get("evidence"), dict)
                    and outcome["evidence"].get("refusal_kind") == "mutable-default-refused"
                    and "intent cannot be shown" not in str(outcome.get("summary", ""))):
                outcome["summary"] = (
                    str(outcome.get("summary", ""))
                    + " intent cannot be shown: expected default repair is not clear."
                )
            return outcome
    return _previous_plan_md(
        work, task, step_budget=step_budget, retry_budget=retry_budget,
        emit=emit, test_command=test_command, test_failure_context=test_failure_context,
    )


def discover(work, *, test_command=None):
    with probe_skips.capture() as skipped:
        base = _previous_discover_md(work, test_command=test_command)
        result = _mutable_default.discover(
            work, test_command=test_command, result=base,
        )
    scan = result.get("scan") or {}
    verified_targets = {
        (str(defect.get("path")), str(defect.get("function")))
        for defect in result.get("defects") or []
        if defect.get("path") and defect.get("function")
    }
    visible_skips = [
        item for item in skipped["items"]
        if item["step"] != "native-planner expression"
        or (item["path"], item["function"]) not in verified_targets
    ]
    if visible_skips:
        scan["probe_skipped_count"] = len(visible_skips)
        scan["probe_skips"] = visible_skips[:40]
        scan["incomplete"] = True
    result["scan"] = scan
    result["scan_incomplete"] = bool(scan.get("incomplete"))
    return result
