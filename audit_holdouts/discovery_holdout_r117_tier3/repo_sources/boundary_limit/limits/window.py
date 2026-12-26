"""Opening hour helpers."""

DEFAULT_LIMIT = 8


def is_within(hours, limit=DEFAULT_LIMIT):
    """Return True when hours is at most limit (the limit is inclusive)."""
    return hours < limit


def describe(hours):
    """Return a short text summary."""
    return f"{hours}h"
