"""Plan delivery routes from one terminal with the Clarke-Wright savings method.

Start with one truck per stop. Joining two routes end to end saves the distance
    d(terminal, i) + d(terminal, j) - d(i, j)
so joins are tried from the largest saving down, and kept only if the combined
route still fits the truck's weight limit, the driver's working time and every
stop's delivery window.

Times are minutes after the truck leaves the terminal. A truck that arrives before
a stop opens waits; one that would arrive after it closes cannot take that order.
"""
import csv
from dataclasses import dataclass, replace
from math import hypot, isfinite
from pathlib import Path
from typing import Optional

TERMINAL = (0.0, 0.0)


@dataclass(frozen=True)
class Stop:
    stop_id: str
    x_km: float
    y_km: float
    weight_lb: int
    service_min: int
    open_min: int = 0  # earliest start of the delivery
    close_min: Optional[int] = None  # latest arrival; None for any time in the shift


@dataclass(frozen=True)
class Truck:
    capacity_lb: int = 12000
    shift_min: int = 540
    speed_kmh: float = 45.0


def distance(a, b):
    return hypot(a[0] - b[0], a[1] - b[1])


def position(stop):
    return stop.x_km, stop.y_km


def route_km(route):
    """Length of terminal -> stops in order -> terminal."""
    points = [TERMINAL] + [position(stop) for stop in route] + [TERMINAL]
    return sum(distance(a, b) for a, b in zip(points, points[1:]))


def arrivals(route, truck):
    """(minute the truck arrives at each stop, minute it is back at the terminal)."""
    clock, here, arrived = 0.0, TERMINAL, []
    for stop in route:
        clock += distance(here, position(stop)) / truck.speed_kmh * 60
        arrived.append(clock)
        clock = max(clock, stop.open_min) + stop.service_min
        here = position(stop)
    return arrived, clock + distance(here, TERMINAL) / truck.speed_kmh * 60


def route_minutes(route, truck):
    """Driving, waiting for stops to open, and service."""
    return arrivals(route, truck)[1]


def late_stops(route, truck):
    """Stops the route reaches after they close."""
    arrived, _ = arrivals(route, truck)
    return [s for s, minute in zip(route, arrived)
            if s.close_min is not None and minute > s.close_min + 1e-9]


def fits(route, truck):
    return (sum(s.weight_lb for s in route) <= truck.capacity_lb
            and route_minutes(route, truck) <= truck.shift_min
            and not late_stops(route, truck))


def require_each_fits(stops, truck):
    for stop in stops:
        if stop.weight_lb > truck.capacity_lb:
            raise ValueError(f"stop {stop.stop_id} weighs {stop.weight_lb} lb, more than one "
                             f"truck carries ({truck.capacity_lb} lb)")
        if late_stops([stop], truck):
            raise ValueError(f"stop {stop.stop_id} closes at minute {stop.close_min}, before "
                             "a truck driving straight there can arrive")
        if not fits([stop], truck):
            raise ValueError(
                f"stop {stop.stop_id} needs {route_minutes([stop], truck):.0f} minutes on its "
                f"own, more than one shift ({truck.shift_min} minutes)")


def nearest_stop_routes(stops, truck):
    """Drive to the closest stop that still fits; what a driver without a plan might do.

    Kept as the plan to beat: it starts well and ends with long trips to leftovers.
    """
    require_each_fits(stops, truck)
    remaining, routes = list(stops), []
    while remaining:
        route = []
        while True:
            here = position(route[-1]) if route else TERMINAL
            options = [s for s in remaining if fits(route + [s], truck)]
            if not options:
                break
            following = min(options, key=lambda s: distance(here, position(s)))
            route.append(following)
            remaining.remove(following)
        routes.append(route)
    return routes


