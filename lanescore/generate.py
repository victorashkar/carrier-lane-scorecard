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
