"""Item label helpers."""

from labels.plural import pluralize


def item_label(count, unit):
    """Return a label like '3 items' or '1 item'."""
    return f"{count} {pluralize(unit, count)}"


def item_code(unit):
    """Return a short code for a unit name."""
    return unit.upper()[:3]
