"""Bounded negative-index and negative-slice repair planner.

Handles only one-step changes of a negative index, a ``len(x) - k`` index or
bound, or a slice start/stop/step bound.  It never executes repository code:
candidate expressions are evaluated with code_gate69 and a small bounded
statement interpreter.  Unsupported cases refuse with a distinct
``negative-index-slice-refused`` reason.
"""
from __future__ import annotations

import ast
import copy
import itertools
from pathlib import Path
import re

import code_gate69

from . import repo
from .config import CliError

_TASK_RE = re.compile(
    r"(?:\bnegative[\s-]+(?:index|indices|slice|bound|step)\b"
    r"|\bnegative[\s-]+index[\s-]+slice\b"
    r"|\bindex\s+from\s+the\s+end\b"
    r"|\boff[\s-]+by[\s-]+one\s+(?:negative|slice)\b"
    r"|\bslice\s+(?:start|stop|step|bound|index)\b)",
    re.I,
)
_REFUSAL_KIND = "negative-index-slice-refused"
_TASK_FILES = ("TASK.md", "TASK.txt")


def request(task: str) -> bool:
    return bool(_TASK_RE.search(str(task or "")))


def _refuse(reason: str) -> dict:
    return {"status": "refused", "reason": reason}


def _not_applicable() -> dict:
    return {"status": "not-applicable", "reason": ""}


def _is_int_literal(node, *, negative: bool = False):
    if not negative and isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (negative and isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) is int):
        return -node.operand.value
    return None


def _safe_len_call(node) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "len"
        and not node.keywords
        and len(node.args) == 1
        and isinstance(node.args[0], (ast.Name, ast.List, ast.Tuple))
    )


def _len_minus(node):
    if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub)
            and _safe_len_call(node.left)
            and isinstance(node.left.args[0], ast.Name)
            and isinstance(node.right, ast.Constant)
            and type(node.right.value) is int
            and node.right.value >= 0):
        return node.left.args[0].id, node.right.value
    return None


def _calls_side_effect(func) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and not _safe_len_call(node):
            return True
    return False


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
            if isinstance(node.op, ast.Add):
                deltas.append(1)
            elif isinstance(node.op, ast.Sub):
                deltas.append(-1)
            else:
                deltas.append(0)
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name
              and isinstance(node.value, ast.BinOp)):
            value = node.value
            if isinstance(value.op, ast.Add):
                if isinstance(value.left, ast.Name) and value.left.id == name:
                    deltas.append(1 if isinstance(value.right, ast.Constant) else 0)
                elif isinstance(value.right, ast.Name) and value.right.id == name:
                    deltas.append(1 if isinstance(value.left, ast.Constant) else 0)
                else:
                    deltas.append(0)
            elif isinstance(value.op, ast.Sub):
                if isinstance(value.left, ast.Name) and value.left.id == name:
                    deltas.append(-1 if isinstance(value.right, ast.Constant) else 0)
                elif isinstance(value.right, ast.Name) and value.right.id == name:
                    deltas.append(1 if isinstance(value.left, ast.Constant) else 0)
                else:
                    deltas.append(0)
            else:
                deltas.append(0)
    return deltas


def _loop_unsafe(func) -> bool:
    for loop in ast.walk(func):
        if not isinstance(loop, ast.While):
            continue
        body_has_return = any(isinstance(n, ast.Return) for n in ast.walk(ast.Module(body=loop.body, type_ignores=[])))
        test = loop.test
        if isinstance(test, ast.Constant):
            if test.value and not body_has_return:
                return True
            continue
        if isinstance(test, ast.Name):
            deltas = _assignment_deltas(loop.body, test.id)
            if body_has_return and not deltas:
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
            return False, "unsupported expression statement; refusing negative-index-slice repair"
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return False, "unsupported assignment target; refusing negative-index-slice repair"
            continue
        if isinstance(stmt, ast.AugAssign):
            if not isinstance(stmt.target, ast.Name):
                return False, "unsupported augmented assignment; refusing negative-index-slice repair"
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
                return False, "while-else control flow is not supported; refusing negative-index-slice repair"
            ok, reason = _valid_statements(stmt.body)
            if not ok:
                return ok, reason
            continue
        return False, "unsupported statement in target function; refusing negative-index-slice repair"
    return True, ""


def _subscripts(func):
    return [node for node in ast.walk(func) if isinstance(node, ast.Subscript)]


