"""Write out a price the way one would check an invoice by hand."""
from dataclasses import dataclass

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
