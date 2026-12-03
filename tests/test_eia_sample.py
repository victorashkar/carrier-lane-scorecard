import csv
import tempfile
import unittest
from pathlib import Path

from lanescore import db
from lanescore.audit import audit_invoices
from lanescore.eia import read_extract
from lanescore.fuel import read_fuel
from lanescore.generate import generate
from lanescore.load import load_directory
from lanescore.report import diesel_note
from lanescore.tariffs import TariffBook


def rows(folder, name):
    with (Path(folder) / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))[1:]


class RealDieselSampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made, real = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        cls.addClassCleanup(made.cleanup)
        cls.addClassCleanup(real.cleanup)
        cls.made, cls.real = made.name, real.name
        generate(cls.made, shipments=1000)
        generate(cls.real, shipments=1000, diesel="eia")
        cls.connection = db.create()
        cls.addClassCleanup(cls.connection.close)
        load_directory(cls.connection, cls.real)

    def test_prices_are_the_cached_eia_ones(self):
        self.assertEqual([tuple(r) for r in rows(self.real, "diesel_prices.csv")], read_extract())

    def test_only_diesel_prices_and_what_is_billed_from_them_change(self):
        for name in ("shipments.csv", "rates.csv", "fuel_schedules.csv", "tenders.csv",
                     "truth_late.csv"):
            self.assertEqual(rows(self.real, name), rows(self.made, name), name)
        self.assertNotEqual(rows(self.real, "invoices.csv"), rows(self.made, "invoices.csv"))

    def test_surcharge_for_a_real_week_by_hand(self):
        # C1's table: 19.50 % at $3.60, 0.25 % a 5-cent step, so 16.50 % at $3.00.
        # The week of 20 January 2025 was $3.715: 71.5 cents above $3.00 is 14 full
        # steps, 16.50 + 14 x 0.25 = 20.00 %.
        schedules, prices = read_fuel(self.connection)
        week, mills = prices.on("2025-01-22")
        self.assertEqual((week, mills), ("2025-01-20", 3715))
        self.assertEqual(schedules["C1"].surcharge_bp(mills), 2000)

    def test_audit_finds_exactly_the_planted_errors(self):
        flagged = {f.invoice_id for f in audit_invoices(self.connection,
                                                        TariffBook(self.connection))}
        self.assertEqual(flagged, {r[0] for r in rows(self.real, "truth_invoices.csv")})

    def test_the_note_tells_real_from_other_prices(self):
        self.assertIn("real U.S. weekly averages", diesel_note(self.connection))
        empty = db.create()
        self.addCleanup(empty.close)
        self.assertIn("none loaded", diesel_note(empty))

    def test_unknown_source_is_refused(self):
        with self.assertRaisesRegex(ValueError, "synthetic, eia"):
            generate(self.made, diesel="guess")


if __name__ == "__main__":
    unittest.main()
