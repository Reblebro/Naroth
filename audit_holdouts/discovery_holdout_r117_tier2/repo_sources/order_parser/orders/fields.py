"""Order field validation helpers."""


def require_positive(value, name):
    """Return value if it is positive; otherwise raise ValueError naming the field."""
    if value <= 0:
        raise ValueError(name + " must be positive")
    return value
