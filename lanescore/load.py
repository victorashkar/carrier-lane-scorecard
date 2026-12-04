"""Read CSV files into SQLite, keeping good rows and explaining each bad one."""
import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .freight_class import check_class
from .money import to_basis_points, to_cents, to_mills
from .workdays import parse_date


@dataclass(frozen=True)
class Reject:
    file: str
    line: int
    reason: str


def _text(value):
    value = value.strip()
    if not value:
        raise ValueError("empty")
    return value


def _optional_text(value):
    return value.strip()


def _date(value):
    return parse_date(value.strip()).isoformat()


def _yes_no(value):
    answer = value.strip().lower()
    if answer not in ("yes", "no"):
        raise ValueError(f"{value!r} is not yes or no")
    return int(answer == "yes")


def _optional(parser):
    return lambda value: parser(value) if value.strip() else None


# file name -> (table, {CSV column: (table column, parser)}), in load order so
# that carriers exist before the rows that reference them.
FILES = {
    "carriers.csv": ("carriers", {
        "carrier_id": ("carrier_id", _text),
        "name": ("name", _text),
        "fuel_pct": ("fuel_bp", to_basis_points),
        "min_density_lb_ft3": ("min_density", int),
    }),
    "accessorials.csv": ("accessorials", {
        "carrier_id": ("carrier_id", _text),
        "code": ("code", _text),
        "charge_usd": ("charge_cents", to_cents),
    }),
    "rates.csv": ("rates", {
        "carrier_id": ("carrier_id", _text),
        "origin": ("origin", _text),
        "dest": ("dest", _text),
        "valid_from": ("valid_from", _date),
        "valid_to": ("valid_to", _date),
        "min_weight_lb": ("min_weight_lb", int),
        "rate_per_cwt_usd": ("cents_per_cwt", to_cents),
        "min_charge_usd": ("min_charge_cents", to_cents),
        "transit_days": ("transit_days", int),
    }),
    "capacity.csv": ("capacity", {
        "carrier_id": ("carrier_id", _text),
        "shipments_per_week": ("shipments_per_week", int),
    }),
    "fuel_schedules.csv": ("fuel_schedules", {
        "carrier_id": ("carrier_id", _text),
        "base_diesel_usd": ("base_diesel_mills", to_mills),
        "base_pct": ("base_bp", to_basis_points),
        "step_usd": ("step_mills", to_mills),
        "step_pct": ("step_bp", to_basis_points),
    }),
    "diesel_prices.csv": ("diesel_prices", {
        "week_start": ("week_start", _date),
        "usd_per_gallon": ("mills", to_mills),
    }),
    "base_rates.csv": ("base_rates", {
        "origin": ("origin", _text),
        "dest": ("dest", _text),
        "freight_class": ("freight_class", check_class),
        "min_weight_lb": ("min_weight_lb", int),
        "rate_per_cwt_usd": ("cents_per_cwt", to_cents),
        "min_charge_usd": ("min_charge_cents", to_cents),
    }),
    "discounts.csv": ("discount_offers", {
        "carrier_id": ("carrier_id", _text),
        "discount_pct": ("discount_bp", to_basis_points),
        "absolute_min_usd": ("absolute_min_cents", to_cents),
        "fak_class": ("fak_class", _optional(check_class)),
        "fak_up_to_class": ("fak_up_to", _optional(check_class)),
    }),
    "tenders.csv": ("tenders", {
        "carrier_id": ("carrier_id", _text),
        "origin": ("origin", _text),
        "dest": ("dest", _text),
        "tender_date": ("tender_date", _date),
        "accepted": ("accepted", _yes_no),
    }),
    "holidays.csv": ("holidays", {"day": ("day", _date)}),
    "shipments.csv": ("shipments", {
        "shipment_id": ("shipment_id", _text),
        "carrier_id": ("carrier_id", _text),
        "origin": ("origin", _text),
        "dest": ("dest", _text),
        "ship_date": ("ship_date", _date),
        "promised_date": ("promised_date", _date),
        "delivered_date": ("delivered_date", _optional(_date)),
        "weight_lb": ("weight_lb", int),
        "volume_ft3": ("volume_ft3", int),
        "pieces_ordered": ("pieces_ordered", int),
        "pieces_delivered": ("pieces_delivered", _optional(int)),
        "accessorials": ("accessorials", _optional_text),
        "exception_code": ("exception_code", _optional_text),
    }),
    "invoices.csv": ("invoices", {
        "invoice_id": ("invoice_id", _text),
        "shipment_id": ("shipment_id", _text),
        "carrier_id": ("carrier_id", _text),
        "billed_usd": ("billed_cents", to_cents),
    }),
    "invoice_lines.csv": ("invoice_lines", {
        "invoice_id": ("invoice_id", _text),
        "charge": ("charge", _text),
        "amount_usd": ("amount_cents", to_cents),
    }),
}


