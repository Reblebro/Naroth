"""Read-only repository scanning, Python inventory, and path/scope resolution.

This module uses only the Python standard library and Naroth code. It never
edits the repository and never calls an external model service.
"""
from __future__ import annotations

import ast
import difflib
import os
from pathlib import Path
import posixpath
import re
import stat

SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".next",
})
_VCS_DIRS = frozenset({".git", ".hg", ".svn"})
_MAX_HIDDEN_SKIPPED = 100000
MAX_FILES = 600
MAX_READ_BYTES = 256 * 1024
MAX_TOTAL_READ = 4 * 1024 * 1024
MAX_LIST = 20
_TEST_FILE_RE = re.compile(r"(^test_.*\.py$|.*_test\.py$|^tests?/.*\.(?:py|js|ts)$)", re.I)
_FILE_MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9_./\\-])"
    r"((?:\.{1,2}/)*\.?[A-Za-z0-9_][A-Za-z0-9_./\\-]*\."
    r"(?:py|pyw|pyi|md|markdown|txt|text|json|jsonl|toml|ya?ml|js|jsx|mjs|cjs|"
    r"ts|tsx|css|html?|sh|bash|zsh|rs|go|c|h|cc|cpp|cxx|hpp|java|kt|kts|rb|php|"
    r"ini|cfg|conf|rst|xml|sql|lock|bat|ps1|env|patch|diff|csv|tsv|tex))\b",
    re.I,
)
_KNOWN_FILE_EXTENSIONS = frozenset(
    "py pyw pyi md markdown txt text json jsonl toml yaml yml js jsx mjs cjs "
    "ts tsx css html htm sh bash zsh rs go c h cc cpp cxx hpp java kt kts rb "
    "php ini cfg conf rst xml sql lock bat ps1 env patch diff csv tsv tex".split()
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
    "rst": ("RST", (".rst",)), "restructuredtext": ("RST", (".rst",)),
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
def _count_skipped_hidden(root: Path, budget: int) -> int:
    """Count real files under one skipped hidden directory, up to a budget."""
    count = 0
    if budget <= 0:
        return 0
    try:
        for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            dirnames[:] = [name for name in dirnames if name not in _VCS_DIRS]
            for name in filenames:
                try:
                    info = os.lstat(os.path.join(dirpath, name))
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    count += 1
                    if count >= budget:
                        return count
    except (OSError, RuntimeError, ValueError):
        pass
    return count
def scan_repo(repo) -> dict | None:
    """Return a bounded read-only inventory of real repository files.

    Dot files and hidden directories are counted and readable. VCS metadata is
    always skipped, and files under other skipped hidden directories are
    reported as hidden entries not counted.
    """
    try:
        root = Path(repo).resolve(strict=True)
        if not root.is_dir():
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    files: list[str] = []
    dirs: list[str] = []
    truncated = False
    hidden_skipped = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        keep_dirs = []
        for name in sorted(dirnames):
            candidate = current / name
            try:
                if candidate.is_symlink():
                    continue
            except OSError:
                continue
            if name in SKIP_DIRS:
                if name.startswith(".") and name not in _VCS_DIRS and hidden_skipped < _MAX_HIDDEN_SKIPPED:
                    hidden_skipped += _count_skipped_hidden(
                        candidate, _MAX_HIDDEN_SKIPPED - hidden_skipped,
                    )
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
            "dirs": sorted(set(dirs)), "truncated": truncated,
            "hidden_skipped": hidden_skipped}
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

    def param_names(node) -> list[str]:
        arguments = getattr(node, "args", None)
        if arguments is None:
            return []
        result: list[str] = []
        positional = list(getattr(arguments, "posonlyargs", [])) + list(arguments.args)
        defaults = list(getattr(arguments, "defaults", []))
        default_start = len(positional) - len(defaults)
        for index, arg in enumerate(positional):
            name = arg.arg
            if index >= default_start:
                name += "=..."
            result.append(name)
        vararg = getattr(arguments, "vararg", None)
        if vararg is not None:
            result.append("*" + vararg.arg)
        elif getattr(arguments, "kwonlyargs", None):
            result.append("*")
        for arg, default in zip(getattr(arguments, "kwonlyargs", []),
                                getattr(arguments, "kw_defaults", [])):
            name = arg.arg + ("=..." if default is not None else "")
            result.append(name)
        kwarg = getattr(arguments, "kwarg", None)
        if kwarg is not None:
            result.append("**" + kwarg.arg)
        return result

    def walk(node, prefix="", in_class=False):
        for child in getattr(node, "body", []):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = (prefix + "." if prefix else "") + child.name
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "returns": _return_values(child, text),
                    "args": param_names(child),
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
def _hidden_note(scan: dict) -> str:
    count = int(scan.get("hidden_skipped") or 0)
    if count <= 0:
        return ""
    return f" {count} hidden entries not counted."
