"""Order line normalization helpers."""

from orders.fields import require_positive


def line_total(record):
    """Return quantity times unit price in cents."""
    price = require_positive(record["price_cents"], "price_cents")
    quantity = require_positive(record.get("count"), "quantity")
    return quantity * price
