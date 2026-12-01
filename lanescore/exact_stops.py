"""Shortest possible plan for a few stops, used only to check the fast planner.

Step 1 (Held-Karp): the shortest tour for every subset of stops.
Step 2: the cheapest way to split all stops into subsets that fit a truck.
Work grows as 3^n, so this is limited to 10 stops.
"""
from .stops import TERMINAL, distance, position

LIMIT = 10


def shortest_total_km(stops, truck):
    count = len(stops)
    if count > LIMIT:
        raise ValueError(f"exact planning is limited to {LIMIT} stops")
    full = (1 << count) - 1
    infinity = float("inf")
    home = [distance(TERMINAL, position(s)) for s in stops]
    between = [[distance(position(a), position(b)) for b in stops] for a in stops]

    # path[subset][last]: shortest way from the terminal through subset, ending at last
    path = [[infinity] * count for _ in range(full + 1)]
    for i in range(count):
        path[1 << i][i] = home[i]
    tour = [infinity] * (full + 1)
    tour[0] = 0.0
    for subset in range(1, full + 1):
        members = [i for i in range(count) if subset >> i & 1]
        for last in members:
            for following in range(count):
                if not subset >> following & 1:
                    grown = subset | 1 << following
                    path[grown][following] = min(path[grown][following],
                                                 path[subset][last] + between[last][following])
        weight = sum(stops[i].weight_lb for i in members)
        km = min(path[subset][i] + home[i] for i in members)
        minutes = km / truck.speed_kmh * 60 + sum(stops[i].service_min for i in members)
        if weight <= truck.capacity_lb and minutes <= truck.shift_min:
            tour[subset] = km

    # best[subset]: cheapest set of routes covering it. The route that holds the
    # lowest-numbered stop is tried first, so each split is counted once.
    best = [infinity] * (full + 1)
    best[0] = 0.0
    for subset in range(1, full + 1):
        lowest = subset & -subset
        part = subset
        while part:
            if part & lowest:
                best[subset] = min(best[subset], tour[part] + best[subset ^ part])
            part = (part - 1) & subset
    return best[full]
