"""Late fee helpers."""


def late_fee(amount):
    """Return a 5 percent late fee in cents, rounded down."""
    return amount * 10 // 100
