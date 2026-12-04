"""Synthetic freight bills: one invoice per delivered shipment, with its lines, and
about 5 % carrying a planted billing error.

Prices come from a separate straight calculation here rather than from
rating.quote(), so the audit is checked against a second implementation.
The planted errors go to truth_invoices.csv, which only the benchmark reads.
"""
import csv
import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

INVOICE_ERRORS = ["FUEL", "FIRST_BREAK", "EXTRA_FEE", "TYPO", "DUPLICATE"]
ERROR_SHARE = 0.05
TARIFF_PERIODS = ("2025-01-01", "2025-07-01")  # valid_from of the two tariff periods


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@dataclass
class PriceLists:
    """What the carriers charge, read back from the files written before invoices."""
    breaks: dict  # (carrier, origin, dest, valid_from) -> weight break rows
    fees: dict  # (carrier, code) -> USD
    densities: dict  # carrier -> minimum density in lb per cubic foot
    fuel_tables: dict  # carrier -> fuel_schedules.csv row
    diesel: dict  # Monday -> USD per gallon

    @classmethod
    def read(cls, folder, densities):
        breaks = {}
        for r in read_rows(folder / "rates.csv"):
            key = (r["carrier_id"], r["origin"], r["dest"], r["valid_from"])
            breaks.setdefault(key, []).append(r)
        return cls(
            breaks=breaks,
            fees={(r["carrier_id"], r["code"]): Decimal(r["charge_usd"])
                  for r in read_rows(folder / "accessorials.csv")},
            densities=densities,
            fuel_tables={r["carrier_id"]: r for r in read_rows(folder / "fuel_schedules.csv")},
            diesel={r["week_start"]: Decimal(r["usd_per_gallon"])
                    for r in read_rows(folder / "diesel_prices.csv")})


@dataclass
class Bill:
    """The correct charges for one shipment, and what a planted error needs."""
    carrier_id: str
    charges: dict  # charge code -> USD, linehaul and fuel first
    fuel_pct: Decimal
    first_break_usd: Decimal  # the linehaul without any weight discount

    @property
    def total(self):
        return sum(self.charges.values())


def correct_bill(shipment, prices):
    """Linehaul at the cheapest weight break (never under the minimum charge), fuel
    as a percentage of linehaul, then the fees for the services the shipment used."""
    carrier_id = shipment["carrier_id"]
    fuel = fuel_pct(prices.fuel_tables[carrier_id], prices.diesel, shipment["ship_date"])
    period = TARIFF_PERIODS[0] if shipment["ship_date"] < TARIFF_PERIODS[1] else TARIFF_PERIODS[1]
    breaks = prices.breaks[carrier_id, shipment["origin"], shipment["dest"], period]
    weight = max(int(shipment["weight_lb"]),
                 int(shipment["volume_ft3"]) * prices.densities[carrier_id])
    options = [to_cent(Decimal(max(weight, int(b["min_weight_lb"])))
                       * Decimal(b["rate_per_cwt_usd"]) / 100) for b in breaks]
    minimum = Decimal(breaks[0]["min_charge_usd"])
    base = max(min(options), minimum)
    charges = {"LINEHAUL": base, "FUEL": to_cent(base * fuel / 100)}
    charges.update((code, prices.fees[carrier_id, code])
                   for code in shipment["accessorials"].split(";") if code)
    return Bill(carrier_id, charges, fuel, max(options[0], minimum))


def billed_charges(bill, error, fees):
    """The lines and the total the carrier bills when it makes `error` ("" for none).
    A typing error leaves the lines right and puts the total $10 too low."""
    charges = dict(bill.charges)
    if error == "FUEL":  # surcharge billed two points too high
        charges["FUEL"] = to_cent(charges["LINEHAUL"] * (bill.fuel_pct + 2) / 100)
    elif error == "FIRST_BREAK":  # weight discount forgotten
        first = bill.first_break_usd
        charges.update(LINEHAUL=first, FUEL=to_cent(first * bill.fuel_pct / 100))
    elif error == "EXTRA_FEE":
        charges["LIFTGATE"] = charges.get("LIFTGATE", 0) + fees[bill.carrier_id, "LIFTGATE"]
    if error == "TYPO":
        return charges, bill.total - 10
    return charges, sum(charges.values())


def invoice_rows(rng, folder, densities):
    """Rows for invoices.csv, invoice_lines.csv and truth_invoices.csv, from the files
    already in `folder`. A duplicate is a second invoice for the same shipment."""
    prices = PriceLists.read(folder, densities)
    rows, lines, truth, seen = [], [], [], set()
    for s in read_rows(folder / "shipments.csv"):
        if not s["delivered_date"] or s["shipment_id"].startswith("BAD"):
            continue
        if s["shipment_id"] in seen:
            continue
        seen.add(s["shipment_id"])
        bill = correct_bill(s, prices)
        error = rng.choice(INVOICE_ERRORS) if rng.random() < ERROR_SHARE else ""
        charges, billed = billed_charges(bill, error, prices.fees)

        invoice_ids = [f"I{len(rows) + 1:06d}"]
        rows.append((invoice_ids[0], s["shipment_id"], s["carrier_id"], billed))
        if billed != bill.total:
            truth.append((invoice_ids[0], error, billed - bill.total))
        if error == "DUPLICATE":
            invoice_ids.append(f"I{len(rows) + 1:06d}")
            rows.append((invoice_ids[1], s["shipment_id"], s["carrier_id"], billed))
            truth.append((invoice_ids[1], error, billed))
        lines += [(invoice_id, charge, amount) for invoice_id in invoice_ids
                  for charge, amount in charges.items()]
    return rows, lines, truth


def fuel_pct(table, diesel, ship_date):
    """The carrier's fuel percentage for the diesel price of the week (from Monday)."""
    shipped = date.fromisoformat(ship_date)
    price = diesel[(shipped - timedelta(days=shipped.weekday())).isoformat()]
    steps = math.floor((price - Decimal(table["base_diesel_usd"])) / Decimal(table["step_usd"]))
    return max(Decimal(0), Decimal(table["base_pct"]) + steps * Decimal(table["step_pct"]))


def to_cent(amount):
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
