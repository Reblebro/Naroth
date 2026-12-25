"""Discount price helpers."""


def discount_price(price, percent):
    """Return price after a percent discount; percent must be 0 to 100."""
    if price < 0 or price > 100:
        raise ValueError("price must be between 0 and 100")
    return price - price * percent // 100
