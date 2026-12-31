"""Reader for call relationships already found by the gap probe.

The graph joins data the gap probe already defines:

- ``called_functions`` names the ``(module, function)`` pairs called in test
  method bodies.
- ``test_call_sites`` names candidate callers with their unittest ids.

The default ``build`` uses an in-memory per-run cache of that probe data.  Each
cache entry is keyed by the test file path, ``mtime_ns``, ``size`` and the
sorted tuple of local ``naroth_cli`` module names.  A cache hit does not read or
parse the test file.  The cache has no entry cap, so a warm build parses nothing
for a tree of any size.  On each scan, the tree's resolved ``tests`` scan root
is ``(base / "tests").resolve()``.  The prune rule is direct-child ownership:
it drops a cache key only when the key's parent directory is that scan root (a
scan reads only top-level ``test_*.py`` files there), so entries for test files
that were deleted or renamed away are dropped, while a key that lies inside the
scan root but belongs to a deeper nested tree with its own root is kept.  Each
tree base also remembers its last resolved ``tests`` root; on a rebuild that
resolves a different root, such as a retargeted ``tests`` symlink, keys whose
parent directory is the old resolved root and that are not live under the new
root are dropped.  A symlinked external ``tests`` directory therefore drops a
stale key both when its test file is deleted through the symlink and when the
link is retargeted to another external directory.  On a cold cache miss,
default ``build`` reads and parses each ``tests/test_*.py`` file once and runs
the gap probe's own tree extractor twice on that one tree (strict calls, then
full call sites with nested scopes, references and embedded Python strings);
embedded strings are parsed only on that cold miss.  Callers that already hold
the probe data can pass ``called_pairs`` and ``call_sites`` and skip the cache
and all parsing.

Known limit: nested ``def``, ``lambda``, reference-only, and
embedded-string-only callers are missed by ``called_functions`` because its
scan stays at test-method top-level executed calls, so a pair reached only by
those four caller kinds has no pair and ``who_calls`` returns ``[]`` for it
even though the full call sites return all four probe caller kinds.  That is a
false negative, pinned by tests.  This module is a reader, not a second parser:
the round 91 call-count probe remains the only gate for closing an
untested-function gap.

The repository call-site lookup (``repo_call_sites``) scans the Python source
files named by a repo question and answers who calls a named function.  Every
result names the calling file, line, calling function, and caller kind: a
direct call, a reference-only use, a string-only use, and an
unresolved indirect use that the graph cannot resolve and reports without
guessing.  A function with no callers returns an empty caller list, so the
chat path can report zero callers instead of refusing.  It reads real files, never
invents a call site, and does not change the test-graph cache or the round 91
call-count gate.
"""
from __future__ import annotations

import ast
from collections import defaultdict
import os
from pathlib import Path
import stat

from . import gap_discovery

__all__ = [
    "SymbolGraph", "build", "gap_data", "repo_call_sites", "who_calls",
]

_SCAN_CACHE: dict[
    tuple[str, int, int, tuple[str, ...]],
    tuple[tuple[dict, ...], tuple[dict, ...]],
] = {}
_SCAN_ROOT_BY_TREE: dict[str, str] = {}


def _clean_pair(module, function) -> tuple[str, str] | None:
    if not isinstance(module, str) or not isinstance(function, str):
        return None
    module_text = module.strip()
    function_text = function.strip()
    if module_text is None or function_text is None:
        return None
    if "\x00" in module_text or "\x00" in function_text:
        return None
    return module_text, function_text


def _caller_parts(caller_id) -> tuple[str, str] | None:
    if not isinstance(caller_id, str):
        return None
    text = caller_id.strip()
    if not text or "\x00" in text or "." not in text:
        return None
    module, function = text.rsplit(".", 1)
    module = module.strip()
    function = function.strip()
    if not module or not function:
        return None
    return module, function


