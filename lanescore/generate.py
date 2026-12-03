"""Make a synthetic year of freight data. Nothing here is real company data.
The one real input is optional: weekly diesel prices from EIA (see eia.py).

The generator also writes truth_*.csv files. They hold the hidden probabilities
and planted invoice errors. The analysis never reads them; only the benchmark
does, to measure how close the analysis gets.
"""
import csv
import math
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .eia import read_extract
from .money import format_usd
from .workdays import WorkCalendar

YEAR_START = date(2025, 1, 1)
YEAR_END = date(2025, 12, 31)
HOLIDAYS = [
    date(2025, 1, 1), date(2025, 5, 26), date(2025, 7, 4),
    date(2025, 9, 1), date(2025, 11, 27), date(2025, 12, 25),
]
ORIGINS = ["ATL", "CHI", "LAX", "NWK"]
DESTS = ["BOS", "CLT", "DAL", "DEN", "DTW", "MIA", "MSP", "PHX", "SEA", "STL"]
BREAK_POINTS = [(0, 100), (500, 82), (1000, 68), (2000, 55), (5000, 44)]  # % of base rate

# name, price level, chance that a shipment is delayed, fuel %, min density
CARRIERS = [
    ("C1", "Northway Freight", 0.90, 0.30, "19.50", 10),
    ("C2", "Bluestone LTL", 0.95, 0.22, "18.00", 10),
    ("C3", "Harbor Lines", 1.00, 0.16, "18.50", 9),
    ("C4", "Summit Express", 1.05, 0.12, "17.25", 10),
    ("C5", "Prairie Motor", 0.93, 0.25, "20.00", 8),
    ("C6", "Keystone Carriers", 1.10, 0.07, "16.50", 9),
    ("C7", "Redline Transport", 0.98, 0.18, "19.00", 11),
    ("C8", "Anchor Regional", 1.03, 0.14, "18.25", 10),
]
# Weekly capacity as a share of the average weekly volume. The shares add up to
# 1.14, so the network fits but the carriers that win the most lanes do not.
CAPACITY_SHARE = {"C1": 0.20, "C2": 0.15, "C3": 0.12, "C4": 0.18,
                  "C5": 0.12, "C6": 0.10, "C7": 0.15, "C8": 0.12}
# Fuel tables: the carrier's fuel % at $3.60 a gallon, moving by the step % for
# every 5 cents. Diesel prices are drawn with their own random stream, so adding
# them left every other generated number as it was.
FUEL_BASE_USD, FUEL_STEP_USD, DIESEL_START = Decimal("3.00"), Decimal("0.05"), 3.60
FUEL_STEP_PCT = {"C1": "0.25", "C2": "0.20", "C3": "0.30", "C4": "0.25",
                 "C5": "0.30", "C6": "0.20", "C7": "0.25", "C8": "0.30"}
# From 1 July one carrier is delayed this many times as often, so that a full year
# of history makes it look better than it now is. The truth file holds its new rate.
WORSE_FROM = date(2025, 7, 1)
WORSENS = {"C2": 2.5}
# A base tariff by freight class, as a share of the lane's class 100 rate, and each
# carrier's offer of a discount off it: (discount %, absolute minimum USD). C4 also
# offers to rate everything up to class 100 as class 70 (FAK). Drawn with their own
# random stream, like diesel prices.
CLASS_SHARE = {"50": 0.54, "55": 0.58, "60": 0.62, "65": 0.66, "70": 0.71, "85": 0.82,
               "92.5": 0.90, "100": 1.00, "125": 1.22, "175": 1.65, "250": 2.25,
               "300": 2.70, "400": 3.50}
BASE_MARKUP = 4.0  # chosen so that some offers beat the carrier's own tariff and some do not
OFFERS = {"C1": ("71.5", "95.00"), "C2": ("70.0", "105.00"), "C3": ("69.0", "110.00"),
          "C4": ("68.0", "115.00"), "C5": ("72.0", "90.00"), "C6": ("66.0", "125.00"),
          "C7": ("70.5", "100.00"), "C8": ("69.5", "110.00")}
FAK = {"C4": ("70", "100")}
# Share of tenders each carrier accepts; the cheap ones refuse more. Each lane varies
# around it. Tender refusals are drawn with their own random stream.
ACCEPTANCE = {"C1": 0.62, "C2": 0.80, "C3": 0.88, "C4": 0.93, "C5": 0.70, "C6": 0.97,
              "C7": 0.85, "C8": 0.90}
