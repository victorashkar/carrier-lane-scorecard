"""Say in sentences why a lane ranking came out as it did."""
from .money import readable_usd
from .report import percent
from .sensitivity import best_by_late_cost, safe_range
from .stats import fisher_exact

CHANCE_LEVEL = 0.05  # below this, a gap in late rates is called real


def usd(cents):
    return "$" + readable_usd(round(cents))


def _surcharge(option):
    """What late deliveries add to an average shipment."""
    return option.risk_cost_cents - option.average_freight_cents


def explain_lane(lane, late_cost_cents):
    """Sentences about the first choice, its rival, its limits and the basket."""
    best = lane.best
    if best is None:
        return [f"No carrier qualifies on {lane.origin}-{lane.dest}."]
    sentences = [
        f"{best.carrier_id} has the lowest risk cost: {usd(best.average_freight_cents)} average "
        f"freight plus {usd(_surcharge(best))} for an estimated {percent(best.late_rate)} of "
        f"deliveries being late."]
    cheapest = min(lane.options, key=lambda o: o.average_freight_cents)
    if cheapest is not best and cheapest.average_freight_cents < best.average_freight_cents:
        sentences.append(
            f"{cheapest.carrier_id} charges "
            f"{usd(best.average_freight_cents - cheapest.average_freight_cents)} "
            f"less freight, but its late deliveries cost "
            f"{usd(_surcharge(cheapest) - _surcharge(best))} more.")
    if len(lane.options) == 1:
        sentences.append("There is no second carrier to fall back on.")
    else:
        second = lane.options[1]
        sentences.append(
            f"The second choice, {second.carrier_id}, costs "
            f"{usd(second.risk_cost_cents - best.risk_cost_cents)} more per shipment.")
        sentences.append(_limits(lane, late_cost_cents))
        sentences.append(_same_punctuality(best, second))
    if lane.basket < lane.shipments:
        sentences.append(
            f"{lane.shipments - lane.basket} of {lane.shipments} shipments are left out of the "
            f"comparison, because not every ranked carrier can price them.")
    return sentences


def chance_of_gap(first, other):
    """Fisher's p for the two lane records, or None if either has no due shipment."""
    if not first.record[1] or not other.record[1]:
        return None
    return fisher_exact(*first.record, *other.record)


def _same_punctuality(best, second):
    chance = chance_of_gap(best, second)
    if chance is None:
        return "One of them has no due shipment on this lane, so their records cannot be compared."
    (late_a, due_a), (late_b, due_b) = best.record, second.record
    verdict = ("so the difference is probably real" if chance < CHANCE_LEVEL else
               "so this lane's own record cannot tell them apart and the estimates lean on "
               "each carrier's record on all lanes")
    return (f"On this lane {best.carrier_id} was late {late_a} of {due_a} times and "
            f"{second.carrier_id} {late_b} of {due_b}. If both were equally punctual, a gap "
            f"at least this large would come up by chance "
            f"{'less than 0.1%' if chance < 0.001 else percent(chance)} of the time, "
            f"{verdict}.")


def _limits(lane, late_cost_cents):
    stays = safe_range(best_by_late_cost(lane.options), lane.best.carrier_id)
    if stays is None:
        return "Its lead depends on a tie."
    low, high = stays
    if low == 0 and high is None:
        return "It stays the first choice whatever a late delivery costs."
    if high is None:
        bounds = f"more than {usd(low)}"
    elif low == 0:
        bounds = f"less than {usd(high)}"
    else:
        bounds = f"between {usd(low)} and {usd(high)}"
    return (f"It stays the first choice while a late delivery costs {bounds}; "
            f"the cost used here is {usd(late_cost_cents)}.")