class SymbolGraph:
    """Read-only graph of called module/function pairs and their callers."""

    def __init__(self, pairs=(), edges=()):
        normalized_pairs: set[tuple[str, str]] = set()
        for item in pairs or ():
            if isinstance(item, (tuple, list)) and len(item) == 2:
                pair = _clean_pair(item[0], item[1])
                if pair is not None:
                    normalized_pairs.add(pair)
        self._pairs = tuple(sorted(normalized_pairs))
        self._callers: dict[tuple[str, str], set[str]] = defaultdict(set)
        self._calls: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for item in edges or ():
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                continue
            target_raw, caller_raw = item
            if not isinstance(target_raw, (tuple, list)) or len(target_raw) != 2:
                continue
            target = _clean_pair(target_raw[0], target_raw[1])
            if target is None or target not in normalized_pairs:
                continue
            if not isinstance(caller_raw, str):
                continue
            caller = caller_raw.strip()
            if not caller or "\x00" in caller:
                continue
            self._callers[target].add(caller)
            self._calls[caller].add(target)

    @property
    def pairs(self) -> list[tuple[str, str]]:
        """Return the sorted module/function pairs from called_functions."""
        return list(self._pairs)

    def has_pair(self, module, function) -> bool:
        pair = _clean_pair(module, function)
        return pair is not None and pair in self._pairs

    def who_calls(self, module, function) -> list[str]:
        """Return sorted unittest ids that call this module/function pair."""
        pair = _clean_pair(module, function)
        if pair is None:
            return []
        return sorted(self._callers.get(pair, ()))

    def caller_pairs(self, module, function) -> list[tuple[str, str]]:
        """Return sorted (module, function) pairs parsed from caller test ids."""
        pair = _clean_pair(module, function)
        if pair is None:
            return []
        callers: set[tuple[str, str]] = set()
        for caller in self._callers.get(pair, ()):
            parts = _caller_parts(caller)
            if parts is not None:
                callers.add(parts)
        return sorted(callers)

    def calls_from(self, caller) -> list[tuple[str, str]]:
        """Return sorted target pairs called by one unittest id."""
        if not isinstance(caller, str):
            return []
        text = caller.strip()
        if not text:
            return []
        return sorted(self._calls.get(text, ()))

    def edges(self) -> list[tuple[str, str, str]]:
        """Return sorted (module, function, caller) edges."""
        return sorted(
            (target[0], target[1], caller)
            for target, callers in self._callers.items()
            for caller in callers
        )


def _scan_test_file(path: Path, base: Path, local_modules, *,
                    parsed_tree=None, parsed_text=None) -> tuple[tuple[dict, ...], tuple[dict, ...]]:
    """Scan one test file once with the gap probe's tree extractor."""
    if parsed_tree is not None and isinstance(parsed_text, str):
        tree = parsed_tree
        text = parsed_text
    else:
        try:
            raw = path.read_bytes()
        except OSError:
            return (), ()
        if b"\x00" in raw:
            return (), ()
        text = raw.decode("utf-8", "replace")
        try:
            tree = ast.parse(text, filename=path.name)
        except (SyntaxError, ValueError, RecursionError):
            return (), ()
    try:
        label = path.relative_to(base).as_posix()
    except ValueError:
        label = path.name
    try:
        module_name = gap_discovery._test_module_name(path, base)
    except (OSError, ValueError):
        module_name = path.stem
    try:
        strict = tuple(gap_discovery._calls_in_tree(
            tree, text, label, module_name, local_modules,
        ))
    except RecursionError:
        strict = ()
    try:
        full = tuple(gap_discovery._calls_in_tree(
            tree, text, label, module_name, local_modules,
            include_nested=True, include_refs=True, scan_strings=True,
        ))
    except RecursionError:
        full = ()
    return strict, full