ACCESSORIALS = {"LIFTGATE": 7500, "RESIDENTIAL": 9500, "INSIDE": 11000}
DIESEL_SOURCES = ("synthetic", "eia")
INVOICE_ERRORS = ["FUEL", "FIRST_BREAK", "EXTRA_FEE", "TYPO", "DUPLICATE"]


def write_csv(path, header, rows):
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def make_carriers(rng, folder):
    write_csv(folder / "carriers.csv",
              ["carrier_id", "name", "fuel_pct", "min_density_lb_ft3"],
              [(c[0], c[1], c[4], c[5]) for c in CARRIERS])
    rows = []
    for carrier in CARRIERS:
        for code, cents in ACCESSORIALS.items():
            if code == "INSIDE" and carrier[0] == "C5":
                continue  # one carrier does not offer inside delivery
            rows.append((carrier[0], code, format_usd(round(cents * rng.uniform(0.8, 1.2)))))
    write_csv(folder / "accessorials.csv", ["carrier_id", "code", "charge_usd"], rows)
    write_csv(folder / "holidays.csv", ["day"], [(d.isoformat(),) for d in HOLIDAYS])


def make_capacity(folder, shipments):
    weekly = shipments / 52
    write_csv(folder / "capacity.csv", ["carrier_id", "shipments_per_week"],
              [(c, round(weekly * share)) for c, share in CAPACITY_SHARE.items()])


def make_fuel(seed, folder, diesel):
    """Weekly diesel prices for every Monday that starts a week of the year, and one
    fuel table per carrier. With diesel="eia" the prices are the real ones cached
    from EIA; the fuel tables stay invented."""
    rng = random.Random(seed + 1_000_003)
    monday = YEAR_START - timedelta(days=YEAR_START.weekday())
    price, weeks = DIESEL_START, []
    while monday <= YEAR_END:
        weeks.append((monday.isoformat(), f"{price:.3f}"))
        price += rng.gauss(0, 0.035) + 0.1 * (DIESEL_START - price)
        monday += timedelta(days=7)
    if diesel == "eia":
        published = dict(read_extract())
        weeks = [(day, published[day]) for day, _ in weeks]
    write_csv(folder / "diesel_prices.csv", ["week_start", "usd_per_gallon"], weeks)
    steps_at_start = (Decimal(str(DIESEL_START)) - FUEL_BASE_USD) / FUEL_STEP_USD
    write_csv(folder / "fuel_schedules.csv",
              ["carrier_id", "base_diesel_usd", "base_pct", "step_usd", "step_pct"],
              [(c[0], FUEL_BASE_USD, Decimal(c[4]) - steps_at_start * Decimal(FUEL_STEP_PCT[c[0]]),
                FUEL_STEP_USD, FUEL_STEP_PCT[c[0]]) for c in CARRIERS])


def make_lanes(rng):
    """Each lane has a service standard and four to six carriers that serve it."""
    lanes = []
    for origin in ORIGINS:
        for dest in DESTS:
            base_days = rng.randint(2, 4)
            offers = []
            for carrier_id, _, level, delay, _, _ in rng.sample(CARRIERS, rng.randint(4, 6)):
                offers.append({
                    "carrier_id": carrier_id,
                    "transit": base_days + rng.choice([-1, 0, 0, 0, 1, 1, 2]),
                    "price": level * rng.uniform(0.9, 1.1),
                    "delay": min(0.6, delay * rng.uniform(0.5, 1.6)),
                })
            lanes.append({
                "origin": origin, "dest": dest, "standard": base_days + 1,
                "base_rate": rng.uniform(1600, 4200) * (0.7 + 0.15 * base_days),
                "offers": offers,
            })
    return lanes


