"""Invoices that differ from the tariff, and the correct price of one of them."""
from flask import Blueprint, render_template, request

from ..audit import audit_invoices, summarise
from ..claims import DEFAULT_WINDOW_DAYS, by_carrier, claim_items, claims_by_carrier
from ..explain import usd
from ..kpi import latest_date
from ..invoice_lines import expected_lines, line_differences
from ..money import format_usd
from ..quote_steps import quote_steps
from ..rating import NoPrice, quote, service_codes
from ..tariffs import TariffBook
from .charts import stacked_bars
from .export import csv_download
from .inputs import InputError, iso_date, money, one_of, whole_number
from .store import open_data

pages = Blueprint("audit", __name__, url_prefix="/audit")
SHOWN = 200
MEANING = {
    "OVERCHARGE": "billed above the tariff",
    "UNDERCHARGE": "billed below the tariff",
    "DUPLICATE": "this shipment was already billed",
    "WRONG_CARRIER": "billed by a carrier that did not move the shipment",
    "NO_SHIPMENT": "names a shipment that is not in the data",
    "NO_TARIFF": "no tariff to check it against",
}
ALL = "ALL"
FUEL = {"fuel table": True, "fixed rate": False}  # how the expected fuel surcharge is found


def _findings():
    """The inputs, every finding, and the findings that pass the filter."""
    tolerance = money(request.args, "tolerance", "Tolerance", 100, 1000_00)
    kind = one_of(request.args, "kind", "Finding", [ALL, *MEANING], ALL)
    fuel = one_of(request.args, "fuel", "Fuel", list(FUEL), "fuel table")
    window = whole_number(request.args, "window", "Filing window", DEFAULT_WINDOW_DAYS, 1, 3650)
    with open_data() as connection:
        as_of = iso_date(request.args, "as_of", "Report date", latest_date(connection))
        findings = audit_invoices(connection, TariffBook(connection, FUEL[fuel]), tolerance)
        billed = connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(billed_cents), 0) FROM invoices").fetchone()
        delivered = dict(connection.execute(
            "SELECT shipment_id, delivered_date FROM shipments").fetchall())
    claims = claim_items(findings, delivered, as_of, window) if as_of else []
    return {"tolerance": tolerance, "kind": kind, "fuel": fuel, "all": findings,
            "billed": tuple(billed), "window": window, "as_of": as_of, "claims": claims,
            "chosen": [f for f in findings if kind in (ALL, f.kind)]}


def _query(result):
    """The inputs of a result, for links that must give the same findings."""
    return {"tolerance": format_usd(result["tolerance"]), "kind": result["kind"],
            "fuel": result["fuel"], "window": result["window"], "as_of": result["as_of"]}


@pages.get("/")
def index():
    result = _findings()
    claims = claims_by_carrier(result["all"])
    chart = stacked_bars("Claims by carrier", ("overcharges", "bills not owed"), [
        (carrier_id, over, not_owed) for carrier_id, (over, not_owed) in claims.items()], usd)
    return render_template(
        "audit.html", result=result, summary=summarise(result["all"]), meaning=MEANING,
        kinds=[ALL, *MEANING], fuels=FUEL, chart=chart if claims else None, shown=SHOWN,
        carriers=by_carrier(result["claims"]), query=_query(result))


@pages.get("/claims/<carrier_id>.csv")
def claim_file(carrier_id):
    """Every bill to claim from one carrier, with its deadline, the most urgent first."""
    items = [i for i in _findings()["claims"] if i.finding.carrier_id == carrier_id]
    if not items:
        raise InputError(f"there is nothing to claim from {carrier_id}")
    return csv_download(f"claim_{carrier_id}.csv", [
        "invoice_id", "shipment_id", "finding", "delivered", "file_by", "days_left",
        "billed_usd", "due_usd", "claim_usd", "reason"], [
        (i.finding.invoice_id, i.finding.shipment_id, i.finding.kind, i.delivered or "",
         i.deadline or "", "" if i.days_left is None else i.days_left,
         format_usd(i.finding.billed_cents), format_usd(i.finding.expected_cents),
         format_usd(i.finding.difference_cents),
         i.finding.cause or MEANING[i.finding.kind]) for i in items])


@pages.get("/export.csv")
def export():
    result = _findings()
    return csv_download("invoice_findings.csv", [
        "invoice_id", "shipment_id", "carrier_id", "finding", "billed_usd", "expected_usd",
        "difference_usd", "likely_cause"], [
        (f.invoice_id, f.shipment_id, f.carrier_id, f.kind, format_usd(f.billed_cents),
         "" if f.expected_cents is None else format_usd(f.expected_cents),
         format_usd(f.difference_cents), f.cause) for f in result["chosen"]])


@pages.get("/<invoice_id>")
def invoice(invoice_id):
    with open_data() as connection:
        row = connection.execute(
            "SELECT i.invoice_id, i.shipment_id AS billed_for, i.carrier_id AS billed_by, "
            "i.billed_cents, s.* FROM invoices i LEFT JOIN shipments s USING (shipment_id) "
            "WHERE i.invoice_id = ?", (invoice_id,)).fetchone()
        if row is None:
            raise InputError(f"there is no invoice {invoice_id}")
        book = TariffBook(connection)
        finding = {f.invoice_id: f for f in audit_invoices(connection, book)}.get(invoice_id)
        billed_lines = dict(connection.execute(
            "SELECT charge, amount_cents FROM invoice_lines WHERE invoice_id = ?",
            (invoice_id,)).fetchall())
        steps, due_lines, problem = _correct_price(row, book)
    return render_template("invoice.html", row=row, finding=finding, meaning=MEANING,
                           steps=steps, problem=problem,
                           lines=_line_table(billed_lines, due_lines))


def _correct_price(row, book):
    """(steps, {charge: cents due}, None), or (None, None, why there is no price)."""
    if row["carrier_id"] is None:
        return None, None, f"Shipment {row['billed_for']} is not in the data."
    tariff = book.find(row["origin"], row["dest"], row["ship_date"]).get(row["carrier_id"])
    if tariff is None:
        return None, None, "The carrier has no tariff on this lane and date."
    codes = service_codes(row["accessorials"])
    try:
        price = quote(tariff, row["weight_lb"], row["volume_ft3"], codes)
    except NoPrice as reason:
        return None, None, f"{reason}."
    return (quote_steps(tariff, row["weight_lb"], row["volume_ft3"], codes),
            expected_lines(price, {code: tariff.accessorials[code] for code in codes}), None)


def _line_table(billed, due):
    """[(charge, billed, due, difference)] with every line, the wrong ones marked by a
    difference; empty when the bill lists no lines or there is nothing to compare."""
    if not billed or due is None:
        return []
    wrong = {d.charge: d.difference_cents for d in line_differences(billed, due)}
    charges = list(due) + sorted(set(billed) - set(due))
    return [(c, billed.get(c), due.get(c), wrong.get(c, 0)) for c in charges]
