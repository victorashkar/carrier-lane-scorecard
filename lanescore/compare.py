"""Compare carriers on a lane by replaying the lane's own shipments.

Every carrier prices the same basket of shipments, so the averages are like for
like. The ranking then adds the expected cost of late deliveries:

    risk cost = average freight + late rate x cost of one late delivery
    cost of one late delivery = flat amount + amount per day x average days when late
"""
from dataclasses import dataclass
from datetime import date

from .rating import NoPrice, quote_shipment


@dataclass(frozen=True)
class Settings:
    late_cost_cents: int = 15000  # flat cost of one late delivery to the shipper
    cost_per_day_cents: int = 0  # added for each calendar day it is late
    min_coverage: float = 0.80  # share of shipments a carrier must be able to price
    min_in_time: float = 0.95  # share its quoted transit must deliver by the promise


@dataclass(frozen=True)
class Option:
    carrier_id: str
    average_freight_cents: float
    late_rate: float
    risk_cost_cents: float
    per_day_cost_cents: float = 0.0  # the part of risk cost that grows with days late
    days_when_late: float = 1.0
    record: tuple = (0, 0)  # (late, due) shipments on this lane

    @property
    def cost_before_flat_cents(self):
        """Everything except the flat cost of a late delivery."""
        return self.average_freight_cents + self.per_day_cost_cents


@dataclass(frozen=True)
class LaneComparison:
    origin: str
    dest: str
    shipments: int  # all shipments on the lane
    basket: int  # shipments used for the like-for-like average
    options: tuple  # Option, best first
    excluded: dict  # carrier_id -> reason

    @property
    def best(self):
        return self.options[0] if self.options else None


def _price_all(book, shipments, origin, dest):
    """{carrier_id: {shipment_id: Quote}}; missing entries could not be priced."""
    quotes = {carrier_id: {} for carrier_id in book.carriers_on(origin, dest)}
    for shipment in shipments:
        for carrier_id, tariff in book.find(origin, dest, shipment["ship_date"]).items():
            try:
                quotes[carrier_id][shipment["shipment_id"]] = quote_shipment(
                    tariff, shipment)
            except NoPrice:
                pass
    return quotes


def _in_time_share(shipments, priced, calendar):
    """Share of the priced shipments the quoted transit delivers by the promise."""
    in_time = 0
    for shipment in shipments:
        if shipment["shipment_id"] in priced:
            arrival = calendar.add_workdays(
                date.fromisoformat(shipment["ship_date"]),
                priced[shipment["shipment_id"]].transit_days)
            in_time += arrival.isoformat() <= shipment["promised_date"]
    return in_time / len(priced)


def compare_lane(shipments, book, late_rates, calendar, origin, dest, settings=Settings()):
    """Rank the carriers on one lane for a list of shipment rows."""
    quotes = _price_all(book, shipments, origin, dest)
    excluded = {}
    for carrier_id, priced in quotes.items():
        if len(priced) < settings.min_coverage * len(shipments) or not priced:
            excluded[carrier_id] = f"prices only {len(priced)} of {len(shipments)} shipments"
            continue
        share = _in_time_share(shipments, priced, calendar)
        if share < settings.min_in_time:
            excluded[carrier_id] = f"quoted transit meets only {share:.0%} of promised dates"

    remaining = [carrier_id for carrier_id in quotes if carrier_id not in excluded]
    basket = [
        s["shipment_id"] for s in shipments
        if all(s["shipment_id"] in quotes[carrier_id] for carrier_id in remaining)
    ] if remaining else []

    options = []
    if basket:
        for carrier_id in remaining:
            freight = sum(quotes[carrier_id][s].total_cents for s in basket) / len(basket)
            late_rate = late_rates.late_rate(carrier_id, origin, dest)
            days = late_rates.days_when_late(carrier_id)
            per_day = late_rate * days * settings.cost_per_day_cents
            options.append(Option(
                carrier_id, freight, late_rate,
                freight + late_rate * settings.late_cost_cents + per_day, per_day, days,
                late_rates.record(carrier_id, origin, dest)))
    options.sort(key=lambda option: (option.risk_cost_cents, option.carrier_id))
    return LaneComparison(origin, dest, len(shipments), len(basket), tuple(options), excluded)


def compare_all(connection, book, late_rates, calendar, settings=Settings(), as_of="9999-12-31"):
    """Compare every lane that had shipments up to the report date."""
    by_lane = {}
    query = "SELECT * FROM shipments WHERE ship_date <= ? ORDER BY shipment_id"
    for row in connection.execute(query, (as_of,)):
        by_lane.setdefault((row["origin"], row["dest"]), []).append(row)
    return [
        compare_lane(rows, book, late_rates, calendar, origin, dest, settings)
        for (origin, dest), rows in sorted(by_lane.items())
    ]
