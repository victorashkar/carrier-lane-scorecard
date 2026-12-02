"""Say in sentences why a discount offer came out cheaper or dearer than the tariff."""
from .explain import usd
from .money import format_usd
from .offer_compare import break_even_discount


def _percent(bp):
    return f"{format_usd(bp)}%"


def _count(number, noun):
    return f"{number:,} {noun}" + ("" if number == 1 else "s")


def _classes(totals):
    names = ", ".join(t.freight_class for t in totals)
    return f"class {names} ({_count(sum(t.shipments for t in totals), 'shipment')})"


def reasons(comparison):
    """Sentences for one OfferComparison, most important first."""
    offer, priced = comparison.offer, comparison.priced
    if not priced:
        return [f"No shipment on a lane where {offer.carrier_id} has a tariff can be priced "
                "with the base tariff."]
    tariff, offered = comparison.tariff_cents, comparison.offer_cents
    gap = tariff - offered
    sentences = [
        f"On {_count(len(priced), 'past shipment')} on "
        f"{_count(len(comparison.lanes), 'lane')}, "
        f"{offer.carrier_id}'s own tariff charges {usd(tariff)} in linehaul and the offer "
        f"{usd(offered)}: the offer is {usd(abs(gap))} ({abs(gap) / tariff:.1%}) "
        + ("cheaper." if gap > 0 else "dearer." if gap < 0 else "the same.")]

    needed = break_even_discount(comparison)
    if needed is None:
        sentences.append(
            f"No discount can match the tariff: the absolute minimum of "
            f"{usd(offer.absolute_min_cents)} on every shipment already costs more.")
    else:
        sentences.append(f"The offer would cost the same as the tariff at a discount of "
                         f"{_percent(needed)}; it offers {_percent(offer.discount_bp)}.")

    by_class = comparison.by_class()
    cheaper = [t for t in by_class if t.saving_cents > 0]
    dearer = [t for t in by_class if t.saving_cents < 0]
    if cheaper and dearer:
        sentences.append(
            f"It is cheaper for {_classes(cheaper)} and dearer for {_classes(dearer)}. "
            "A class tariff charges light freight more per pound; the carrier's tariff "
            "does that only below its minimum density.")

    at_minimum = sum(t.at_absolute_minimum for t in by_class)
    if at_minimum:
        sentences.append(f"The absolute minimum of {usd(offer.absolute_min_cents)} set the "
                         f"price of {_count(at_minimum, 'small shipment')}.")

    if offer.fak_class:
        moved = sum(p.offer.rated_class != p.offer.density_class for p in priced)
        sentences.append(f"The FAK rule rated {_count(moved, 'shipment')} of class "
                         f"{offer.fak_up_to} or below as class {offer.fak_class}.")
    if comparison.unpriced:
        sentences.append(f"Left out: {_count(comparison.unpriced, 'shipment')} whose class "
                         "the base tariff has no rates for.")
    return sentences
