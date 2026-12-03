"""The figures in the README's Results section, measured on the loaded data.

Three questions about the main calculation, the risk-cost ranking of carriers per lane:

1. On how many lanes does the ranking pick a carrier other than the cheapest one, and
   what does that buy: more freight paid against expected late costs avoided, over the
   lane's shipments of the year.
2. How much of the freight bill is fuel surcharge at the loaded diesel prices.
3. Does the diesel price change the pick? Every lane is compared again as if every
   week had cost the cheapest, and then the dearest, of the loaded weekly prices.
"""
from dataclasses import dataclass

from .compare import Settings, compare_all
from .fuel import format_diesel
from .kpi import latest_date
from .money import readable_usd
from .rating import NoPrice, quote_shipment
from .reliability import LateRates
from .report import diesel_note
from .tariffs import TariffBook
from .workdays import calendar_from


@dataclass(frozen=True)
class Picks:
    lanes: int  # lanes with at least one ranked carrier
    not_cheapest: tuple  # (lane, pick, cheapest) where the pick is not the lowest freight
    extra_freight_cents: float  # pick's freight above the cheapest, x lane shipments
    late_cost_avoided_cents: float  # cheapest's late cost above the pick's, x shipments


def picks(comparisons):
    """Where ranking by risk cost and ranking by freight alone disagree, and the money."""
    not_cheapest, extra, avoided, lanes = [], 0.0, 0.0, 0
    for lane in comparisons:
        if not lane.options:
            continue
        lanes += 1
        best = lane.best
        cheapest = min(lane.options, key=lambda o: (o.average_freight_cents, o.carrier_id))
        if cheapest is best:
            continue
        not_cheapest.append((f"{lane.origin}-{lane.dest}", best.carrier_id, cheapest.carrier_id))
        extra += (best.average_freight_cents - cheapest.average_freight_cents) * lane.shipments
        avoided += ((cheapest.risk_cost_cents - cheapest.average_freight_cents)
                    - (best.risk_cost_cents - best.average_freight_cents)) * lane.shipments
    return Picks(lanes, tuple(not_cheapest), extra, avoided)


def first_choices(comparisons):
    return {f"{lane.origin}-{lane.dest}": lane.best.carrier_id
            for lane in comparisons if lane.best}


def changed(before, after):
    """Lanes whose first choice differs: [(lane, before, after)]."""
    return [(lane, before[lane], after.get(lane)) for lane in sorted(before)
            if after.get(lane) != before[lane]]


def fuel_bill(connection, book):
    """(fuel cents, total cents, shipments priced) with the carrier that moved each one."""
    fuel = total = priced = 0
    for row in connection.execute("SELECT * FROM shipments ORDER BY shipment_id"):
        tariff = book.find(row["origin"], row["dest"], row["ship_date"]).get(row["carrier_id"])
        if tariff is None:
            continue
        try:
            quote = quote_shipment(tariff, row)
        except NoPrice:
            continue
        fuel += quote.fuel_cents
        total += quote.total_cents
        priced += 1
    return fuel, total, priced


@dataclass(frozen=True)
class Results:
    note: str
    shipments: int
    weeks: int
    low_mills: int
    high_mills: int
    mean_mills: float
    picks: Picks
    fuel: tuple  # fuel_bill at the weekly prices
    fuel_low: tuple  # every week at the cheapest price
    fuel_high: tuple  # every week at the dearest price
    changed_low: list  # first choices that change against the weekly prices
    changed_high: list
    late_cost_cents: int


def measure(connection, late_cost_cents=15000):
    """Run the comparison at the weekly prices and at the lowest and highest one."""
    prices = [row[0] for row in connection.execute("SELECT mills FROM diesel_prices")]
    if not prices:
        raise ValueError("no diesel prices loaded; the results compare diesel prices")
    as_of = latest_date(connection)
    late_rates, calendar = LateRates(connection, as_of), calendar_from(connection)
    settings = Settings(late_cost_cents=late_cost_cents)

    def run(book):
        return compare_all(connection, book, late_rates, calendar, settings, as_of)

    weekly_book = TariffBook(connection)
    low_book = TariffBook(connection, diesel_mills=min(prices))
    high_book = TariffBook(connection, diesel_mills=max(prices))
    weekly = run(weekly_book)
    chosen = first_choices(weekly)
    return Results(
        note=diesel_note(connection),
        shipments=connection.execute("SELECT COUNT(*) FROM shipments").fetchone()[0],
        weeks=len(prices), low_mills=min(prices), high_mills=max(prices),
        mean_mills=sum(prices) / len(prices),
        picks=picks(weekly),
        fuel=fuel_bill(connection, weekly_book),
        fuel_low=fuel_bill(connection, low_book),
        fuel_high=fuel_bill(connection, high_book),
        changed_low=changed(chosen, first_choices(run(low_book))),
        changed_high=changed(chosen, first_choices(run(high_book))),
        late_cost_cents=late_cost_cents)


def usd(cents):
    return "$" + readable_usd(round(cents))


def lines(r):
    """The results as plain sentences and figures."""
    p = r.picks
    fuel, total, priced = r.fuel
    swing = r.fuel_high[0] - r.fuel_low[0]
    out = [
        r.note,
        f"{r.shipments:,} shipments; {r.weeks} weekly diesel prices from "
        f"${format_diesel(r.low_mills)} to ${format_diesel(r.high_mills)} a gallon, "
        f"mean ${r.mean_mills / 1000:.3f}.",
        "",
        f"Carrier picks at a late cost of {usd(r.late_cost_cents)}:",
        f"  lanes ranked                               {p.lanes}",
        f"  first choice is not the cheapest carrier   {len(p.not_cheapest)}",
        *(f"    {lane}: {pick} instead of {cheapest}" for lane, pick, cheapest in p.not_cheapest),
        f"  on those lanes, extra freight paid         {usd(p.extra_freight_cents)}",
        f"  on those lanes, expected late cost avoided {usd(p.late_cost_avoided_cents)}",
        f"  net saving over the year                   "
        f"{usd(p.late_cost_avoided_cents - p.extra_freight_cents)}",
        "",
        f"Fuel surcharge on {priced:,} shipments, each priced with the carrier that moved it:",
        f"  at the weekly prices    {usd(fuel)} of {usd(total)}, {fuel / total:.1%} of the bill",
        f"  every week at ${format_diesel(r.low_mills)}    {usd(r.fuel_low[0])}",
        f"  every week at ${format_diesel(r.high_mills)}    {usd(r.fuel_high[0])}",
        f"  difference              {usd(swing)}, {swing / total:.1%} of the bill",
        "",
        "First choices that change when every week costs",
    ]
    for mills, moved in ((r.low_mills, r.changed_low), (r.high_mills, r.changed_high)):
        detail = ", ".join(f"{lane} {a} to {b}" for lane, a, b in moved)
        out.append(f"  ${format_diesel(mills)}: {len(moved)} of {p.lanes} lanes"
                   + (f" ({detail})" if detail else ""))
    return out