def savings_routes(stops, truck):
    """Routes (lists of stops) that together visit every stop once."""
    require_each_fits(stops, truck)
    savings = []
    for i, a in enumerate(stops):
        for j in range(i + 1, len(stops)):
            b = stops[j]
            saved = (distance(TERMINAL, position(a)) + distance(TERMINAL, position(b))
                     - distance(position(a), position(b)))
            savings.append((-saved, i, j))
    savings.sort()  # largest saving first, then input order

    route_of = {i: [i] for i in range(len(stops))}  # stop index -> its shared route list
    for negative, i, j in savings:
        if negative >= 0:
            break
        first, second = route_of[i], route_of[j]
        if first is second:
            continue
        # Only the two ends of a route can be joined. Turn both lists so that
        # i is the last stop of the first one and j the first stop of the second.
        if i not in (first[0], first[-1]) or j not in (second[0], second[-1]):
            continue
        left = first if first[-1] == i else first[::-1]
        right = second if second[0] == j else second[::-1]
        # With delivery windows the direction matters, so the reverse is tried too.
        for joined in (left + right, right[::-1] + left[::-1]):
            if fits([stops[k] for k in joined], truck):
                for k in joined:
                    route_of[k] = joined
                break
    unique = {id(route): route for route in route_of.values()}
    return [[stops[k] for k in route] for route in unique.values()]


def two_opt(route, truck=Truck()):
    """Reverse stretches of a route while that makes it shorter and it still fits:
    a shorter route can reach a stop after it closes."""
    best = list(route)
    improved = True
    while improved:
        improved = False
        for start in range(len(best) - 1):
            for end in range(start + 1, len(best)):
                candidate = best[:start] + best[start:end + 1][::-1] + best[end + 1:]
                if route_km(candidate) < route_km(best) - 1e-9 and fits(candidate, truck):
                    best, improved = candidate, True
    return best


def plan(stops, truck=Truck()):
    """Savings routes, each tidied with 2-opt."""
    return [two_opt(route, truck) for route in savings_routes(stops, truck)]


def total_km(routes):
    return sum(route_km(route) for route in routes)


def plan_ignoring_windows(stops, truck=Truck()):
    """(routes planned as if no stop had a window, the stops those routes reach late).

    Shows what the windows cost in distance and what ignoring them would break."""
    free = {s.stop_id: replace(s, open_min=0, close_min=None) for s in stops}
    real = {s.stop_id: s for s in stops}
    routes = [[real[s.stop_id] for s in route] for route in plan(list(free.values()), truck)]
    return routes, [s for route in routes for s in late_stops(route, truck)]


def _window(row):
    """(open, close) minutes from the optional columns; blank means no limit."""
    opens = (row.get("open_min") or "").strip()
    closes = (row.get("close_min") or "").strip()
    window = int(opens) if opens else 0, int(closes) if closes else None
    if window[0] < 0 or (window[1] is not None and window[1] < window[0]):
        raise ValueError("a delivery window must not open before 0 or close before it opens")
    return window


def read_stops(path):
    """Stops from a CSV; a bad row stops the plan, because skipping one loses a delivery.

    The columns open_min and close_min may be left out or blank.
    """
    stops, seen = [], set()
    name = Path(path).name
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = {"stop_id", "x_km", "y_km", "weight_lb", "service_min"}
        missing -= set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{name} has no column {', '.join(sorted(missing))}")
        for row in reader:
            try:
                stop = Stop(row["stop_id"], float(row["x_km"]), float(row["y_km"]),
                            int(row["weight_lb"]), int(row["service_min"]), *_window(row))
                if not (isfinite(stop.x_km) and isfinite(stop.y_km)):
                    raise ValueError("position is not a number")
                if stop.weight_lb <= 0 or stop.service_min < 0:
                    raise ValueError("weight must be positive and service time not negative")
                if stop.stop_id in seen:
                    raise ValueError(f"stop {stop.stop_id} appears twice")
            except (ValueError, TypeError) as error:
                raise ValueError(f"{name} line {reader.line_num}: {error}") from None
            seen.add(stop.stop_id)
            stops.append(stop)
    return stops
