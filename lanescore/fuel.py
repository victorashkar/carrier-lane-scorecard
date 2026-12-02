"""Fuel surcharge from a carrier's fuel table and the week's diesel price.

Carriers publish a table such as "17 % at $3.00 a gallon, plus 0.25 % for every
full 5 cents above it". The price used is the one published for the week of the
ship date, so the same carrier can bill a different percentage every week.
"""
from bisect import bisect_right
from dataclasses import dataclass


def format_diesel(mills):
    """3859 -> '3.859'"""
    return f"{mills // 1000}.{mills % 1000:03d}"


@dataclass(frozen=True)
class FuelSchedule:
    base_diesel_mills: int  # tenths of a cent per gallon
    base_bp: int
    step_mills: int
    step_bp: int

    def surcharge_bp(self, diesel_mills):
        """Percentage in basis points; a price below the base lowers it, never below 0."""
        steps = (diesel_mills - self.base_diesel_mills) // self.step_mills  # floors below 0 too
        return max(0, self.base_bp + steps * self.step_bp)


class DieselPrices:
    def __init__(self, weeks):
        """`weeks` is [(week start as ISO date, mills)]."""
        ordered = sorted(weeks)
        self._starts = [start for start, _ in ordered]
        self._mills = [mills for _, mills in ordered]

    def __bool__(self):
        return bool(self._starts)

    def on(self, day):
        """(week start, mills) of the latest price published on or before `day`, or None."""
        index = bisect_right(self._starts, day)
        return (self._starts[index - 1], self._mills[index - 1]) if index else None


def read_fuel(connection):
    """({carrier_id: FuelSchedule}, DieselPrices) from the database."""
    schedules = {row["carrier_id"]: FuelSchedule(row["base_diesel_mills"], row["base_bp"],
                                                 row["step_mills"], row["step_bp"])
                 for row in connection.execute("SELECT * FROM fuel_schedules")}
    prices = DieselPrices([(row["week_start"], row["mills"])
                           for row in connection.execute("SELECT * FROM diesel_prices")])
    return schedules, prices
