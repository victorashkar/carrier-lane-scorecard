"""Command line: python3 -m lanescore <command>."""
import argparse
import sys
from contextlib import closing
from pathlib import Path

from . import __version__, db
from .acceptance import AcceptanceRates
from .award import demands_from, every_method, limits_for, weekly_capacity, weeks_of_history
from .award_explain import capacity_value, lane_rows
from .audit import audit_invoices, summarise
from .claims import DEFAULT_WINDOW_DAYS, by_carrier, claim_items
from .class_tariff import read_offers
from .compare import Settings, compare_all
from .explain import explain_lane
from .generate import DIESEL_SOURCES, generate
from .kpi import GROUPS, latest_date, on_time
from .lane_guides import lane_guides
from .money import format_usd, readable_usd, to_cents
from .offer_compare import break_even_discount, compare_offer
from .offer_explain import reasons
from .reliability import METHODS
from .report import percent, write_report
from .results import lines as result_lines, measure
from .stops import Truck, nearest_stop_routes, plan, read_stops, route_km, route_minutes, total_km
from .tariffs import TariffBook
from .transit import transit_records
from .workdays import calendar_from, parse_date
from .workspace import Workspace

READS_DATABASE = {"kpi", "transit", "compare", "award", "tenders", "offers", "audit", "report",
                  "results"}


def table(header, rows):
    """Plain text table with aligned columns."""
    cells = [header] + [[str(value) for value in row] for row in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip()
                     for row in cells)


def cmd_generate(args):
    generate(args.data, args.shipments, args.seed, args.diesel)
    real = "; diesel prices are real, from EIA" if args.diesel == "eia" else ""
    print(f"wrote synthetic data to {args.data}{real}")


def cmd_load(args):
    counts, rejects = Workspace(args.data).rebuild()
    print(table(["file", "rows"], counts.items()))
    print(f"\n{len(rejects)} rows rejected")
    for reject in rejects[:args.show]:
        print(f"  {reject.file} line {reject.line}: {reject.reason}")


def cmd_kpi(args, connection):
    rows = []
    for k in on_time(connection, args.by, args.as_of, args.early_days):
        low, high = k.on_time_range or (None, None)
        late = k.average_days_late
        rows.append([k.group, k.due, percent(k.on_time_rate), f"{percent(low)}-{percent(high)}",
                     percent(k.in_window_rate), percent(k.otif_rate),
                     percent(k.carrier_on_time_rate),
                     "-" if late is None else f"{late:.1f}", k.lost, k.open])
    print(table([args.by, "due", "on time", "95% range", "in window", "OTIF", "excl. excused",
                 "days late", "lost", "not due"], rows))


def cmd_transit(args, connection):
    print(table(["carrier", "due", "kept quoted transit", "too slow for promise",
                 "missed promise by choice"], [
        [r.carrier_id, r.due, percent(r.kept_rate), r.too_slow, r.missed_by_choice]
        for r in transit_records(connection, TariffBook(connection), calendar_from(connection),
                                 args.as_of)]))


def run_comparison(args, connection):
    return compare_all(
        connection, TariffBook(connection), METHODS[args.method](connection, args.as_of),
        calendar_from(connection),
        Settings(late_cost_cents=args.late_cost, cost_per_day_cents=args.cost_per_day),
        args.as_of)


def cmd_compare(args, connection):
    results = run_comparison(args, connection)
    if args.lane:
        results = [r for r in results if f"{r.origin}-{r.dest}" == args.lane]
        if not results:
            raise ValueError(f"no shipments on lane {args.lane}")
    rows = []
    for lane in results:
        for rank, option in enumerate(lane.options, 1):
            rows.append([f"{lane.origin}-{lane.dest}", rank, option.carrier_id,
                         format_usd(round(option.average_freight_cents)),
                         percent(option.late_rate), format_usd(round(option.risk_cost_cents))])
            if not args.lane:
                break
    print(table(["lane", "rank", "carrier", "avg freight", "late", "risk cost"], rows))
    if args.lane:
        for carrier_id, reason in sorted(results[0].excluded.items()):
            print(f"excluded {carrier_id}: {reason}")
        print("\n" + "\n".join(explain_lane(results[0], args.late_cost)))


def cmd_award(args, connection):
    weeks = weeks_of_history(connection, args.as_of)
    weekly = weekly_capacity(connection)
    limits = limits_for(weekly, weeks)
    demands = demands_from(run_comparison(args, connection))
    awards = every_method(demands, limits, args.backup_share)
    chosen = awards[args.award]
    print(f"{sum(d.shipments for d in demands)} shipments over {weeks:.1f} weeks, "
          f"awarded again with the limits in capacity.csv\n")
    print(table(["method", "risk cost", "unassigned"], [
        [name, readable_usd(award.cost_cents(demands)), sum(award.unassigned.values())]
        for name, award in awards.items()]))
    load = chosen.load()
    values = capacity_value(demands, limits, args.backup_share, weeks)
    print("\n" + table(["carrier", "per week", "limit", args.award, "one more a week saves"], [
        [c, weekly.get(c, "-"), limits.get(c, "none"), load.get(c, 0),
         readable_usd(values[c]) if c in values else "-"]
        for c in sorted(set(load) | set(limits))]))
    print("\n" + table(["lane", "carriers", "reason"], [
        [f"{r.origin}-{r.dest}", " ".join(f"{c}:{n}" for c, n in r.split.items()), r.reason]
        for r in lane_rows(chosen, demands, limits, args.backup_share)]))


