"""Reader for call relationships already found by the gap probe.

The graph is built only from data ``gap_discovery`` already produces:

- ``called_functions`` names the ``(module, function)`` pairs called in test
  method bodies.
- ``test_call_sites`` names candidate callers with their unittest ids.

This module never parses Python source.  It joins the existing probe data into
a small read-only graph and answers "who calls this function".  The round 91
call-count probe remains the only gate for closing an untested-function gap.
"""
from __future__ import annotations

from collections import defaultdict

from . import gap_discovery

__all__ = ["SymbolGraph", "build", "who_calls"]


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


def build(naroth_dir, *, called_pairs=None, call_sites=None) -> SymbolGraph:
    """Build a graph from called_functions and test_call_sites probe data.

    When ``called_pairs`` or ``call_sites`` is given, that value is used as-is
    and the matching probe function is not run.
    """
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
    """Convenience query that builds the graph from the probe data once."""
    return build(naroth_dir).who_calls(module, function)
