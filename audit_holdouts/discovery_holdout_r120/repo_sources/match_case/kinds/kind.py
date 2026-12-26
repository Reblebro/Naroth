def kind(value):
    """Return 'number', 'text', or 'other'."""
    match value:
        case int():
            return "number"
        case str():
            return "text"
        case _:
            return "number"
