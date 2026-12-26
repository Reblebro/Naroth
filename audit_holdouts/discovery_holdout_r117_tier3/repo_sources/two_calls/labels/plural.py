"""Plural helpers."""


def pluralize(unit, count):
    """Return the unit word for a count; 1 is singular, all other counts are plural."""
    return unit if count != 1 else unit + "s"
