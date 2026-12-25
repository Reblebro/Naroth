"""Collect bounded evidence skips for one discovery run."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

_ACTIVE = ContextVar("naroth_probe_skips", default=None)


@contextmanager
def capture():
    state = {"count": 0, "items": []}
    token = _ACTIVE.set(state)
    try:
        yield state
    finally:
        _ACTIVE.reset(token)


def record(step: str, path: str, node, exc: BaseException, *, subject: str | None = None) -> None:
    state = _ACTIVE.get()
    if state is None:
        return
    state["count"] += 1
    state["items"].append({
        "step": step,
        "path": str(path),
        "function": subject,
        "example": "line " + str(getattr(node, "lineno", "?")),
        "reason": f"{type(exc).__name__}: {exc}",
    })


def record_example(step: str, source: str, args: tuple, expected, exc: BaseException,
                   *, subject: str) -> None:
    # A candidate that fails by type or operation is disproved by the example.
    # A budget failure cannot disprove it: real Python may complete and pass.
    bounded_reasons = (
        "budget", "loop bound", "integer value is outside supported bounds",
        "float value is outside supported bounds",
        "string value is outside supported bounds",
    )
    if not isinstance(exc, ValueError) or not str(exc).startswith(bounded_reasons):
        return
    state = _ACTIVE.get()
    if state is None:
        return
    item = {
        "step": step,
        "path": str(source).removeprefix("repository:"),
        "function": subject,
        "example": f"{args!r} -> {expected!r}",
        "reason": f"{type(exc).__name__}: {exc}",
    }
    if item not in state["items"]:
        state["count"] += 1
        state["items"].append(item)
