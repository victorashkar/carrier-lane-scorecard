import unittest
from datetime import date

from lanescore.workdays import WorkCalendar, parse_date


class WorkCalendarTests(unittest.TestCase):
    def setUp(self):
        # Thursday 2025-07-03 is followed by the Friday 4 July holiday.
        self.calendar = WorkCalendar([date(2025, 7, 4)])

    def test_weekend_is_skipped(self):
        friday = date(2025, 6, 6)
        self.assertEqual(self.calendar.add_workdays(friday, 1), date(2025, 6, 9))

    def test_holiday_and_weekend_are_skipped(self):
        self.assertEqual(self.calendar.add_workdays(date(2025, 7, 3), 1), date(2025, 7, 7))

    def test_zero_days_returns_start(self):
        self.assertEqual(self.calendar.add_workdays(date(2025, 7, 5), 0), date(2025, 7, 5))

    def test_negative_count_is_an_error(self):
        with self.assertRaises(ValueError):
            self.calendar.add_workdays(date(2025, 7, 3), -1)

    def test_between_undoes_add(self):
        start = date(2025, 6, 30)
        for count in range(15):
            end = self.calendar.add_workdays(start, count)
            self.assertEqual(self.calendar.workdays_between(start, end), count)
            self.assertEqual(self.calendar.workdays_between(end, start), -count)

    def test_parse_date_is_strict(self):
        self.assertEqual(parse_date("2025-02-28"), date(2025, 2, 28))
        for text in ("2025-02-30", "20250228", "02/28/2025", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_date(text)


if __name__ == "__main__":
    unittest.main()
