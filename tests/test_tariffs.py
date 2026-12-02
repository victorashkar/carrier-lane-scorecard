import unittest

from lanescore.tariffs import TariffBook
from tests.helpers import add_rate, make_db


class TariffBookTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def test_price_changes_on_the_effective_date(self):
        add_rate(self.db, "C1", 2000, valid_to="2025-06-30")
        add_rate(self.db, "C1", 2100, valid_from="2025-07-01")
        book = TariffBook(self.db)
        for day, expected in (("2025-06-30", 2000), ("2025-07-01", 2100)):
            tariff = book.find("CHI", "DAL", day)["C1"]
            self.assertEqual(tariff.breaks[0].cents_per_cwt, expected)

    def test_later_period_wins_an_overlap(self):
        add_rate(self.db, "C1", 2500, valid_from="2025-03-01")
        add_rate(self.db, "C1", 2000)
        tariff = TariffBook(self.db).find("CHI", "DAL", "2025-04-01")["C1"]
        self.assertEqual(tariff.breaks[0].cents_per_cwt, 2500)

    def test_breaks_of_one_tariff_are_grouped(self):
        add_rate(self.db, "C1", 1500, min_weight=1000)
        add_rate(self.db, "C1", 2000)
        tariff = TariffBook(self.db).find("CHI", "DAL", "2025-04-01")["C1"]
        self.assertEqual([b.min_weight_lb for b in tariff.breaks], [0, 1000])

    def test_unknown_lane_or_expired_tariff(self):
        add_rate(self.db, "C1", 2000)
        book = TariffBook(self.db)
        self.assertEqual(book.find("CHI", "SEA", "2025-04-01"), {})
        self.assertEqual(book.find("CHI", "DAL", "2026-01-01"), {})
        self.assertEqual(book.carriers_on("CHI", "SEA"), [])
        self.assertEqual(book.lanes(), [("CHI", "DAL")])


class WeeklyFuelTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()  # both carriers have a fixed 10 % in carriers.csv
        self.addCleanup(self.db.close)
        add_rate(self.db, "C1", 2000, valid_to="2025-06-30")
        add_rate(self.db, "C1", 2100, valid_from="2025-07-01")
        add_rate(self.db, "C2", 2000)
        self.db.execute("INSERT INTO fuel_schedules VALUES ('C1', 3000, 1500, 50, 25)")
        self.db.executemany("INSERT INTO diesel_prices VALUES (?, ?)",
                            [("2025-03-03", 3500), ("2025-03-10", 3549), ("2025-03-17", 3550)])

    def fuel(self, day, **options):
        return {c: (t.fuel_bp, t.diesel)
                for c, t in TariffBook(self.db, **options).find("CHI", "DAL", day).items()}

    def test_ship_date_picks_the_week(self):
        # 3.500 is 10 full steps above 3.000, 3.549 still 10, 3.550 makes 11.
        self.assertEqual(self.fuel("2025-03-05")["C1"], (1750, ("2025-03-03", 3500)))
        self.assertEqual(self.fuel("2025-03-14")["C1"][0], 1750)
        self.assertEqual(self.fuel("2025-03-17")["C1"][0], 1775)

    def test_fixed_percentage_without_a_table_or_a_price(self):
        self.assertEqual(self.fuel("2025-03-05")["C2"], (1000, None))
        self.assertEqual(self.fuel("2025-02-28")["C1"], (1000, None))
        self.assertEqual(self.fuel("2025-03-05", weekly_fuel=False)["C1"], (1000, None))

    def test_other_periods_keep_the_fuel_of_the_day(self):
        book = TariffBook(self.db)
        tariff = book.find("CHI", "DAL", "2025-03-05")["C1"]
        other, = book.other_periods("CHI", "DAL", tariff)
        self.assertEqual((other.breaks[0].cents_per_cwt, other.fuel_bp), (2100, 1750))


if __name__ == "__main__":
    unittest.main()
