"""Write the results to files: a Markdown report and a routing guide CSV."""
from pathlib import Path

from .audit import summarise
from .eia import is_eia
from .generate import write_csv
from .kpi import on_time
from .money import format_usd


def markdown_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def percent(rate):
    return "-" if rate is None else f"{rate:.1%}"


def routing_guide(comparisons):
    """One row per lane: the first and second choice and what separates them."""
    rows = []
    for lane in comparisons:
        first = lane.options[0] if lane.options else None
        second = lane.options[1] if len(lane.options) > 1 else None
        cheapest = min(lane.options, key=lambda o: o.average_freight_cents, default=None)
        if first is None:
            note = "no carrier qualifies"
        elif first is cheapest:
            note = "also the lowest freight cost"
        else:
            note = f"{cheapest.carrier_id} is cheaper but late more often"
        rows.append((
            lane.origin, lane.dest, lane.shipments,
            first.carrier_id if first else "", second.carrier_id if second else "",
            format_usd(round(first.average_freight_cents)) if first else "",
            f"{first.late_rate:.4f}" if first else "",
            format_usd(round(first.risk_cost_cents)) if first else "", note))
    return rows


DATA_NOTE = ("The sample data is synthetic: a script in this repository generates it, and it "
             "describes no real company. Only its diesel prices can be real, if chosen.")
GUIDE_HEADER = ["origin", "dest", "shipments", "primary", "backup", "avg_freight_usd",
                "late_rate", "risk_cost_usd", "note"]


def diesel_note(connection):
    """Say where the loaded diesel prices come from, so real and made-up are not mixed up."""
    weeks = [tuple(row) for row in connection.execute("SELECT week_start, mills FROM diesel_prices")]
    if not weeks:
        return "Diesel prices: none loaded, so each carrier's fixed fuel rate applies."
    if is_eia(weeks):
        return ("Diesel prices: real U.S. weekly averages. Source: U.S. Energy Information "
                "Administration (Dec 2026).")
    return "Diesel prices: not the cached EIA figures (in the sample they are synthetic)."


def write_report(folder, connection, comparisons, findings, as_of):
    """Write report.md and routing_guide.csv. Returns the two paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    guide = routing_guide(comparisons)
    guide_path = folder / "routing_guide.csv"
    write_csv(guide_path, GUIDE_HEADER, guide)

    parts = [f"# Carrier scorecard as of {as_of}", DATA_NOTE, diesel_note(connection)]
    for title, group in (("On-time delivery by carrier", "carrier"),
                         ("On-time delivery by promised month", "month")):
        parts.append(f"## {title}")
        parts.append(markdown_table(
            [group, "due", "on time", "OTIF", "excl. excused", "not due"],
            [[k.group, k.due, percent(k.on_time_rate), percent(k.otif_rate),
              percent(k.carrier_on_time_rate), k.open]
             for k in on_time(connection, group, as_of)]))
    parts.append("## Routing guide")
    parts.append(markdown_table(GUIDE_HEADER, guide))
    parts.append("## Invoice audit")
    parts.append(markdown_table(
        ["finding", "invoices", "net USD"],
        [[kind, count, format_usd(cents)]
         for kind, (count, cents) in summarise(findings).items()]))
    report_path = folder / "report.md"
    report_path.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return report_path, guide_path