def _sequence_issue(node):
    if isinstance(node, ast.Name):
        return None
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (str, bytes)):
            return None
        return "operand is not a sequence; refusing negative-index-slice repair"
    if isinstance(node, (ast.List, ast.Tuple)):
        return None
    if isinstance(node, ast.Call):
        return "call has side effects; refusing negative-index-slice repair"
    return "operand is not a sequence or cannot be proven to be one; refusing negative-index-slice repair"


def _bound_candidates(bound_node, bound_attr: str, site: int, site_seq: str):
    """Return (descriptor, refusal reason)."""
    neg = _is_int_literal(bound_node, negative=True)
    if neg is not None:
        variants = []
        for value in (neg - 1, neg + 1):
            node = ast.Constant(value=value) if value >= 0 else ast.UnaryOp(
                op=ast.USub(), operand=ast.Constant(value=-value),
            )
            variants.append((value, node, ast.unparse(node)))
        return {
            "site": site, "attr": bound_attr, "kind": "slice-bound",
            "node": bound_node, "seq": site_seq,
            "from": ast.unparse(bound_node),
            "candidates": [
                {"bound_id": f"s{site}.{bound_attr}", "from": ast.unparse(bound_node),
                 "to": text, "value": value, "new_node": node,
                 "sequence": site_seq, "site": site, "attr": bound_attr}
                for value, node, text in variants
            ],
        }, None
    if isinstance(bound_node, ast.Constant) and type(bound_node.value) is int:
        value = bound_node.value
        variants = []
        for new_value in (value - 1, value + 1):
            node = ast.Constant(value=new_value) if new_value >= 0 else ast.UnaryOp(
                op=ast.USub(), operand=ast.Constant(value=-new_value),
            )
            text = ast.unparse(node)
            variants.append((new_value, node, text))
        return {
            "site": site, "attr": bound_attr, "kind": "slice-bound",
            "node": bound_node, "seq": site_seq,
            "from": ast.unparse(bound_node),
            "candidates": [
                {"bound_id": f"s{site}.{bound_attr}", "from": ast.unparse(bound_node),
                 "to": text, "value": value, "new_node": node,
                 "sequence": site_seq, "site": site, "attr": bound_attr}
                for value, node, text in variants
            ],
        }, None
    lm = _len_minus(bound_node)
    if lm is not None:
        name, k = lm
        variants = []
        for new_k in (k - 1, k + 1):
            if new_k < 0:
                continue
            node = ast.BinOp(
                left=ast.Call(func=ast.Name(id="len", ctx=ast.Load()),
                              args=[ast.Name(id=name, ctx=ast.Load())], keywords=[]),
                op=ast.Sub(),
                right=ast.Constant(value=new_k),
            )
            candidates = {
                "bound_id": f"s{site}.{bound_attr}",
                "from": ast.unparse(bound_node),
                "to": f"len({name}) - {new_k}",
                "value": new_k, "new_node": node, "sequence": name,
                "site": site, "attr": bound_attr, "len_minus": True,
            }
            variants.append(candidates)
        return {
            "site": site, "attr": bound_attr, "kind": "len-minus",
            "node": bound_node, "seq": name,
            "from": ast.unparse(bound_node), "candidates": variants,
        }, None
    if (isinstance(bound_node, ast.Constant)
            and type(bound_node.value) in (float, bool, complex)):
        return None, ("index is computed from a value that cannot be proven an integer; "
                      "refusing negative-index-slice repair")
    if isinstance(bound_node, ast.Constant):
        return None, ("index is computed from a value that cannot be proven an integer; "
                      "refusing negative-index-slice repair")
    if isinstance(bound_node, ast.Call) and not _safe_len_call(bound_node):
        return None, "call has side effects; refusing negative-index-slice repair"
    return None, ("index is computed from a value that cannot be proven an integer or is not "
                  "a supported slice bound form; refusing negative-index-slice repair")


