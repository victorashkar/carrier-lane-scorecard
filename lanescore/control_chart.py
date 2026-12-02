"""Tell a bad month from ordinary variation (a p-chart of monthly late rates).

Even a carrier that never changes has better and worse months. With an average late
rate p, a month of n shipments normally stays within p +/- 3 x sqrt(p (1 - p) / n).
Only a month outside these limits, a shift seen in two or more recent months, or a
long run of months on one side of the average, is a reason to ask the carrier what
happened. The shift rules are the Western Electric rules used in quality control:
each is about as unlikely as one month outside the limits when nothing has changed.
"""
from dataclasses import dataclass
from math import sqrt

from .kpi import on_time

RUN_LENGTH = 8  # months in a row on one side of the average
# (months, out of the latest, more than this many standard errors on one side)
SHIFT_RULES = ((2, 3, 2.0), (4, 5, 1.0))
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
    months, side, run, scores = [], 0, 0, []
    for name, due, late in counts:
        low, high = control_limits(average, due)
        rate = late / due
        here = (rate > average) - (rate < average)
        run = run + 1 if here == side and here else abs(here)
        side = here
        error = sqrt(average * (1 - average) / due)
        scores.append((rate - average) / error if error else 0.0)
        months.append(Month(name, due, late, low, high,
                            _signal(rate, average, due, low, high, side, run, scores)))
    return average, months


def _signal(rate, average, due, low, high, side, run, scores):
    """`scores` are the months so far in standard errors from the average, this one last."""
    if min(average, 1 - average) * due < LEAST_EXPECTED:
        return ""  # the limits are not reliable for so few shipments
    if rate > high:
        return "later than chance explains"
    if rate < low:
        return "more punctual than chance explains"
    words = "above" if side > 0 else "below"
    for count, latest, errors in SHIFT_RULES:
        window = [side * score for score in scores[-latest:]]
        if (len(window) == latest and window[-1] > errors
                and sum(score > errors for score in window) >= count):
            unit = "standard error" if errors == 1 else "standard errors"
            return (f"{count} of the last {latest} months more than {errors:g} {unit} "
                    f"{words} average")
    if run >= RUN_LENGTH:
        return f"{run} months in a row {words} average"
    return ""


def carrier_months(connection, carrier_id, as_of):
    """judge_months for one carrier's shipments by promised month."""
    counts = [(k.group, k.due, k.due - k.on_time)
              for k in on_time(connection, "month", as_of, carrier_id=carrier_id)]
    return judge_months(counts)