def _cached_gap_data(naroth_dir, *, parsed_test=None):
    """Return (called pairs, call sites) from the per-run file cache."""
    base = Path(naroth_dir)
    local_modules = gap_discovery._local_module_names(base)
    module_key = tuple(sorted(local_modules))
    parsed_path = None
    parsed_tree = None
    parsed_text = None
    if parsed_test is not None:
        try:
            raw_path, raw_text, raw_tree = parsed_test
            parsed_path = str(Path(raw_path).resolve())
            if isinstance(raw_text, str):
                parsed_text = raw_text
                parsed_tree = raw_tree
        except (TypeError, ValueError, OSError):
            parsed_path = None
            parsed_tree = None
            parsed_text = None
    pairs: set[tuple[str, str]] = set()
    sites: list[dict] = []
    live_paths: set[str] = set()
    for path in gap_discovery._test_file_paths(base):
        try:
            info = path.lstat()
            resolved = str(path.resolve())
            key = (resolved, info.st_mtime_ns, info.st_size, module_key)
        except OSError:
            continue
        live_paths.add(resolved)
        cached = _SCAN_CACHE.get(key)
        if cached is None:
            if parsed_tree is not None and resolved == parsed_path:
                cached = _scan_test_file(
                    path, base, local_modules,
                    parsed_tree=parsed_tree, parsed_text=parsed_text,
                )
            else:
                cached = _scan_test_file(path, base, local_modules)
            for old_key in [item for item in _SCAN_CACHE if item[0] == resolved]:
                _SCAN_CACHE.pop(old_key, None)
            _SCAN_CACHE[key] = cached
        strict, full = cached
        for site in strict:
            pair = _clean_pair(site.get("module"), site.get("name"))
            if pair is not None:
                pairs.add(pair)
        sites.extend(full)
    scan_root = None
    tree_root = None
    try:
        scan_root = (base / "tests").resolve()
        tree_root = str(base.resolve())
    except (OSError, RuntimeError, ValueError):
        scan_root = None
        tree_root = None
    if scan_root is not None:
        old_scan_root = None
        if tree_root is not None:
            old_raw = _SCAN_ROOT_BY_TREE.get(tree_root)
            if old_raw:
                old_scan_root = Path(old_raw)
            _SCAN_ROOT_BY_TREE[tree_root] = str(scan_root)
        for old_key in list(_SCAN_CACHE):
            try:
                key_parent = Path(old_key[0]).parent
                owned = key_parent == scan_root
                old_owned = (
                    old_scan_root is not None
                    and old_scan_root != scan_root
                    and key_parent == old_scan_root
                )
            except (OSError, ValueError):
                owned = False
                old_owned = False
            if (owned or old_owned) and old_key[0] not in live_paths:
                _SCAN_CACHE.pop(old_key, None)
    return pairs, sites


def gap_data(naroth_dir, *, parsed_test=None):
    """Return (called pairs, call sites) from the per-run cache.

    Call sites include nested scopes, references, and embedded Python strings.
    """
    return _cached_gap_data(naroth_dir, parsed_test=parsed_test)


def build(naroth_dir, *, called_pairs=None, call_sites=None) -> SymbolGraph:
    """Build a graph from called_functions and test_call_sites probe data.

    With neither argument, the default path uses the per-run gap-data cache keyed
    by each test file's path, mtime_ns, size and the local module names; a cold
    miss parses each test file once and there is no entry cap.  When either
    argument is given, the matching probe side is only run if it is missing.
    """
    if called_pairs is None and call_sites is None:
        called_pairs, call_sites = _cached_gap_data(naroth_dir)
    else:
        if called_pairs is None:
            called_pairs = gap_discovery.called_functions(naroth_dir)
        if call_sites is None:
            call_sites = gap_discovery.test_call_sites(naroth_dir)
    pairs: set[tuple[str, str]] = set()
    for item in called_pairs or ():
        if isinstance(item, (tuple, list)) and len(item) == 2:
            pair = _clean_pair(item[0], item[1])
            if pair is not None:
                pairs.add(pair)
    edges: list[tuple[tuple[str, str], str]] = []
    for site in call_sites or ():
        if not isinstance(site, dict):
            continue
        target = _clean_pair(site.get("module"), site.get("name"))
        caller = site.get("test_id")
        if target is None or not isinstance(caller, str):
            continue
        caller_text = caller.strip()
        if not caller_text or "\x00" in caller_text:
            continue
        edges.append((target, caller_text))
    return SymbolGraph(pairs, edges)


def who_calls(naroth_dir, module: str, function: str) -> list[str]:
    """Convenience query that builds the graph from the cached probe data."""
    return build(naroth_dir).who_calls(module, function)


_CALL_KIND_DIRECT = "direct call"
_CALL_KIND_REFERENCE = "reference-only use"
_CALL_KIND_STRING = "string-only use"
_CALL_KIND_UNRESOLVED = "unresolved indirect use"
_CALL_SITE_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".next",
})
_MAX_CALL_SITE_BYTES = 1024 * 1024


