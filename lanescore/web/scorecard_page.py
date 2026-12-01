"""Weighted carrier scores with weights the user can change."""
from flask import Blueprint, render_template, request

from ..compare import compare_all
from ..kpi import latest_date
from ..reliability import LateRates
from ..scorecard import DEFAULT_WEIGHTS, MEASURES, measure_carriers, scorecard
from ..tariffs import TariffBook
from ..workdays import calendar_from
from .charts import bars
from .export import csv_download
from .inputs import InputError, iso_date, whole_number
from .store import open_data

pages = Blueprint("scorecard", __name__, url_prefix="/scorecard")


def _scores():
    """(weights, report date, scores)"""
    weights = {name: whole_number(request.args, name, f"Weight of {measure.label}",
                                  DEFAULT_WEIGHTS[name], 0, 100)
               for name, measure in MEASURES.items()}
    if not any(weights.values()):
        raise InputError("At least one weight must be above 0")
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        book, calendar = TariffBook(connection), calendar_from(connection)
        lanes = compare_all(connection, book, LateRates(connection, as_of), calendar,
                            as_of=as_of) if as_of else []
        measured = measure_carriers(connection, book, calendar, lanes, as_of)
    return weights, as_of, scorecard(measured, weights)


@pages.get("/")
def index():
    weights, as_of, scores = _scores()
    chart = bars("Carrier scores", [(s.carrier_id, s.total) for s in scores
                                    if s.total is not None], 100, "{:.1f}".format)
    return render_template("scorecard.html", weights=weights, as_of=as_of, scores=scores,
                           measures=MEASURES, chart=chart)


@pages.get("/export.csv")
def export():
    _, _, scores = _scores()
    header = ["carrier_id", "score"]
    for name in MEASURES:
        header += [name, f"{name}_points"]
    rows = []
    for s in scores:
        row = [s.carrier_id, s.total]
        for name in MEASURES:
            row += [s.values[name], s.points[name]]
        rows.append(row)
    return csv_download("carrier_scorecard.csv", header, rows)
