"""Two small statistics used to avoid over-reading a few shipments."""
from math import sqrt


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
