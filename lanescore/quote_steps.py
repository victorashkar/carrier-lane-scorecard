"""Write out a price the way one would check an invoice by hand."""
from dataclasses import dataclass

from .class_tariff import class_linehaul
from .freight_class import density
from .fuel import format_diesel
from .money import format_usd
from .rating import quote, rate_at_each_break


@dataclass(frozen=True)
class Step:
    name: str
    working: str
    result: str


def _pounds(weight_lb):
    return f"{weight_lb:,} lb"


def _rating_step(billable_lb, tariff):
    rated = rate_at_each_break(billable_lb, tariff.breaks)
    best = min(rated, key=lambda r: (r.cents, r.rated_lb))
    working = (f"{_pounds(best.rated_lb)} / 100 x {format_usd(best.rate.cents_per_cwt)} "
               f"({best.rate.min_weight_lb:,} lb break)")
    if best.rated_lb > billable_lb:
        plain = [r for r in rated if r.rated_lb == billable_lb]
        working += f"; declared heavier than {_pounds(billable_lb)}"
        if plain:
            working += f" because that would cost {format_usd(min(r.cents for r in plain))}"
    return Step("Linehaul", working, format_usd(best.cents)), best.cents


def quote_steps(tariff, weight_lb, volume_ft3, accessorial_codes=()):
    """Steps from weight to total. Raises NoPrice like rating.quote."""
    priced = quote(tariff, weight_lb, volume_ft3, accessorial_codes)
    density_lb = volume_ft3 * tariff.min_density
    steps = [Step(
        "Billable weight",
        f"larger of {_pounds(weight_lb)} and {volume_ft3:,} ft3 x {tariff.min_density} lb "
        f"= {_pounds(density_lb)}", _pounds(priced.billable_lb))]
    linehaul, cents = _rating_step(priced.billable_lb, tariff)
    steps.append(linehaul)
    if cents < tariff.min_charge_cents:
        steps.append(Step("Minimum charge", f"{format_usd(cents)} is below the minimum",
                          format_usd(tariff.min_charge_cents)))
    fuel = f"{format_usd(tariff.fuel_bp)} % of {format_usd(priced.linehaul_cents)}"
    if tariff.diesel:
        week, mills = tariff.diesel
        fuel += (f"; the fuel table's rate for diesel at {format_diesel(mills)} USD "
                 f"in the week of {week}")
    else:
        fuel += "; the carrier's fixed rate"
    steps.append(Step("Fuel surcharge", fuel, format_usd(priced.fuel_cents)))
    steps += [Step(code.capitalize(), "fixed fee", format_usd(tariff.accessorials[code]))
              for code in accessorial_codes]
    steps.append(Step("Total", "", format_usd(priced.total_cents)))
    return steps


def offer_steps(base, offer, weight_lb, volume_ft3):
    """Linehaul under a discount offer, step by step. Raises NoPrice for a class the
    base tariff does not rate."""
    price = class_linehaul(base, offer, weight_lb, volume_ft3)
    steps = [Step("Density", f"{_pounds(weight_lb)} / {volume_ft3:,} ft3",
                  f"{float(density(weight_lb, volume_ft3)):.2f} lb/ft3"),
             Step("Class", "from the density scale", price.density_class)]
    if price.rated_class != price.density_class:
        steps.append(Step("FAK", f"classes up to {offer.fak_up_to} are rated as "
                                 f"{offer.fak_class}", price.rated_class))
    working = f"base tariff, class {price.rated_class}, rated at {_pounds(price.rated_lb)}"
    if price.rated_lb > weight_lb:
        working += " (a heavier break was cheaper)"
    if price.gross_cents == base.min_charge_cents:
        working += "; the base minimum charge"
    steps.append(Step("Gross charge", working, format_usd(price.gross_cents)))
    steps.append(Step("Discount", f"{format_usd(offer.discount_bp)} % of "
                                  f"{format_usd(price.gross_cents)}",
                      "-" + format_usd(price.discount_cents)))
    if price.absolute_minimum_applied:
        steps.append(Step("Absolute minimum",
                          f"{format_usd(price.gross_cents - price.discount_cents)} is below it",
                          format_usd(offer.absolute_min_cents)))
    steps.append(Step("Linehaul", "", format_usd(price.linehaul_cents)))
    return steps
