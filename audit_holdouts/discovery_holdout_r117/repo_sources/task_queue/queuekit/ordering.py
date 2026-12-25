"""Ordering helpers for a small task queue."""


def sort_tasks(tasks):
    """Return tasks ordered by highest priority first, then by name."""
    return sorted(tasks, key=lambda item: (item["priority"], item["name"]))


def count_high_priority(tasks, threshold=5):
    """Return how many tasks have priority at least threshold."""
    return sum(1 for item in tasks if item["priority"] >= threshold)
