"""Estimate how often a carrier will be late on a lane, and by how many days."""
from collections import defaultdict
from dataclasses import dataclass

from .kpi import DAYS_LATE_SQL, LOST_SQL, STATUS_SQL
from .stats import blended_rate, wilson_interval


@dataclass
class _History:
    """Counts over some group of shipments."""

    late: int = 0
    due: int = 0
    late_days: float = 0.0
    delayed: int = 0  # late but not lost, so late_days has a meaning

    def add(self, row):
        self.late += row["late"]
        self.due += row["due"]
        self.late_days += row["late_days"]
        self.delayed += row["late"] - row["lost"]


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
        self._lane = {}
        by_carrier = defaultdict(_History)
        total = _History()
        query = f"""
            SELECT carrier_id, origin, dest,
                   SUM(status = 'LATE') AS late, SUM(status <> 'OPEN') AS due,
                   SUM({DAYS_LATE_SQL}) AS late_days, SUM({LOST_SQL}) AS lost
            FROM ({STATUS_SQL}) GROUP BY carrier_id, origin, dest
        """
        for row in connection.execute(query, {"as_of": as_of}):
            self._lane[row["carrier_id"], row["origin"], row["dest"]] = row["late"], row["due"]
            by_carrier[row["carrier_id"]].add(row)
            total.add(row)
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

    def days_when_late(self, carrier_id):
        """Average calendar days late over a carrier's late shipments on all lanes.

        One lane has too few late shipments to average, so there is no lane figure.
        Shipments presumed lost are left out.
        """
        return self._days_when_late.get(carrier_id, self.overall_days_when_late)

    def carrier_rate(self, carrier_id):
        return self._carrier.get(carrier_id, self.overall)

    def history(self, carrier_id, origin, dest):
        """(late, due) counts seen on the lane."""
        return self._lane.get((carrier_id, origin, dest), (0, 0))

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


METHODS = {"blended": LateRates, "cautious": CautiousLateRates}
