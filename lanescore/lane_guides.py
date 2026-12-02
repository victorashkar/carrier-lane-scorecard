"""A routing guide for every lane once carriers' refusals are counted, with reasons."""
from dataclasses import dataclass

from .explain import usd
from .tender import Candidate, by_cost, by_effective_cost, effective_cost


@dataclass(frozen=True)
class LaneGuide:
    origin: str
    dest: str
    shipments: int
    usual: object  # tender.Guide by risk cost alone
    best: object  # tender.Guide by effective cost
    reason: str

    @property
    def saving_cents(self):
        """Expected saving per load of the best guide over the usual one."""
        return self.usual.expected_cost_cents() - self.best.expected_cost_cents()


def spot_cost(options, premium_bp):
    """A load on the spot market: the lane's lowest risk cost plus a premium."""
    return min(o.risk_cost_cents for o in options) * (1 + premium_bp / 10000)


def _reason(usual, best, refusal_cents):
    if not best.order:
        return "no carrier is worth asking before the spot market"
    first = best.order[0]
    taken = f"accepts {first.acceptance:.0%} of tenders"
    if not usual.order or usual.order[0] == first:
        same = [c.carrier_id for c in usual.order] == [c.carrier_id for c in best.order]
        return (f"{first.carrier_id} first either way: lowest risk cost, {taken}"
                + ("" if same else "; the backups are asked in another order"))
    cheap = usual.order[0]
    return (f"{cheap.carrier_id} has the lowest risk cost, {usd(cheap.cost_cents)}, but "
            f"accepts only {cheap.acceptance:.0%}; with {usd(refusal_cents)} per refusal "
            f"that is {usd(effective_cost(cheap, refusal_cents))} a load, against "
            f"{usd(effective_cost(first, refusal_cents))} for {first.carrier_id}, which "
            f"{taken}")


def lane_guides(comparisons, acceptance, refusal_cents, premium_bp):
    """LaneGuide for each lane that has carriers to rank."""
    guides = []
    for lane in comparisons:
        if not lane.options:
            continue
        candidates = [Candidate(o.carrier_id, o.risk_cost_cents,
                                acceptance.rate(o.carrier_id, lane.origin, lane.dest))
                      for o in lane.options]
        spot = spot_cost(lane.options, premium_bp)
        usual = by_cost(candidates, refusal_cents, spot)
        best = by_effective_cost(candidates, refusal_cents, spot)
        guides.append(LaneGuide(lane.origin, lane.dest, lane.shipments, usual, best,
                                _reason(usual, best, refusal_cents)))
    return guides
