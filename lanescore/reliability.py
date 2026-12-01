"""Estimate how often a carrier will be late on a lane, and by how many days."""
from collections import Counter

from .kpi import DAYS_LATE_SQL, STATUS_SQL
from .stats import blended_rate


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
        query = f"""
            SELECT carrier_id, origin, dest,
                   SUM(status = 'LATE') AS late, SUM(status <> 'OPEN') AS due,
                   SUM({DAYS_LATE_SQL}) AS late_days
            FROM ({STATUS_SQL}) GROUP BY carrier_id, origin, dest
        """
        carrier = {}
        days = Counter()
        total_late = total_due = 0
        for row in connection.execute(query, {"as_of": as_of}):
            self._lane[row["carrier_id"], row["origin"], row["dest"]] = row["late"], row["due"]
            late, due = carrier.get(row["carrier_id"], (0, 0))
            carrier[row["carrier_id"]] = late + row["late"], due + row["due"]
            days[row["carrier_id"]] += row["late_days"]
            total_late += row["late"]
            total_due += row["due"]
        # With no history at all, assume late half of the time rather than never.
        self.overall = total_late / total_due if total_due else 0.5
        self._carrier = {
            name: blended_rate(late, due, self.overall, prior_weight)
            for name, (late, due) in carrier.items()
        }

        overall_days = sum(days.values()) / total_late if total_late else 1.0
        self._days_when_late = {
            name: blended_rate(days[name], late, overall_days, prior_weight)
            for name, (late, _) in carrier.items()
        }
        self.overall_days_when_late = overall_days

    def days_when_late(self, carrier_id):
        """Average calendar days late over a carrier's late shipments on all lanes.

        One lane has too few late shipments to average, so there is no lane figure.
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
