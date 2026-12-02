"""Would a carrier's discount offer have been cheaper than its own tariff?

Both prices are worked out for the same past shipments: every shipment on the lanes
where the carrier has a tariff and the base tariff has rates, whichever carrier
moved it. Only linehaul is compared. The fuel surcharge is a percentage of linehaul
and the fees stay the same, so the cheaper linehaul is also the cheaper total.
"""
from collections import defaultdict
from dataclasses import dataclass

from .class_tariff import class_linehaul, net_charge
from .freight_class import CLASSES
from .rating import NoPrice, billable_weight, linehaul_cents


@dataclass(frozen=True)
class PricedShipment:
    shipment_id: str
    lane: str
    weight_lb: int
    volume_ft3: int
    tariff_cents: int
    offer: object  # ClassPrice


@dataclass(frozen=True)
class ClassTotal:
    freight_class: str
    shipments: int
    tariff_cents: int
    offer_cents: int
    at_absolute_minimum: int

    @property
    def saving_cents(self):
        """Positive when the offer is cheaper."""
        return self.tariff_cents - self.offer_cents


@dataclass(frozen=True)
class OfferComparison:
    offer: object  # DiscountOffer
    priced: tuple  # PricedShipment
    unpriced: int  # shipments on the carrier's lanes the base tariff cannot price
    lanes: tuple  # lanes with both a tariff and base rates

    @property
    def tariff_cents(self):
        return sum(p.tariff_cents for p in self.priced)

    @property
    def offer_cents(self):
        return sum(p.offer.linehaul_cents for p in self.priced)

    def by_class(self):
        """ClassTotal per density class, from dense to light."""
        groups = defaultdict(list)
        for p in self.priced:
            groups[p.offer.density_class].append(p)
        return [ClassTotal(c, len(groups[c]), sum(p.tariff_cents for p in groups[c]),
                           sum(p.offer.linehaul_cents for p in groups[c]),
                           sum(p.offer.absolute_minimum_applied for p in groups[c]))
                for c in CLASSES if c in groups]


def compare_offer(shipments, book, base, offer):
    """Price `shipments` (rows of the shipments table) both ways for `offer.carrier_id`."""
    priced, unpriced, lanes = [], 0, set()
    for s in shipments:
        lane = s["origin"], s["dest"]
        tariff = book.find(*lane, s["ship_date"]).get(offer.carrier_id)
        if tariff is None or lane not in base:
            continue
        try:
            offered = class_linehaul(base[lane], offer, s["weight_lb"], s["volume_ft3"])
        except NoPrice:
            unpriced += 1
            continue
        lanes.add(lane)
        billable = billable_weight(s["weight_lb"], s["volume_ft3"], tariff.min_density)
        priced.append(PricedShipment(
            s["shipment_id"], "-".join(lane), s["weight_lb"], s["volume_ft3"],
            linehaul_cents(billable, tariff.breaks, tariff.min_charge_cents), offered))
    return OfferComparison(offer, tuple(priced), unpriced,
                           tuple("-".join(lane) for lane in sorted(lanes)))


def offer_total(comparison, discount_bp):
    """What the same shipments would cost at another discount, absolute minimum kept."""
    minimum = comparison.offer.absolute_min_cents
    return sum(net_charge(p.offer.gross_cents, discount_bp, minimum)[1]
               for p in comparison.priced)


def break_even_discount(comparison):
    """The smallest discount, in basis points, at which the offer costs no more than the
    carrier's tariff on these shipments; None if even 100 % off cannot, because the
    absolute minimum alone is dearer."""
    target = comparison.tariff_cents
    if not comparison.priced or offer_total(comparison, 10000) > target:
        return None
    low, high = 0, 10000
    while low < high:  # the total never rises as the discount grows
        middle = (low + high) // 2
        if offer_total(comparison, middle) <= target:
            high = middle
        else:
            low = middle + 1
    return low