def _call_module_name(rel: str) -> str:
    parts = [part for part in str(rel).replace("\\", "/").split("/") if part]
    if parts and parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _module_named(module: str, modules) -> bool:
    if not module or not modules:
        return False
    text = module.strip(".")
    if not text:
        return False
    if text in modules:
        return True
    parts = text.split(".")
    for known in modules:
        known_parts = str(known).strip(".").split(".")
        if len(parts) <= len(known_parts) and known_parts[-len(parts):] == parts:
            return True
        if len(known_parts) <= len(parts) and parts[-len(known_parts):] == known_parts:
            return True
    return False


def _dotted_parts(node) -> tuple[str, ...] | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    parts.reverse()
    return tuple(parts)


def _definitions_in_body(body, prefix=()):
    for stmt in _scope_statements(body):
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qual = ".".join(prefix + (stmt.name,))
            yield qual, stmt
            yield from _definitions_in_body(stmt.body, prefix + (stmt.name,))
        elif isinstance(stmt, ast.ClassDef):
            qual = ".".join(prefix + (stmt.name,))
            yield from _definitions_in_body(stmt.body, prefix + (stmt.name,))


def _scope_statements(body):
    for stmt in body:
        yield stmt
        if isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While,
                             ast.With, ast.AsyncWith)):
            yield from _scope_statements(stmt.body)
            yield from _scope_statements(getattr(stmt, "orelse", []))
        elif isinstance(stmt, ast.Try) or isinstance(stmt, getattr(ast, "TryStar", ())):
            yield from _scope_statements(stmt.body)
            for handler in stmt.handlers:
                yield from _scope_statements(handler.body)
            yield from _scope_statements(stmt.orelse)
            yield from _scope_statements(stmt.finalbody)


def _same_scope_nodes(node):
    yield node
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                         ast.ClassDef, ast.Lambda)):
        return
    for child in ast.iter_child_nodes(node):
        yield from _same_scope_nodes(child)


def _import_bound_names(node) -> list[str]:
    names: list[str] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            names.append(alias.asname or alias.name.split(".", 1)[0])
    elif isinstance(node, ast.ImportFrom):
        for alias in node.names:
            if alias.name != "*":
                names.append(alias.asname or alias.name)
    return names


def _function_shadowed_names(func_node) -> set[str]:
    names: set[str] = set()
    arguments = list(func_node.args.posonlyargs) + list(func_node.args.args) \
        + list(func_node.args.kwonlyargs)
    if func_node.args.vararg:
        arguments.append(func_node.args.vararg)
    if func_node.args.kwarg:
        arguments.append(func_node.args.kwarg)
    for arg in arguments:
        if arg.arg not in ("self", "cls"):
            names.add(arg.arg)

    def walk(node):
        if isinstance(node, ast.Lambda):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
            return
        if isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in func_node.body:
        walk(stmt)
    return names


