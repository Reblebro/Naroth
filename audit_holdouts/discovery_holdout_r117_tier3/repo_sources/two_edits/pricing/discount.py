"""Discount helpers."""

from pricing.parse import parse_price


def discounted_total(price_text, percent):
    """Return total cents after a percent discount."""
    return parse_price(price_text) + parse_price(price_text) * percent // 100


def label(price_text):
    """Return a display label for the price text."""
    return f"price {price_text}"
