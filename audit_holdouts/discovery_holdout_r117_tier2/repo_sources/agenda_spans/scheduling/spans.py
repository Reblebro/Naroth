"""Span helpers for clock times in minutes."""


def span_minutes(start, end):
    """Return minutes from start to end; end must not be before start."""
    if end < start:
        raise ValueError("end must not be before start")
    return end - start