def _index_candidates(index_node, site: int, site_seq: str):
    neg = _is_int_literal(index_node, negative=True)
    if neg is not None:
        variants = []
        for value in (neg - 1, neg + 1):
            node = ast.Constant(value=value) if value >= 0 else ast.UnaryOp(
                op=ast.USub(), operand=ast.Constant(value=-value),
            )
            variants.append((value, node, ast.unparse(node)))
        return {
            "site": site, "attr": "index", "kind": "negative-index",
            "node": index_node, "seq": site_seq,
            "from": ast.unparse(index_node),
            "candidates": [
                {"bound_id": f"s{site}.index", "from": ast.unparse(index_node),
                 "to": text, "value": value, "new_node": node,
                 "sequence": site_seq, "site": site, "attr": "index"}
                for value, node, text in variants
            ],
        }, None
    lm = _len_minus(index_node)
    if lm is not None:
        name, k = lm
        variants = []
        for new_k in (k - 1, k + 1):
            if new_k < 0:
                continue
            node = ast.BinOp(
                left=ast.Call(func=ast.Name(id="len", ctx=ast.Load()),
                              args=[ast.Name(id=name, ctx=ast.Load())], keywords=[]),
                op=ast.Sub(),
                right=ast.Constant(value=new_k),
            )
            variants.append({
                "bound_id": f"s{site}.index", "from": ast.unparse(index_node),
                "to": f"len({name}) - {new_k}", "value": new_k,
                "new_node": node, "sequence": name, "site": site, "attr": "index",
                "len_minus": True,
            })
        return {
            "site": site, "attr": "index", "kind": "len-minus",
            "node": index_node, "seq": name,
            "from": ast.unparse(index_node), "candidates": variants,
        }, None
    if isinstance(index_node, ast.Constant) and type(index_node.value) in (str, bytes, type(None)):
        return None, "__not-applicable__"
    if isinstance(index_node, ast.Constant) and type(index_node.value) is int:
        return None, "__not-applicable__"
    if isinstance(index_node, ast.Constant) and type(index_node.value) in (float, bool, complex):
        return None, ("index is computed from a value that cannot be proven an integer; "
                      "refusing negative-index-slice repair")
    if isinstance(index_node, ast.Call) and not _safe_len_call(index_node):
        return None, "call has side effects; refusing negative-index-slice repair"
    return None, ("index is computed from a value that cannot be proven an integer; "
                  "refusing negative-index-slice repair")


def structure(target: dict) -> dict:
    func = target["node"]
    np = _np()
    if not isinstance(func, ast.FunctionDef):
        return _refuse("function is async or not a plain function; refusing negative-index-slice repair")
    if func.decorator_list:
        return _refuse("function is decorated; refusing negative-index-slice repair")
    params = np._simple_params(func)
    if params is None:
        return _refuse("function is not a plain simple-parameter function; refusing negative-index-slice repair")
    if _has_nested_definition(func):
        return _refuse("function body contains nested definitions; refusing negative-index-slice repair")
    ok, reason = _valid_statements(func.body, top=True)
    if not ok:
        return _refuse(reason)
    if _loop_unsafe(func):
        return _refuse("loop does not terminate; refusing negative-index-slice repair")
    subs = _subscripts(func)
    if not subs:
        return _not_applicable()
    descriptors = []
    saw_plausible = False
    first_refusal = None
    for site, sub in enumerate(subs):
        seq = sub.value
        if isinstance(sub.slice, ast.Slice):
            slice_node = sub.slice
            bounds = [("lower", slice_node.lower), ("upper", slice_node.upper), ("step", slice_node.step)]
            present = [(name, node) for name, node in bounds if node is not None]
            if not present:
                continue
            saw_plausible = True
            seq_name = seq.id if isinstance(seq, ast.Name) else ""
            site_desc = None
            for attr, bound_node in present:
                desc, refusal = _bound_candidates(bound_node, attr, site, seq_name)
                if refusal:
                    if refusal == "__not-applicable__":
                        continue
                    if first_refusal is None:
                        first_refusal = refusal
                    continue
                desc["seq_node"] = seq
                descriptors.append(desc)
                site_desc = True
            if site_desc is None and first_refusal is not None:
                continue
        else:
            index_node = sub.slice
            if isinstance(index_node, ast.Constant) and type(index_node.value) in (str, bytes, type(None)):
                continue
            neg = _is_int_literal(index_node, negative=True)
            lm = _len_minus(index_node)
            if neg is None and lm is None and isinstance(index_node, ast.Constant) and type(index_node.value) is int:
                continue
            saw_plausible = True
            seq_name = seq.id if isinstance(seq, ast.Name) else ""
            desc, refusal = _index_candidates(index_node, site, seq_name)
            if refusal:
                if refusal == "__not-applicable__":
                    continue
                if first_refusal is None:
                    first_refusal = refusal
                continue
            desc["seq_node"] = seq
            descriptors.append(desc)
    if first_refusal:
        return _refuse(first_refusal)
    if not saw_plausible or not descriptors:
        return _not_applicable()
    seq_issue = None
    for desc in descriptors:
        issue = _sequence_issue(desc["seq_node"])
        if issue and seq_issue is None:
            seq_issue = issue
    if seq_issue:
        return _refuse(seq_issue)
    if _calls_side_effect(func):
        return _refuse("call has side effects; refusing negative-index-slice repair")
    candidates = []
    for desc in descriptors:
        candidates.extend(desc["candidates"])
    return {
        "status": "ok", "function": func, "params": list(params),
        "descriptors": descriptors, "candidates": candidates,
        "kind": descriptors[0]["kind"],
        "current_expression": descriptors[0]["from"],
        "site_count": len(subs),
    }