# Without these files the rest still works: no capacity file means no limits,
# without a fuel table or diesel prices the carrier's fixed fuel percentage applies,
# without a base tariff and discounts there are no offers to compare, without
# tenders every carrier is taken to accept every load, and bills without lines are
# checked by their total only.
OPTIONAL = {"capacity.csv", "fuel_schedules.csv", "diesel_prices.csv", "base_rates.csv",
            "discounts.csv", "tenders.csv", "invoice_lines.csv"}
# The column a file's foreign key is on, when it is not carrier_id.
REFERENCE = {"invoice_lines.csv": "invoice_id"}


def _parse(row, columns, header_size):
    # csv.DictReader puts values beyond the header under the key None. A value there
    # means a comma inside an unquoted field shifted every later value one column
    # to the right, so no value after it can be trusted. Blank cells to the right of
    # the table (trailing commas) shift nothing and are ignored.
    extra = row.get(None) or []
    if any(value.strip() for value in extra):
        raise ValueError(f"{header_size + len(extra)} values for {header_size} columns; "
                         "quote any value that contains a comma")
    values = []
    for name, (_, parser) in columns.items():
        raw = row[name]
        if raw is None:
            raise ValueError(f"{name}: missing")
        try:
            values.append(parser(raw))
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from None
    return values


def _explain(error, values, file_name):
    """Say in the user's words which database rule a row broke."""
    text = str(error)
    if text.startswith("FOREIGN KEY"):
        column = REFERENCE.get(file_name, "carrier_id")
        return f"unknown {column.removesuffix('_id')} {values[column]}"
    if text.startswith("UNIQUE"):
        return "duplicate: a row with the same key was already loaded"
    if text.startswith("CHECK"):
        rule = text.partition(": ")[2]
        return f"breaks the rule {rule}"
    return text


def load_file(connection, path):
    """Load one CSV. Returns (rows loaded, [Reject]).

    utf-8-sig also reads files saved by Excel, which start with a byte order mark.
    """
    path = Path(path)
    if not path.exists():
        if path.name in OPTIONAL:
            return 0, []
        raise ValueError(f"{path.name} is missing")
    table, columns = FILES[path.name]
    names = ", ".join(column for column, _ in columns.values())
    marks = ", ".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({names}) VALUES ({marks})"
    loaded, rejects = 0, []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        try:
            missing = set(columns) - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"{path.name} has no column {', '.join(sorted(missing))}")
            for row in reader:
                try:
                    connection.execute(sql, _parse(row, columns, len(reader.fieldnames)))
                    loaded += 1
                except sqlite3.IntegrityError as error:
                    reason = _explain(error, row, path.name)
                    rejects.append(Reject(path.name, reader.line_num, reason))
                except (ValueError, OverflowError) as error:
                    rejects.append(Reject(path.name, reader.line_num, str(error)))
        except UnicodeDecodeError:
            raise ValueError(f"{path.name} is not UTF-8 text; save it as CSV UTF-8") from None
    return loaded, rejects


def load_directory(connection, directory):
    """Load every known CSV in `directory`. Returns ({file: rows}, [Reject])."""
    counts, rejects = {}, []
    with connection:
        for name in FILES:
            counts[name], bad = load_file(connection, Path(directory) / name)
            rejects += bad
    return counts, rejects
