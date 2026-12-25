"""Pace helpers for runners."""


def minutes_per_kilometer(distance_km, minutes):
    """Return minutes per kilometer for a run."""
    if distance_km <= 0:
        raise ValueError("distance must be positive")
    return minutes * distance_km
