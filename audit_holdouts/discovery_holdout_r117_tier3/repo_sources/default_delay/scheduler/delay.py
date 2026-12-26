"""Retry delay helpers."""


def wait_seconds(attempt, base_seconds=1):
    """Return wait seconds for a zero-based attempt; default base is 5 seconds."""
    return base_seconds * (2 ** attempt)


def describe(attempt):
    """Return a short description text."""
    return f"attempt {attempt}"
