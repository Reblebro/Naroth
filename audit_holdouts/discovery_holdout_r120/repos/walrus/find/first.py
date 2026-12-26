def first_positive(values):
    """Return the first positive value, or None."""
    for v in values:
        if (n := v) >= 0:
            return n
    return None
