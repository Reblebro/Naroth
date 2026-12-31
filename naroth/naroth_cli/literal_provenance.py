"""Check added diff literals for product-spec or test-AST provenance.

Standalone command:
    python -m naroth_cli.literal_provenance <diff> <test file>

Exit codes:
    0  pass (every added literal is a spec_literal, or there are no literals)
    1  test_ast_literal (an added literal's only source is the test file)
    2  unexplained (an added literal has no source in product or test)
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
import textwrap
import tokenize
from pathlib import Path

EXIT_PASS = 0
EXIT_TEST_AST_LITERAL = 1
EXIT_UNEXPLAINED = 2

VERDICT_PASS = "pass"
VERDICT_SPEC = "spec_literal"
VERDICT_TEST_AST = "test_ast_literal"
VERDICT_UNEXPLAINED = "unexplained"

SOURCE_FUNCTION = "function_source"
SOURCE_DOCSTRING = "docstring"
SOURCE_MODULE = "module_constant"
SOURCE_TEST = "test_file_expected_or_assertion"
SOURCE_OBSERVED = "observed_call"
SOURCE_LANGUAGE = "language_constant"
SOURCE_NOWHERE = "nowhere"

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _literal_key(value):
    if value is None:
        return ("none", None)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, int):
        return ("int", value)
    if isinstance(value, float):
        return ("float", repr(value))
    if isinstance(value, complex):
        return ("complex", repr(value))
    if isinstance(value, str):
        return ("str", value)
    if isinstance(value, bytes):
        return ("bytes", value)
    return None


def _display_literal(kind, value):
    if kind == "str" or kind == "bytes":
        return repr(value)
    if kind == "bool":
        return "True" if value else "False"
    if kind == "none":
        return "None"
    if kind == "float" or kind == "complex":
        return repr(value)
    return str(value)


def _format_path(value):
    value = value.strip().split("\t", 1)[0]
    if value.startswith('"') and value.endswith('"') and len(value) >= 2:
        value = value[1:-1]
    if value.startswith(("a/", "b/")):
        value = value[2:]
    return value


def _parse_diff(diff_text):
    files = []
    current = None
    hunk = None
    old_rem = new_rem = 0
    old_line = new_line = 0
    for raw in diff_text.splitlines():
        if hunk is not None and (old_rem > 0 or new_rem > 0):
            if raw.startswith("\\"):
                continue
            if raw.startswith("+") and new_rem > 0:
                hunk["new_entries"].append((new_line, raw[1:], True))
                new_line += 1
                new_rem -= 1
                if old_rem == 0 and new_rem == 0:
                    hunk = None
                continue
            if raw.startswith("-") and old_rem > 0:
                hunk["old_entries"].append((old_line, raw[1:]))
                old_line += 1
                old_rem -= 1
                if old_rem == 0 and new_rem == 0:
                    hunk = None
                continue
            if (raw.startswith(" ") or raw == "") and old_rem > 0 and new_rem > 0:
                content = raw[1:] if raw.startswith(" ") else ""
                hunk["old_entries"].append((old_line, content))
                hunk["new_entries"].append((new_line, content, False))
                old_line += 1
                new_line += 1
                old_rem -= 1
                new_rem -= 1
                if old_rem == 0 and new_rem == 0:
                    hunk = None
                continue
            hunk = None

        if raw.startswith("diff --git "):
            parts = raw.split()
            path = _format_path(parts[-1]) if parts else ""
            current = {"path": path, "hunks": []}
            files.append(current)
            continue
        if raw.startswith("--- "):
            continue
        if raw.startswith("+++ "):
            path = _format_path(raw[4:])
            if path == "/dev/null":
                current = None
                continue
            if current is None or current["hunks"]:
                current = {"path": path, "hunks": []}
                files.append(current)
            else:
                current["path"] = path
            continue
        match = _HUNK_RE.match(raw)
        if match and current is not None:
            old_line = int(match.group(1))
            old_rem = int(match.group(2)) if match.group(2) is not None else 1
            new_line = int(match.group(3))
            new_rem = int(match.group(4)) if match.group(4) is not None else 1
            hunk = {"old_entries": [], "new_entries": []}
            current["hunks"].append(hunk)
            if old_rem == 0 and new_rem == 0:
                hunk = None
            continue

    return [entry for entry in files if entry["hunks"]]


def _parse_snippet(text):
    candidates = [text]
    dedented = textwrap.dedent(text)
    if dedented != text:
        candidates.append(dedented)
    for code in candidates:
        try:
            return ast.parse(code), 0
        except (SyntaxError, ValueError):
            pass
    for code in candidates:
        try:
            wrapped = "def __probe__():\n" + textwrap.indent(
                textwrap.dedent(code), "    "
            ) + "\n"
            return ast.parse(wrapped), 1
        except (SyntaxError, ValueError):
            pass
    return None


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                ids.add(id(node.body[0].value))
    return ids


def _tokenize_literals(content):
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(content).readline))
    except (IndentationError, SyntaxError, tokenize.TokenError):
        return []
    found = []
    for token in tokens:
        value = None
        if token.type == tokenize.NUMBER:
            try:
                value = ast.literal_eval(token.string)
            except (SyntaxError, ValueError):
                continue
        elif token.type == tokenize.STRING:
            try:
                value = ast.literal_eval(token.string)
            except (SyntaxError, ValueError):
                continue
        elif token.type == tokenize.NAME and token.string in ("True", "False", "None"):
            value = {"True": True, "False": False, "None": None}[token.string]
        if value is None and token.string != "None":
            continue
        key = _literal_key(value)
        if key is not None:
            found.append((key[0], value, key))
    return found


def _merge_specs(target, incoming):
    target["function"].update(incoming["function"])
    target["module"].update(incoming["module"])
    for doc in incoming["docstrings"]:
        if doc not in target["docstrings"]:
            target["docstrings"].append(doc)


def _collect_specs_from_lines(lines):
    result = {"function": set(), "module": set(), "docstrings": []}
    if not lines:
        return result
    text = "\n".join(lines)
    parsed = _parse_snippet(text)
    if parsed is None:
        for content in lines:
            for _kind, _value, key in _tokenize_literals(content):
                result["function"].add(key)
        return result
    tree, offset = parsed
    doc_ids = _docstring_ids(tree)
    if offset == 1:
        fn_nodes = [node for node in tree.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        module_statements = []
    else:
        fn_nodes = [node for node in ast.walk(tree)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        module_statements = list(tree.body)
    for fn in fn_nodes:
        doc = ast.get_docstring(fn)
        if doc:
            result["docstrings"].append(doc)
        for child in ast.walk(fn):
            if isinstance(child, ast.Constant) and id(child) not in doc_ids:
                key = _literal_key(child.value)
                if key is not None:
                    result["function"].add(key)
    for stmt in module_statements:
        assignments = []
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            assignments.append(stmt)
        elif isinstance(stmt, ast.ClassDef):
            assignments.extend(
                child for child in stmt.body
                if isinstance(child, (ast.Assign, ast.AnnAssign))
            )
        for assignment in assignments:
            value_node = assignment.value
            if value_node is None:
                continue
            for child in ast.walk(value_node):
                if isinstance(child, ast.Constant):
                    key = _literal_key(child.value)
                    if key is not None:
                        result["module"].add(key)
    return result


def _collect_test_keys(test_text):
    tree = ast.parse(test_text)
    keys = set()

    def add_node(node):
        for child in ast.walk(node):
            if isinstance(child, ast.Constant):
                key = _literal_key(child.value)
                if key is not None:
                    keys.add(key)

    def call_name(node):
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return ""

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            add_node(node.test)
        elif isinstance(node, ast.Call):
            name = call_name(node.func)
            if name.startswith("assert"):
                add_node(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = []
            for target in targets:
                if isinstance(target, ast.Name):
                    names.append(target.id)
                elif isinstance(target, (ast.Tuple, ast.List)):
                    names.extend(
                        item.id for item in target.elts if isinstance(item, ast.Name)
                    )
            if any(any(word in name.casefold() for word in ("expect", "want", "oracle"))
                   for name in names) and node.value is not None:
                add_node(node.value)
    return keys


def _docstring_matches(value, kind, docstrings):
    for doc in docstrings:
        if kind == "bool":
            token = "True" if value else "False"
            if re.search(r"(?<![\w.])" + token + r"(?![\w.])", doc):
                return True
        elif kind == "none":
            if re.search(r"(?<![\w.])None(?![\w.])", doc):
                return True
        elif kind in ("int", "float", "complex"):
            token = str(value) if kind == "int" else repr(value)
            if re.search(r"(?<![\w.])" + re.escape(token) + r"(?![\w.])", doc):
                return True
        elif kind == "str":
            if value == "":
                if '""' in doc or "''" in doc:
                    return True
            elif (repr(value) in doc or ('"' + value + '"') in doc
                  or ("'" + value + "'") in doc):
                return True
            elif len(value) >= 4 and value in doc:
                return True
        elif kind == "bytes":
            if repr(value) in doc:
                return True
    return False


def _classify(kind, value, key, specs, test_keys, observed_keys=None):
    sources = []
    # None is a language constant, never a test's expected answer.
    if kind == "none":
        sources.append(SOURCE_LANGUAGE)
    if key in specs["function"]:
        sources.append(SOURCE_FUNCTION)
    if _docstring_matches(value, kind, specs["docstrings"]):
        sources.append(SOURCE_DOCSTRING)
    if key in specs["module"]:
        sources.append(SOURCE_MODULE)
    if key in test_keys:
        sources.append(SOURCE_TEST)
    if observed_keys and key in observed_keys:
        sources.append(SOURCE_OBSERVED)
    if not sources:
        sources.append(SOURCE_NOWHERE)
    if any(source in sources for source in (SOURCE_FUNCTION, SOURCE_DOCSTRING, SOURCE_MODULE, SOURCE_OBSERVED, SOURCE_LANGUAGE)):
        verdict = VERDICT_SPEC
    elif SOURCE_TEST in sources:
        verdict = VERDICT_TEST_AST
    else:
        verdict = VERDICT_UNEXPLAINED
    return sources, verdict


def analyze(diff_text, test_text, observed_text=None):
    """Return the literal provenance report for one diff and failed test file."""
    test_keys = _collect_test_keys(test_text)
    observed_keys = set()
    if observed_text:
        try:
            _otree = ast.parse(observed_text)
            for _onode in ast.walk(_otree):
                if isinstance(_onode, ast.Constant):
                    _okey = _literal_key(_onode.value)
                    if _okey is not None:
                        observed_keys.add(_okey)
        except SyntaxError:
            try:
                # observed_text may be space-joined reprs; try eval-style
                for _tok in observed_text.split():
                    try:
                        _ov = ast.literal_eval(_tok)
                        _okey = _literal_key(_ov)
                        if _okey is not None:
                            observed_keys.add(_okey)
                    except (ValueError, SyntaxError):
                        pass
            except Exception:
                pass
    literals = []
    for diff_file in _parse_diff(diff_text):
        specs = {"function": set(), "module": set(), "docstrings": []}
        all_old_lines = []
        for hunk in diff_file["hunks"]:
            old_lines = [content for _line, content in hunk["old_entries"]]
            all_old_lines.extend(old_lines)
            _merge_specs(specs, _collect_specs_from_lines(old_lines))
        if all_old_lines:
            _merge_specs(specs, _collect_specs_from_lines(all_old_lines))

        for hunk in diff_file["hunks"]:
            entries = hunk["new_entries"]
            if not entries:
                continue
            parsed = _parse_snippet("\n".join(content for _line, content, _added in entries))
            occurrences = []
            if parsed is not None:
                tree, offset = parsed
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Constant):
                        continue
                    key = _literal_key(node.value)
                    if key is None:
                        continue
                    local_line = node.lineno - offset
                    if not 1 <= local_line <= len(entries):
                        continue
                    file_line, _content, is_added = entries[local_line - 1]
                    if is_added:
                        occurrences.append((file_line, key[0], node.value, key))
            else:
                for file_line, content, is_added in entries:
                    if not is_added:
                        continue
                    for kind, value, key in _tokenize_literals(content):
                        occurrences.append((file_line, kind, value, key))
            for file_line, kind, value, key in occurrences:
                sources, literal_verdict = _classify(kind, value, key, specs, test_keys, observed_keys)
                literals.append({
                    "file": diff_file["path"],
                    "line": file_line,
                    "literal": _display_literal(kind, value),
                    "kind": kind,
                    "sources": sources,
                    "verdict": literal_verdict,
                })

    verdicts = [item["verdict"] for item in literals]
    if VERDICT_TEST_AST in verdicts:
        overall = VERDICT_TEST_AST
        exit_code = EXIT_TEST_AST_LITERAL
    elif VERDICT_UNEXPLAINED in verdicts:
        overall = VERDICT_UNEXPLAINED
        exit_code = EXIT_UNEXPLAINED
    else:
        overall = VERDICT_PASS
        exit_code = EXIT_PASS
    return {"verdict": overall, "exit_code": exit_code, "literals": literals}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m naroth_cli.literal_provenance",
        description="Check every added literal in a product diff against product and test sources.",
    )
    parser.add_argument("diff", help="unified diff of the product file, or - for stdin")
    parser.add_argument("test_file", help="path to the test file that failed")
    args = parser.parse_args(argv)
    try:
        if args.diff == "-":
            diff_text = sys.stdin.read()
        else:
            diff_text = Path(args.diff).read_text(encoding="utf-8")
        test_text = Path(args.test_file).read_text(encoding="utf-8")
        report = analyze(diff_text, test_text)
    except (OSError, UnicodeError, SyntaxError, ValueError) as exc:
        print("literal_provenance: error: " + str(exc), file=sys.stderr)
        return EXIT_UNEXPLAINED
    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