def _near_file_matches(scan: dict, mention: str) -> list[str]:
    """Return existing file names near a missing mention, names only."""
    needle = Path(mention.replace("\\", "/")).name.casefold()
    stem = needle.rsplit(".", 1)[0] if "." in needle else needle
    if len(stem) < 2:
        return []
    needle_tokens = {token for token in re.findall(r"[a-z0-9]+", stem) if len(token) >= 3}
    scored: list[tuple[float, float, str, str]] = []
    seen = {needle}
    for rel in scan["files"]:
        name = Path(rel).name
        folded = name.casefold()
        if folded in seen:
            continue
        other_stem = folded.rsplit(".", 1)[0] if "." in folded else folded
        other_tokens = {token for token in re.findall(r"[a-z0-9]+", other_stem) if len(token) >= 3}
        shared = needle_tokens & other_tokens
        ratio = difflib.SequenceMatcher(None, stem, other_stem).ratio()
        shorter, longer = sorted((len(stem), len(other_stem)))
        substring = (
            shorter >= 2
            and shorter >= 0.6 * longer
            and (stem in other_stem or other_stem in stem)
        )
        strong_shared = len(shared) >= 2 or bool(needle_tokens and shared == needle_tokens)
        if not (substring or strong_shared or ratio >= 0.62):
            continue
        score = (2.0 if substring else 0.0) + float(len(shared)) + ratio
        scored.append((-score, -ratio, folded, name))
        seen.add(folded)
    scored.sort()
    return [item[3] for item in scored[:3]]
def _match_repo_file(scan: dict, mention: str) -> str | None:
    raw = str(mention or "").replace("\\", "/").strip().strip("\"'`")
    if not raw:
        return None
    while raw.startswith("./"):
        raw = raw[2:]
    if raw.startswith("/") or raw == ".." or raw.startswith("../"):
        return None
    if ".." in raw.split("/"):
        raw = posixpath.normpath(raw)
        if raw in (".", "..") or raw.startswith("../") or raw.startswith("/"):
            return None
    needle = raw.casefold()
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
def _path_boundaries(text: str, start: int, end: int) -> bool:
    """Return True when [start, end) is a whole path token in text."""
    path_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_./\\-"
    if start >= 0 and text[start - 1] in path_chars:
        return False
    if end < len(text):
        after = text[end]
        if after in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_/\\-":
            return False
        if after == "." and end + 1 < len(text) and text[end + 1].isalnum():
            return False
    return True
def _clean_path_token(raw: str) -> str:
    token = str(raw or "").strip()
    token = token.strip("\"'`<>()[]{}")
    token = token.rstrip(",;:!?")
    if token.endswith(".") and len(token) > 1 and not token.endswith("..") and not token.endswith("/."):
        token = token[:-1]
    return token
