"""Best carrier on every lane, and one lane in detail."""
from dataclasses import dataclass

from flask import Blueprint, render_template, request

from ..compare import Settings, compare_all
from ..explain import chance_of_gap, explain_lane, usd
from ..kpi import latest_date
from ..reliability import METHODS
from ..report import GUIDE_HEADER, routing_guide
from ..sensitivity import best_by_late_cost
from ..tariffs import TariffBook
from ..workdays import calendar_from
from .charts import crossing_lines, stacked_bars
from .export import csv_download
from .inputs import InputError, iso_date, money, one_of, whole_number
from .store import open_data

pages = Blueprint("lanes", __name__, url_prefix="/lanes")
HIGHEST_COST = 10_000_00


@dataclass(frozen=True)
class Comparison:
    """The lanes and the inputs they were computed with."""

    lanes: list
    settings: Settings
    as_of: str
    prior_weight: int
    method: str

    methods = tuple(METHODS)

    @property
    def query(self):
        """The inputs as address parameters, so links keep them."""
        return {"late_cost": self.settings.late_cost_cents / 100,
                "cost_per_day": self.settings.cost_per_day_cents / 100,
                "prior_weight": self.prior_weight, "method": self.method, "as_of": self.as_of}


def compare_from_request():
    """Lane comparisons with the late-cost inputs of the address."""
    settings = Settings(
        late_cost_cents=money(request.args, "late_cost", "Cost of a late delivery",
                              Settings.late_cost_cents, HIGHEST_COST),
        cost_per_day_cents=money(request.args, "cost_per_day", "Cost per day late",
                                 Settings.cost_per_day_cents, HIGHEST_COST))
    prior_weight = whole_number(request.args, "prior_weight", "Blending weight", 10, 0, 1000)
    method = one_of(request.args, "method", "Late rate", list(METHODS), "blended")
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        lanes = compare_all(connection, TariffBook(connection),
                            METHODS[method](connection, as_of, prior_weight),
                            calendar_from(connection), settings, as_of)
    return Comparison(lanes, settings, as_of, prior_weight, method)


@pages.get("/")
def index():
    comparison = compare_from_request()
    return render_template("lanes.html", c=comparison,
                           guide=[dict(zip(GUIDE_HEADER, row))
                                  for row in routing_guide(comparison.lanes)])


@pages.get("/export.csv")
def export():
    comparison = compare_from_request()
    return csv_download("routing_guide.csv", GUIDE_HEADER, routing_guide(comparison.lanes))


@pages.get("/<origin>/<dest>")
def lane(origin, dest):
    comparison = compare_from_request()
    found = [x for x in comparison.lanes if (x.origin, x.dest) == (origin, dest)]
    if not found:
        raise InputError(f"no shipments on lane {origin}-{dest} by {comparison.as_of}")
    chosen = found[0]
    return render_template(
        "lane.html", c=comparison, lane=chosen,
        reasons=explain_lane(chosen, comparison.settings.late_cost_cents),
        chances={o.carrier_id: chance_of_gap(chosen.best, o) for o in chosen.options[1:]},
        bars=stacked_bars("Risk cost per shipment", ("average freight", "cost of being late"), [
            (o.carrier_id, o.average_freight_cents,
             o.risk_cost_cents - o.average_freight_cents) for o in chosen.options], usd),
        lines=_late_cost_chart(chosen, comparison.settings.late_cost_cents)
        if chosen.options else None)


def _late_cost_chart(chosen, late_cost):
    reigns = best_by_late_cost(chosen.options)
    ever_best = {reign.carrier_id for reign in reigns}
    x_max = max(1.0, 2 * late_cost, 1.25 * reigns[-1].from_late_cost_cents)
    # Very distant crossings would squeeze the part around the cost in use.
    x_max = min(x_max, max(6 * late_cost, 30000))
    return crossing_lines(
        "Risk cost against the cost of a late delivery", "cost of one late delivery",
        [(o.carrier_id, o.cost_before_flat_cents, o.cost_before_flat_cents + o.late_rate * x_max,
          o.carrier_id in ever_best) for o in chosen.options], x_max, late_cost, usd)
