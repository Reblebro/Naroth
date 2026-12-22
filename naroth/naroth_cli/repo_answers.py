"""Read-only repository answers from real inspected files and counts.

This module uses only the Python standard library and Naroth code. It never
edits the repository and never calls an external model service.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import shlex
import stat

SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".next",
})
MAX_FILES = 600
MAX_READ_BYTES = 256 * 1024
MAX_TOTAL_READ = 4 * 1024 * 1024
MAX_LIST = 20
_TEST_FILE_RE = re.compile(r"(^test_.*\.py$|.*_test\.py$|^tests?/.*\.(?:py|js|ts)$)", re.I)
_FILE_MENTION_RE = re.compile(
    r"\b([A-Za-z0-9_./-]+\.(?:py|md|txt|json|toml|ya?ml|js|jsx|ts|tsx|css|html|sh|rs|go|c|h|cpp|java|rb|php|ini|cfg))\b",
    re.I,
)
_CODE_CALL_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*\(\)")
_REPO_WORDS = re.compile(
    r"\b(?:repo|repository|project|codebase|code base|folder|directory|directories|"
    r"files?|modules?|functions?|classes?|methods?|tests?|test command|test suite|"
    r"readme|config|configuration|package|packages|imports?|tree|structure|"
    r"source files?|lines of code|defined|definition|implemented)\b",
    re.I,
)
_QUESTION_START = re.compile(
    r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|could|"
    r"list|show|find|tell|explain|describe|name|count|give)\b",
    re.I,
)
_TASK_START = re.compile(
    r"^(?:add|fix|make|change|update|remove|rename|refactor|implement|create|"
    r"write|edit|patch|return|set|delete)\b",
    re.I,
)
_STOP_SYMBOLS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "in", "into", "is", "it", "its", "me", "my", "of", "on",
    "or", "please", "repo", "repository", "project", "file", "files", "show",
    "list", "tell", "find", "where", "which", "what", "who", "when", "why",
    "the", "this", "that", "to", "use", "with", "defined", "define", "function",
    "functions", "class", "classes", "method", "methods", "module", "modules",
    "test", "tests", "code", "line", "lines", "many", "much", "explain",
    "describe", "name", "count", "give", "readme", "config", "tree",
    "structure", "source", "sources", "working", "run", "runs", "can", "could",
    "hi", "hello", "hey", "naroth",
})
_VOICE_PREFIX = {
    "Simple": "Repo check: ",
    "Smart": "I checked the repo: ",
    "Super": "Dug through the repo: ",
    "Ultra": "Repository inspection: ",
    "MAX": "MAX INSPECTED THE REPO: ",
}
_README_NAMES = ("README.md", "README.txt", "README.rst", "README")
_LANGUAGES = {
    "python": ("Python", (".py",)), "py": ("Python", (".py",)),
    "rust": ("Rust", (".rs",)), "rs": ("Rust", (".rs",)),
    "javascript": ("JavaScript", (".js", ".jsx", ".mjs", ".cjs")),
    "js": ("JavaScript", (".js", ".jsx", ".mjs", ".cjs")),
    "typescript": ("TypeScript", (".ts", ".tsx")),
    "ts": ("TypeScript", (".ts", ".tsx")),
    "go": ("Go", (".go",)), "golang": ("Go", (".go",)),
    "c": ("C", (".c", ".h")),
    "c++": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "cpp": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "cxx": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "java": ("Java", (".java",)),
    "ruby": ("Ruby", (".rb",)), "rb": ("Ruby", (".rb",)),
    "php": ("PHP", (".php",)),
    "shell": ("Shell", (".sh", ".bash")), "bash": ("Shell", (".sh", ".bash")),
    "sh": ("Shell", (".sh", ".bash")),
    "markdown": ("Markdown", (".md", ".markdown")), "md": ("Markdown", (".md", ".markdown")),
    "json": ("JSON", (".json",)),
    "html": ("HTML", (".html", ".htm")),
    "css": ("CSS", (".css",)),
    "yaml": ("YAML", (".yaml", ".yml")), "yml": ("YAML", (".yaml", ".yml")),
    "toml": ("TOML", (".toml",)), "xml": ("XML", (".xml",)),
    "sql": ("SQL", (".sql",)), "kotlin": ("Kotlin", (".kt", ".kts")),
    "swift": ("Swift", (".swift",)), "scala": ("Scala", (".scala",)),
    "haskell": ("Haskell", (".hs",)), "lua": ("Lua", (".lua",)),
    "perl": ("Perl", (".pl", ".pm")), "r": ("R", (".r",)),
    "dart": ("Dart", (".dart",)), "elixir": ("Elixir", (".ex", ".exs")),
    "erlang": ("Erlang", (".erl",)), "clojure": ("Clojure", (".clj", ".cljs")),
    "vue": ("Vue", (".vue",)), "svelte": ("Svelte", (".svelte",)),
    "text": ("Text", (".txt",)),
}
_LANGUAGE_QUESTION = re.compile(
    r"\b(?:how many|count|number of)\s+(?:the\s+)?\.?([a-z][a-z0-9+#]*)\s+files?\b"
)


_RETURN_QUESTION_RE = re.compile(
    r"\bwhat\s+does\s+(?:the\s+)?(?:(?:function|method)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
    r"\s+(?:in\s+[A-Za-z0-9_./-]+\s+)?return\b",
    re.I,
)
_EMPTY_FILE_QUESTION = re.compile(
    r"\bempty\b.*\bfiles?\b|\bfiles?\b.*\bempty\b",
    re.I,
)
_SYMBOL_QUESTION = re.compile(
    r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file)\b",
    re.I,
)


def _clip(text, limit: int = 180) -> str:
    value = " ".join(str(text or "").replace("\x00", " ").split())
    if len(value) <= limit:
        return value
    if limit <= 3:
        kept = value[:limit]
    else:
        kept = value[: limit - 3].rstrip()
    omitted = len(value) - len(kept)
    if omitted <= 0:
        return kept
    return kept + f"... ({omitted} characters left out)"


def _clip_line(text, limit: int = 140, tail: int = 80) -> str:
    value = " ".join(str(text or "").replace("\x00", " ").split())
    if len(value) <= limit:
        return value
    head_len = max(1, limit - 3)
    head = value[:head_len].rstrip()
    remaining = len(value) - len(head)
    tail_len = min(max(0, tail), max(0, remaining - 1))
    if tail_len <= 0:
        omitted = len(value) - len(head)
        return f"{head}... ({omitted} characters left out at the end)"
    tail_text = value[-tail_len:].lstrip()
    omitted = len(value) - len(head) - len(tail_text)
    if omitted <= 0:
        return value
    return (f"{head}... ({omitted} characters left out in the middle) "
            f"...{tail_text}")


def _safe_text(path: Path, limit: int = MAX_READ_BYTES) -> str | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        raw = path.read_bytes()
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if len(raw) > limit or b"\x00" in raw:
        return None
    return raw.decode("utf-8", "replace")


def scan_repo(repo) -> dict | None:
    """Return a bounded read-only inventory of real repository files."""
    try:
        root = Path(repo).resolve(strict=True)
        if not root.is_dir():
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    files: list[str] = []
    dirs: list[str] = []
    truncated = False
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        keep_dirs = []
        for name in sorted(dirnames):
            if name in SKIP_DIRS or name.startswith("."):
                continue
            candidate = current / name
            try:
                if candidate.is_symlink():
                    continue
            except OSError:
                continue
            keep_dirs.append(name)
            rel_dir = candidate.relative_to(root).as_posix()
            dirs.append(rel_dir)
        dirnames[:] = keep_dirs
        for filename in sorted(filenames):
            if len(files) >= MAX_FILES:
                truncated = True
                break
            candidate = current / filename
            try:
                info = candidate.lstat()
            except OSError:
                continue
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                continue
            files.append(candidate.relative_to(root).as_posix())
        if truncated:
            break
    return {"root": root, "name": root.name or str(root), "files": sorted(files),
            "dirs": sorted(set(dirs)), "truncated": truncated}


def _return_values(node, text: str) -> list[str]:
    """Return real return literals or source expressions for one function."""
    values: list[str] = []

    def record(expr) -> None:
        if expr is None:
            values.append("None")
            return
        try:
            values.append(repr(ast.literal_eval(expr)))
            return
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            pass
        segment = None
        try:
            segment = ast.get_source_segment(text, expr)
        except (AttributeError, TypeError, ValueError):
            segment = None
        if not segment:
            try:
                segment = ast.unparse(expr)
            except (AttributeError, TypeError, ValueError, RecursionError):
                segment = "an unclear expression"
        values.append(" ".join(segment.split()))

    def visit(body) -> None:
        for child in body:
            if isinstance(child, ast.Return):
                record(child.value)
            elif isinstance(child, ast.If):
                visit(child.body)
                visit(child.orelse)
            elif isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                visit(child.body)
                visit(child.orelse)
            elif isinstance(child, (ast.With, ast.AsyncWith)):
                visit(child.body)
            elif isinstance(child, ast.Try):
                visit(child.body)
                for handler in child.handlers:
                    visit(handler.body)
                visit(child.orelse)
                visit(child.finalbody)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            elif hasattr(child, "body") and isinstance(child.body, list):
                visit(child.body)

    visit(getattr(node, "body", []))
    return values


def _extract_python(rel: str, text: str) -> dict:
    info = {
        "rel": rel, "lines": len(text.splitlines()), "ok": False,
        "top_functions": [], "functions": [], "classes": [], "test_functions": [],
    }
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return info
    source_lines = text.splitlines()
    info["ok"] = True

    def signature(node) -> str:
        if 1 <= node.lineno <= len(source_lines):
            return _clip(source_lines[node.lineno - 1].strip(), 120)
        return node.name

    def doc_first(node) -> str:
        try:
            value = ast.get_docstring(node) or ""
        except (AttributeError, TypeError):
            value = ""
        return _clip(value.splitlines()[0] if value else "", 120)

    def walk(node, prefix="", in_class=False):
        for child in getattr(node, "body", []):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = (prefix + "." if prefix else "") + child.name
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "returns": _return_values(child, text),
                    "rel": rel, "kind": "method" if in_class else "function",
                }
                info["functions"].append(entry)
                if not prefix:
                    info["top_functions"].append(entry)
                if child.name.startswith("test_"):
                    info["test_functions"].append(entry)
                walk(child, qual, False)
            elif isinstance(child, ast.ClassDef):
                qual = (prefix + "." if prefix else "") + child.name
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "rel": rel, "kind": "class",
                }
                info["classes"].append(entry)
                walk(child, qual, True)

    walk(tree)
    return info


def _python_inventory(root: Path, files: list[str]) -> dict[str, dict]:
    inventory: dict[str, dict] = {}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        text = _safe_text(root / rel)
        if text is None:
            continue
        inventory[rel] = _extract_python(rel, text)
    return inventory


def _all_symbols(inventory: dict[str, dict]) -> list[dict]:
    symbols: list[dict] = []
    for info in inventory.values():
        symbols.extend(info.get("functions", []))
        symbols.extend(info.get("classes", []))
    return symbols


def _near_file_matches(scan: dict, mention: str) -> list[str]:
    """Return existing file names near a missing mention, names only."""
    needle = Path(mention.replace("\\", "/")).name.casefold()
    stem = Path(needle).stem
    if len(stem) < 2:
        return []
    names = []
    seen = {needle}
    for rel in scan["files"]:
        name = Path(rel).name
        folded = name.casefold()
        if folded in seen:
            continue
        other = Path(folded).stem
        if stem in folded or (len(other) >= 2 and other in stem):
            seen.add(folded)
            names.append(name)
        if len(names) >= 3:
            break
    return sorted(names)


def _match_repo_file(scan: dict, mention: str) -> str | None:
    needle = mention.replace("\\", "/").strip().lstrip("./").casefold()
    files = scan["files"]
    for rel in files:
        if rel.casefold() == needle:
            return rel
    for rel in files:
        if Path(rel).name.casefold() == needle:
            return rel
    for rel in files:
        if rel.casefold().endswith("/" + needle):
            return rel
    return None


def _scoped_symbols(inventory: dict[str, dict], mentions) -> list[dict]:
    rels = set(mentions) if mentions else None
    items: list[dict] = []
    for rel, info in inventory.items():
        if rels is not None and rel not in rels:
            continue
        items.extend(info.get("functions", []))
        items.extend(info.get("classes", []))
    return items


def _requested_symbol_matches(inventory: dict[str, dict], raw_text: str, mentions=None) -> list[dict]:
    symbols = _scoped_symbols(inventory, mentions)
    qualified: list[dict] = []
    for item in symbols:
        qual = item.get("qualname") or item["name"]
        if "." not in qual:
            continue
        pattern = r"(?<![A-Za-z0-9_.])" + re.escape(qual) + r"(?![A-Za-z0-9_])"
        if re.search(pattern, raw_text) and item not in qualified:
            qualified.append(item)
    if qualified:
        return qualified
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw_text)
    class_tokens = set()
    for item in symbols:
        if item.get("kind") != "class":
            continue
        name = item["name"]
        if name in tokens:
            class_tokens.add(name)
    if class_tokens:
        wanted = {token for token in tokens if token.casefold() not in _STOP_SYMBOLS}
        for cls in sorted(class_tokens):
            hits = [item for item in symbols
                    if (item.get("qualname") or "").startswith(cls + ".")
                    and item["name"] in wanted]
            if hits:
                return hits
    matches: list[dict] = []
    for token in tokens:
        if token.casefold() in _STOP_SYMBOLS or len(token) < 2:
            continue
        for item in symbols:
            if item["name"] == token and item not in matches:
                matches.append(item)
    return matches


def _ambiguity_body(name: str, matches: list[dict]) -> str:
    shown = "; ".join(
        f"{item.get('qualname') or item['name']} in {item['rel']} at line {item['line']}"
        for item in matches[:6]
    )
    extra = f", and {len(matches) - 6} more" if len(matches) > 6 else ""
    return (f"the name {name} matches {len(matches)} symbols: {shown}{extra}. "
            "Which one do you mean?")


def _return_answer(level: str, raw_text: str, inventory: dict[str, dict], mentions):
    match = _RETURN_QUESTION_RE.search(raw_text)
    if match is None:
        return None
    name = match.group("name")
    short_name = name.rsplit(".", 1)[-1]
    matches = [item for item in _requested_symbol_matches(inventory, raw_text, mentions)
               if item.get("kind") != "class" and item["name"] == short_name]
    if len(matches) > 1:
        return _format_voice(level, _ambiguity_body(name, matches))
    if not matches:
        if mentions:
            broken = [rel for rel in mentions
                      if rel in inventory and not inventory[rel].get("ok")]
            if broken:
                return _format_voice(
                    level,
                    f"{broken[0]} could not be parsed as Python, so what {name} returns is unclear.",
                )
            return _format_voice(
                level, f"no function named {name} was found in {', '.join(mentions)}.",
            )
        return _format_voice(
            level, f"no function named {name} was found in the repository Python files.",
        )
    item = matches[0]
    label = item.get("qualname") or item["name"]
    where = f"{label} in {item['rel']} at line {item['line']}"
    returns = item.get("returns") or []
    if not returns:
        return _format_voice(level, f"{where} has no return statement.")
    shown = ", ".join(returns[:5])
    if len(returns) > 5:
        shown += f", +{len(returns) - 5} more"
    return _format_voice(level, f"{where} returns {shown}.")


def _symbol_answer(level: str, raw_text: str, value: str,
                   inventory: dict[str, dict], mentions):
    if not _SYMBOL_QUESTION.search(value):
        return None
    matches = _requested_symbol_matches(inventory, raw_text, mentions)
    if not matches:
        return None
    if len(matches) > 1:
        return _format_voice(level, _ambiguity_body(matches[0]["name"], matches))
    item = matches[0]
    label = item.get("qualname") or item["name"]
    body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
    if item.get("doc"):
        body += f" Doc: {item['doc']}"
    return _format_voice(level, body if body.endswith((".", "!", "?")) else body + ".")


def _has_symbol(repo, name: str) -> bool:
    try:
        root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return False
    pattern = re.compile(r"(?:def|class)\s+" + re.escape(name) + r"\b")
    checked = 0
    for rel in scan_repo(root)["files"]:
        if not rel.endswith(".py"):
            continue
        checked += 1
        if checked > 300:
            break
        text = _safe_text(root / rel)
        if text and pattern.search(text):
            return True
    return False


def is_repo_question(text: str, repo=None) -> bool:
    """Return True when input asks about repository files, symbols, or counts."""
    if not isinstance(text, str):
        return False
    raw = text.strip()
    if not raw:
        return False
    value = " ".join(raw.casefold().split())
    looks_question = raw.endswith("?") or bool(_QUESTION_START.match(value))
    if not looks_question:
        return False
    if _TASK_START.match(value) and not _QUESTION_START.match(value):
        return False
    if _REPO_WORDS.search(value) or _FILE_MENTION_RE.search(raw):
        return True
    if re.search(r"\bwhere\s+is\s+[A-Za-z_][A-Za-z0-9_]*\s+defined\b", value):
        return True
    return False


def _format_voice(level: str, body: str) -> str:
    from . import levels
    try:
        name = levels.get_level(level).name
    except (ValueError, TypeError):
        name = "Smart"
    if name == "MAX":
        return _VOICE_PREFIX[name] + str(body).upper()
    return _VOICE_PREFIX[name] + body


def _test_command(root: Path) -> tuple[str | None, str]:
    path = root / ".naroth.json"
    text = _safe_text(path, 64 * 1024) if path.exists() else None
    if not text:
        return None, "No .naroth.json test command is configured."
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None, "The .naroth.json file is not valid JSON, so no test command is available."
    command = data.get("test") if isinstance(data, dict) else None
    if (not isinstance(command, list) or not command
            or not all(isinstance(part, str) and part.strip() for part in command)):
        return None, "The .naroth.json file has no usable test command list."
    return shlex.join(command), "Configured test command"


def _file_description(root: Path, rel: str, py_info: dict | None) -> str:
    if py_info is not None:
        functions = py_info.get("top_functions", [])
        classes = py_info.get("classes", [])
        methods = [item for item in py_info.get("functions", [])
                   if item.get("kind") == "method"]
        parts = [f"{rel} has {py_info['lines']} lines"]
        if not py_info.get("ok"):
            parts.append("Python syntax could not be parsed")
        else:
            if functions:
                shown = ", ".join(f"{item['name']} (line {item['line']})" for item in functions[:8])
                if len(functions) > 8:
                    shown += f", +{len(functions) - 8} more"
                parts.append(f"{len(functions)} function(s): {shown}")
            else:
                parts.append("0 top-level functions")
            if classes:
                shown = ", ".join(f"{item['name']} (line {item['line']})" for item in classes[:8])
                parts.append(f"{len(classes)} class(es): {shown}")
            if methods:
                shown = ", ".join(
                    f"{item.get('qualname') or item['name']} (line {item['line']})"
                    for item in methods[:8]
                )
                parts.append(f"{len(methods)} method(s): {shown}")
        return "; ".join(parts) + "."
    text = _safe_text(root / rel)
    if text is None:
        return f"{rel} is binary or too large to read as text."
    lines = text.splitlines()
    first = ""
    for line in lines:
        if line.strip():
            first = _clip_line(line)
            break
    if first:
        return f"{rel} has {len(lines)} lines. First line: {first}"
    return f"{rel} has {len(lines)} lines and is empty."


def _total_text_lines(root: Path, files: list[str]) -> tuple[int, int]:
    total = 0
    read_files = 0
    budget = MAX_TOTAL_READ
    for rel in files:
        if budget <= 0:
            break
        path = root / rel
        try:
            info = path.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_size > min(MAX_READ_BYTES, budget):
            continue
        text = _safe_text(path)
        if text is None:
            continue
        budget -= len(text.encode("utf-8", "replace"))
        total += len(text.splitlines())
        read_files += 1
    return total, read_files


def _flatten_json(value, prefix="") -> list[tuple[str, object]]:
    pairs: list[tuple[str, object]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(item, dict) and item:
                pairs.extend(_flatten_json(item, name))
            else:
                pairs.append((name, item))
    else:
        pairs.append((prefix or "value", value))
    return pairs


def _json_answer(level: str, raw_text: str, root: Path, rel: str):
    text = _safe_text(root / rel)
    if text is None:
        return _format_voice(level, f"{rel} is binary or too large to read as text.")
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return _format_voice(level, f"{rel} is not valid JSON, so its value cannot be read.")
    pairs = _flatten_json(data)
    clean = raw_text
    for name in sorted({rel, Path(rel).name}, key=len, reverse=True):
        clean = re.sub(re.escape(name), " ", clean, flags=re.I)
    lowered = clean.casefold()
    tokens = {token.casefold() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", clean)}
    matched: list[tuple[str, object]] = []
    for path, item in pairs:
        leaf = path.rsplit(".", 1)[-1]
        leaf_folded = leaf.casefold()
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(leaf_folded) + r"(?![A-Za-z0-9_])"
        if (path.casefold() in tokens or leaf_folded in tokens
                or re.search(pattern, lowered)):
            if (path, item) not in matched:
                matched.append((path, item))
    def render(items):
        return "; ".join(
            f"{path} = {json.dumps(item, ensure_ascii=False, sort_keys=True)}"
            for path, item in items
        )
    if matched:
        return _format_voice(level, f"In {rel}: {render(matched)}.")
    asked = re.search(
        r"\b(?:value\s+of|key\s+(?:named\s+)?|setting\s+(?:for\s+)?|for)\s+"
        r"[`'\"]?([A-Za-z_][A-Za-z0-9_.-]*)", clean, re.I,
    )
    if asked and asked.group(1).casefold() not in {
            "the", "a", "an", "in", "of", "config", "json", "value"}:
        names = ", ".join(path for path, _item in pairs)
        body = f"In {rel}, no key named {asked.group(1)} was found."
        if names:
            body += f" Available keys: {names}."
        return _format_voice(level, body)
    if pairs:
        raw_value = json.dumps(data, ensure_ascii=False, sort_keys=True)
        return _format_voice(level, f"In {rel}: {render(pairs)}. JSON: {raw_value}")
    raw_value = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return _format_voice(level, f"In {rel}: {raw_value}.")


def _markdown_answer(level: str, raw_text: str, root: Path, rel: str, value: str):
    if not re.search(r"\b(?:heading|headings|section|sections|title|titles)\b", value):
        return None
    text = _safe_text(root / rel)
    if text is None:
        return _format_voice(level, f"{rel} is binary or too large to read as text.")
    headings: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if match:
            title = match.group(2).strip()
            if title:
                headings.append((number, title))
    if not headings:
        return _format_voice(level, f"{rel} has no Markdown headings.")
    clean = raw_text
    for name in sorted({rel, Path(rel).name}, key=len, reverse=True):
        clean = re.sub(re.escape(name), " ", clean, flags=re.I)
    tokens = {token.casefold() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", clean)}
    ignore = {"heading", "headings", "section", "sections", "title", "titles",
              "what", "which", "where", "is", "are", "the", "this", "that",
              "in", "of", "for", "readme", "md", "file", "repo", "repository"}
    matched = []
    for number, title in headings:
        words = {word.casefold() for word in re.findall(r"[A-Za-z0-9_]+", title)}
        wanted = {word for word in words if len(word) >= 2 and word not in ignore}
        if wanted & tokens:
            matched.append((number, title))
    selected = matched or headings
    shown = "; ".join(f"{rel} line {number} heading: {title}" for number, title in selected[:20])
    if len(selected) > 20:
        shown += f", and {len(selected) - 20} more"
    return _format_voice(level, shown + ".")


def _count_answer(scan: dict, inventory: dict[str, dict], value: str, root: Path,
                  mentions=None) -> str | None:
    files = scan["files"]
    if re.search(r"\b(?:how many|count|number of)\b.*\b(?:lines?|loc)\b", value) or "lines of code" in value:
        total, read_files = _total_text_lines(root, files)
        suffix = " (scan capped)" if scan["truncated"] else ""
        return f"{total} lines in {read_files} readable text file(s){suffix}."
    if re.search(r"\b(?:how many|count|number of)\b.*\btests?\b", value) or "test count" in value:
        test_files = [rel for rel in files if _TEST_FILE_RE.search(rel)]
        test_count = sum(len(info.get("test_functions", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python test functions."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its test functions cannot be counted."
            file_tests = info.get("test_functions", [])
            return (f"{rel} has {len(file_tests)} Python test function(s). "
                    f"Repo-wide: {test_count} Python test function(s) in {len(test_files)} test file(s).")
        names = ", ".join(test_files[:8]) + (f" (+{len(test_files) - 8} more)" if len(test_files) > 8 else "")
        return (f"{len(test_files)} test file(s)"
                + (f" ({names})" if names else "")
                + f" and {test_count} Python test function(s).")
    language_match = _LANGUAGE_QUESTION.search(value)
    if language_match:
        if mentions:
            return None
        language = _LANGUAGES.get(language_match.group(1))
        if language is not None:
            display_name, extensions = language
            matched = [rel for rel in files
                       if any(rel.casefold().endswith(ext) for ext in extensions)]
            names = ", ".join(matched[:MAX_LIST])
            if len(matched) > MAX_LIST:
                names += f", +{len(matched) - MAX_LIST} more"
            return f"{len(matched)} {display_name} file(s)" + (f": {names}." if names else ".")
    if re.search(r"\b(?:how many|count|number of)\b.*\bmethods?\b", value):
        method_items = [(rel, item) for rel, info in inventory.items()
                        for item in info.get("functions", [])
                        if item.get("kind") == "method"]
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python methods."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its methods cannot be counted."
            file_methods = [item for item in info.get("functions", [])
                            if item.get("kind") == "method"]
            shown = ", ".join(
                f"{item.get('qualname') or item['name']} (line {item['line']})"
                for item in file_methods[:8]
            )
            more = f", +{len(file_methods) - 8} more" if len(file_methods) > 8 else ""
            first = f"{rel} has {len(file_methods)} method(s)"
            if shown:
                first += f": {shown}{more}"
            return first + f". Repo-wide: {len(method_items)} method(s)."
        return f"{len(method_items)} Python method(s)."
    if re.search(r"\b(?:how many|count|number of)\b.*\bfunctions?\b", value):
        top = sum(len(info.get("top_functions", [])) for info in inventory.values())
        every = sum(len(info.get("functions", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python functions."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its functions cannot be counted."
            file_top = info.get("top_functions", [])
            file_all = info.get("functions", [])
            shown = ", ".join(f"{item['name']} (line {item['line']})" for item in file_top[:8])
            more = f", +{len(file_top) - 8} more" if len(file_top) > 8 else ""
            first = f"{rel} has {len(file_top)} top-level Python function(s)"
            if shown:
                first += f": {shown}{more}"
            first += f"; {len(file_all)} function(s) counting methods."
            return (first + f" Repo-wide: {top} top-level Python function(s) and "
                    f"{every} function(s) counting methods.")
        return f"{top} top-level Python function(s) and {every} function(s) counting methods."
    if re.search(r"\b(?:how many|count|number of)\b.*\bclasses?\b", value):
        count = sum(len(info.get("classes", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python classes."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its classes cannot be counted."
            file_classes = info.get("classes", [])
            shown = ", ".join(f"{item['name']} (line {item['line']})" for item in file_classes[:8])
            more = f", +{len(file_classes) - 8} more" if len(file_classes) > 8 else ""
            first = f"{rel} has {len(file_classes)} top-level Python class(es)"
            if shown:
                first += f": {shown}{more}"
            return first + f". Repo-wide: {count} top-level Python class(es)."
        return f"{count} top-level Python class(es)."
    if re.search(r"\b(?:how many|count|number of)\b.*\b(?:files?|folders?|directories)\b", value) or "file count" in value:
        if mentions:
            return None
        ext_counts: dict[str, int] = {}
        for rel in files:
            suffix = Path(rel).suffix.lower() or "(no extension)"
            ext_counts[suffix] = ext_counts.get(suffix, 0) + 1
        top = sorted(ext_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
        breakdown = ", ".join(f"{suffix} {count}" for suffix, count in top)
        suffix = " (scan capped)" if scan["truncated"] else ""
        return (f"{len(files)} file(s) in {len(scan['dirs'])} director(y/ies){suffix}"
                + (f"; by extension: {breakdown}" if breakdown else "") + ".")
    return None


def answer_question(repo, text: str, level: str = "Smart") -> str:
    """Answer a repository question from a fresh bounded scan of real files."""
    scan = scan_repo(repo)
    if scan is None:
        return _format_voice(level, "the repository path could not be read.")
    root = scan["root"]
    files = scan["files"]
    dirs = scan["dirs"]
    value = " ".join(str(text or "").casefold().split())
    inventory = _python_inventory(root, files)
    mentions = []
    missing = []
    for match in _FILE_MENTION_RE.finditer(str(text or "")):
        mention = match.group(1)
        rel = _match_repo_file(scan, mention)
        if rel:
            if rel not in mentions:
                mentions.append(rel)
        elif mention not in missing:
            missing.append(mention)
    if missing:
        target = missing[0]
        body = f"the file {target} is missing from this repository."
        near = _near_file_matches(scan, target)
        if near:
            body += " Near matches: " + ", ".join(near) + "."
        return _format_voice(level, body)
    answer = _return_answer(level, str(text or ""), inventory, mentions)
    if answer is not None:
        return answer
    if mentions and re.search(
            r"\b(?:how many|count|number of)\b.*\b(?:lines?|loc)\b|\blines of code\b", value):
        rel = mentions[0]
        info = inventory.get(rel)
        if info is not None:
            return _format_voice(level, f"{rel} has {info['lines']} lines.")
        body_text = _safe_text(root / rel)
        if body_text is None:
            return _format_voice(level, f"{rel} is binary or too large to read as text.")
        return _format_voice(level, f"{rel} has {len(body_text.splitlines())} lines.")

    count = _count_answer(scan, inventory, value, root, mentions=mentions)
    if count is not None:
        return _format_voice(level, count)

    if not mentions and _EMPTY_FILE_QUESTION.search(value):
        empties = []
        for rel in files:
            try:
                info = (root / rel).lstat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and info.st_size == 0:
                empties.append(rel)
        if empties:
            if len(empties) == 1:
                return _format_voice(level, f"{empties[0]} is empty (0 bytes).")
            shown = ", ".join(empties[:MAX_LIST])
            if len(empties) > MAX_LIST:
                shown += f", +{len(empties) - MAX_LIST} more"
            return _format_voice(level, f"{len(empties)} empty file(s): {shown}.")
        return _format_voice(level, "no empty files were found in this repository.")

    if re.search(r"\b(?:test command|how (?:do|are|can) .*tests?.*run|how to run tests?)\b", value):
        command, note = _test_command(root)
        test_files = [rel for rel in files if _TEST_FILE_RE.search(rel)]
        if command:
            body = f"{note}: {command}. {len(test_files)} test file(s) in the repo."
        else:
            body = f"{note} {len(test_files)} test file(s) in the repo."
        return _format_voice(level, body)

    if mentions:
        rel = mentions[0]
        suffix = Path(rel).suffix.lower()
        if suffix == ".json":
            return _json_answer(level, str(text or ""), root, rel)
        if suffix in (".md", ".markdown"):
            markdown = _markdown_answer(level, str(text or ""), root, rel, value)
            if markdown is not None:
                return markdown
    elif re.search(r"\b(?:readme|heading|headings|section|sections|title|titles)\b", value):
        lookup = {Path(rel).name.casefold(): rel for rel in files if "/" not in rel}
        readme_rel = next(
            (lookup[wanted.casefold()] for wanted in _README_NAMES
             if wanted.casefold() in lookup), None,
        )
        if readme_rel:
            markdown = _markdown_answer(level, str(text or ""), root, readme_rel, value)
            if markdown is not None:
                return markdown

    symbol = _symbol_answer(level, str(text or ""), value, inventory, mentions)
    if symbol is not None:
        return symbol

    if mentions:
        rel = mentions[0]
        return _format_voice(level, _file_description(root, rel, inventory.get(rel)))

    top_functions = [item for info in inventory.values() for item in info.get("top_functions", [])]
    classes = [item for info in inventory.values() for item in info.get("classes", [])]
    all_symbols = _all_symbols(inventory)

    if re.search(r"\b(?:list|show|what are|which|name)\b.*\bfunctions?\b", value) and not re.search(
            r"\b(?:where|defined|what does|explain|describe)\b", value):
        if not top_functions:
            return _format_voice(level, "no top-level Python functions were found in the scanned files.")
        shown = ", ".join(f"{item['rel']}: {item['name']} (line {item['line']})" for item in top_functions[:MAX_LIST])
        more = f", +{len(top_functions) - MAX_LIST} more" if len(top_functions) > MAX_LIST else ""
        return _format_voice(level, f"{len(top_functions)} top-level Python function(s): {shown}{more}.")
    if re.search(r"\b(?:list|show|what are|which|name)\b.*\bclasses?\b", value):
        if not classes:
            return _format_voice(level, "no top-level Python classes were found in the scanned files.")
        shown = ", ".join(f"{item['rel']}: {item['name']} (line {item['line']})" for item in classes[:MAX_LIST])
        more = f", +{len(classes) - MAX_LIST} more" if len(classes) > MAX_LIST else ""
        return _format_voice(level, f"{len(classes)} top-level Python class(es): {shown}{more}.")
    if (re.search(r"\b(?:which|what|list|show|name|tell)\b.*\btests?\b", value)
            and not re.search(r"\b(?:how many|count|number|command|run)\b", value)):
        test_items = [item for info in inventory.values() for item in info.get("test_functions", [])]
        if not test_items:
            return _format_voice(
                level, "no Python test functions starting with test_ were found in the scanned files."
            )
        shown = ", ".join(
            f"{item['rel']}: {item['name']} (line {item['line']})" for item in test_items[:MAX_LIST]
        )
        more = f", +{len(test_items) - MAX_LIST} more" if len(test_items) > MAX_LIST else ""
        return _format_voice(level, f"{len(test_items)} Python test function(s): {shown}{more}.")

    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", str(text or ""))
    symbol_hits = []
    raw_text = str(text or "")
    for item in all_symbols:
        qual = item.get("qualname") or item["name"]
        if "." in qual and re.search(
                r"(?<![A-Za-z0-9_])" + re.escape(qual) + r"(?![A-Za-z0-9_])", raw_text):
            if item not in symbol_hits:
                symbol_hits.append(item)
    for token in tokens:
        if token.casefold() in _STOP_SYMBOLS or len(token) < 2:
            continue
        for item in all_symbols:
            if item["name"] == token and item not in symbol_hits:
                symbol_hits.append(item)
    if symbol_hits and re.search(r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file)\b", value):
        item = symbol_hits[0]
        label = item.get("qualname") or item["name"]
        body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
        if item.get("doc"):
            body += f" Doc: {item['doc']}"
        return _format_voice(level, body if body.endswith((".", "!", "?")) else body + ".")
    if re.search(r"\bwhere\s+(?:is|are)\b", value) and re.search(r"\bdefined\b", value):
        wanted = re.search(r"\bwhere\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\s+defined\b", value)
        name = wanted.group(1) if wanted else "that symbol"
        if mentions:
            return _format_voice(
                level, f"no function, method, or class named '{name}' was found in {mentions[0]}."
            )
        return _format_voice(
            level, f"no function, method, or class named '{name}' was found in the repository Python files."
        )

    if re.search(r"\b(?:readme|what is this (?:repo|repository|project)|describe (?:this|the) (?:repo|repository|project)|what does this (?:repo|repository|project) do)\b", value):
        readme_rel = None
        lookup = {Path(rel).name.casefold(): rel for rel in files if "/" not in rel}
        for wanted in _README_NAMES:
            if wanted.casefold() in lookup:
                readme_rel = lookup[wanted.casefold()]
                break
        if readme_rel:
            text_body = _safe_text(root / readme_rel) or ""
            lines = text_body.splitlines()
            summary = ""
            for index, line in enumerate(lines):
                stripped = line.strip()
                if not stripped or stripped.startswith(("```", "~~~", "---", "===", "![", "[![", "<")):
                    continue
                if stripped.startswith("#"):
                    heading = stripped.lstrip("#").strip()
                    paragraph = ""
                    for follow in lines[index + 1:index + 12]:
                        candidate = follow.strip()
                        if not candidate:
                            if paragraph:
                                break
                            continue
                        if candidate.startswith("#"):
                            break
                        paragraph += (" " if paragraph else "") + candidate
                    summary = heading + (": " + _clip(paragraph, 160) if paragraph else "")
                else:
                    summary = _clip(stripped, 180)
                break
            body = f"{readme_rel} has {len(lines)} lines"
            if summary:
                body += f"; {summary.rstrip('.')}"
            body += f". The repo has {len(files)} file(s) in {len(dirs)} director(y/ies)."
            if scan["truncated"]:
                body += " The scan hit its file cap."
            return _format_voice(level, body)
        body = (f"no README file was found. The repo has {len(files)} file(s) in "
                f"{len(dirs)} director(y/ies).")
        if scan["truncated"]:
            body += " The scan hit its file cap."
        return _format_voice(level, body)

    if re.search(r"\b(?:what is the )?(?:repo|repository) name\b", value):
        return _format_voice(level, f"the repository name is {scan['name']} and its path is {root}.")

    if re.search(r"\b(?:files?|tree|structure|what is in (?:this|the) (?:repo|repository|project)|what(?:'s| is) in (?:this|the) (?:repo|repository|project))\b", value) or re.search(r"\b(?:list|show)\b", value):
        if re.search(r"\b(?:tree|structure|directories|folders)\b", value):
            dirs_shown = ", ".join(dirs[:MAX_LIST]) + (f", +{len(dirs) - MAX_LIST} more" if len(dirs) > MAX_LIST else "")
            body = (f"{len(files)} file(s) and {len(dirs)} director(y/ies)"
                    + (f"; directories: {dirs_shown}" if dirs_shown else "")
                    + ".")
        else:
            shown = ", ".join(files[:MAX_LIST])
            if len(files) > MAX_LIST:
                shown += f", +{len(files) - MAX_LIST} more"
            body = f"{len(files)} file(s): {shown}." if shown else "0 files were found."
        if scan["truncated"]:
            body += " The scan hit its file cap."
        return _format_voice(level, body)

    top_entries = [Path(rel).parts[0] + ("/" if len(Path(rel).parts) > 1 else "")
                   for rel in files]
    seen = []
    for entry in top_entries:
        if entry not in seen:
            seen.append(entry)
    shown = ", ".join(seen[:MAX_LIST])
    if len(seen) > MAX_LIST:
        shown += f", +{len(seen) - MAX_LIST} more"
    body = (f"{scan['name']} at {root} has {len(files)} file(s) and "
            f"{len(dirs)} director(y/ies). Top-level entries: {shown}.")
    if scan["truncated"]:
        body += " The scan hit its file cap."
    return _format_voice(level, body)
