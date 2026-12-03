"""Real weekly U.S. diesel prices from the Energy Information Administration (EIA).

This is the only real data in the project. EIA publishes the series as an HTML
table with one row a month and a date and price for each week in it. A copy of the
weeks the sample year needs is kept in real/eia_diesel_weekly.csv, so nothing here
or in the tests needs the network. scripts/fetch_diesel.py makes that copy again.
See docs/DATA.md.
"""
import csv
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

URL = ("https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx"
       "?n=PET&s=EMD_EPD2D_PTE_NUS_DPG&f=W")
EXTRACT = Path(__file__).parent / "real" / "eia_diesel_weekly.csv"
HEADER = ["week_start", "usd_per_gallon"]  # the columns of diesel_prices.csv


class _Rows(HTMLParser):
    """The text of every table row's cells."""

    def __init__(self):
        super().__init__()
        self.rows, self._cell = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag == "td" and self.rows:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self._cell is not None:
            self.rows[-1].append("".join(self._cell).strip())
            self._cell = None


def parse_history(page):
    """[(ISO date, price as published)] from the EIA history page, oldest first.

    A row is "2025-Jan", then date ("01/06") and price pairs; unused pairs are blank.
    """
    parser = _Rows()
    parser.feed(page)
    weeks = []
    for cells in parser.rows:
        month = re.fullmatch(r"(\d{4})-[A-Z][a-z]{2}", cells[0]) if cells else None
        if not month:
            continue
        for day, price in zip(cells[1::2], cells[2::2]):
            if not day or not price:
                continue
            if not re.fullmatch(r"\d\.\d{3}", price):
                raise ValueError(f"unexpected price {price!r} in the EIA table")
            month_number, day_number = map(int, day.split("/"))
            weeks.append((date(int(month[1]), month_number, day_number).isoformat(), price))
    if not weeks:
        raise ValueError("no weekly prices found; the EIA page layout may have changed")
    return sorted(weeks)


def read_extract(path=EXTRACT):
    """[(ISO date, price text)] of the cached copy."""
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return [(row["week_start"], row["usd_per_gallon"]) for row in csv.DictReader(handle)]


def is_eia(weeks):
    """Whether every (ISO date, mills) pair is a price in the cached EIA copy."""
    real = {(day, int(price.replace(".", ""))) for day, price in read_extract()}
    weeks = set(weeks)
    return bool(weeks) and weeks <= real
