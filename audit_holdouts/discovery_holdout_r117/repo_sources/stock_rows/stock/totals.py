"""Stock helpers for rows loaded from CSV text."""


def total_units(rows):
    """Return the total units from rows of text values."""
    return sum(row["units"] for row in rows)


def low_stock(rows, threshold):
    """Return names of rows with units below threshold."""
    return [row["name"] for row in rows if int(row["units"]) < threshold]