class _LoopBound(Exception):
    pass


def _subs_of(node):
    return [n for n in ast.walk(node) if isinstance(n, ast.Subscript)]


def _transform(func, changes):
    cloned = copy.deepcopy(func)
    subs = _subs_of(cloned)
    for change in changes:
        sub = subs[change["site"]]
        if change["attr"] == "index":
            sub.slice = copy.deepcopy(change["new_node"])
        else:
            inner = sub.slice
            if not isinstance(inner, ast.Slice):
                raise ValueError("slice shape changed")
            setattr(inner, change["attr"], copy.deepcopy(change["new_node"]))
    return cloned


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
        env[param] = code_gate69.bounded(arg)
    fuel = [code_gate69.MAX_FUEL]
    loop_limit = 64

    def block(stmts):
        for stmt in stmts:
            fuel[0] -= 1
            if fuel[0] < 0:
                raise ValueError("budget")
            if isinstance(stmt, ast.Return):
                if stmt.value is None:
                    return True, None
                return True, code_gate69.evaluate(stmt.value, env, fuel)
            if isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Expr):
                if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                    continue
                raise ValueError("unsupported expression")
            if isinstance(stmt, ast.Assign):
                value = code_gate69.evaluate(stmt.value, env, fuel)
                env[stmt.targets[0].id] = value
                continue
            if isinstance(stmt, ast.AugAssign):
                if stmt.target.id not in env:
                    raise ValueError("unknown name")
                left = env[stmt.target.id]
                right = code_gate69.evaluate(stmt.value, env, fuel)
                if stmt.target.id in env:
                    env[stmt.target.id] = code_gate69.bounded(
                        _augop_value(stmt.op, left, right)
                    )
                continue
            if isinstance(stmt, ast.If):
                cond = code_gate69.evaluate(stmt.test, env, fuel)
                branch = stmt.body if cond else stmt.orelse
                returned, value = block(branch)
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
                    if not code_gate69.evaluate(stmt.test, env, fuel):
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


def _map_exception(exc):
    text = str(exc).lower()
    if isinstance(exc, _LoopBound):
        return "loop does not terminate; refusing negative-index-slice repair"
    if isinstance(exc, ValueError):
        if "unsupported indexing" in text:
            return "operand is not a sequence; refusing negative-index-slice repair"
        if "slice step" in text or "step" in text and "zero" in text:
            return ("the change runs off the end of the sequence or raises a different error; "
                    "refusing negative-index-slice repair")
    return None


def _outcome(func, args, changes, path=None):
    try:
        return True, _execute(func, args, changes)
    except (_LoopBound, ValueError, TypeError, IndexError, KeyError, AttributeError, ArithmeticError, RecursionError) as exc:
        return False, exc
    except Exception as exc:
        raise CliError(
            "negative-index-slice repair step execute failed for "
            f"{path or '<unknown>'}: {type(exc).__name__}: {exc}"
        ) from exc


def _matches(ok, value, expected, path=None):
    if not ok:
        return False
    try:
        return code_gate69.exact(value, expected)
    except Exception as exc:
        raise CliError(
            "negative-index-slice repair step match-compare failed for "
            f"{path or '<unknown>'}: {type(exc).__name__}: {exc}"
        ) from exc


def _sequence_precheck(structure_info, examples):
    func = structure_info["function"]
    params = structure_info["params"]
    seq_names = set()
    for desc in structure_info["descriptors"]:
        seq = desc.get("seq_node")
        if isinstance(seq, ast.Name) and seq.id in params:
            seq_names.add(seq.id)
    for args, _expected, _source in examples.values():
        env_args = dict(zip(params, args))
        for name in seq_names:
            value = env_args.get(name)
            if type(value) not in (list, tuple, str):
                return ("operand is not a sequence; refusing negative-index-slice repair")
    return None


