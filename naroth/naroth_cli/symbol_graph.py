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
"""
from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path

from . import gap_discovery

__all__ = ["SymbolGraph", "build", "gap_data", "who_calls"]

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
    if not module_text or not function_text:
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