def share(text):
    """A percentage from 0 to 50 as a fraction."""
    value = float(text)
    if not 0 <= value <= 50:
        raise argparse.ArgumentTypeError("must be from 0 to 50")
    return value / 100


def cmd_tenders(args, connection):
    acceptance = AcceptanceRates(connection, args.as_of)
    if not acceptance.known:
        print("no tenders.csv loaded: every carrier is taken to accept every load\n")
    print(table(["carrier", "accepted", "offered", "share"], [
        [c, taken, offered, percent(taken / offered)]
        for c, (taken, offered) in acceptance.carriers().items()]))
    guides = lane_guides(run_comparison(args, connection), acceptance, args.refusal_cost,
                         args.spot_premium * 100)
    print("\n" + table(["lane", "by risk cost", "refusals counted", "saves a load", "reason"], [
        [f"{g.origin}-{g.dest}", " ".join(c.carrier_id for c in g.usual.order),
         " ".join(c.carrier_id for c in g.best.order), format_usd(round(g.saving_cents)),
         g.reason] for g in guides if g.saving_cents >= 1 or args.all]))


def cmd_offers(args, connection):
    base, offers = read_offers(connection)
    if not offers or not base:
        raise ValueError("no discount offers: base_rates.csv and discounts.csv are not loaded")
    if args.carrier and args.carrier not in offers:
        raise ValueError(f"{args.carrier} has made no offer")
    book = TariffBook(connection)
    shipments = connection.execute("SELECT * FROM shipments ORDER BY shipment_id").fetchall()
    results = [compare_offer(shipments, book, base, offers[c])
               for c in sorted(offers) if c == (args.carrier or c)]
    rows = []
    for r in results:
        needed = break_even_discount(r)
        rows.append([r.offer.carrier_id, len(r.priced), f"{format_usd(r.offer.discount_bp)}%",
                     "-" if needed is None else f"{format_usd(needed)}%",
                     readable_usd(r.tariff_cents), readable_usd(r.offer_cents),
                     readable_usd(r.tariff_cents - r.offer_cents)])
    print(table(["carrier", "shipments", "discount", "break-even", "own tariff", "offer",
                 "offer saves"], rows))
    if args.carrier:
        print("\n" + table(["class", "shipments", "own tariff", "offer", "at minimum"], [
            [t.freight_class, t.shipments, readable_usd(t.tariff_cents),
             readable_usd(t.offer_cents), t.at_absolute_minimum]
            for t in results[0].by_class()]))
        print("\n" + "\n".join(reasons(results[0])))


def cmd_audit(args, connection):
    findings = audit_invoices(connection, TariffBook(connection), args.tolerance)
    print(table(["finding", "invoices", "net USD"], [
        [kind, count, format_usd(cents)]
        for kind, (count, cents) in summarise(findings).items()]))
    for f in findings[:args.show]:
        expected = "unknown" if f.expected_cents is None else format_usd(f.expected_cents)
        print(f"  {f.invoice_id} {f.kind}: billed {format_usd(f.billed_cents)}, "
              f"expected {expected}" + (f"; {f.cause}" if f.cause else ""))
    delivered = dict(connection.execute("SELECT shipment_id, delivered_date FROM shipments"))
    claims = by_carrier(claim_items(findings, delivered, args.as_of, args.window))
    print(f"\nClaims as of {args.as_of}, filed within {args.window} days of delivery")
    print(table(["carrier", "bills", "claim USD", "file first by", "too late", "lost USD"], [
        [c.carrier_id, len(c.items), readable_usd(c.claim_cents), c.first_deadline or "now",
         len(c.late), readable_usd(c.lost_cents)] for c in claims]))


def cmd_report(args, connection):
    findings = audit_invoices(connection, TariffBook(connection))
    for path in write_report(args.out, connection, run_comparison(args, connection),
                             findings, args.as_of):
        print(f"wrote {path}")


def cmd_results(args, connection):
    print("\n".join(result_lines(measure(connection, args.late_cost))))


def cmd_routes(args):
    truck = Truck(capacity_lb=args.capacity)
    stops = read_stops(args.stops)
    routes = plan(stops, truck)
    print(table(["route", "stops", "lb", "km", "minutes", "order"], [
        [n, len(route), sum(s.weight_lb for s in route), f"{route_km(route):.1f}",
         f"{route_minutes(route, truck):.0f}", " ".join(s.stop_id for s in route)]
        for n, route in enumerate(routes, 1)]))
    print(f"total {total_km(routes):.1f} km; driving to the nearest next stop would take "
          f"{total_km(nearest_stop_routes(stops, truck)):.1f} km")


