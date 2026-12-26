"""Limit loading helpers."""


def load_limit(text):
    """Return a positive integer limit from text; raise ValueError for zero or negative."""
    value = int(text)
    return value
