"""Rank label formatting helpers."""


def rank_label(position, name):
    """Return a label like '1. Alice'; name must be text."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    return f"{position}. {name.strip()}"
