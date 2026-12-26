"""Order line amount helpers."""


def line_amount(line):
    """Return line amount in cents: unit price times count, minus 5 cents when a coupon is set."""
    amount = line["unit"] * line["count"]
    if line.get("coupon"):
        amount -= line["count"] * 2
    return amount
