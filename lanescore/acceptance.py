"""How often a carrier takes the loads it is offered, from the tender history.

Like late rates, a lane with a handful of tenders says little, so the lane's share is
blended with the carrier's share on all lanes, as if 10 more tenders had been seen.
"""
from .stats import blended_rate, wilson_interval


class AcceptanceRates:
    def __init__(self, connection, as_of, prior_weight=10):
        self.prior_weight = prior_weight
        self._lane, self._carrier = {}, {}  # (accepted, offered)
        query = """SELECT carrier_id, origin, dest, SUM(accepted), COUNT(*)
                   FROM tenders WHERE tender_date <= ? GROUP BY carrier_id, origin, dest"""
        for carrier_id, origin, dest, taken, offered in connection.execute(query, (as_of,)):
            self._lane[carrier_id, origin, dest] = taken, offered
            before = self._carrier.get(carrier_id, (0, 0))
            self._carrier[carrier_id] = before[0] + taken, before[1] + offered
        taken = sum(t for t, _ in self._carrier.values())
        offered = sum(o for _, o in self._carrier.values())
        self.known = offered > 0
        self.overall = taken / offered if offered else 1.0

    def record(self, carrier_id, origin, dest):
        """(accepted, offered) tenders on the lane."""
        return self._lane.get((carrier_id, origin, dest), (0, 0))

    def carriers(self):
        """{carrier_id: (accepted, offered)} on all lanes."""
        return dict(sorted(self._carrier.items()))

    def carrier_rate(self, carrier_id):
        taken, offered = self._carrier.get(carrier_id, (0, 0))
        return blended_rate(taken, offered, self.overall, self.prior_weight)

    def rate(self, carrier_id, origin, dest):
        """Estimated share of tenders the carrier accepts on the lane; 1 with no tenders."""
        taken, offered = self.record(carrier_id, origin, dest)
        return blended_rate(taken, offered, self.carrier_rate(carrier_id), self.prior_weight)

    def lane_range(self, carrier_id, origin, dest):
        """95 % range of the lane's own share, or None without tenders on it."""
        taken, offered = self.record(carrier_id, origin, dest)
        return wilson_interval(taken, offered) if offered else None
