"""Formatting helpers for money values."""


def format_cents(amount_cents):
    """Return a dollar amount with a leading currency sign."""
    sign = "-" if amount_cents < 0 else ""
    value = abs(int(amount_cents))
    return f"{sign}${value // 100}.{value % 100:02d}"


def parse_cents(text):
    """Parse a dollar string such as '12.50' into cents."""
    text = str(text).strip()
    negative = text.startswith("-")
    if negative or text.startswith("+"):
        text = text[1:]
    if "." in text:
        dollars, cents = text.split(".", 1)
    else:
        dollars, cents = text, "00"
    cents = (cents + "00")[:2]
    value = int(dollars or "0") * 100 + int(cents)
    return -value if negative else value
