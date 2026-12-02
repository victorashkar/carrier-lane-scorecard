"""Why each lane of an award went where it did, and what more capacity is worth."""
from dataclasses import dataclass

from .award import cheapest, most_for_one_carrier
from .explain import usd


@dataclass(frozen=True)
class LaneAwardRow:
    origin: str
    dest: str
    shipments: int
    split: dict  # carrier_id -> shipments, largest first
    unassigned: int
    risk_cost_cents: int  # of the shipments that were given a carrier
    above_best_cents: int  # extra against every shipment going to the lane's best carrier
    reason: str


def lane_rows(award, demands, limits, backup_share):
    load = award.load()
    rows = []
    for demand in demands:
        split = award.shipments.get(demand.lane, {})
        split = dict(sorted(split.items(), key=lambda item: (-item[1], item[0])))
        short = award.unassigned.get(demand.lane, 0)
        cost = sum(demand.costs[c] * count for c, count in split.items())
        best = min(demand.costs, key=lambda c: (demand.costs[c], c))
        above = cost - demand.costs[best] * sum(split.values())
        rows.append(LaneAwardRow(demand.origin, demand.dest, demand.shipments, split, short,
                                 cost, above, _reason(demand, split, short, best, above,
                                                      load, limits, backup_share)))
    return rows


def _reason(demand, split, short, best, above, load, limits, backup_share):
    to_best = split.get(best, 0)
    moved = demand.shipments - to_best - short
    parts = []
    if to_best == demand.shipments:
        parts.append(f"all to {best}, " + ("the lowest risk cost" if len(demand.costs) > 1
                                           else "the only carrier that qualifies"))
    elif moved:
        others = ", ".join(c for c in split if c != best)
        full = best in limits and load.get(best, 0) >= limits[best]
        kept = to_best == most_for_one_carrier(demand, backup_share) < demand.shipments
        if kept:
            why = f"{backup_share:.0%} is kept for a second carrier"
        elif full:
            why = f"{best} is full"
        else:
            why = f"{best} costs the same elsewhere"
        parts.append(f"{why}; {moved} went to {others} at {usd(above / moved)} more each")
    if short:
        parts.append(f"{short} have no carrier with room left")
    return "; ".join(parts)


def capacity_value(demands, limits, backup_share, weeks):
    """{carrier_id: cents saved over the period by one more shipment a week}.

    Only carriers that the cheapest award fills completely are worth more room.
    Empty when shipments are left unassigned: then more room serves more freight
    and the totals no longer compare like for like.
    """
    base = cheapest(demands, limits, backup_share)
    if base.unassigned:
        return {}
    cost, load = base.cost_cents(demands), base.load()
    extra = max(1, round(weeks))
    values = {}
    for carrier_id, limit in sorted(limits.items()):
        if load.get(carrier_id, 0) >= limit:
            wider = cheapest(demands, {**limits, carrier_id: limit + extra}, backup_share)
            values[carrier_id] = cost - wider.cost_cents(demands)
    return values
