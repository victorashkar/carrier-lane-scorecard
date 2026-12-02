"""Small statistics used to avoid over-reading a few shipments."""
from math import comb, sqrt


def wilson_interval(successes, total, z=1.96):
    """95 % range for a true success rate, given `successes` out of `total`.

    Unlike the simple +/- formula it stays between 0 and 1 and works for small
    samples and for rates of exactly 0 % or 100 %.
    """
    if not 0 <= successes <= total or total == 0:
        raise ValueError("need 0 <= successes <= total and total > 0")
    rate = successes / total
    shrink = 1 + z * z / total
    centre = (rate + z * z / (2 * total)) / shrink
    margin = z * sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / shrink
    return max(0.0, centre - margin), min(1.0, centre + margin)


def blended_rate(events, total, prior_rate, prior_weight):
    """Mix an observed rate with a prior, as if `prior_weight` extra cases were seen."""
    if total + prior_weight == 0:
        return prior_rate
    return (events + prior_rate * prior_weight) / (total + prior_weight)


def fisher_exact(events_a, total_a, events_b, total_b):
    """Chance of a split at least this uneven if both groups had the same true rate.

    Fisher's exact test, two-sided. Given how many events there were in all, every
    way to share them between the groups has a known probability; the result adds
    the probabilities of all shares no more likely than the one seen. Exact for any
    sample size, which suits lanes with a dozen shipments.
    """
    if not (0 <= events_a <= total_a and 0 <= events_b <= total_b):
        raise ValueError("need 0 <= events <= total for both groups")
    events, total = events_a + events_b, total_a + total_b
    ways = comb(total, events)
    if ways == 0 or total_a == 0 or total_b == 0:
        return 1.0

    def chance(k):
        return comb(total_a, k) * comb(total_b, events - k) / ways

    seen = chance(events_a)
    low, high = max(0, events - total_b), min(events, total_a)
    # The tolerance keeps shares exactly as likely as the observed one despite rounding.
    return min(1.0, sum(p for p in map(chance, range(low, high + 1)) if p <= seen * (1 + 1e-9)))