def evaluate(structure_info: dict, examples: dict, *, explicit: bool = True, path=None) -> dict:
    cases = [(args, expected, source) for args, expected, source in examples.values()]
    if not cases:
        return _refuse(
            "evidence is ambiguous: no literal assertions pin the negative-index-slice behavior; "
            "refusing negative-index-slice repair"
        )
    precheck = _sequence_precheck(structure_info, examples)
    if precheck:
        return _refuse(precheck)
    func = structure_info["function"]
    candidates = structure_info["candidates"]
    base_outcomes = []
    for args, expected, _source in cases:
        ok, value = _outcome(func, args, [], path=path)
        if not ok:
            mapped = _map_exception(value)
            if mapped:
                return _refuse(mapped)
            if not isinstance(value, IndexError):
                return _refuse(
                    "tests cannot reproduce a value-mismatch negative-index-slice defect; "
                    "refusing negative-index-slice repair"
                )
        base_outcomes.append((ok, value))
    results = []
    for cand in candidates:
        outcomes = []
        for args, expected, _source in cases:
            ok, value = _outcome(func, args, [cand], path=path)
            mapped = _map_exception(value) if not ok else None
            if mapped and ("loop" in mapped or "operand" in mapped):
                return _refuse(mapped)
            outcomes.append((ok, value, _matches(ok, value, expected, path=path)))
        results.append((cand, outcomes))
    failing = [
        i for i, (args, expected, _src) in enumerate(cases)
        if not (base_outcomes[i][0] and _matches(True, base_outcomes[i][1], expected, path=path))
    ]
    if not failing:
        for cand, outcomes in results:
            if any(not item[0] for item in outcomes):
                return _refuse(
                    "the change runs off the end of the sequence or raises a different error; "
                    "refusing negative-index-slice repair"
                )
        return _refuse(
            "the change also alters the result for valid input; "
            "refusing negative-index-slice repair"
        )
    good = []
    for cand, outcomes in results:
        if all(item[2] for item in outcomes):
            good.append((cand, outcomes))
    if len(good) == 1:
        cand, outcomes = good[0]
        return {
            "status": "accepted",
            "kind": cand.get("kind", structure_info["kind"]),
            "from": cand["from"], "to": cand["to"],
            "candidate": cand, "examples": len(cases),
            "verified": True, "neighbors": len(candidates) - 1,
        }
    if len(good) > 1:
        return _refuse(
            "evidence is ambiguous: several one-step bound changes pass all literal examples; "
            "refusing negative-index-slice repair"
        )
    valid = [i for i in range(len(cases)) if i not in failing]
    matching_failing = []
    for cand, outcomes in results:
        if failing and all(outcomes[i][2] for i in failing):
            matching_failing.append((cand, outcomes))
        elif not failing and all(item[2] for item in outcomes):
            matching_failing.append((cand, outcomes))
    for cand, outcomes in matching_failing:
        if any(not outcomes[i][0] for i in range(len(cases))):
            return _refuse(
                "the change runs off the end of the sequence or raises a different error; "
                "refusing negative-index-slice repair"
            )
        altered = False
        for i in valid:
            ok, value, match = outcomes[i]
            if not ok or not match:
                altered = True
                break
        if altered:
            return _refuse(
                "the change also alters the result for valid input; "
                "refusing negative-index-slice repair"
            )
    descriptors = structure_info["descriptors"]
    if len(descriptors) >= 2:
        for size in (2, 3):
            if size > len(descriptors):
                continue
            for combo_desc in itertools.combinations(descriptors, size):
                if len({d["site"] for d in combo_desc}) == 0:
                    continue
                option_lists = [d["candidates"] for d in combo_desc]
                for combo in itertools.product(*option_lists):
                    if len({c["bound_id"] for c in combo}) != len(combo):
                        continue
                    all_match = True
                    for args, expected, _source in cases:
                        ok, value = _outcome(func, args, list(combo), path=path)
                        if not _matches(ok, value, expected, path=path):
                            all_match = False
                            break
                    if all_match:
                        return _refuse(
                            "more than one bound is wrong; refusing negative-index-slice repair"
                        )
    for cand, outcomes in results:
        for i, (ok, value, match) in enumerate(outcomes):
            if not ok:
                mapped = _map_exception(value)
                if mapped:
                    return _refuse(mapped)
                if isinstance(value, IndexError):
                    return _refuse(
                        "the change runs off the end of the sequence or raises a different error; "
                        "refusing negative-index-slice repair"
                    )
        for i in valid:
            ok, value, match = outcomes[i]
            if not ok:
                return _refuse(
                    "the change runs off the end of the sequence or raises a different error; "
                    "refusing negative-index-slice repair"
                )
    for cand, outcomes in results:
        for i in failing:
            ok, value, match = outcomes[i]
            if ok and not match and all(outcomes[j][2] for j in failing if j != i):
                return _refuse(
                    "the change also alters the result for valid input; "
                    "refusing negative-index-slice repair"
                )
    return _refuse(
        "evidence is ambiguous: no one-step bound change matches the literal examples; "
        "refusing negative-index-slice repair"
    )


