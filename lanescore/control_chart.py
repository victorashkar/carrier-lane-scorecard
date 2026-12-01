"""Tell a bad month from ordinary variation (a p-chart of monthly late rates).

Even a carrier that never changes has better and worse months. With an average late
rate p, a month of n shipments normally stays within p +/- 3 x sqrt(p (1 - p) / n).
Only a month outside these limits, or a long run of months on one side of the
average, is a reason to ask the carrier what happened.
"""
from dataclasses import dataclass
from math import sqrt

from .kpi import on_time

RUN_LENGTH = 8  # months in a row on one side of the average
LEAST_EXPECTED = 5  # late and on-time shipments a month must be expected to have


@dataclass(frozen=True)
class Month:
    name: str
    due: int
    late: int
    low: float
    high: float
    signal: str  # '' when the month is ordinary or too small to judge

    @property
    def late_rate(self):
        return self.late / self.due


def control_limits(average, due):
    """(low, high) for a month with `due` shipments, kept within 0 and 1."""
    margin = 3 * sqrt(average * (1 - average) / due)
    return max(0.0, average - margin), min(1.0, average + margin)


def judge_months(counts):
    """(average late rate, [Month]) for (name, due, late) tuples in time order."""
    counts = [(name, due, late) for name, due, late in counts if due]
    total_due = sum(due for _, due, _ in counts)
    if not total_due:
        return None, []
    average = sum(late for _, _, late in counts) / total_due
    months, side, run = [], 0, 0
    for name, due, late in counts:
        low, high = control_limits(average, due)
        rate = late / due
        here = (rate > average) - (rate < average)
        run = run + 1 if here == side and here else abs(here)
        side = here
        months.append(Month(name, due, late, low, high,
                            _signal(rate, average, due, low, high, side, run)))
    return average, months


def _signal(rate, average, due, low, high, side, run):
    if min(average, 1 - average) * due < LEAST_EXPECTED:
        return ""  # the limits are not reliable for so few shipments
    if rate > high:
        return "later than chance explains"
    if rate < low:
        return "more punctual than chance explains"
    if run >= RUN_LENGTH:
        return f"{run} months in a row {'above' if side > 0 else 'below'} average"
    return ""


def carrier_months(connection, carrier_id, as_of):
    """judge_months for one carrier's shipments by promised month."""
    counts = [(k.group, k.due, k.due - k.on_time)
              for k in on_time(connection, "month", as_of, carrier_id=carrier_id)]
    return judge_months(counts)
