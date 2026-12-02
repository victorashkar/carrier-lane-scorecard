"""On-time delivery by carrier, lane or month."""
from flask import Blueprint, render_template, request

from ..control_chart import RUN_LENGTH, carrier_months
from ..kpi import GROUPS, LOST_AFTER_DAYS, latest_date, on_time
from ..report import percent
from ..tariffs import TariffBook
from ..transit import transit_records
from ..workdays import calendar_from
from .charts import control_chart, rate_ranges, stacked_bars
from .export import csv_download
from .inputs import InputError, iso_date, one_of, whole_number
from .store import open_data

pages = Blueprint("kpi", __name__, url_prefix="/kpi")
LABELS = {"carrier": "Carrier", "lane": "Lane", "month": "Promised month",
          "carrier_lane": "Carrier and lane", "all": "Everything"}


def _kpis():
    """(grouping, report date, early limit, KPIs) for the query in the address."""
    by = one_of(request.args, "by", "Group by", list(GROUPS), "carrier")
    early_days = whole_number(request.args, "early_days", "Earliest delivery", None, 0, 60)
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        return by, as_of, early_days, on_time(connection, by, as_of, early_days)


@pages.get("/")
def index():
    by, as_of, early_days, kpis = _kpis()
    due = [k for k in kpis if k.due]
    chart = rate_ranges("On-time rate with its 95 % range", [
        (k.group, k.on_time_rate, *k.on_time_range,
         f"{k.group}: {k.on_time} of {k.due} on time, true rate likely "
         f"{percent(k.on_time_range[0])} to {percent(k.on_time_range[1])}")
        for k in due])
    return render_template("kpi.html", by=by, as_of=as_of, early_days=early_days, kpis=kpis,
                           labels=LABELS, chart=chart if due else None, lost_after=LOST_AFTER_DAYS)


def _transit():
    """(report date, transit records, {carrier: on-time rate against the promise})"""
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        records = transit_records(
            connection, TariffBook(connection), calendar_from(connection), as_of)
        promised = {k.group: k.on_time_rate for k in on_time(connection, "carrier", as_of)}
    return as_of, records, promised


@pages.get("/transit")
def transit():
    as_of, records, promised = _transit()
    chart = stacked_bars(
        "Shipments by whether the carrier kept its quoted transit time",
        ("kept the quote", "missed the quote"),
        [(r.carrier_id, r.kept, r.due - r.kept) for r in records], str)
    return render_template("transit.html", as_of=as_of, records=records, promised=promised,
                           chart=chart)


@pages.get("/transit.csv")
def transit_export():
    as_of, records, promised = _transit()
    return csv_download(f"transit_{as_of}.csv", [
        "carrier_id", "shipments", "kept_promise_rate", "kept_quote_rate",
        "quote_too_slow_for_promise", "missed_promise_kept_quote"], [
        (r.carrier_id, r.due, promised.get(r.carrier_id), r.kept_rate, r.too_slow,
         r.missed_by_choice) for r in records])


def _months():
    """(report date, carriers, chosen carrier, average late rate, judged months)"""
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        carriers = [row["carrier_id"] for row in connection.execute(
            "SELECT carrier_id FROM carriers ORDER BY carrier_id")]
        if not carriers:
            raise InputError("carriers.csv holds no carriers")
        carrier = one_of(request.args, "carrier", "Carrier", carriers, carriers[0])
        average, judged = carrier_months(connection, carrier, as_of)
    return as_of, carriers, carrier, average, judged


@pages.get("/months")
def months():
    as_of, carriers, carrier, average, judged = _months()
    chart = control_chart(f"Monthly late rate of {carrier}", average, [
        (m.name, m.late_rate, m.low, m.high, m.signal) for m in judged]) if judged else None
    return render_template("months.html", as_of=as_of, carriers=carriers, carrier=carrier,
                           average=average, months=judged, chart=chart, run_length=RUN_LENGTH)


@pages.get("/months.csv")
def months_export():
    as_of, _, carrier, average, judged = _months()
    return csv_download(f"late_by_month_{carrier}_{as_of}.csv", [
        "carrier_id", "promised_month", "due", "late", "late_rate", "average_late_rate",
        "lower_limit", "upper_limit", "signal"], [
        (carrier, m.name, m.due, m.late, m.late_rate, average, m.low, m.high, m.signal)
        for m in judged])


@pages.get("/export.csv")
def export():
    by, as_of, early_days, kpis = _kpis()
    rows = []
    for k in kpis:
        low, high = k.on_time_range or ("", "")
        rows.append([k.group, k.due, k.on_time, k.on_time_rate, low, high,
                     k.in_window_rate, k.otif_rate, k.carrier_on_time_rate, k.average_days_late,
                     k.lost, k.open])
    return csv_download(f"on_time_by_{by}_{as_of}.csv", [
        by, "due", "on_time", "on_time_rate", "range_low", "range_high", "in_window_rate",
        "otif_rate", "rate_excluding_excused", "average_days_late", "presumed_lost",
        "not_due_yet"], rows)