def make_rates(lanes, folder):
    """Two tariff periods: every price rises 4.9 % on 1 July."""
    periods = [(YEAR_START, date(2025, 6, 30), 1.0), (date(2025, 7, 1), YEAR_END, 1.049)]
    rows = []
    for lane in lanes:
        for offer in lane["offers"]:
            for start, end, increase in periods:
                base = lane["base_rate"] * offer["price"] * increase
                for min_weight, percent in BREAK_POINTS:
                    rows.append((
                        offer["carrier_id"], lane["origin"], lane["dest"],
                        start.isoformat(), end.isoformat(), min_weight,
                        format_usd(round(base * percent / 100)),
                        format_usd(round(base * 3.2)), offer["transit"],
                    ))
    write_csv(folder / "rates.csv", [
        "carrier_id", "origin", "dest", "valid_from", "valid_to", "min_weight_lb",
        "rate_per_cwt_usd", "min_charge_usd", "transit_days"], rows)


def make_base_tariff(seed, lanes, folder):
    rng = random.Random(seed + 2_000_003)
    rows = []
    for lane in lanes:
        class_100 = lane["base_rate"] * BASE_MARKUP * rng.uniform(0.95, 1.05)
        for freight_class, share in CLASS_SHARE.items():
            for min_weight, percent in BREAK_POINTS:
                rows.append((lane["origin"], lane["dest"], freight_class, min_weight,
                             format_usd(round(class_100 * share * percent / 100)),
                             format_usd(round(class_100 * 1.2))))
    write_csv(folder / "base_rates.csv", ["origin", "dest", "freight_class", "min_weight_lb",
                                          "rate_per_cwt_usd", "min_charge_usd"], rows)
    write_csv(folder / "discounts.csv",
              ["carrier_id", "discount_pct", "absolute_min_usd", "fak_class", "fak_up_to_class"],
              [(carrier_id, pct, amc, *FAK.get(carrier_id, ("", "")))
               for carrier_id, (pct, amc) in OFFERS.items()])


SHIPMENT_HEADER = [
    "shipment_id", "carrier_id", "origin", "dest", "ship_date", "promised_date",
    "delivered_date", "weight_lb", "volume_ft3", "pieces_ordered", "pieces_delivered",
    "accessorials", "exception_code"]


def delay_days(rng, chance):
    """0 with probability 1 - chance, otherwise 1, 2, 3 ... each half as likely."""
    if rng.random() >= chance:
        return 0
    days = 1
    while rng.random() < 0.5:
        days += 1
    return days


def delay_chance(offer, shipped):
    if shipped >= WORSE_FROM:
        return min(0.9, offer["delay"] * WORSENS.get(offer["carrier_id"], 1))
    return offer["delay"]


def true_late_probability(offer, standard, shipped=YEAR_END):
    """Chance that delay_days() is larger than the slack before the promised day."""
    slack = standard - offer["transit"]
    if slack < 0:
        return 1.0
    return delay_chance(offer, shipped) * 0.5 ** slack


