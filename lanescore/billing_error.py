"""Guess which billing error explains a wrong freight invoice.

Each known error is replayed: what would the invoice say if the carrier had made
this one mistake? The first error that gives the billed amount to the cent is
named. It is a likely cause to raise with the carrier, not a proof.
"""
from dataclasses import replace

from .money import format_usd
from .rating import NoPrice, quote

FUEL_STEP_BP = 25  # a wrong fuel rate is tried in quarter points either side of the right one
FUEL_SEARCH_BP = 1000
ROUND_AMOUNT_CENTS = 1000


def likely_cause(billed_cents, tariff, other_tariffs, weight_lb, volume_ft3, codes):
    """A phrase for a claim letter, or '' when no single known error fits.

    `other_tariffs` are the carrier's tariffs on this lane for other dates.
    """
    correct = quote(tariff, weight_lb, volume_ft3, codes)

    def bills(changed):
        try:
            return quote(changed, weight_lb, volume_ft3, codes).total_cents == billed_cents
        except NoPrice:
            return False

    if billed_cents == correct.total_cents:
        return ""
    if any(bills(other) for other in other_tariffs):
        return "priced with the tariff of another period"
    if bills(replace(tariff, breaks=tariff.breaks[:1])):
        return "weight break discount not applied"
    if bills(replace(tariff, min_density=0)):
        return "actual weight used instead of minimum density"
    difference = billed_cents - correct.total_cents
    for code, fee in tariff.accessorials.items():
        if difference == fee:
            return f"{code} fee billed but not ordered"
        if difference == -fee and code in codes:
            return f"{code} fee ordered but not billed"
    for offset in range(-FUEL_SEARCH_BP, FUEL_SEARCH_BP + 1, FUEL_STEP_BP):
        fuel_bp = tariff.fuel_bp + offset
        if offset and fuel_bp >= 0 and bills(replace(tariff, fuel_bp=fuel_bp)):
            return (f"fuel surcharge billed at {format_usd(fuel_bp)} % instead of "
                    f"{format_usd(tariff.fuel_bp)} %")
    if difference % ROUND_AMOUNT_CENTS == 0:
        return "off by a round amount, possibly a typing error"
    return ""