def _np():
    from . import native_planner
    return native_planner


def build_edit(target: dict, structure_info: dict, candidate: dict) -> dict | None:
    np = _np()
    text = target["data"]["text"]
    raw = target["data"]["raw"]
    bound_node = None
    for desc in structure_info["descriptors"]:
        if desc["site"] == candidate["site"] and desc["attr"] == candidate["attr"]:
            bound_node = desc["node"]
            break
    if bound_node is None:
        return None
    func_start, func_end = np._byte_offsets(text, target["node"])
    start, end = np._byte_offsets(text, bound_node)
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


def _evaluate_target(target, files, name, structure_info, *, test_command=None, work=None):
    issues: list[str] = []
    examples = _examples(
        files, name, structure_info["params"],
        test_command=test_command, work=work, issues=issues,
    )
    if issues:
        return {"status": "refused",
                "reason": "evidence is ambiguous: " + "; ".join(issues[:3])}
    result = evaluate(structure_info, examples, explicit=True, path=target.get("path"))
    if result["status"] != "accepted":
        return result
    edit = build_edit(target, structure_info, result["candidate"])
    if edit is None:
        return _refuse("could not build a one-bound source edit; refusing negative-index-slice repair")
    result["edit"] = edit
    result["examples_map"] = examples
    return result


def _target(files, functions, name):
    entries = functions.get(name) or []
    if len(entries) != 1:
        return None, (f"function {name} is missing or defined more than once; "
                      "refusing negative-index-slice repair")
    target = entries[0]
    if target["path"] not in files:
        return None, (f"function {name} is not in a scanned Python file; "
                      "refusing negative-index-slice repair")
    return target, ""


