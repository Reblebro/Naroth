"""Cart charge helpers.

Each helper takes a text amount from the cart and returns cents.
"""

from cart.money import parse_cents


def subtotal_from_text(text):
    """Return the cart subtotal in cents."""
    return parse_cents(text)


def tax_from_text(text):
    """Return 10 percent tax in cents, rounded down."""
    return parse_cents(text) * 10 // 100


def discount_from_text(text):
    """Return 5 percent discount in cents, rounded down."""
    return parse_cents(text) * 5 // 100
