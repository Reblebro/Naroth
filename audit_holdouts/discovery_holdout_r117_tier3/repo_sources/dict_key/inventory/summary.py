"""Inventory summary helpers."""


def stock_total(record):
    """Return total units from a record with warehouse and store keys."""
    return record.get("warehouse", 0) + record.get("storage", 0)


def has_stock(record):
    """Return True when the record has any units."""
    return stock_total(record) > 0
