"""Chat command handler for /undo, kept separate to bound chat.py size."""
from __future__ import annotations

from . import undo_journal, voice


def _history_too_old(session) -> bool:
    if getattr(session, "folded_tasks", 0) > 0:
        return True
    for turn in getattr(session, "turns", []) or []:
        if isinstance(turn, dict) and turn.get("kind") == "task":
            changed = turn.get("changed")
            if isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed):
                return True
    return False


def handle_undo(session) -> None:
    """Handle /undo for a chat session with level-voice output."""
    level = session.level
    if session.repo is None:
        session._out(voice.undo_no_repo_reply(level))
        return
    result = undo_journal.undo_latest(session.repo, session.home)
    outcome = result.get("outcome")
    if outcome == "empty":
        if _history_too_old(session):
            session._out(voice.undo_too_old_reply(level))
        else:
            session._out(voice.undo_empty_reply(level))
        return
    if outcome == "too_old":
        session._out(voice.undo_too_old_reply(level))
        return
    if outcome == "outside":
        session._out(voice.undo_outside_repo_reply(level, result.get("path", "")))
        return
    if outcome == "protected":
        session._out(voice.undo_protected_reply(level, result.get("path", "")))
        return
    if outcome != "done":
        session._out(voice.undo_error_reply(level, result.get("detail", "undo failed")))
        return
    events = result.get("events") if isinstance(result.get("events"), list) else []
    restored = sum(1 for item in events if isinstance(item, dict) and item.get("restored"))
    if restored:
        session._out(voice.undo_header_reply(level, restored))
    for item in events:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if item.get("restored"):
            session._out(voice.undo_restored_line(level, path, int(item.get("lines", 0))))
            continue
        reason = item.get("reason")
        if reason == "changed":
            line = voice.undo_skip_changed_reply(level, path)
        elif reason == "created":
            line = voice.undo_skip_created_reply(level, path)
        elif reason == "not_regular":
            line = voice.undo_skip_not_regular_reply(level, path)
        elif reason == "write_error":
            line = voice.undo_skip_write_error_reply(level, path)
        else:
            line = voice.undo_skip_missing_reply(level, path)
        session._out(line)
    if restored:
        session._load_project_instruction()


def handle_redo(session) -> None:
    """Handle /redo for a chat session with level-voice output."""
    level = session.level
    if session.repo is None:
        session._out(voice.redo_no_repo_reply(level))
        return
    result = undo_journal.redo_latest(session.repo, session.home)
    outcome = result.get("outcome")
    if outcome == "empty":
        session._out(voice.redo_empty_reply(level))
        return
    if outcome == "outside":
        session._out(voice.redo_outside_repo_reply(level, result.get("path", "")))
        return
    if outcome == "protected":
        session._out(voice.redo_protected_reply(level, result.get("path", "")))
        return
    if outcome == "changed":
        session._out(voice.redo_changed_reply(level, result.get("path", "")))
        return
    if outcome != "done":
        session._out(voice.redo_error_reply(level, result.get("detail", "redo failed")))
        return
    events = result.get("events") if isinstance(result.get("events"), list) else []
    restored = sum(1 for item in events if isinstance(item, dict) and item.get("restored"))
    if restored:
        session._out(voice.redo_header_reply(level, restored))
    for item in events:
        if not isinstance(item, dict) or not item.get("restored"):
            continue
        path = str(item.get("path") or "")
        session._out(voice.redo_restored_line(level, path, int(item.get("lines", 0))))
    if restored:
        session._load_project_instruction()
