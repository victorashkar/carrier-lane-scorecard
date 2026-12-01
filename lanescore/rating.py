"""Price one shipment with one carrier's tariff.

Steps, in the order a less-than-truckload invoice applies them:
  1. billable weight  = the larger of actual weight and volume x minimum density
  2. linehaul         = best weight break, including "deficit weight" rating
  3. minimum charge   = linehaul is never below it
  4. fuel surcharge   = percentage of linehaul
  5. accessorials     = fixed fees such as liftgate or residential delivery
"""
from dataclasses import dataclass

from .money import divide_half_up


@dataclass(frozen=True)
class RateBreak:
    """From `min_weight_lb` upwards, each 100 lb costs `cents_per_cwt`."""

    min_weight_lb: int
    cents_per_cwt: int


def billable_weight(weight_lb, volume_ft3, min_density):
    """Light, bulky freight is charged as if it had the carrier's minimum density."""
    return max(weight_lb, volume_ft3 * min_density)


def linehaul_cents(weight_lb, breaks, min_charge_cents):
    """Cheapest allowed linehaul charge.

    A shipper may declare a heavier weight to reach a cheaper break (deficit
    weight rating), so every break is tried at max(actual weight, break weight).
    """
    if not breaks:
        raise ValueError("a tariff needs at least one weight break")
    if weight_lb <= 0:
        raise ValueError("weight must be positive")
    best = min(
        divide_half_up(max(weight_lb, b.min_weight_lb) * b.cents_per_cwt, 100)
        for b in breaks
    )
    return max(best, min_charge_cents)