def cmd_serve(args):
    try:
        from .web import create_app
    except ModuleNotFoundError as error:
        raise ValueError(f"{error}; run 'pip install -r requirements.txt' first") from None
    create_app(args.data).run(host="127.0.0.1", port=args.port)


def iso_date(text):
    return parse_date(text).isoformat()


def build_parser():
    parser = argparse.ArgumentParser(prog="lanescore", description=__doc__)
    parser.add_argument("--version", action="version", version=f"lanescore {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, help_text):
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(function=function)
        return sub

    def add_late_costs(sub):
        sub.add_argument("--late-cost", type=to_cents, default="150",
                         help="USD per late delivery")
        sub.add_argument("--cost-per-day", type=to_cents, default="0",
                         help="USD for each calendar day a delivery is late")
        sub.add_argument("--method", choices=METHODS, default="blended",
                         help="how to estimate late rates")

    sub = add("generate", cmd_generate, "write a synthetic data set")
    sub.add_argument("--data", default="data")
    sub.add_argument("--shipments", type=int, default=12000)
    sub.add_argument("--seed", type=int, default=7)
    sub.add_argument("--diesel", choices=DIESEL_SOURCES, default="synthetic",
                     help="eia: real U.S. weekly diesel prices (docs/DATA.md)")

    sub = add("load", cmd_load, "load the CSV files into SQLite")
    sub.add_argument("--data", default="data")
    sub.add_argument("--show", type=int, default=5, help="rejected rows to print")

    sub = add("kpi", cmd_kpi, "on-time delivery KPIs")
    sub.add_argument("--by", choices=GROUPS, default="carrier")
    sub.add_argument("--early-days", type=int,
                     help="earliest allowed delivery, days before the promised date")
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("transit", cmd_transit, "carriers against their own quoted transit time")
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("compare", cmd_compare, "best carrier per lane")
    sub.add_argument("--lane", help="show every carrier on one lane, such as CHI-DAL")
    add_late_costs(sub)
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("award", cmd_award, "award every lane at once within carrier capacity")
    sub.add_argument("--award", choices=["lane by lane", "regret", "cheapest"],
                     default="cheapest", help="which award to list by carrier and lane")
    sub.add_argument("--backup-share", type=share, default=0.0,
                     help="percent of each lane kept for a second carrier")
    add_late_costs(sub)
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("tenders", cmd_tenders, "routing guides that count refused tenders")
    sub.add_argument("--refusal-cost", type=to_cents, default="40",
                     help="USD each time a carrier refuses a load")
    sub.add_argument("--spot-premium", type=int, default=30,
                     help="percent the spot market costs above the lowest risk cost")
    sub.add_argument("--all", action="store_true", help="list lanes where nothing changes too")
    add_late_costs(sub)
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("offers", cmd_offers, "discount offers off a base tariff against own tariffs")
    sub.set_defaults(as_of=None)
    sub.add_argument("--carrier", help="show one carrier by freight class, with reasons")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("audit", cmd_audit, "check invoices against tariffs")
    sub.add_argument("--tolerance", type=to_cents, default="1.00", help="USD")
    sub.add_argument("--window", type=int, default=DEFAULT_WINDOW_DAYS,
                     help="days after delivery to file a claim")
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--show", type=int, default=5, help="findings to print")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("report", cmd_report, "write a Markdown report and a routing guide CSV")
    add_late_costs(sub)
    sub.add_argument("--as-of", type=iso_date, help="report date, default the last day in the data")
    sub.add_argument("--out", default="out")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("results", cmd_results, "the figures of the README's Results section")
    sub.set_defaults(as_of=None)
    sub.add_argument("--late-cost", type=to_cents, default="150", help="USD per late delivery")
    sub.add_argument("--db", default="data/freight.db")

    sub = add("routes", cmd_routes, "plan delivery stops")
    sub.add_argument("--stops", default="data/stops.csv")
    sub.add_argument("--capacity", type=int, default=12000, help="truck limit in lb")

    sub = add("serve", cmd_serve, "open the web pages on this computer")
    sub.add_argument("--data", default="data")
    sub.add_argument("--port", type=int, default=8000)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command in READS_DATABASE and not Path(args.db).exists():
        print(f"error: {args.db} not found; run 'generate' and 'load' first", file=sys.stderr)
        return 2
    try:
        if args.command in READS_DATABASE:
            with closing(db.connect(args.db)) as connection:
                if not db.is_current(connection):
                    raise ValueError(f"{args.db} was made by an older version; "
                                     "run 'load' again")
                args.as_of = args.as_of or latest_date(connection)
                args.function(args, connection)
        else:
            args.function(args)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
