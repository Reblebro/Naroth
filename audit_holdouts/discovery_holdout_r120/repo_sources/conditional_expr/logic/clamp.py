def clamp(value, low, high):
    """Clamp value to [low, high]."""
    return low if value < low else high if value > high else value + 1
