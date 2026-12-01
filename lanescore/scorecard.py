"""One weighted score per carrier, as used in a quarterly review.

Each measure becomes 0 to 100 points: 0 at its floor or worse, 100 at its target
or better, and in proportion between. The score is their weighted average. The
floors and targets are judgements; changing a weight shows how firm a rank is.
"""
from dataclasses import dataclass
from typing import Optional

from .audit import audit_invoices
from .kpi import on_time
from .transit import transit_records


@dataclass(frozen=True)
class Measure:
    label: str
    floor: float
    target: float
    weight: int  # default weight
    meaning: str

    def points(self, value):
        share = (value - self.floor) / (self.target - self.floor)
        return 100 * min(1.0, max(0.0, share))


MEASURES = {
    "transit": Measure("Transit kept", 0.60, 0.98, 35,
                       "delivered within the carrier's own quoted transit time"),
    "in_full": Measure("On time in full", 0.50, 0.95, 25,
                       "delivered by the promised date with every piece"),
    "billing": Measure("Billing accuracy", 0.90, 0.995, 15,
                       "invoices without an audit finding"),
    "price": Measure("Price index", 1.15, 0.85, 25,
                     "freight compared with the average carrier on the same lanes; 1.00 is average"),
}
DEFAULT_WEIGHTS = {name: measure.weight for name, measure in MEASURES.items()}


@dataclass(frozen=True)
class Score:
    carrier_id: str
    values: dict  # measure -> value, None when there is nothing to measure
    points: dict  # measure -> 0..100 or None
    total: Optional[float]


def price_index(lanes):
    """{carrier: average of its lane freight / mean freight on that lane}, by shipments."""
    weighted, shipments = {}, {}
    for lane in lanes:
        if len(lane.options) < 2:
            continue  # nobody to compare with
        mean = sum(o.average_freight_cents for o in lane.options) / len(lane.options)
        for option in lane.options:
            name = option.carrier_id
            share = option.average_freight_cents / mean
            weighted[name] = weighted.get(name, 0) + share * lane.shipments
            shipments[name] = shipments.get(name, 0) + lane.shipments
    return {name: weighted[name] / shipments[name] for name in weighted}


def billing_accuracy(connection, findings):
    """{carrier: share of its invoices without a finding}"""
    bad = {}
    for finding in findings:
        bad[finding.carrier_id] = bad.get(finding.carrier_id, 0) + 1
    rows = connection.execute("SELECT carrier_id, COUNT(*) AS sent FROM invoices GROUP BY 1")
    return {r["carrier_id"]: 1 - bad.get(r["carrier_id"], 0) / r["sent"] for r in rows}


def measure_carriers(connection, book, calendar, lanes, as_of):
    """{carrier: {measure: value}} for every carrier in the data."""
    found = {
        "transit": {r.carrier_id: r.kept_rate
                    for r in transit_records(connection, book, calendar, as_of)},
        "in_full": {k.group: k.otif_rate for k in on_time(connection, "carrier", as_of)},
        "billing": billing_accuracy(connection, audit_invoices(connection, book)),
        "price": price_index(lanes),
    }
    carriers = [r["carrier_id"] for r in connection.execute("SELECT carrier_id FROM carriers")]
    return {carrier: {name: found[name].get(carrier) for name in MEASURES}
            for carrier in carriers}


def score(values, weights):
    """(points per measure, total). Measures without a value do not count."""
    points = {name: None if values[name] is None else MEASURES[name].points(values[name])
              for name in MEASURES}
    counted = [name for name in MEASURES if points[name] is not None]
    weight = sum(weights[name] for name in counted)
    if not weight:
        return points, None
    return points, sum(weights[name] * points[name] for name in counted) / weight


def scorecard(measured, weights):
    """Scores, best first; carriers that cannot be scored come last."""
    scores = []
    for carrier_id, values in measured.items():
        points, total = score(values, weights)
        scores.append(Score(carrier_id, values, points, total))
    return sorted(scores, key=lambda s: (s.total is None, -(s.total or 0), s.carrier_id))
