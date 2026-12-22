"""Naroth local coding CLI.

Runs without API keys, cloud services, or third-party Python packages.
Structured edit plans use no planner. Free-text tasks use Naroth's
stdlib-only deterministic native planner with no network calls or external
model service.
"""
from __future__ import annotations

import os
import sys

try:
    import _signal
except ImportError:  # pragma: no cover - CPython always provides _signal
    _signal = None

__version__ = "1.0.0"
FORMAT = "naroth-coding-cli-v1"

_STARTUP_INTERRUPT_TEXT = {
    "Simple": "Stopped before the chat started. Nothing was read or changed. Run naroth again when ready.",
    "Smart": "Naroth stopped before startup finished. Nothing was read or changed. Start it again when ready.",
    "Super": "Startup stopped early. No files were read or changed. Launch Naroth again when ready.",
    "Ultra": "Startup was interrupted before the session opened. Nothing was read or changed. Run Naroth again when ready.",
    "MAX": "MAX STOPPED DURING STARTUP. NOTHING WAS READ OR CHANGED. RUN MAX AGAIN WHEN READY.",
}


def startup_interrupt_name(level: str) -> str:
    """Return the canonical level name for a startup interrupt message."""
    for name in _STARTUP_INTERRUPT_TEXT:
        if str(level).casefold() == name.casefold():
            return name
    return "Smart"


def startup_interrupt_reply(level: str = "Smart") -> str:
    """Return the clean startup Ctrl+C line for one level voice."""
    return _STARTUP_INTERRUPT_TEXT[startup_interrupt_name(level)]


def startup_interrupt_level(argv=None) -> str:
    """Return the requested level name from raw CLI arguments."""
    args = list(sys.argv if argv is None else argv)
    for index, item in enumerate(args):
        if item == "--level" and index + 1 < len(args):
            return startup_interrupt_name(args[index + 1])
        if isinstance(item, str) and item.startswith("--level="):
            return startup_interrupt_name(item.split("=", 1)[1])
    return "Smart"


def startup_interrupt_line(argv=None) -> str:
    """Return the complete startup interrupt line for raw CLI arguments."""
    return "naroth: " + startup_interrupt_reply(startup_interrupt_level(argv))


_startup_guard_installed = False
_startup_guard_previous = None


def _startup_sigint_handler(signum, frame):
    try:
        sys.stdout.write(startup_interrupt_line() + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        pass
    os._exit(130)


def install_startup_sigint_guard() -> bool:
    """Install the early Ctrl+C guard for CLI startup on the main thread."""
    global _startup_guard_installed, _startup_guard_previous
    if _startup_guard_installed:
        return True
    if _signal is None:
        return False
    try:
        _startup_guard_previous = _signal.getsignal(_signal.SIGINT)
        _signal.signal(_signal.SIGINT, _startup_sigint_handler)
    except (ValueError, OSError, AttributeError):
        return False
    _startup_guard_installed = True
    return True


def release_startup_sigint_guard() -> None:
    """Restore the normal KeyboardInterrupt handler once main starts."""
    global _startup_guard_installed
    if not _startup_guard_installed:
        return
    if _signal is not None:
        try:
            _signal.signal(_signal.SIGINT, _signal.default_int_handler)
        except (ValueError, OSError, AttributeError):
            pass
    _startup_guard_installed = False


if len(sys.argv) > 0 and sys.argv[0] == "-m":
    install_startup_sigint_guard()
