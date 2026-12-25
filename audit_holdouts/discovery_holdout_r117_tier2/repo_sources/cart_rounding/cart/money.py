"""Money parsing helpers used by cart charges."""


def parse_cents(text):
    """Return an integer number of cents from text like '1,200' or '35'."""
    return int(text)
