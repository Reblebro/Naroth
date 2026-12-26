"""Discount helpers."""


def discount(price, percent):
    """Return price after a percent discount, rounded down."""
    return price - price * percent // 100
