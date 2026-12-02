"""Price one shipment with one carrier's tariff.

Steps, in the order a less-than-truckload invoice applies them:
  1. billable weight  = the larger of actual weight and volume x minimum density
  2. linehaul         = best weight break, including "deficit weight" rating
  3. minimum charge   = linehaul is never below it
  4. fuel surcharge   = percentage of linehaul (fixed, or from the week's diesel price)
  5. accessorials     = fixed fees such as liftgate or residential delivery
"""
from dataclasses import dataclass
from typing import Optional

from .money import divide_half_up


@dataclass(frozen=True)
class RateBreak:
    """From `min_weight_lb` upwards, each 100 lb costs `cents_per_cwt`."""

    min_weight_lb: int
    cents_per_cwt: int


def billable_weight(weight_lb, volume_ft3, min_density):
    """Light, bulky freight is charged as if it had the carrier's minimum density."""
    return max(weight_lb, volume_ft3 * min_density)


@dataclass(frozen=True)
class RatedBreak:
    """The charge when a shipment is rated at one weight break."""

    rate: RateBreak
    rated_lb: int  # above the shipment's weight when a deficit weight is declared
    cents: int


def rate_at_each_break(weight_lb, breaks):
    """A shipper may declare a heavier weight to reach a cheaper break (deficit
    weight rating), so every break is tried at max(actual weight, break weight).
    """
    if not breaks:
        raise ValueError("a tariff needs at least one weight break")
    if weight_lb <= 0:
        raise ValueError("weight must be positive")
    rated = []
    for b in breaks:
        rated_lb = max(weight_lb, b.min_weight_lb)
        rated.append(RatedBreak(b, rated_lb, divide_half_up(rated_lb * b.cents_per_cwt, 100)))
    return rated


def linehaul_cents(weight_lb, breaks, min_charge_cents):
    """Cheapest allowed linehaul charge."""
    cheapest = min(rated.cents for rated in rate_at_each_break(weight_lb, breaks))
    return max(cheapest, min_charge_cents)


@dataclass(frozen=True)
class Tariff:
    """One carrier's price and service offer on one lane for a date range."""

    carrier_id: str
    breaks: tuple
    min_charge_cents: int
    transit_days: int
    fuel_bp: int  # fuel surcharge in basis points: 1850 = 18.50 %
    min_density: int  # pounds per cubic foot
    accessorials: dict  # code -> cents
    diesel: Optional[tuple] = None  # (week start, mills) when fuel_bp came from a fuel table


@dataclass(frozen=True)
class Quote:
    carrier_id: str
    billable_lb: int
    linehaul_cents: int
    fuel_cents: int
    accessorial_cents: int
    transit_days: int

    @property
    def total_cents(self):
        return self.linehaul_cents + self.fuel_cents + self.accessorial_cents


def service_codes(text):
    """Accessorial codes of a shipment row: 'LIFTGATE;INSIDE' -> ['LIFTGATE', 'INSIDE']."""
    return [code for code in text.split(";") if code]


def quote_shipment(tariff, shipment):
    """Price of a row of the shipments table, or NoPrice."""
    return quote(tariff, shipment["weight_lb"], shipment["volume_ft3"],
                 service_codes(shipment["accessorials"]))


class NoPrice(Exception):
    """The carrier does not publish a price for what was asked."""


def quote(tariff, weight_lb, volume_ft3, accessorial_codes=()):
    """Full price breakdown for a shipment, or NoPrice if a service is not offered."""
    missing = [code for code in accessorial_codes if code not in tariff.accessorials]
    if missing:
        raise NoPrice(f"{tariff.carrier_id} has no price for {', '.join(missing)}")
    billable = billable_weight(weight_lb, volume_ft3, tariff.min_density)
    linehaul = linehaul_cents(billable, tariff.breaks, tariff.min_charge_cents)
    return Quote(
        carrier_id=tariff.carrier_id,
        billable_lb=billable,
        linehaul_cents=linehaul,
        fuel_cents=divide_half_up(linehaul * tariff.fuel_bp, 10000),
        accessorial_cents=sum(tariff.accessorials[c] for c in accessorial_codes),
        transit_days=tariff.transit_days,
    )