def make_shipments(rng, lanes, folder, count):
    calendar = WorkCalendar(HOLIDAYS)
    workdays = [YEAR_START + timedelta(days=n) for n in range(365)]
    workdays = [day for day in workdays if calendar.is_workday(day)]
    rows = []
    for number in range(1, count + 1):
        lane = rng.choice(lanes)
        offer = rng.choice(lane["offers"])
        shipped = rng.choice(workdays)
        promised = calendar.add_workdays(shipped, lane["standard"])
        delay = delay_days(rng, delay_chance(offer, shipped))
        delivered = calendar.add_workdays(shipped, offer["transit"] + delay)
        lost = rng.random() < 0.002
        arrived = delivered <= YEAR_END and not lost
        weight = min(9500, max(60, round(rng.lognormvariate(6.6, 0.9))))
        pieces = max(1, weight // 180)
        services = [code for code in ACCESSORIALS if rng.random() < 0.08]
        if offer["carrier_id"] == "C5" and "INSIDE" in services:
            services.remove("INSIDE")
        short = rng.random() < 0.02
        reason = ""
        if arrived and delivered > promised:
            reason = rng.choice(["CARRIER", "CARRIER", "CARRIER", "WEATHER", "CONSIGNEE"])
        rows.append([
            f"S{number:06d}", offer["carrier_id"], lane["origin"], lane["dest"],
            shipped.isoformat(), promised.isoformat(),
            delivered.isoformat() if arrived else "",
            weight, max(1, round(weight / rng.uniform(5, 22))), pieces,
            (pieces - 1 if short else pieces) if arrived else "",
            ";".join(services), reason,
        ])
    write_csv(folder / "shipments.csv", SHIPMENT_HEADER, rows + dirty_rows(rng, rows))
    write_csv(folder / "truth_late.csv", ["carrier_id", "origin", "dest", "late_probability"], [
        (offer["carrier_id"], lane["origin"], lane["dest"],
         round(true_late_probability(offer, lane["standard"]), 6))
        for lane in lanes for offer in lane["offers"]])
    return rows


def make_tenders(seed, lanes, shipments, folder):
    """Every shipment was accepted by its carrier after a number of refusals by the same
    carrier of other loads on the lane: as many as a carrier with that acceptance rate
    refuses on average before it accepts one. Refusals carry the shipment's date."""
    rng = random.Random(seed + 3_000_003)
    accepts = {}
    for lane in lanes:
        for offer in lane["offers"]:
            share = min(0.99, ACCEPTANCE[offer["carrier_id"]] * rng.uniform(0.85, 1.05))
            accepts[offer["carrier_id"], lane["origin"], lane["dest"]] = share
    rows = []
    for row in shipments:
        key, shipped = (row[1], row[2], row[3]), row[4]
        while rng.random() >= accepts[key]:
            rows.append((*key, shipped, "no"))
        rows.append((*key, shipped, "yes"))
    write_csv(folder / "tenders.csv", ["carrier_id", "origin", "dest", "tender_date",
                                       "accepted"], rows)
    write_csv(folder / "truth_acceptance.csv", ["carrier_id", "origin", "dest", "acceptance"],
              [(*key, round(share, 6)) for key, share in sorted(accepts.items())])


def dirty_rows(rng, rows):
    """Broken copies of some rows, so the loader has something to reject."""
    broken = []
    for index in range(len(rows) // 100):
        row = list(rng.choice(rows))
        row[0] = f"BAD{index:05d}"
        fault = index % 5
        if fault == 0:
            row[0] = rows[0][0]  # duplicate id
        elif fault == 1:
            row[1] = "C99"  # unknown carrier
        elif fault == 2:
            row[7] = -row[7]
        elif fault == 3:
            row[4] = "2025-02-30"
        else:
            row[6] = "2024-12-01"  # delivered before it was shipped
        broken.append(row)
    return broken


def make_invoices(rng, folder):
    """One invoice per delivered shipment, with its lines; about 5 % carry an error.

    Prices come from a separate straight calculation here rather than from
    rating.quote(), so the audit is checked against a second implementation.
    """
    with (folder / "rates.csv").open(newline="", encoding="utf-8") as handle:
        rates = {}
        for r in csv.DictReader(handle):
            key = (r["carrier_id"], r["origin"], r["dest"], r["valid_from"])
            rates.setdefault(key, []).append(r)
    with (folder / "accessorials.csv").open(newline="", encoding="utf-8") as handle:
        fees = {(r["carrier_id"], r["code"]): Decimal(r["charge_usd"])
                for r in csv.DictReader(handle)}
    carriers = {c[0]: c[5] for c in CARRIERS}
    with (folder / "fuel_schedules.csv").open(newline="", encoding="utf-8") as handle:
        tables = {r["carrier_id"]: r for r in csv.DictReader(handle)}
    with (folder / "diesel_prices.csv").open(newline="", encoding="utf-8") as handle:
        diesel = {r["week_start"]: Decimal(r["usd_per_gallon"]) for r in csv.DictReader(handle)}
    with (folder / "shipments.csv").open(newline="", encoding="utf-8") as handle:
        shipments = [r for r in csv.DictReader(handle) if r["delivered_date"]]

    rows, lines, truth, seen = [], [], [], set()
    for s in shipments:
        if s["shipment_id"].startswith("BAD") or s["shipment_id"] in seen:
            continue
        seen.add(s["shipment_id"])
        density = carriers[s["carrier_id"]]
        fuel = _fuel_pct(tables[s["carrier_id"]], diesel, s["ship_date"])
        period = "2025-01-01" if s["ship_date"] < "2025-07-01" else "2025-07-01"
        breaks = rates[s["carrier_id"], s["origin"], s["dest"], period]
        weight = max(int(s["weight_lb"]), int(s["volume_ft3"]) * density)
        options = [_round(Decimal(max(weight, int(b["min_weight_lb"])))
                          * Decimal(b["rate_per_cwt_usd"]) / 100) for b in breaks]
        base = max(min(options), Decimal(breaks[0]["min_charge_usd"]))
        charges = {"LINEHAUL": base, "FUEL": _round(base * fuel / 100)}
        charges.update((c, fees[s["carrier_id"], c]) for c in s["accessorials"].split(";") if c)
        total = sum(charges.values())

        error = rng.choice(INVOICE_ERRORS) if rng.random() < 0.05 else ""
        billed = total
        if error == "FUEL":  # surcharge billed two points too high
            charges["FUEL"] = _round(base * (fuel + 2) / 100)
        elif error == "FIRST_BREAK":  # weight discount forgotten
            first = max(options[0], Decimal(breaks[0]["min_charge_usd"]))
            charges.update(LINEHAUL=first, FUEL=_round(first * fuel / 100))
        elif error == "EXTRA_FEE":
            charges["LIFTGATE"] = charges.get("LIFTGATE", 0) + fees[s["carrier_id"], "LIFTGATE"]
        if error != "TYPO":
            billed = sum(charges.values())
        else:  # the total typed $10 too low; the lines are right
            billed = total - 10
        invoice_ids = [f"I{len(rows) + 1:06d}"]
        rows.append((invoice_ids[0], s["shipment_id"], s["carrier_id"], billed))
        if billed != total:
            truth.append((invoice_ids[0], error, billed - total))
        if error == "DUPLICATE":
            invoice_ids.append(f"I{len(rows) + 1:06d}")
            rows.append((invoice_ids[1], s["shipment_id"], s["carrier_id"], billed))
            truth.append((invoice_ids[1], error, billed))
        lines += [(invoice_id, charge, amount) for invoice_id in invoice_ids
                  for charge, amount in charges.items()]
    write_csv(folder / "invoices.csv",
              ["invoice_id", "shipment_id", "carrier_id", "billed_usd"], rows)
    write_csv(folder / "invoice_lines.csv", ["invoice_id", "charge", "amount_usd"], lines)
    write_csv(folder / "truth_invoices.csv", ["invoice_id", "error", "difference_usd"], truth)


def make_stops(rng, seed, folder, count=40):
    """One day of local deliveries around a terminal at (0, 0). About a third of the
    stops take deliveries only in a two-hour window, drawn with their own random
    stream so that the stops themselves stay as they were."""
    window_rng = random.Random(seed + 4_000_003)
    rows = []
    for n in range(1, count + 1):
        row = [f"T{n:02d}", round(rng.uniform(-40, 40), 1), round(rng.uniform(-40, 40), 1),
               rng.randint(100, 3000), rng.randint(10, 30)]
        if window_rng.random() < 1 / 3:
            opens = window_rng.choice(range(0, 361, 60))
            row += [opens, opens + 120]
        else:
            row += ["", ""]
        rows.append(row)
    write_csv(folder / "stops.csv", ["stop_id", "x_km", "y_km", "weight_lb", "service_min",
                                     "open_min", "close_min"], rows)


def _fuel_pct(table, diesel, ship_date):
    shipped = date.fromisoformat(ship_date)
    price = diesel[(shipped - timedelta(days=shipped.weekday())).isoformat()]
    steps = math.floor((price - Decimal(table["base_diesel_usd"])) / Decimal(table["step_usd"]))
    return max(Decimal(0), Decimal(table["base_pct"]) + steps * Decimal(table["step_pct"]))


def _round(amount):
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate(folder, shipments=12000, seed=7, diesel="synthetic"):
    """Write a full data set. The same arguments always give the same files.

    `diesel` is one of DIESEL_SOURCES. Invoices are billed with whichever prices
    are chosen, so the audit still finds only the planted errors.
    """
    if diesel not in DIESEL_SOURCES:
        raise ValueError(f"diesel must be one of {', '.join(DIESEL_SOURCES)}")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    make_carriers(rng, folder)
    make_capacity(folder, shipments)
    make_fuel(seed, folder, diesel)
    lanes = make_lanes(rng)
    make_rates(lanes, folder)
    make_base_tariff(seed, lanes, folder)
    rows = make_shipments(rng, lanes, folder, shipments)
    make_tenders(seed, lanes, rows, folder)
    make_invoices(rng, folder)
    make_stops(rng, seed, folder)
