"""Download EIA's weekly U.S. diesel prices and write them as a diesel_prices.csv.

    python scripts/fetch_diesel.py                      # refresh the cached copy
    python scripts/fetch_diesel.py --from 2026-01-05 --to 2026-11-30 --out diesel_prices.csv

No key or account is needed. The source and its terms are in docs/DATA.md.
"""
import argparse
import csv
import sys
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lanescore.eia import EXTRACT, HEADER, URL, parse_history  # noqa: E402
from lanescore.workdays import parse_date  # noqa: E402


def download():
    request = Request(URL, headers={"User-Agent": "lanescore-fetch/1.0"})
    with urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", errors="replace")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    # The defaults are the weeks the sample year (2025) needs.
    parser.add_argument("--from", dest="first", default="2024-12-30", help="first week")
    parser.add_argument("--to", dest="last", default="2025-12-29", help="last week")
    parser.add_argument("--out", default=str(EXTRACT))
    parser.add_argument("--page", help="read a saved copy of the page instead of downloading")
    args = parser.parse_args(argv)
    try:
        first, last = parse_date(args.first).isoformat(), parse_date(args.last).isoformat()
        page = Path(args.page).read_text(encoding="utf-8", errors="replace") if args.page \
            else download()
        weeks = [(day, price) for day, price in parse_history(page) if first <= day <= last]
        if not weeks:
            raise ValueError(f"EIA has no prices from {first} to {last}")
        with open(args.out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(HEADER)
            writer.writerows(weeks)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"wrote {len(weeks)} weeks, {weeks[0][0]} to {weeks[-1][0]}, to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
