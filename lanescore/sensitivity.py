"""How the best carrier on a lane changes with the cost of a late delivery.

Risk cost is a straight line in the flat late cost: average freight, plus any
per-day cost, is where it starts and the late rate is its slope. The best carrier is whichever line is lowest, so
raising the late cost hands the lane from the cheapest carrier to more punctual
ones, one crossing at a time.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Reign:
    """From this late cost upwards, until the next Reign, the carrier is best."""

    from_late_cost_cents: float
    carrier_id: str


def _crossing(current, other):
    """Late cost at which a dearer but more punctual carrier becomes as cheap."""
    return ((other.cost_before_flat_cents - current.cost_before_flat_cents)
            / (current.late_rate - other.late_rate))


def best_by_late_cost(options):
    """Reigns in order of late cost, starting at zero. Empty without options."""
    if not options:
        return []
    current = min(options, key=lambda o: (o.cost_before_flat_cents, o.late_rate, o.carrier_id))
    reigns = [Reign(0.0, current.carrier_id)]
    while True:
        punctual = [o for o in options if o.late_rate < current.late_rate]
        if not punctual:
            return reigns
        # At the same crossing the most punctual carrier is best just beyond it.
        following = min(punctual, key=lambda o: (_crossing(current, o), o.late_rate))
        reigns.append(Reign(_crossing(current, following), following.carrier_id))
        current = following


def safe_range(reigns, carrier_id):
    """(lowest, highest) late cost at which the carrier stays best; highest None = no limit."""
    for reign, following in zip(reigns, [*reigns[1:], None]):
        if reign.carrier_id == carrier_id:
            return (reign.from_late_cost_cents,
                    following.from_late_cost_cents if following else None)
    return None
