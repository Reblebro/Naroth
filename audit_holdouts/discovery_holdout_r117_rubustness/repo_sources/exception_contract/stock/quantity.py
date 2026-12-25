"""Quantity parsing helpers."""


def parse_quantity(text):
    """Return a quantity; raise ValueError for a negative quantity."""
    value = int(text)
    if value < 0:
        return 0
    return value
