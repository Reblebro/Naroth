import unittest

from scheduling.agenda import total_minutes
from scheduling.spans import span_minutes
from scheduling.timeparse import parse_clock


class AgendaTests(unittest.TestCase):
    def test_total_minutes_sum(self):
        events = [
            {"start": "09:00", "end": "10:30"},
            {"start": "11:00", "end": "11:45"},
        ]
        self.assertEqual(total_minutes(events), 135)

    def test_empty_agenda(self):
        self.assertEqual(total_minutes([]), 0)

    def test_span_helper(self):
        self.assertEqual(span_minutes(parse_clock("10:00"), parse_clock("10:20")), 20)


if __name__ == "__main__":
    unittest.main()
