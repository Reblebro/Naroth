"""Small statistics helpers."""


def average(values):
    """Return the average of values, or 0 for an empty list."""
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)


def spread(values):
    """Return the difference between max and min, or 0 when empty."""
    if not values:
        return 0
    return max(values) - min(values)
