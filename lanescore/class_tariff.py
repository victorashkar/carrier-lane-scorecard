"""Price linehaul the class-based way: a discount off a base tariff.

Many LTL contracts do not have their own price list. They take a published base
tariff, which has a rate per 100 lb for every lane, freight class and weight break,
and give a large discount off it. The steps on an invoice are:

  1. class         = from density, unless a FAK rule rates a range of classes as one
  2. gross charge  = base rate for that class at the best weight break (deficit weight
                     allowed), but not below the base tariff's minimum charge
  3. discount      = a percentage off the gross charge
  4. absolute minimum charge (AMC): the discounted charge is never below it

Without the AMC a 70 % discount would cut the base minimum charge too, and small
shipments would be carried for almost nothing.
"""
from dataclasses import dataclass
from typing import Optional

from .freight_class import CLASSES, freight_class
from .money import divide_half_up
from .rating import NoPrice, rate_at_each_break


@dataclass(frozen=True)
class BaseTariff:
    """One lane of the base tariff: {class: weight breaks} and its minimum charge."""

    breaks_by_class: dict
    min_charge_cents: int


@dataclass(frozen=True)
class DiscountOffer:
    """A carrier's offer: `discount_bp` off the base tariff (7000 = 70 %), never below
    `absolute_min_cents`. With a FAK rule, every class up to `fak_up_to` is rated as
    `fak_class` (freight all kinds)."""

    carrier_id: str
    discount_bp: int
    absolute_min_cents: int
    fak_class: Optional[str] = None
    fak_up_to: Optional[str] = None

    def rated_class(self, density_class):
        if self.fak_class and CLASSES.index(density_class) <= CLASSES.index(self.fak_up_to):
            return self.fak_class
        return density_class


@dataclass(frozen=True)
class ClassPrice:
    density_class: str
    rated_class: str
    rated_lb: int  # above the weight when a heavier break was cheaper
    gross_cents: int
    discount_cents: int
    linehaul_cents: int

    @property
    def absolute_minimum_applied(self):
        return self.linehaul_cents > self.gross_cents - self.discount_cents


def gross_charge(base, rated_class, weight_lb):
    """(rated weight, charge) at the cheapest break of the base tariff, at least its minimum."""
    breaks = base.breaks_by_class.get(rated_class)
    if not breaks:
        raise NoPrice(f"the base tariff has no rates for class {rated_class}")
    best = min(rate_at_each_break(weight_lb, breaks), key=lambda r: (r.cents, r.rated_lb))
    return best.rated_lb, max(best.cents, base.min_charge_cents)


def class_linehaul(base, offer, weight_lb, volume_ft3):
    """The linehaul charge of one shipment under a discount offer."""
    density_class = freight_class(weight_lb, volume_ft3)
    rated_class = offer.rated_class(density_class)
    rated_lb, gross = gross_charge(base, rated_class, weight_lb)
    discount = divide_half_up(gross * offer.discount_bp, 10000)
    return ClassPrice(density_class, rated_class, rated_lb, gross, discount,
                      max(gross - discount, offer.absolute_min_cents))
