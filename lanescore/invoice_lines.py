"""Check a freight bill line by line: linehaul, fuel and each fee.

A bill that lists its charges shows where it is wrong, so no cause has to be
guessed, and two mistakes on one bill are both seen.
"""
from dataclasses import dataclass
from typing import Optional

from .money import format_usd

LINEHAUL, FUEL = "LINEHAUL", "FUEL"


@dataclass(frozen=True)
class LineDifference:
    charge: str
    billed_cents: Optional[int]  # None: not on the bill
    expected_cents: Optional[int]  # None: not owed at all

    @property
    def difference_cents(self):
        return (self.billed_cents or 0) - (self.expected_cents or 0)

    def describe(self):
        if self.expected_cents is None:
            return f"{self.charge} billed but not owed ({format_usd(self.billed_cents)})"
        if self.billed_cents is None:
            return f"{self.charge} not billed ({format_usd(self.expected_cents)})"
        direction = "too high" if self.difference_cents > 0 else "too low"
        return (f"{self.charge} {format_usd(abs(self.difference_cents))} {direction} "
                f"({format_usd(self.billed_cents)} for {format_usd(self.expected_cents)})")


def expected_lines(quote, fees):
    """{charge: cents} the tariff gives; `fees` maps each ordered service to its fee."""
    return {LINEHAUL: quote.linehaul_cents, FUEL: quote.fuel_cents, **fees}


def line_differences(billed, expected):
    """LineDifference for every charge that is not billed exactly as the tariff gives it,
    in the order linehaul, fuel, then fees by name."""
    order = sorted(set(billed) | set(expected),
                   key=lambda charge: ({LINEHAUL: 0, FUEL: 1}.get(charge, 2), charge))
    return [LineDifference(charge, billed.get(charge), expected.get(charge))
            for charge in order if billed.get(charge) != expected.get(charge)]


def lines_cause(billed_total, billed, expected):
    """A phrase for a claim letter from the lines of one bill, or '' if they all agree."""
    parts = [d.describe() for d in line_differences(billed, expected)]
    listed = sum(billed.values())
    if listed != billed_total:
        parts.append(f"lines add up to {format_usd(listed)}, not the billed "
                     f"{format_usd(billed_total)}")
    return "; ".join(parts)
