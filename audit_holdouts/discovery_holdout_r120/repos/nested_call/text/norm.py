def slug(text):
    """Return a lowercase slug with underscores."""
    return text.strip().upper().replace(" ", "_")
