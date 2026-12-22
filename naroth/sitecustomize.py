"""Early Ctrl+C guard for Naroth CLI startup.

bin/naroth and the CLI test launchers put the naroth directory on PYTHONPATH,
so Python loads this small module during site setup, before runpy imports the
CLI package. It uses the built-in _signal module so almost no Python code runs
before the handler is active. main() restores the normal KeyboardInterrupt
handler before any task or chat work runs.
"""
import _signal
import os
import sys

_STARTUP_INTERRUPT_TEXT = {
    "Simple": "Stopped before the chat started. Nothing was read or changed. Run naroth again when ready.",
    "Smart": "Naroth stopped before startup finished. Nothing was read or changed. Start it again when ready.",
    "Super": "Startup stopped early. No files were read or changed. Launch Naroth again when ready.",
    "Ultra": "Startup was interrupted before the session opened. Nothing was read or changed. Run Naroth again when ready.",
    "MAX": "MAX STOPPED DURING STARTUP. NOTHING WAS READ OR CHANGED. RUN MAX AGAIN WHEN READY.",
}


def _level_name(level):
    lowered = str(level).casefold()
    for name in _STARTUP_INTERRUPT_TEXT:
        if lowered == name.casefold():
            return name
    return "Smart"


def _requested_level(argv):
    args = list(argv)
    for index, item in enumerate(args):
        if item == "--level" and index + 1 < len(args):
            return _level_name(args[index + 1])
        if isinstance(item, str) and item.startswith("--level="):
            return _level_name(item.split("=", 1)[1])
    return "Smart"


def _startup_interrupt_handler(signum, frame):
    try:
        level = _requested_level(sys.argv)
        sys.stdout.write("naroth: " + _STARTUP_INTERRUPT_TEXT[level] + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        pass
    os._exit(130)


try:
    if sys.argv and sys.argv[0] == "-m":
        _signal.signal(_signal.SIGINT, _startup_interrupt_handler)
except (ValueError, OSError, AttributeError):
    pass
