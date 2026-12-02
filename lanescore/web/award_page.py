"""Award every lane at once within carrier capacity, three ways side by side."""
from dataclasses import dataclass

from flask import Blueprint, render_template, request

from ..award import demands_from, every_method, limits_for, weekly_capacity, weeks_of_history
from ..award_explain import capacity_value, lane_rows
from ..money import format_usd
from .charts import bars_against_limits
from .export import csv_download
from .inputs import one_of, whole_number
from .lane_page import compare_from_request
from .store import open_data

pages = Blueprint("award", __name__, url_prefix="/award")
AWARDS = ("lane by lane", "regret", "cheapest")


@dataclass(frozen=True)
class AwardStudy:
    comparison: object  # lane_page.Comparison
    weekly: dict
    weeks: float
    limits: dict
    demands: list
    awards: dict
    shown: str
    backup_percent: int
    capacity_percent: int

    @property
    def query(self):
        return {**self.comparison.query, "backup_share": self.backup_percent,
                "capacity": self.capacity_percent, "award": self.shown}

    @property
    def backup_share(self):
        return self.backup_percent / 100

    @property
    def chosen(self):
        return self.awards[self.shown]


def _study():
    backup = whole_number(request.args, "backup_share", "Share kept for a second carrier",
                          0, 0, 50)
    scale = whole_number(request.args, "capacity", "Capacity", 100, 0, 1000)
    shown = one_of(request.args, "award", "Award to list", AWARDS, "cheapest")
    comparison = compare_from_request()
    with open_data() as connection:
        weekly = weekly_capacity(connection)
        weeks = weeks_of_history(connection, comparison.as_of)
    weekly = {c: per_week * scale / 100 for c, per_week in weekly.items()}
    limits = limits_for(weekly, weeks)
    demands = demands_from(comparison.lanes)
    return AwardStudy(comparison, weekly, weeks, limits, demands,
                      every_method(demands, limits, backup / 100), shown, backup, scale)


@pages.get("/")
def index():
    study = _study()
    demands, limits = study.demands, study.limits
    best = study.awards["cheapest"]
    best_cost, best_short = best.cost_cents(demands), sum(best.unassigned.values())
    methods = []
    for name, award in study.awards.items():
        load = award.load()
        cost = award.cost_cents(demands)
        served, short = sum(load.values()), sum(award.unassigned.values())
        methods.append({
            "name": name, "cost": cost, "per_shipment": cost / served if served else 0,
            # Totals compare only when the same number of shipments was served.
            "above_cheapest": cost - best_cost if short == best_short else None,
            "more_served": best_short - short,
            "unassigned": short,
            "over": sorted(c for c, n in load.items() if c in limits and n > limits[c])})
    loads = {name: award.load() for name, award in study.awards.items()}
    carriers = sorted(set(limits) | {c for load in loads.values() for c in load})
    chosen = loads[study.shown]
    chart = bars_against_limits(
        f"Shipments per carrier, {study.shown} award",
        [(c, chosen.get(c, 0), limits.get(c)) for c in carriers]) if carriers else None
    return render_template(
        "award.html", s=study, methods=methods, loads=loads, carriers=carriers, chart=chart,
        values=capacity_value(demands, limits, study.backup_share, study.weeks),
        rows=lane_rows(study.chosen, demands, limits, study.backup_share),
        total=sum(d.shipments for d in demands))


@pages.get("/export.csv")
def export():
    study = _study()
    rows = []
    for row in lane_rows(study.chosen, study.demands, study.limits, study.backup_share):
        costs = next(d.costs for d in study.demands if (d.origin, d.dest) == (row.origin, row.dest))
        for carrier_id, count in row.split.items():
            rows.append((row.origin, row.dest, carrier_id, count,
                         format_usd(costs[carrier_id]), row.reason))
        if row.unassigned:
            rows.append((row.origin, row.dest, "", row.unassigned, "", row.reason))
    return csv_download("lane_award.csv", ["origin", "dest", "carrier_id", "shipments",
                                           "risk_cost_usd", "reason"], rows)
