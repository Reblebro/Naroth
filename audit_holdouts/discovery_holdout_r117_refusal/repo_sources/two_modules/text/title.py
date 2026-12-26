"""Title cleanup helpers."""

from text.alpha import normalize


def clean_title(value):
    """Return a clean title for display."""
    return normalize(value)
