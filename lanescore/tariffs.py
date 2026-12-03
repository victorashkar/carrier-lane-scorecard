"""Find the tariffs that apply to a lane on a given day."""
from collections import defaultdict
from dataclasses import replace

from .fuel import DieselPrices, read_fuel
from .rating import RateBreak, Tariff


class TariffBook:
    """All tariffs in memory, looked up by (lane, date).

    With `weekly_fuel` a carrier that has a fuel table is charged the surcharge of
    the ship date's diesel price; otherwise, and when no price is known yet, its
    fixed percentage from carriers.csv applies. `diesel_mills` prices every week at
    one diesel price instead, to ask what a cheaper or dearer week would change.
    """

    def __init__(self, connection, weekly_fuel=True, diesel_mills=None):
        self._fuel_tables, self._diesel = read_fuel(connection) if weekly_fuel else ({}, None)
        if diesel_mills is not None and weekly_fuel:
            self._diesel = DieselPrices([("0001-01-01", diesel_mills)])
        accessorials = defaultdict(dict)
        for row in connection.execute("SELECT * FROM accessorials"):
            accessorials[row["carrier_id"]][row["code"]] = row["charge_cents"]

        # One group of weight breaks per carrier, lane and tariff period.
        groups = defaultdict(list)
        query = """
            SELECT r.*, c.fuel_bp, c.min_density
            FROM rates r JOIN carriers c USING (carrier_id)
            ORDER BY r.carrier_id, r.origin, r.dest, r.valid_from, r.min_weight_lb
        """
        for row in connection.execute(query):
            key = (row["origin"], row["dest"], row["carrier_id"], row["valid_from"])
            groups[key].append(row)

        self._by_lane = defaultdict(list)
        for (origin, dest, carrier_id, valid_from), rows in groups.items():
            first = rows[0]
            tariff = Tariff(
                carrier_id=carrier_id,
                breaks=tuple(RateBreak(r["min_weight_lb"], r["cents_per_cwt"]) for r in rows),
                min_charge_cents=first["min_charge_cents"],
                transit_days=first["transit_days"],
                fuel_bp=first["fuel_bp"],
                min_density=first["min_density"],
                accessorials=accessorials[carrier_id],
            )
            self._by_lane[origin, dest].append((valid_from, first["valid_to"], tariff))

    def lanes(self):
        return sorted(self._by_lane)

    def carriers_on(self, origin, dest):
        return sorted({t.carrier_id for _, _, t in self._by_lane.get((origin, dest), [])})

    def find(self, origin, dest, day):
        """{carrier_id: Tariff} valid on an ISO date string.

        If periods overlap, the one that started last wins.
        """
        found = {}
        for valid_from, valid_to, tariff in self._by_lane.get((origin, dest), []):
            if valid_from <= day <= valid_to:
                found[tariff.carrier_id] = tariff  # rows are ordered by valid_from
        return {carrier_id: self._with_fuel(tariff, day) for carrier_id, tariff in found.items()}

    def _with_fuel(self, tariff, day):
        table = self._fuel_tables.get(tariff.carrier_id)
        price = self._diesel.on(day) if table and self._diesel else None
        if price is None:
            return tariff
        return replace(tariff, fuel_bp=table.surcharge_bp(price[1]), diesel=price)

    def other_periods(self, origin, dest, tariff):
        """The same carrier's rates on the lane for other dates, with the fuel of `tariff`."""
        same_fuel = [replace(t, fuel_bp=tariff.fuel_bp, diesel=tariff.diesel)
                     for _, _, t in self._by_lane.get((origin, dest), [])
                     if t.carrier_id == tariff.carrier_id]
        return [t for t in same_fuel if t != tariff]
