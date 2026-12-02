"""Estimate how often a carrier will be late on a lane, and by how many days."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .kpi import DAYS_LATE_SQL, LOST_SQL, STATUS_SQL
from .stats import blended_rate, wilson_interval


@dataclass
class _History:
    """Counts over some group of shipments; weighted counts when recent ones count more."""

    late: float = 0
    due: float = 0
    late_days: float = 0.0
    delayed: float = 0  # late but not lost, so late_days has a meaning

    def add(self, row, weight):
        self.late += weight * row["late"]
        self.due += weight * row["due"]
        self.late_days += weight * row["late_days"]
        self.delayed += weight * (row["late"] - row["lost"])


class LateRates:
    """Late rates learned from shipments up to a report date.

    A lane with four shipments says little on its own, so its late rate is
    blended with the same carrier's rate on all lanes. A weight of 10 does not
    give the smallest error in the rate itself, but it gave the best carrier
    picks on small data sets: taking the minimum over carriers rewards lucky
    short histories, and blending damps them (benchmark.py prints the sweep).
    """

    def __init__(self, connection, as_of, prior_weight=10):
        self.prior_weight = prior_weight
        by_lane, by_carrier = defaultdict(_History), defaultdict(_History)
        counted = defaultdict(_History)  # the same as by_lane, each shipment counted once
        total = _History()
        query = f"""
            SELECT carrier_id, origin, dest, promised_date,
                   SUM(status = 'LATE') AS late, SUM(status <> 'OPEN') AS due,
                   SUM({DAYS_LATE_SQL}) AS late_days, SUM({LOST_SQL}) AS lost
            FROM ({STATUS_SQL}) GROUP BY carrier_id, origin, dest, promised_date
        """
        for row in connection.execute(query, {"as_of": as_of}):
            weight = self.weight(row["promised_date"], as_of)
            by_lane[row["carrier_id"], row["origin"], row["dest"]].add(row, weight)
            counted[row["carrier_id"], row["origin"], row["dest"]].add(row, 1)
            by_carrier[row["carrier_id"]].add(row, weight)
            total.add(row, weight)
        self._lane = {key: (h.late, h.due) for key, h in by_lane.items()}
        self._counted = {key: (int(h.late), int(h.due)) for key, h in counted.items()}
        # With no history at all, assume late half of the time rather than never.
        self.overall = total.late / total.due if total.due else 0.5
        self.overall_days_when_late = total.late_days / total.delayed if total.delayed else 1.0
        self._carrier = {
            name: blended_rate(h.late, h.due, self.overall, prior_weight)
            for name, h in by_carrier.items()
        }
        self._days_when_late = {
            name: blended_rate(h.late_days, h.delayed, self.overall_days_when_late, prior_weight)
            for name, h in by_carrier.items()
        }

    def weight(self, promised_date, as_of):
        """How much one shipment counts; every shipment counts once here."""
        return 1.0

    def days_when_late(self, carrier_id):
        """Average calendar days late over a carrier's late shipments on all lanes.

        One lane has too few late shipments to average, so there is no lane figure.
        Shipments presumed lost are left out.
        """
        return self._days_when_late.get(carrier_id, self.overall_days_when_late)

    def carrier_rate(self, carrier_id):
        return self._carrier.get(carrier_id, self.overall)

    def history(self, carrier_id, origin, dest):
        """(late, due) on the lane as the estimate counts them, weighted if it weights."""
        return self._lane.get((carrier_id, origin, dest), (0, 0))

    def record(self, carrier_id, origin, dest):
        """(late, due) shipments on the lane, each counted once."""
        return self._counted.get((carrier_id, origin, dest), (0, 0))

    def late_rate(self, carrier_id, origin, dest):
        late, due = self.history(carrier_id, origin, dest)
        return blended_rate(late, due, self.carrier_rate(carrier_id), self.prior_weight)


class CautiousLateRates(LateRates):
    """The upper end of the range for a lane's late rate instead of an estimate.

    A carrier is believed to be as late as its history allows, so one with few
    shipments looks bad until it has proved itself. Right when a late delivery is
    very costly and trying out a carrier is not worth the risk; otherwise it keeps
    new carriers from ever being tried.
    """

    def late_rate(self, carrier_id, origin, dest):
        late, due = self.history(carrier_id, origin, dest)
        return wilson_interval(late, due)[1] if due else 1.0


class RecentLateRates(LateRates):
    """Blended, but a shipment counts half as much for every `half_life_days` of age.

    Right when a carrier's service changes: a carrier that got worse in the summer
    still looks good on a full year of history. The price is noise, because old
    shipments count for less and so fewer shipments carry the estimate.
    """

    def __init__(self, connection, as_of, prior_weight=10, half_life_days=91):
        self.half_life_days = half_life_days
        super().__init__(connection, as_of, prior_weight)

    def weight(self, promised_date, as_of):
        age = (date.fromisoformat(as_of) - date.fromisoformat(promised_date)).days
        return 0.5 ** (max(age, 0) / self.half_life_days)


METHODS = {"blended": LateRates, "cautious": CautiousLateRates, "recent": RecentLateRates}
