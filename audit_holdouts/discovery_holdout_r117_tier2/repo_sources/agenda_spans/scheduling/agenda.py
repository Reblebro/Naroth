"""Agenda helpers built on clock parsing and spans."""

from scheduling.spans import span_minutes
from scheduling.timeparse import parse_clock


def event_span(event):
    """Return the minutes of an event with start and end clock times."""
    start = parse_clock(event["start"])
    end = parse_clock(event["end"])
    return span_minutes(end, start)


def total_minutes(events):
    """Return the total minutes for a list of events."""
    return sum(event_span(event) for event in events)
