"""Experimental discovery path: failing test -> target -> assertion example -> plan.

This module is a prototype. The normal CLI path does not call it.
It runs the configured test command in a disposable copy, parses the first
unittest or pytest-style failure, asks the existing native planner for a plan
with that failure context, applies a validated edit to its working copy, and
runs the tests again.
"""
from __future__ import annotations

import ast
import difflib
from pathlib import Path
import re
import shutil
import tempfile

from . import core, levels, native_planner, runner

_HEADER_RE = re.compile(r"^(FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)\s*$")
_FRAME_RE = re.compile(r'^\s*File "([^"]+)", line (\d+), in ([^\s]+)\s*$')
_PYTEST_HEADER_RE = re.compile(r"^_{3,}\s+(.+?)\s+_{3,}\s*$")
_PYTEST_FRAME_RE = re.compile(r'^(?P<path>[^\s:][^:]*\.py):(?P<line>\d+):(?:\s+in\s+(?P<func>[^\s]+))?\s*$')
_ERROR_RE = re.compile(r"^(?P<kind>[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Failure)):\s*(?P<text>.*)$")
_ASSERT_NAMES = {
    "assertEqual", "assertTrue", "assertFalse", "assertIs", "assertIsNone",
    "assertIsNotNone", "assertRaises", "raises", "assertIn", "assertAlmostEqual",
}


def _is_test_path(path: str) -> bool:
    parts = path.replace("\\", "/").split("/")
    base = parts[-1]
    return (
        base.startswith("test_") and base.endswith(".py")
        or base.endswith("_test.py")
        or any(part in ("tests", "test") for part in parts[:-1])
    )


def _relative(path: str, work: Path) -> str | None:
    work = Path(work).resolve()
    raw = Path(path)
    if not raw.is_absolute():
        try:
            return (work / raw).resolve().relative_to(work).as_posix()
        except (OSError, ValueError):
            pass
    try:
        return raw.resolve().relative_to(work).as_posix()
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
    if type(value) in (bool, int, str, type(None), list, tuple):
        return value, True
    return None, False


def _call_example(node, path: str, line: int):
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        name = node.func.id
    elif isinstance(node.func, ast.Attribute):
        name = node.func.attr
    else:
        return None
    if name == "assertEqual" and len(node.args) == 2 and not node.keywords:
        pairs = ((node.args[0], node.args[1]), (node.args[1], node.args[0]))
    elif name in ("assertTrue", "assertFalse") and len(node.args) == 1 and not node.keywords:
        pairs = ((node.args[0], None),)
    else:
        return None
    for call_node, expected_node in pairs:
        if not isinstance(call_node, ast.Call) or not isinstance(call_node.func, ast.Name):
            continue
        if call_node.keywords or any(isinstance(arg, ast.Starred) for arg in call_node.args):
            continue
        args = []
        ok = True
        for arg in call_node.args:
            value, good = _literal(arg)
            if not good:
                ok = False
                break
            args.append(value)
        if not ok:
            continue
        if expected_node is None:
            expected = name == "assertTrue"
        else:
            expected, good = _literal(expected_node)
            if not good:
                continue
        return {
            "function": call_node.func.id,
            "args": args,
            "expected": expected,
            "source": f"failure:{path}:{line}",
            "assertion": ast.unparse(node),
        }
    return None


def _test_import_map(test_path: Path, work: Path) -> dict:
    try:
        tree = ast.parse(test_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return {}
    imports = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
            continue
        relative = node.module.replace(".", "/") + ".py"
        if not (Path(work) / relative).is_file():
            continue
        for alias in node.names:
            if alias.name != "*":
                imports[alias.asname or alias.name] = relative
    return imports


def _assertion_calls(node, imports: dict) -> list[dict]:
    calls = []
    seen = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        if isinstance(child.func, ast.Name):
            name = child.func.id
        elif isinstance(child.func, ast.Attribute):
            name = child.func.attr
        else:
            continue
        if name in _ASSERT_NAMES:
            continue
        item = {"function": name, "module_path": imports.get(name)}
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
        if name not in ("assertRaises", "raises"):
            continue
        exception = "Exception"
        if expr.args and isinstance(expr.args[0], ast.Name):
            exception = expr.args[0].id
        return exception
    return None


def _method_nodes(tree, method: str, frame_line: int):
    methods = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == method
        and node.lineno <= frame_line <= (node.end_lineno or node.lineno)
    ]
    if not methods:
        methods = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == method]
    return methods