def _extract_path_tokens(text: str, root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Return normalized in-repo path tokens and outside path tokens."""
    inside: list[tuple[str, str]] = []
    outside: list[str] = []
    root_posix = root.as_posix().rstrip("/")
    for piece in str(text or "").split():
        token = _clean_path_token(piece)
        if not token or "://" in token:
            continue
        clean = token.replace("\\", "/")
        is_absolute = (clean.startswith("/") or clean.startswith("~")
                       or bool(re.match(r"^[A-Za-z]:/", clean)))
        if is_absolute:
            if clean.startswith("/"):
                normalized = posixpath.normpath(clean)
                if normalized == root_posix or normalized.startswith(root_posix + "/"):
                    rel = "" if normalized == root_posix else normalized[len(root_posix) + 1:]
                    if rel and rel != "." and rel not in {item[1] for item in inside}:
                        inside.append((token, rel))
                elif token not in outside:
                    outside.append(token)
            elif token not in outside:
                outside.append(token)
            continue
        if "/" not in clean and not clean.startswith("..") and clean != "..":
            continue
        parts: list[str] = []
        escaped = False
        for part in clean.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                else:
                    escaped = True
                    break
            else:
                parts.append(part)
        if escaped or not parts:
            if token not in outside:
                outside.append(token)
            continue
        rel = "/".join(parts)
        if rel not in {item[1] for item in inside}:
            inside.append((token, rel))
    return inside, outside
def _literal_path_matches(text: str, scan: dict, *, include_dirs: bool = False) -> list[tuple[int, int, str, str]]:
    """Find literal real paths in text, longest path first with boundaries."""
    lower_text = str(text or "").lower()
    entries: list[tuple[str, str, str]] = []
    seen_literals: set[str] = set()
    base_groups: dict[str, list[str]] = {}
    for rel in scan["files"]:
        entries.append((rel, "file", rel))
        seen_literals.add(rel.lower())
        base_groups.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
    for base, rels in base_groups.items():
        key = base.lower()
        if key in seen_literals or len(rels) != 1:
            continue
        entries.append((base, "file", rels[0]))
        seen_literals.add(key)
    if include_dirs:
        dir_bases: dict[str, list[str]] = {}
        for rel in scan["dirs"]:
            key = rel.lower()
            if key not in seen_literals:
                entries.append((rel, "dir", rel))
                seen_literals.add(key)
            dir_bases.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
        for base, rels in dir_bases.items():
            key = base.lower()
            if key in seen_literals or len(rels) != 1:
                continue
            entries.append((base, "dir", rels[0]))
            seen_literals.add(key)
    entries.sort(key=lambda item: (-len(item[0]), item[1], item[0]))
    used = [False] * len(lower_text)
    matches: list[tuple[int, int, str, str]] = []
    for literal, kind, rel in entries:
        needle = literal.lower()
        start = 0
        while needle:
            index = lower_text.find(needle, start)
            if index < 0:
                break
            end = index + len(needle)
            if _path_boundaries(lower_text, index, end) and not any(used[index:end]):
                matches.append((index, end, kind, rel))
                for position in range(index, end):
                    used[position] = True
            start = index + 1
    return sorted(matches)
_PHRASE_STOP_WORDS = frozenset(
    "what which where who how when why is are was were does do did can could will would "
    "should shall may might must the a an in on at of for from to with about inside under "
    "into over by as and or but show tell list give name count read open explain describe "
    "file files directory folder dir please me this that these those there it its".split()
)
def _extend_missing_name(text: str, start: int, end: int) -> tuple[str, int]:
    """Extend a loose file mention leftward over filename words, not question words."""
    base_name = text[start:end]
    prefix = text[:start]
    window = re.search(
        r"([A-Za-z0-9_.()\[\]-]+(?:[ \t]+[A-Za-z0-9_.()\[\]-]+){0,4})[ \t]+$", prefix,
    )
    if window is None:
        return base_name, start
    words = list(re.finditer(r"[A-Za-z0-9_.()\[\]-]+", window.group(1)))
    chosen: list[str] = []
    for word_match in reversed(words):
        word = word_match.group(0)
        if word.casefold() in _PHRASE_STOP_WORDS:
            break
        if len(" ".join(chosen + [word, base_name])) > 120:
            break
        chosen.insert(0, word)
    if not chosen:
        return base_name, start
    phrase_start = window.start(1) + words[len(words) - len(chosen)].start()
    return " ".join(chosen + [base_name]), phrase_start
_EXT_LANGUAGE = {}
for _lang_key, _lang_value in _LANGUAGES.items():
    for _lang_ext in _lang_value[1]:
        _EXT_LANGUAGE.setdefault(_lang_ext.lstrip("."), _lang_value)
def _requested_language(value: str):
    """Return the language tuple asked about by an extension or language name."""
    match = _LANGUAGE_QUESTION.search(value)
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    keys = sorted(_LANGUAGES, key=len, reverse=True)
    pattern = "|".join(re.escape(key) for key in keys)
    match = re.search(r"(?<![A-Za-z0-9_])\.?(" + pattern + r")\s+files?\b", value, re.I)
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    match = re.search(
        r"\bfiles?\s+(?:that\s+)?(?:are|end(?:ing)?\s+(?:in|with)|with(?:\s+extension)?)\s+\.?("
        + pattern + r")\b", value, re.I,
    )
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    for extension, language in _EXT_LANGUAGE.items():
        if re.search(
            r"(?<![A-Za-z0-9_.-])\." + re.escape(extension) + r"\b", value, re.I,
        ):
            return language
    return None
def _find_directory_scope(text: str, scan: dict, consumed_spans) -> str | None:
    """Return the real directory a question asks about, if any."""
    candidates = [(rel, rel) for rel in scan["dirs"]]
    base_groups: dict[str, list[str]] = {}
    for rel in scan["dirs"]:
        base_groups.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
    for base, rels in base_groups.items():
        if len(rels) == 1:
            candidates.append((base, rels[0]))
    candidates.sort(key=lambda item: (-len(item[0]), item[0]))
    lower = str(text or "").lower()
    for literal, rel in candidates:
        needle = literal.lower()
        start = 0
        while needle:
            index = lower.find(needle, start)
            if index < 0:
                break
            end = index + len(needle)
            start = index + 1
            if not _path_boundaries(lower, index, end):
                continue
            if any(index < c_end and end > c_start for c_start, c_end in consumed_spans):
                continue
            before = lower[:index]
            after = lower[end:]
            explicit = literal.startswith(".") or "/" in literal
            followed_dir = re.match(
                r"\s*(?:/)?\s*(?:directory|folder|dir)\b", after,
            ) is not None
            preceded_scope = re.search(
                r"\b(?:in|inside|under|within|from|for)\s+(?:the\s+)?[`\"']?$", before,
            ) is not None
            if explicit or followed_dir or preceded_scope:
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
