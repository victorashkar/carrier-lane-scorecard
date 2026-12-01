"""Measure carriers against their own quoted transit time.

The promised date is what the customer was told. The quoted arrival is what the
carrier offered: the ship date plus its transit time in working days. A shipment
can miss the promise although the carrier kept its quote, when the shipper chose
a carrier that was too slow for the promise. Those misses cannot be blamed on it.
"""
from dataclasses import dataclass
from datetime import date


@dataclass
class TransitRecord:
    """One carrier's shipments whose quoted arrival has passed."""

    carrier_id: str
    due: int = 0
    kept: int = 0  # delivered by the quoted arrival
    too_slow: int = 0  # quoted arrival later than the promise, whoever is to blame
    missed_by_choice: int = 0  # kept its quote, yet missed the promise

    @property
    def kept_rate(self):
        return self.kept / self.due if self.due else None


def quoted_arrival(shipment, tariff, calendar):
    """ISO date on which the carrier said the shipment would arrive."""
    shipped = date.fromisoformat(shipment["ship_date"])
    return calendar.add_workdays(shipped, tariff.transit_days).isoformat()


def transit_records(connection, book, calendar, as_of):
    """TransitRecord per carrier in name order. Shipments without a tariff are skipped."""
    records = {}
    query = "SELECT * FROM shipments WHERE ship_date <= ?"
    for shipment in connection.execute(query, (as_of,)):
        carrier_id, promised = shipment["carrier_id"], shipment["promised_date"]
        tariff = book.find(
            shipment["origin"], shipment["dest"], shipment["ship_date"]).get(carrier_id)
        if tariff is None:
            continue
        arrival = quoted_arrival(shipment, tariff, calendar)
        if arrival >= as_of:  # same rule as the KPIs: undecided until the day has passed
            continue
        record = records.setdefault(carrier_id, TransitRecord(carrier_id))
        kept = shipment["delivered_date"] is not None and shipment["delivered_date"] <= arrival
        record.due += 1
        record.kept += kept
        record.too_slow += arrival > promised
        record.missed_by_choice += kept and shipment["delivered_date"] > promised
    return [records[carrier_id] for carrier_id in sorted(records)]
