import unittest
from datetime import date

from lanescore.tariffs import TariffBook
from lanescore.transit import TransitRecord, transit_records
from lanescore.workdays import WorkCalendar
from tests.helpers import add_rate, add_shipment, make_db


class TransitTests(unittest.TestCase):
    """Shipped Monday 3 March, promised Thursday 6 March; quoted arrival by transit days."""

    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def records(self, as_of="2025-12-31", holidays=()):
        return transit_records(self.db, TariffBook(self.db), WorkCalendar(holidays), as_of)

    def test_miss_that_is_not_the_carriers_fault(self):
        add_rate(self.db, "C1", 2000, transit=4)  # Friday, a day after the promise
        add_shipment(self.db, "S1", delivered="2025-03-07")
        self.assertEqual(self.records(), [TransitRecord("C1", 1, 1, 1, 1)])

    def test_promise_kept_although_the_quote_was_missed(self):
        add_rate(self.db, "C1", 2000, transit=2)  # Wednesday
        add_shipment(self.db, "S1", delivered="2025-03-06")
        self.assertEqual(self.records(), [TransitRecord("C1", 1, 0, 0, 0)])

    def test_holiday_moves_the_quoted_arrival(self):
        add_rate(self.db, "C1", 2000, transit=3)
        add_shipment(self.db, "S1", delivered="2025-03-07")
        self.assertEqual(self.records()[0].kept, 0)
        self.assertEqual(self.records(holidays=[date(2025, 3, 4)])[0].kept, 1)

    def test_undelivered_counts_only_after_the_quoted_day_has_passed(self):
        add_rate(self.db, "C1", 2000, transit=3)
        add_shipment(self.db, "S1", delivered=None)
        self.assertEqual(self.records("2025-03-06"), [])
        self.assertEqual(self.records("2025-03-07")[0].kept_rate, 0)

    def test_shipment_without_a_tariff_is_skipped(self):
        add_shipment(self.db, "S1")
        self.assertEqual(self.records(), [])


if __name__ == "__main__":
    unittest.main()
