"""Make a synthetic year of freight data. Nothing here is real company data.

The generator also writes truth_*.csv files. They hold the hidden probabilities
and planted invoice errors. The analysis never reads them; only the benchmark
does, to measure how close the analysis gets.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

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
ACCESSORIALS = {"LIFTGATE": 7500, "RESIDENTIAL": 9500, "INSIDE": 11000}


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


def true_late_probability(offer, standard):
    """Chance that delay_days() is larger than the slack before the promised day."""
    slack = standard - offer["transit"]
    if slack < 0:
        return 1.0
    return offer["delay"] * 0.5 ** slack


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
        delay = delay_days(rng, offer["delay"])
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


def generate(folder, shipments=12000, seed=7):
    """Write a full data set. The same seed always gives the same files."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    make_carriers(rng, folder)
    lanes = make_lanes(rng)
    make_rates(lanes, folder)
    make_shipments(rng, lanes, folder, shipments)
