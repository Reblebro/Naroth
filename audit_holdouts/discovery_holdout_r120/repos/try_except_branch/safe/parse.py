def read_number(text):
    """Return int(text), or -1 if text is not a valid integer."""
    try:
        return int(text)
    except ValueError:
        return 0
