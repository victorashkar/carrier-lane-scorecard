"""The order in which to offer a lane's loads to carriers, when carriers can refuse.

A routing guide lists carriers for a lane. A load is tendered to the first; if it
refuses, to the second, and so on; if all refuse, it goes to the spot market. Each
refusal costs something: someone re-tenders, and the load leaves later.

Expected cost of a guide, with a_k the share of tenders carrier k accepts:

    sum over k of  P(reach k) x (a_k x cost_k + (1 - a_k) x refusal cost)
    + P(all refuse) x spot cost,     where P(reach k) = (1 - a_1) ... (1 - a_{k-1})

Swapping two neighbours i, j changes it by a_i a_j (cost_i - cost_j) - (a_i - a_j) x
refusal cost, so i belongs first exactly when

    cost_i + refusal cost / a_i  <=  cost_j + refusal cost / a_j.

Ordering by this effective cost is therefore the cheapest guide. The spot market
accepts everything, so it is a carrier with a = 1, and a carrier whose effective cost
is above spot cost + refusal cost is never worth asking.
"""
from dataclasses import dataclass
from math import inf


@dataclass(frozen=True)
class Candidate:
    carrier_id: str
    cost_cents: float  # risk cost of a load the carrier accepts
    acceptance: float  # share of tenders it accepts, 0 to 1


def effective_cost(candidate, refusal_cents):
    """Cost of a load plus the refusals expected before the carrier accepts one."""
    if candidate.acceptance <= 0:
        return inf
    return candidate.cost_cents + refusal_cents / candidate.acceptance


@dataclass(frozen=True)
class Guide:
    order: tuple  # Candidate, first tendered first
    refusal_cents: float
    spot_cents: float

    def shares(self):
        """[(carrier_id, chance it moves a load)], with "SPOT" last for the rest."""
        reach, shares = 1.0, []
        for c in self.order:
            shares.append((c.carrier_id, reach * c.acceptance))
            reach *= 1 - c.acceptance
        return shares + [("SPOT", reach)]

    def expected_refusals(self):
        reach, refusals = 1.0, 0.0
        for c in self.order:
            refusals += reach * (1 - c.acceptance)
            reach *= 1 - c.acceptance
        return refusals

    def expected_cost_cents(self):
        costs = {c.carrier_id: c.cost_cents for c in self.order}
        costs["SPOT"] = self.spot_cents
        return (sum(share * costs[carrier] for carrier, share in self.shares())
                + self.expected_refusals() * self.refusal_cents)


def by_cost(candidates, refusal_cents, spot_cents):
    """The usual guide: cheapest risk cost first, refusals ignored."""
    order = sorted((c for c in candidates if c.cost_cents < spot_cents),
                   key=lambda c: (c.cost_cents, c.carrier_id))
    return Guide(tuple(order), refusal_cents, spot_cents)


def by_effective_cost(candidates, refusal_cents, spot_cents):
    """The cheapest guide once refusals are counted."""
    limit = spot_cents + refusal_cents
    order = sorted((c for c in candidates if effective_cost(c, refusal_cents) < limit),
                   key=lambda c: (effective_cost(c, refusal_cents), c.carrier_id))
    return Guide(tuple(order), refusal_cents, spot_cents)