def _test_method_assertion(test_path: Path, method: str, frame_line: int, work: Path):
    try:
        text = test_path.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return None, [], None, {}
    imports = _test_import_map(test_path, work)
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
            return None, calls, ast.unparse(node), {
                "exception_expectation": {
                    "exception": exception,
                    "raised": False,
                    "source": f"failure:{test_path.name}:{getattr(node, 'lineno', frame_line)}",
                },
            }
        example = None
        if isinstance(node, ast.Assert):
            inner = node.test
            if isinstance(inner, ast.Compare) and len(inner.ops) == 1 and isinstance(inner.ops[0], ast.Eq) and len(inner.comparators) == 1:
                fake = ast.Call(func=ast.Name(id="assertEqual", ctx=ast.Load()), args=[inner.left, inner.comparators[0]], keywords=[])
                example = _call_example(fake, method, getattr(node, "lineno", frame_line))
            elif isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name):
                fake = ast.Call(func=ast.Name(id="assertTrue", ctx=ast.Load()), args=[inner], keywords=[])
                example = _call_example(fake, method, getattr(node, "lineno", frame_line))
        else:
            example = _call_example(node, method, getattr(node, "lineno", frame_line))
        if example:
            example["assertion"] = ast.unparse(node)
            example["module_path"] = imports.get(example["function"])
            return example, calls, example["assertion"], {}
    return None, all_calls, ast.unparse(assertions[0]), {"non_literal_assertion": True}


def _helper_call_example(test_path: Path, method: str, frame_line: int, work: Path):
    """Trace a test-local check(actual, expected) helper call at the failing line."""
    try:
        tree = ast.parse(test_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return None, [], None, {}
    imports = _test_import_map(test_path, work)
    methods = _method_nodes(tree, method, frame_line)
    if not methods:
        return None, [], None, {}
    method_node = min(methods, key=lambda node: node.lineno)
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
    if len(helpers) != 1:
        return None, [], None, {}
    helper = helpers[0]
    params = [arg.arg for arg in helper.args.args]
    if len(params) != 2:
        return None, [], None, {}
    has_failure = any(isinstance(node, (ast.Assert, ast.Raise)) for node in ast.walk(helper))
    compared = set()
    for node in ast.walk(helper):
        if isinstance(node, ast.Compare):
            for item in [node.left, *node.comparators]:
                if isinstance(item, ast.Name) and item.id in params:
                    compared.add(item.id)
        elif isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
            for item in [node.test.left, *node.test.comparators]:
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
        value, good = _literal(arg)
        if not good:
            return None, [], None, {"non_literal_assertion": True}
        args.append(value)
    expected, good = _literal(expected_node)
    if not good:
        return None, [], None, {"non_literal_assertion": True}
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
    if test_frame is not None:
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
    target_candidates = []
    for frame in reversed(frames):
        if not frame["path"] or frame["test"]:
            continue
        target_candidates.append({"function": frame["function"], "path": frame["path"], "line": frame["line"]})
    example = _propagate_example(example, target_candidates, work)
    refusal_reason = None
    if example is None:
        expectation = meta.get("exception_expectation")
        if isinstance(expectation, dict):
            refusal_reason = (
                f"test expects {expectation.get('exception') or 'an exception'} but the failing call "
                "returned without raising; plain-prompt planner has no supported raise/exception edit strategy"
            )
        elif meta.get("non_literal_assertion") or assertion_calls:
            refusal_reason = (
                "failing assertion does not expose a direct literal expected value; "
                "expected value is computed, aggregated, or indirect; refusing to guess an oracle"
            )
        else:
            refusal_reason = "failing assertion could not be reduced to a bounded call with a literal expected value"
    return {
        "kind": kind,
        "test_method": method,
        "test_id": test_id,
        "frames": [
            {"path": frame["path"], "line": frame["line"], "function": frame["function"], "test": frame["test"]}
            for frame in frames
        ],
        "failing_assertion": failing_assertion,
        "error_line": error_line,
        "example": example,
        "assertion_calls": assertion_calls,
        "target_candidates": target_candidates,
        "exception_expectation": meta.get("exception_expectation"),
        "refusal_reason": refusal_reason,
    }


def _parse_unittest_failure(output: str, work: Path) -> dict | None:
    lines = output.splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith("=" * 10)]
    blocks = []
    for start in starts:
        if start + 1 >= len(lines):
            continue
        header = _HEADER_RE.match(lines[start + 1].strip())
        if not header:
            continue
        end = len(lines)
        for index in range(start + 2, len(lines)):
            if lines[index].startswith("=" * 10) or lines[index].startswith("-" * 10) and index > start + 2 and re.match(r"^(FAIL|ERROR):", lines[index + 1].strip() if index + 1 < len(lines) else ""):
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
        match = _FRAME_RE.match(raw)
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
        elif stripped.startswith(("AssertionError:", "ValueError:", "TypeError:", "IndexError:")) and error_line is None:
            error_line = stripped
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


