"""Port parsing helpers."""


def parse_port(text):
    """Return a port number from text; return 0 for blank text."""
    if not text.strip():
        return 0
    return int(text)
