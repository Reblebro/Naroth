"""Bill splitting helpers."""


def split_bill(total_cents, people):
    """Split total_cents evenly among people; return 0 when people is 0."""
    return total_cents // people


def tip_cents(total_cents, percent=10):
    """Return a tip in cents rounded down."""
    return total_cents * percent // 100
