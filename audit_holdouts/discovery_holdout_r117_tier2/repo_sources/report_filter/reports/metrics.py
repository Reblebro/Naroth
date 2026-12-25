"""Metric counting helpers."""

from reports.coerce import to_int


def count_over(values, limit):
    """Return how many values are above limit."""
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) > bound)


def count_under(values, limit):
    """Return how many values are below limit."""
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) < bound)


def range_size(low, high):
    """Return how many integers are from low to high inclusive."""
    return to_int(high) - to_int(low) + 1