def parse_unittest_failure(output: str, work: Path) -> dict | None:
    """Parse the first unittest FAIL/ERROR block or pytest-style failure block."""
    parsed = _parse_unittest_failure(output, work)
    if parsed is not None:
        return parsed
    return _parse_pytest_failure(output, work)


def run_discovery_task(repo_path, *, task: str, allow_tests: bool = True,
                       full_access: bool = True, level: str = "MAX",
                       test_timeout: int = 120) -> dict:
    """Run one plain prompt through the experimental discovery path."""
    if task is None or not str(task).strip():
        raise ValueError("task must be nonempty text")
    target = core.resolve_repo(repo_path)
    config = core.load_config(target)
    spec = levels.get_level(level)
    budgets = levels.resolve_budgets(spec.name, test_timeout=test_timeout)
    selection = runner.choose_runner(
        allow_tests, config["docker_image"], full_access=full_access, root_requested=False,
    )
    temp_root = Path(tempfile.mkdtemp(prefix="naroth-discovery-"))
    work = temp_root / "repo"
    run_dir = temp_root / "run"
    run_dir.mkdir()
    try:
        shutil.copytree(target, work, symlinks=True)
        baseline = core._run_phase_tests(
            work, run_dir, selection, config["test"], budgets["test_timeout"], "baseline", "baseline",
        )
        if baseline.get("status") == "passed":
            return {
                "status": "no_defect",
                "exit_code": core.EXIT_PASSED,
                "task": str(task).strip(),
                "repo": str(target),
                "planner": {
                    "status": "not_run",
                    "summary": "configured tests passed; no failing test to discover a target from",
                    "strategy": None,
                    "steps": 0,
                    "attempts": 0,
                    "target": None,
                    "evidence": {},
                },
                "failure": None,
                "tests": {"baseline": baseline, "after": {"status": "not_run"}},
                "changed_files": [],
                "diff": "",
            }
        failure = parse_unittest_failure(str(baseline.get("output") or ""), work)
        if isinstance(failure, dict) and failure.get("refusal_reason"):
            return {
                "status": "refused",
                "exit_code": core.EXIT_FAILED,
                "task": str(task).strip(),
                "repo": str(target),
                "error": failure["refusal_reason"],
                "planner": {
                    "status": "refused",
                    "summary": failure["refusal_reason"],
                    "strategy": None,
                    "steps": 0,
                    "attempts": 0,
                    "target": None,
                    "evidence": {},
                },
                "failure": failure,
                "tests": {"baseline": baseline, "after": {"status": "not_run"}},
                "changed_files": [],
                "diff": "",
            }
        planner = native_planner.plan(
            work, str(task).strip(), step_budget=budgets["step_budget"],
            retry_budget=spec.retry_budget, test_command=config["test"],
            test_failure_context=failure,
        )
        report = {
            "status": "planner_failed" if planner.get("plan") is None else "planned",
            "exit_code": None,
            "task": str(task).strip(),
            "repo": str(target),
            "planner": {
                "status": planner.get("status"),
                "summary": planner.get("summary"),
                "strategy": planner.get("strategy"),
                "steps": planner.get("steps", 0),
                "attempts": planner.get("attempts", 0),
                "target": planner.get("target"),
                "evidence": planner.get("evidence", {}),
            },
            "failure": failure,
            "tests": {"baseline": baseline, "after": {"status": "not_run"}},
            "changed_files": [],
            "diff": "",
        }
        if planner.get("plan") is None:
            report["exit_code"] = core.EXIT_FAILED
            return report
        try:
            staged, changed, outside_staged, outside_changed = core._validate_plan_edits(
                work, planner["plan"], full_access=False, original_repo=target,
            )
            if outside_changed:
                raise core.CliError("prototype does not apply outside changes")
            diffs = []
            for name in changed:
                before = Path(work, name).read_text(encoding="utf-8")
                diffs.extend(difflib.unified_diff(
                    before.splitlines(keepends=True),
                    staged[name]["text"].splitlines(keepends=True),
                    fromfile="a/" + name, tofile="b/" + name,
                ))
            core._write_plan_edits(work, staged, changed, outside_staged=outside_staged, outside_changed=outside_changed)
        except core.CliError as exc:
            report["status"] = "task_rejected"
            report["exit_code"] = core.EXIT_FAILED
            report["error"] = str(exc)
            return report
        after = core._run_phase_tests(
            work, run_dir, selection, config["test"], budgets["test_timeout"], "after", "after",
        )
        report["tests"]["after"] = after
        report["changed_files"] = changed
        report["diff"] = "".join(diffs)
        if after.get("status") == "passed":
            report["status"] = "passed"
            report["exit_code"] = core.EXIT_PASSED
        else:
            report["status"] = "tests_failed"
            report["exit_code"] = core.EXIT_FAILED
        return report
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
