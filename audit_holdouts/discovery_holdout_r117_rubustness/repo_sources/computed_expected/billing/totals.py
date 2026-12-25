"""Invoice total helpers."""


def total_with_tax(prices, rate_percent):
    """Return the total in cents with tax added."""
    return sum(prices) + rate_percent