class _CallSiteScanner:
    """Scan one parsed Python file for call sites of one named function."""

    def __init__(self, rel, tree, target_name, target_modules, known_modules):
        self.rel = rel
        self.tree = tree
        self.target_name = target_name
        self.target_modules = target_modules
        self.known_modules = known_modules
        self.local_module = _call_module_name(rel)
        self.module_imports: dict[str, str] = {}
        self.function_imports: dict[str, tuple[str, str]] = {}
        self.star_imports: set[str] = set()
        self.local_functions: set[str] = set()
        self.module_shadowed: set[str] = set()
        self.callers: list[dict] = []
        self.unresolved: list[dict] = []
        self._seen: set[tuple[str, int, str, str]] = set()
        self._prepare_module()

    def _prepare_module(self):
        for stmt in self.tree.body:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                self._record_import(
                    stmt, self.module_imports, self.function_imports,
                    self.star_imports,
                )
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.local_functions.add(stmt.name)
                self.function_imports.pop(stmt.name, None)
                self.module_imports.pop(stmt.name, None)
                self.module_shadowed.discard(stmt.name)
            elif isinstance(stmt, ast.ClassDef):
                self.module_shadowed.add(stmt.name)
        for stmt in self.tree.body:
            if isinstance(stmt, (ast.Import, ast.ImportFrom,
                                 ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                continue
            for node in _same_scope_nodes(stmt):
                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    self.module_shadowed.add(node.id)

    def _record_import(self, node, module_imports, function_imports, star_imports):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    module_imports[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    module_imports[top] = top
            return
        if not isinstance(node, ast.ImportFrom):
            return
        if node.level:
            parts = [part for part in self.rel.replace("\\", "/").split("/")[:-1]
                     if part]
            drop = node.level - 1
            if drop:
                parts = parts[:-drop] if drop <= len(parts) else []
            if node.module:
                parts = parts + node.module.split(".")
            base = ".".join(parts)
        else:
            base = node.module or ""
        for alias in node.names:
            if alias.name == "*":
                if base:
                    star_imports.add(base)
                continue
            bound = alias.asname or alias.name
            full = base + "." + alias.name if base else alias.name
            if _module_named(full, self.known_modules):
                module_imports[bound] = full
            else:
                function_imports[bound] = (base, alias.name)

    def _resolve(self, node, ctx):
        mods = ctx["module_imports"]
        funcs = ctx["function_imports"]
        stars = ctx["star_imports"]
        shadowed = ctx["shadowed"]
        local_functions = ctx["local_functions"]
        if isinstance(node, ast.Name):
            name = node.id
            if name in shadowed:
                return ("unknown_name", name, None)
            if name in funcs:
                module, original = funcs[name]
                return ("resolved", module, original)
            if name in mods:
                return ("module_ref", mods[name], None)
            if name in local_functions:
                return ("resolved", self.local_module, name)
            if stars and name == self.target_name:
                for star in sorted(stars):
                    if self.target_modules is None or _module_named(star, self.target_modules):
                        return ("resolved", star, name)
                return ("unknown_name", name, None)
            if name == self.target_name:
                return ("unknown_name", name, None)
            return ("none", None, None)
        if isinstance(node, ast.Attribute):
            chain = _dotted_parts(node)
            attr = node.attr
            if chain is None:
                return ("unknown_attr", attr, None)
            root = chain[0]
            if root in shadowed:
                return ("unknown_attr", attr, None) if attr == self.target_name else ("none", None, None)
            if root in mods:
                base = mods[root]
                if len(chain) == 2:
                    return ("resolved", base, chain[1])
                return ("resolved", base + "." + ".".join(chain[1:-1]), chain[-1])
            if root == "self":
                return ("unknown_attr", attr, None) if attr == self.target_name else ("none", None, None)
            if attr == self.target_name:
                return ("unknown_attr", attr, chain)
            return ("none", None, None)
        return ("none", None, None)

    def _matches_target(self, module, name) -> bool:
        if name != self.target_name:
            return False
        if self.target_modules is None:
            return True
        return _module_named(module or "", self.target_modules)

    def _record(self, bucket, line, caller, kind, symbol):
        line_number = int(line or 0)
        key = (self.rel, line_number, caller, kind)
        if key in self._seen:
            return
        self._seen.add(key)
        bucket.append({
            "file": self.rel,
            "line": line_number,
            "caller": caller,
            "kind": kind,
            "function": symbol,
        })

    def _record_caller(self, line, caller, kind, symbol):
        self._record(self.callers, line, caller, kind, symbol)

    def _record_unresolved(self, line, caller, symbol):
        self._record(self.unresolved, line, caller, _CALL_KIND_UNRESOLVED, symbol)

    def _is_getattr_target(self, func, call_node) -> bool:
        if not isinstance(func, ast.Name) or func.id != "getattr":
            return False
        args = list(call_node.args)
        if len(args) >= 2 and isinstance(args[1], ast.Constant) \
                and args[1].value == self.target_name:
            return True
        for keyword in call_node.keywords:
            if keyword.arg == "name" and isinstance(keyword.value, ast.Constant) \
                    and keyword.value.value == self.target_name:
                return True
        return False

    def _check_call(self, node, caller, ctx):
        func = node.func
        if self._is_getattr_target(func, node):
            self._record_unresolved(node.lineno, caller, self.target_name)
            return
        if isinstance(func, ast.Call) and self._is_getattr_target(func.func, func):
            self._record_unresolved(node.lineno, caller, self.target_name)
            return
        status, first, second = self._resolve(func, ctx)
        if status == "resolved":
            if self._matches_target(first, second):
                self._record_caller(node.lineno, caller, _CALL_KIND_DIRECT, second)
            return
        if status in ("unknown_name", "unknown_attr") and first == self.target_name:
            self._record_unresolved(node.lineno, caller, self.target_name)

    def _check_reference(self, node, caller, ctx):
        if not isinstance(node, (ast.Name, ast.Attribute)):
            return
        if not isinstance(node.ctx, ast.Load):
            return
        status, first, second = self._resolve(node, ctx)
        if status == "resolved":
            if self._matches_target(first, second):
                self._record_caller(node.lineno, caller, _CALL_KIND_REFERENCE, second)
        elif status in ("unknown_name", "unknown_attr") and first == self.target_name:
            self._record_unresolved(node.lineno, caller, self.target_name)

    def _check_subscript(self, node, caller):
        if isinstance(node.slice, ast.Constant) \
                and node.slice.value == self.target_name:
            self._record_unresolved(node.lineno, caller, self.target_name)

    def _check_string(self, node, caller, ctx):
        value = node.value
        if not isinstance(value, str) or len(value) > 10000:
            return
        if "(" not in value or self.target_name not in value:
            return
        try:
            tree = ast.parse(value, filename="<embedded>")
        except (SyntaxError, ValueError, RecursionError):
            doctest_lines = []
            for raw_line in value.splitlines():
                stripped = raw_line.lstrip()
                for marker in (">>>", "..."):
                    if stripped.startswith(marker):
                        code = stripped[len(marker):]
                        if code.startswith(" "):
                            code = code[1:]
                        doctest_lines.append(code)
                        break
            if not doctest_lines:
                return
            try:
                tree = ast.parse(
                    "\n".join(doctest_lines), filename="<embedded>",
                )
            except (SyntaxError, ValueError, RecursionError):
                return
        embedded = {
            "module_imports": dict(ctx["module_imports"]),
            "function_imports": dict(ctx["function_imports"]),
            "star_imports": set(ctx["star_imports"]),
            "shadowed": set(ctx["shadowed"]),
            "local_functions": set(ctx["local_functions"]),
        }
        for stmt in tree.body:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                self._record_import(
                    stmt, embedded["module_imports"],
                    embedded["function_imports"], embedded["star_imports"],
                )
                for bound in _import_bound_names(stmt):
                    embedded["shadowed"].discard(bound)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                embedded["local_functions"].add(stmt.name)
                embedded["shadowed"].discard(stmt.name)
        found = False
        for sub in ast.walk(tree):
            if isinstance(sub, ast.Call):
                if self._is_getattr_target(sub.func, sub):
                    found = True
                    break
                if isinstance(sub.func, ast.Call) \
                        and self._is_getattr_target(sub.func.func, sub.func):
                    found = True
                    break
                status, first, second = self._resolve(sub.func, embedded)
                if status == "resolved":
                    if self._matches_target(first, second):
                        found = True
                        break
                elif status in ("unknown_name", "unknown_attr") and first == self.target_name:
                    found = True
                    break
            elif isinstance(sub, (ast.Name, ast.Attribute)) \
                    and isinstance(sub.ctx, ast.Load):
                status, first, second = self._resolve(sub, embedded)
                if status == "resolved":
                    if self._matches_target(first, second):
                        found = True
                        break
                elif status in ("unknown_name", "unknown_attr") and first == self.target_name:
                    found = True
                    break
        if found:
            self._record_caller(node.lineno, caller, _CALL_KIND_STRING, self.target_name)

    def _function_context(self, node, outer):
        mods = dict(outer["module_imports"])
        funcs = dict(outer["function_imports"])
        stars = set(outer["star_imports"])
        shadowed = set(outer["shadowed"]) | _function_shadowed_names(node)
        local_functions = set(outer["local_functions"])
        for stmt in node.body:
            for sub in _same_scope_nodes(stmt):
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    self._record_import(sub, mods, funcs, stars)
                    for bound in _import_bound_names(sub):
                        shadowed.discard(bound)
        return {
            "module_imports": mods, "function_imports": funcs,
            "star_imports": stars, "shadowed": shadowed,
            "local_functions": local_functions,
        }

    def _lambda_context(self, node, outer):
        shadowed = set(outer["shadowed"])
        arguments = list(node.args.posonlyargs) + list(node.args.args) \
            + list(node.args.kwonlyargs)
        if node.args.vararg:
            arguments.append(node.args.vararg)
        if node.args.kwarg:
            arguments.append(node.args.kwarg)
        for arg in arguments:
            if arg.arg not in ("self", "cls"):
                shadowed.add(arg.arg)
        return {
            "module_imports": dict(outer["module_imports"]),
            "function_imports": dict(outer["function_imports"]),
            "star_imports": set(outer["star_imports"]),
            "shadowed": shadowed,
            "local_functions": set(outer["local_functions"]),
        }

    def scan(self):
        ctx = {
            "module_imports": self.module_imports,
            "function_imports": self.function_imports,
            "star_imports": self.star_imports,
            "shadowed": set(self.module_shadowed),
            "local_functions": set(self.local_functions),
        }
        self._walk_block(self.tree.body, "<module>", ctx)
        return self.callers, self.unresolved

    def _walk_block(self, body, caller, ctx):
        for stmt in body:
            self._walk_node(stmt, caller, ctx, frozenset())

    def _walk_node(self, node, caller, ctx, skip_refs):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                self._walk_node(decorator, caller, ctx, skip_refs)
            for default in list(node.args.defaults) + list(node.args.kw_defaults):
                if default is not None:
                    self._walk_node(default, caller, ctx, skip_refs)
            qual = node.name if caller == "<module>" else caller + "." + node.name
            self._walk_block(node.body, qual, self._function_context(node, ctx))
            return
        if isinstance(node, ast.ClassDef):
            for decorator in node.decorator_list:
                self._walk_node(decorator, caller, ctx, skip_refs)
            for base in node.bases:
                self._walk_node(base, caller, ctx, skip_refs)
            for keyword in node.keywords:
                self._walk_node(keyword.value, caller, ctx, skip_refs)
            qual = node.name if caller == "<module>" else caller + "." + node.name
            class_ctx = {
                "module_imports": dict(ctx["module_imports"]),
                "function_imports": dict(ctx["function_imports"]),
                "star_imports": set(ctx["star_imports"]),
                "shadowed": set(ctx["shadowed"]),
                "local_functions": set(ctx["local_functions"]),
            }
            self._walk_block(node.body, qual, class_ctx)
            return
        if isinstance(node, ast.Lambda):
            for default in list(node.args.defaults) + list(node.args.kw_defaults):
                if default is not None:
                    self._walk_node(default, caller, ctx, skip_refs)
            self._walk_node(
                node.body, caller + ".<lambda>", self._lambda_context(node, ctx),
                skip_refs,
            )
            return
        if isinstance(node, ast.Call):
            self._check_call(node, caller, ctx)
            skip = set(skip_refs)
            if isinstance(node.func, (ast.Name, ast.Attribute)):
                skip.add(id(node.func))
            self._walk_node(node.func, caller, ctx, frozenset(skip))
            for arg in node.args:
                self._walk_node(arg, caller, ctx, frozenset(skip))
            for keyword in node.keywords:
                self._walk_node(keyword.value, caller, ctx, frozenset(skip))
            return
        if isinstance(node, (ast.Name, ast.Attribute)):
            if id(node) not in skip_refs and isinstance(node.ctx, ast.Load):
                self._check_reference(node, caller, ctx)
            for child in ast.iter_child_nodes(node):
                self._walk_node(child, caller, ctx, skip_refs)
            return
        if isinstance(node, ast.Constant):
            self._check_string(node, caller, ctx)
            return
        if isinstance(node, ast.Subscript):
            self._check_subscript(node, caller)
            for child in ast.iter_child_nodes(node):
                self._walk_node(child, caller, ctx, skip_refs)
            return
        for child in ast.iter_child_nodes(node):
            self._walk_node(child, caller, ctx, skip_refs)


def repo_call_sites(repo_root, function: str, *, module: str | None = None,
                    files=None, scope_files=None) -> dict:
    """Find call sites of one named function in repository Python files.

    Returns a dict with ``definitions``, ``ambiguous``, ``callers`` (each a
    dict with file, line, caller, kind and function), ``unresolved`` entries,
    and file counts.  Caller kinds are direct call, reference-only use,
    string-only use, and unresolved indirect use; unresolved uses are never
    counted as confirmed callers.  Zero callers returns an empty list; a
    missing or ambiguous definition is reported, never guessed.
    """
    root = Path(repo_root)
    raw = str(function or "").strip()
    qualifier = module.strip().strip(".") if isinstance(module, str) else None
    target_name = raw.rsplit(".", 1)[-1]
    if "." in raw and not qualifier:
        qualifier = raw.rsplit(".", 1)[0].strip(".") or None
    py_files: list[str] = []
    if files is None:
        try:
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                current = Path(dirpath)
                dirnames[:] = sorted(
                    name for name in dirnames
                    if name not in _CALL_SITE_SKIP_DIRS
                    and not (current / name).is_symlink()
                )
                for name in sorted(filenames):
                    if not name.endswith(".py"):
                        continue
                    candidate = current / name
                    try:
                        info = candidate.lstat()
                    except OSError:
                        continue
                    if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                        py_files.append(candidate.relative_to(root).as_posix())
        except OSError:
            py_files = []
    else:
        for item in files or ():
            text = str(item).replace("\\", "/").strip()
            if not text or not text.lower().endswith(".py"):
                continue
            if text.startswith("/") or ".." in text.split("/"):
                continue
            py_files.append(text)
    py_files = sorted(set(py_files))
    parsed: list[tuple[str, ast.AST]] = []
    skipped = 0
    for rel in py_files:
        path = root / rel
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) \
                    or info.st_size > _MAX_CALL_SITE_BYTES:
                skipped += 1
                continue
            raw_bytes = path.read_bytes()
        except OSError:
            skipped += 1
            continue
        if b"\x00" in raw_bytes:
            skipped += 1
            continue
        text = raw_bytes.decode("utf-8", "replace")
        try:
            tree = ast.parse(text, filename=rel)
        except (SyntaxError, ValueError, RecursionError):
            skipped += 1
            continue
        parsed.append((rel, tree))
    known_modules = {_call_module_name(rel) for rel, _tree in parsed}
    definitions: list[dict] = []
    for rel, tree in parsed:
        module_name = _call_module_name(rel)
        for qual, node in _definitions_in_body(tree.body):
            if node.name != target_name:
                continue
            definitions.append({
                "file": rel,
                "line": int(getattr(node, "lineno", 0) or 0),
                "qualname": qual,
                "module": module_name,
            })
    chosen = list(definitions)
    if qualifier:
        matched = []
        for item in chosen:
            qual_match = item["qualname"] == qualifier + "." + target_name \
                or item["qualname"].endswith("." + qualifier + "." + target_name)
            mod_match = _module_named(item["module"], {qualifier})
            if qual_match or mod_match:
                matched.append(item)
        chosen = matched
    scope = [str(item).replace("\\", "/") for item in (scope_files or ())]
    if scope and chosen:
        scoped = [item for item in chosen if item["file"] in scope]
        if scoped:
            chosen = scoped
    unique_defs: list[dict] = []
    seen_defs: set[tuple[str, str]] = set()
    for item in chosen:
        key = (item["file"], item["qualname"])
        if key not in seen_defs:
            seen_defs.add(key)
            unique_defs.append(item)
    chosen = unique_defs
    ambiguous = len(chosen) > 1
    if ambiguous:
        target_modules = None
    elif chosen:
        target_modules = {item["module"] for item in chosen}
    elif qualifier:
        target_modules = {qualifier}
    else:
        target_modules = None
    callers: list[dict] = []
    unresolved: list[dict] = []
    if not ambiguous:
        for rel, tree in parsed:
            scanner = _CallSiteScanner(
                rel, tree, target_name, target_modules, known_modules,
            )
            file_callers, file_unresolved = scanner.scan()
            callers.extend(file_callers)
            unresolved.extend(file_unresolved)
    callers.sort(key=lambda item: (item["file"], item["line"], item["caller"], item["kind"]))
    unresolved.sort(key=lambda item: (item["file"], item["line"], item["caller"]))
    return {
        "function": raw,
        "target": target_name,
        "definitions": chosen,
        "ambiguous": ambiguous,
        "callers": callers,
        "unresolved": unresolved,
        "target_modules": sorted(target_modules) if target_modules else [],
        "python_files": len(py_files),
        "parsed_files": len(parsed),
        "skipped_files": skipped,
    }
