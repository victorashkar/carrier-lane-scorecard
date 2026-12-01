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


if __name__ == "__main__":
    unittest.main()
