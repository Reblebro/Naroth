"""Clock time parsing helpers."""


def parse_clock(text):
    """Parse HH:MM text into minutes after midnight."""
    hours, minutes = text.split(":")
    h, m = int(hours), int(minutes)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError("clock time out of range: " + text)
    return h * 60 + m
