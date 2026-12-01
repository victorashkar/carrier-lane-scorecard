"""On-time delivery by carrier, lane or month."""
from flask import Blueprint, render_template, request

from ..kpi import GROUPS, LOST_AFTER_DAYS, latest_date, on_time
from ..report import percent
from .charts import rate_ranges
from .export import csv_download
from .inputs import iso_date, one_of
from .store import open_data

pages = Blueprint("kpi", __name__, url_prefix="/kpi")
LABELS = {"carrier": "Carrier", "lane": "Lane", "month": "Promised month",
          "carrier_lane": "Carrier and lane", "all": "Everything"}


def _kpis():
    """(grouping, report date, KPIs) for the query in the address."""
    by = one_of(request.args, "by", "Group by", list(GROUPS), "carrier")
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        return by, as_of, on_time(connection, by, as_of)


@pages.get("/")
def index():
    by, as_of, kpis = _kpis()
    due = [k for k in kpis if k.due]
    chart = rate_ranges("On-time rate with its 95 % range", [
        (k.group, k.on_time_rate, *k.on_time_range,
         f"{k.group}: {k.on_time} of {k.due} on time, true rate likely "
         f"{percent(k.on_time_range[0])} to {percent(k.on_time_range[1])}")
        for k in due])
    return render_template("kpi.html", by=by, as_of=as_of, kpis=kpis, labels=LABELS,
                           chart=chart if due else None, lost_after=LOST_AFTER_DAYS)


@pages.get("/export.csv")
def export():
    by, as_of, kpis = _kpis()
    rows = []
    for k in kpis:
        low, high = k.on_time_range or ("", "")
        rows.append([k.group, k.due, k.on_time, k.on_time_rate, low, high, k.otif_rate,
                     k.carrier_on_time_rate, k.average_days_late, k.lost, k.open])
    return csv_download(f"on_time_by_{by}_{as_of}.csv", [
        by, "due", "on_time", "on_time_rate", "range_low", "range_high", "otif_rate",
        "rate_excluding_excused", "average_days_late", "presumed_lost",
        "not_due_yet"], rows)
