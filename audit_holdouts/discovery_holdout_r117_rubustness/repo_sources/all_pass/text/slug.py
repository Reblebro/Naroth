"""Slug helpers."""


def slugify(title):
    """Return a lowercase slug for a title."""
    return "-".join(title.lower().split())
