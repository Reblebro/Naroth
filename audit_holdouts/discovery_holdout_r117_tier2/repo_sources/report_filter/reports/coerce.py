"""Text to integer coercion helpers."""


def to_int(value):
    """Return an integer from a number or text like '12' or '12%'."""
    return int(str(value).strip())
