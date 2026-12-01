"""Business-day calendar used for transit times and lateness."""
from datetime import date, timedelta


class WorkCalendar:
    """Monday to Friday, minus a set of holiday dates."""

    def __init__(self, holidays=()):
        self.holidays = frozenset(holidays)

    def is_workday(self, day):
        return day.weekday() < 5 and day not in self.holidays

    def add_workdays(self, start, count):
        """The date `count` working days after `start` (start itself is day 0)."""
        if count < 0:
            raise ValueError("count must not be negative")
        day = start
        while count > 0:
            day += timedelta(days=1)
            if self.is_workday(day):
                count -= 1
        return day

    def workdays_between(self, start, end):
        """Working days after `start` up to and including `end`; negative if end < start."""
        if end < start:
            return -self.workdays_between(end, start)
        count = 0
        day = start
        while day < end:
            day += timedelta(days=1)
            if self.is_workday(day):
                count += 1
        return count


def parse_date(text):
    """Strict YYYY-MM-DD parser."""
    if len(text) != 10:
        raise ValueError(f"not a YYYY-MM-DD date: {text!r}")
    return date.fromisoformat(text)


def calendar_from(connection):
    """Build the calendar from the holidays table."""
    rows = connection.execute("SELECT day FROM holidays")
    return WorkCalendar(date.fromisoformat(row["day"]) for row in rows)
