"""Cart totals, discounts, and shipping for small shop orders."""

from .formatting import format_cents

FREE_SHIPPING_THRESHOLD_CENTS = 5000
STANDARD_SHIPPING_CENTS = 450


def line_total(unit_price_cents, quantity):
    """Return the total in cents for a quantity of one item."""
    return unit_price_cents * quantity


def discounted_price(price_cents, discount_percent):
    """Return the price in cents after a percentage discount."""
    return price_cents + (price_cents * discount_percent // 100)


def shipping_fee(subtotal_cents):
    """Return the shipping fee in cents for a cart subtotal."""
    if subtotal_cents >= FREE_SHIPPING_THRESHOLD_CENTS:
        return 0
    return STANDARD_SHIPPING_CENTS


def receipt_lines(items, discount_percent=0):
    """Return formatted receipt lines for (name, unit_price_cents, quantity) items."""
    lines = []
    subtotal = 0
    for name, unit_price_cents, quantity in items:
        total = line_total(unit_price_cents, quantity)
        discounted = discounted_price(total, discount_percent)
        subtotal += discounted
        lines.append(
            f"{name} x{quantity}: {format_cents(total)} -> {format_cents(discounted)}"
        )
    shipping = shipping_fee(subtotal)
    lines.append(f"Shipping: {format_cents(shipping)}")
    lines.append(f"Total: {format_cents(subtotal + shipping)}")
    return lines
