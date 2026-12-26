"""Price text parsing helpers."""


def parse_price(text):
    """Return cents from a dollar text such as '$12'."""
    return int(text.lstrip("$")) * 10
