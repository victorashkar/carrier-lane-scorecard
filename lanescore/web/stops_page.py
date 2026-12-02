"""Plan one day of delivery stops."""
from flask import Blueprint, current_app, render_template, request

from ..stops import (
    TERMINAL, Truck, arrivals, nearest_stop_routes, plan, plan_ignoring_windows, read_stops,
    route_km, route_minutes, total_km,
)
from .charts import route_map
from .export import csv_download
from .inputs import InputError, whole_number

pages = Blueprint("stops", __name__, url_prefix="/stops")
MOST_STOPS = 200  # planning time grows quickly beyond this


def _plan():
    """(truck, stops, routes) for the query in the address."""
    truck = Truck(
        capacity_lb=whole_number(request.args, "capacity", "Truck limit", Truck.capacity_lb,
                                 100, 80000),
        shift_min=whole_number(request.args, "shift", "Shift", Truck.shift_min, 30, 840),
        speed_kmh=whole_number(request.args, "speed", "Speed", int(Truck.speed_kmh), 5, 120))
    path = current_app.config["WORKSPACE"].stops
    if not path.exists():
        raise InputError("There is no stops.csv yet. Load it on the Data page first.")
    try:
        stops = read_stops(path)
        if len(stops) > MOST_STOPS:
            raise InputError(f"{len(stops)} stops are more than this page plans ({MOST_STOPS})")
        return truck, stops, plan(stops, truck)
    except ValueError as error:
        raise InputError(str(error)) from None


@pages.get("/")
def index():
    truck, stops, routes = _plan()
    rows = [{"stops": " ".join(s.stop_id for s in route), "count": len(route),
             "lb": sum(s.weight_lb for s in route), "km": route_km(route),
             "minutes": route_minutes(route, truck)} for route in routes]
    chart = route_map(
        "Map of the routes", TERMINAL,
        [[(s.stop_id, s.x_km, s.y_km) for s in route] for route in routes],
        lambda number: f"route {number}: {rows[number - 1]['km']:.1f} km")
    windowed = [s for s in stops if s.close_min is not None or s.open_min]
    ignoring, broken = plan_ignoring_windows(stops, truck) if windowed else ([], [])
    return render_template(
        "stops.html", truck=truck, rows=rows, stops=stops, chart=chart if routes else None,
        km=total_km(routes), nearest_km=total_km(nearest_stop_routes(stops, truck)),
        schedule=list(_schedule(routes, truck)), windowed=windowed,
        ignoring_km=total_km(ignoring), broken=broken)


def _schedule(routes, truck):
    """(route, position, stop, arrival minute, minutes waited) for every stop."""
    for number, route in enumerate(routes, 1):
        arrived, _ = arrivals(route, truck)
        for place, (stop, minute) in enumerate(zip(route, arrived), 1):
            yield number, place, stop, minute, max(0.0, stop.open_min - minute)


@pages.get("/export.csv")
def export():
    truck, _, routes = _plan()
    return csv_download("routes.csv", [
        "route", "position", "stop_id", "weight_lb", "open_min", "close_min", "arrive_min",
        "wait_min"], [
        (number, place, stop.stop_id, stop.weight_lb, stop.open_min,
         "" if stop.close_min is None else stop.close_min, f"{minute:.1f}", f"{wait:.1f}")
        for number, place, stop, minute, wait in _schedule(routes, truck)])