def _request_defect(task, files, functions, *, norm, line_number, requested, named_files,
                    test_command, work):
    np = _np()
    test_files, test_dirs = np._configured_test_targets(test_command, work)
    function_label = ", ".join(requested) if requested else Path(norm).stem
    target_path = named_files[0] if named_files else norm
    base = {
        "id": f"{norm}:{line_number}:negative-index-slice-request",
        "function": function_label,
        "path": target_path,
        "line": line_number,
        "params": [],
        "current_expression": "",
        "selected_tests": [],
        "source_sha256": None,
        "example_count": 0,
        "examples": [],
        "evidence_kind": "negative-index-slice",
        "task": task,
        "request_path": norm,
    }
    if len(requested) != 1:
        base.update({
            "refusal_kind": _REFUSAL_KIND,
            "observed": ("negative-index-slice request must name exactly one function; "
                         "refusing negative-index-slice repair"),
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
        reason = info.get("reason") or (
            "no negative index, len(x) - k expression, or slice bound in target function; "
            "refusing negative-index-slice repair"
        )
        base.update({"refusal_kind": _REFUSAL_KIND, "observed": reason})
        return base
    evaluated = _evaluate_target(
        target, files, target_name, info,
        test_command=test_command, work=work,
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
            "passes literal negative-index-slice evidence"
        ),
        "negative_index_slice": {
            "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
            "bound": cand["bound_id"], "verified": True,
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
            "negative-index-slice repair step request-list failed for "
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
                "negative-index-slice repair step request-read failed for "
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


def discover(work, *, test_command=None):
    np = _np()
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
                    and d.get("evidence_kind") != "negative-index-slice")
        ]
        if any(d.get("path") == target["path"] and d.get("function") == name
               and d.get("evidence_kind") == "negative-index-slice" for d in defects):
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
            "evidence_kind": "negative-index-slice",
            "task": (
                f"Fix the negative-index slice in {name}() from {evaluated['from']} "
                f"to {evaluated['to']}."
            ),
            "observed": (
                f"single {evaluated['kind']} change {evaluated['from']} -> {evaluated['to']} "
                "passes literal negative-index-slice evidence"
            ),
            "negative_index_slice": {
                "kind": evaluated["kind"], "from": evaluated["from"],
                "to": evaluated["to"], "bound": cand["bound_id"],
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
            "Naroth native planner cannot plan this task yet: " + detail +
            ". Use --task-file PLAN.json for an explicit edit plan."
        )
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": path,
                  "status": "unsupported", "reason": detail[:300]})
        return result

    if np._task_negates_repair(task):
        return refuse("task wording negates the requested repair")
    explicit_names = np._task_function_names(task, files)
    if len(explicit_names) > 1:
        return refuse(
            "several functions could match negative-index-slice repair: "
            + ", ".join(explicit_names)
        )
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
            evaluated = evaluate(info, examples, explicit=False)
            if evaluated["status"] == "accepted":
                matches.append((name, target_entry, info, examples, evaluated))
        if len(matches) > 1:
            return refuse(
                "several functions could match negative-index-slice repair: "
                + ", ".join(sorted(item[0] for item in matches))
            )
        if not matches:
            return refuse(
                "could not match an explicit negative-index-slice target function in the repository"
            )
        target_name, target, info, examples, evaluated = matches[0]
        edit = build_edit(target, info, evaluated["candidate"])
        if edit is None:
            return refuse(
                "could not build a one-bound source edit; refusing negative-index-slice repair",
                target["path"],
            )
        result["target"] = {
            "function": target_name, "path": target["path"], "line": target["node"].lineno,
        }
        result["attempts"] = 1
        result["steps"] = 1
        result["evidence"]["expression"] = f"{evaluated['from']} -> {evaluated['to']}"
        result["evidence"]["negative_index_slice"] = {
            "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
            "bound": evaluated["candidate"]["bound_id"], "verified": True,
            "examples": evaluated["examples"], "neighbors": evaluated["neighbors"],
            "path": target["path"],
        }
        result.update({
            "status": "planned",
            "summary": (
                f"Naroth native planner matched function {target_name} in {target['path']} "
                "with negative-index-slice."
            ),
            "plan": {"goal": task, "edits": [edit]},
            "strategy": "negative-index-slice",
        })
        if emit:
            emit({"round": 1, "tool": "native_planner", "path": edit["path"],
                  "status": "planned", "reason": "negative-index-slice"})
        return result
    result["target"] = {
        "function": target_name, "path": target["path"], "line": target["node"].lineno,
    }
    result["attempts"] = 1
    if np._simple_params(target["node"]) is None:
        return refuse(
            "function is not a plain simple-parameter function; refusing negative-index-slice repair",
            target["path"],
        )
    info = structure(target)
    if info["status"] != "ok":
        reason = info.get("reason") or (
            "no negative index, len(x) - k expression, or slice bound in target function; "
            "refusing negative-index-slice repair"
        )
        return refuse(reason, target["path"])
    evaluated = _evaluate_target(
        target, files, target_name, info,
        test_command=test_command, work=work,
    )
    if evaluated["status"] != "accepted":
        return refuse(evaluated["reason"], target["path"])
    examples = evaluated["examples_map"]
    result["steps"] = 1
    result["evidence"]["expression"] = f"{evaluated['from']} -> {evaluated['to']}"
    result["evidence"]["negative_index_slice"] = {
        "kind": evaluated["kind"], "from": evaluated["from"], "to": evaluated["to"],
        "bound": evaluated["candidate"]["bound_id"], "verified": True,
        "examples": evaluated["examples"], "neighbors": evaluated["neighbors"],
        "path": target["path"],
    }
    result.update({
        "status": "planned",
        "summary": (
            f"Naroth native planner matched function {target_name} in {target['path']} "
            "with negative-index-slice."
        ),
        "plan": {"goal": task, "edits": [evaluated["edit"]]},
        "strategy": "negative-index-slice",
    })
    if emit:
        emit({"round": 1, "tool": "native_planner", "path": evaluated["edit"]["path"],
              "status": "planned", "reason": "negative-index-slice"})
    return result
