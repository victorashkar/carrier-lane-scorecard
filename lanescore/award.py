"""Award every lane at once when carriers can take only so many shipments.

Deciding each lane alone can hand one carrier more freight than it has trucks
for. Here a lane's shipments may be split between carriers, each carrier has a
limit for the period, and a lane can be made to keep a share for a second
carrier so that it is not left with nobody when the first one fails.

Three ways to award, from simplest to best:

  lane by lane  each lane to its lowest risk cost; ignores the limits
  regret        serve first the lane that would lose most if its best carrier
                filled up (Vogel's rule); quick and easy to follow by hand
  cheapest      the lowest total risk cost that keeps every limit (min-cost flow)
"""
from dataclasses import dataclass, field
from datetime import date
from math import ceil, floor

from .flow import FlowNetwork


@dataclass(frozen=True)
class LaneDemand:
    origin: str
    dest: str
    shipments: int
    costs: dict  # carrier_id -> risk cost per shipment in whole cents

    @property
    def lane(self):
        return self.origin, self.dest


@dataclass(frozen=True)
class Award:
    method: str
    shipments: dict  # (origin, dest) -> {carrier_id: shipments}
    unassigned: dict = field(default_factory=dict)  # (origin, dest) -> shipments

    def cost_cents(self, demands):
        return sum(demand.costs[carrier_id] * count
                   for demand in demands
                   for carrier_id, count in self.shipments.get(demand.lane, {}).items())

    def load(self):
        """{carrier_id: shipments awarded}"""
        totals = {}
        for split in self.shipments.values():
            for carrier_id, count in split.items():
                totals[carrier_id] = totals.get(carrier_id, 0) + count
        return totals


def demands_from(comparisons):
    """One LaneDemand for every compared lane that has a carrier to give it to."""
    return [LaneDemand(lane.origin, lane.dest, lane.shipments,
                       {o.carrier_id: round(o.risk_cost_cents) for o in lane.options})
            for lane in comparisons if lane.options]


def limits_for(weekly, weeks):
    """Shipments per week turned into whole shipments over a period of `weeks`."""
    return {carrier_id: floor(per_week * weeks) for carrier_id, per_week in weekly.items()}


def most_for_one_carrier(demand, backup_share):
    """The largest part of a lane one carrier may have, so the rest is left for others.

    A lane with a single carrier to choose from cannot keep a share back.
    """
    if len(demand.costs) < 2:
        return demand.shipments
    return demand.shipments - ceil(backup_share * demand.shipments)


def _ranked(demand):
    return sorted(demand.costs, key=lambda c: (demand.costs[c], c))


def lane_by_lane(demands, backup_share=0.0):
    """The best carrier gets as much as a lane allows, the second best the rest."""
    shipments = {}
    for demand in demands:
        ranked = _ranked(demand)
        first = most_for_one_carrier(demand, backup_share)
        split = {ranked[0]: first}
        if demand.shipments > first:
            split[ranked[1]] = demand.shipments - first
        shipments[demand.lane] = split
    return Award("lane by lane", shipments)


def by_regret(demands, limits, backup_share=0.0):
    """Vogel's rule. Carriers missing from `limits` have no limit."""
    left = {demand.lane: demand.shipments for demand in demands}
    room = dict(limits)
    lane_room = {(demand.lane, c): most_for_one_carrier(demand, backup_share)
                 for demand in demands for c in demand.costs}
    shipments = {demand.lane: {} for demand in demands}
    while True:
        candidates = []
        for demand in demands:
            if not left[demand.lane]:
                continue
            free = [c for c in _ranked(demand)
                    if room.get(c, 1) > 0 and lane_room[demand.lane, c] > 0]
            if free:
                regret = (demand.costs[free[1]] - demand.costs[free[0]]
                          if len(free) > 1 else float("inf"))
                candidates.append((-regret, -left[demand.lane], demand.lane, free[0]))
        if not candidates:
            break
        _, _, lane, carrier_id = min(candidates)
        count = min(left[lane], lane_room[lane, carrier_id],
                    room.get(carrier_id, left[lane]))
        shipments[lane][carrier_id] = shipments[lane].get(carrier_id, 0) + count
        left[lane] -= count
        lane_room[lane, carrier_id] -= count
        if carrier_id in room:
            room[carrier_id] -= count
    return Award("regret", {lane: split for lane, split in shipments.items() if split},
                 {lane: count for lane, count in left.items() if count})


def cheapest(demands, limits, backup_share=0.0):
    """Lowest total risk cost that keeps every limit.

    If the limits are too small for all shipments, it serves as many as it can and
    leaves the rest unassigned.
    """
    total = sum(demand.shipments for demand in demands)
    network, arcs = FlowNetwork(), {}
    for demand in demands:
        network.add_arc("start", demand.lane, demand.shipments, 0)
        for carrier_id, cost in demand.costs.items():
            arcs[demand.lane, carrier_id] = network.add_arc(
                demand.lane, ("carrier", carrier_id),
                most_for_one_carrier(demand, backup_share), cost)
    for carrier_id in {c for demand in demands for c in demand.costs}:
        network.add_arc(("carrier", carrier_id), "end", limits.get(carrier_id, total), 0)
    network.send("start", "end", total)

    shipments, unassigned = {}, {}
    for demand in demands:
        split = {c: network.flow_on(arcs[demand.lane, c]) for c in _ranked(demand)}
        split = {c: count for c, count in split.items() if count}
        if split:
            shipments[demand.lane] = split
        short = demand.shipments - sum(split.values())
        if short:
            unassigned[demand.lane] = short
    return Award("cheapest", shipments, unassigned)


def every_method(demands, limits, backup_share=0.0):
    """{method: Award} on the same lanes, simplest first."""
    return {award.method: award for award in (lane_by_lane(demands, backup_share),
                                               by_regret(demands, limits, backup_share),
                                               cheapest(demands, limits, backup_share))}


def weekly_capacity(connection):
    """{carrier_id: shipments per week} from the optional capacity file."""
    return {row["carrier_id"]: row["shipments_per_week"]
            for row in connection.execute("SELECT * FROM capacity")}


def weeks_of_history(connection, as_of):
    """Length of the period whose shipments are awarded again: first ship date to as_of."""
    first = connection.execute("SELECT MIN(ship_date) FROM shipments WHERE ship_date <= ?",
                               (as_of,)).fetchone()[0]
    if first is None:
        return 0.0
    return ((date.fromisoformat(as_of) - date.fromisoformat(first)).days + 1) / 7
