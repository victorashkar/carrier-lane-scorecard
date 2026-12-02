import unittest

from lanescore.acceptance import AcceptanceRates
from tests.helpers import make_db


def tender(connection, carrier, accepted, times, lane=("CHI", "DAL"), day="2025-03-03"):
    connection.executemany("INSERT INTO tenders VALUES (?, ?, ?, ?, ?)",
                           [(carrier, *lane, day, accepted)] * times)


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def test_hand_computed_blend(self):
        # C1 on CHI-DAL: 3 of 4 taken. On CHI-MIA: 6 of 6. Everywhere C1 9 of 10;
        # C2 0 of 10. All carriers 9 of 20 = 0.45.
        tender(self.db, "C1", 1, 3)
        tender(self.db, "C1", 0, 1)
        tender(self.db, "C1", 1, 6, lane=("CHI", "MIA"))
        tender(self.db, "C2", 0, 10)
        rates = AcceptanceRates(self.db, "2025-12-31")
        self.assertAlmostEqual(rates.overall, 0.45)
        # C1 everywhere: (9 + 10 x 0.45) / 20 = 0.675; on CHI-DAL (3 + 6.75) / 14.
        self.assertAlmostEqual(rates.carrier_rate("C1"), 0.675)
        self.assertAlmostEqual(rates.rate("C1", "CHI", "DAL"), 9.75 / 14)
        self.assertEqual(rates.record("C1", "CHI", "DAL"), (3, 4))
        # A lane without tenders gets the carrier's share.
        self.assertAlmostEqual(rates.rate("C1", "ATL", "BOS"), 0.675)
        self.assertIsNone(rates.lane_range("C1", "ATL", "BOS"))

    def test_without_tenders_every_load_is_taken(self):
        rates = AcceptanceRates(self.db, "2025-12-31")
        self.assertFalse(rates.known)
        self.assertEqual(rates.rate("C1", "CHI", "DAL"), 1.0)

    def test_tenders_after_the_report_date_are_ignored(self):
        tender(self.db, "C1", 0, 5, day="2026-01-05")
        tender(self.db, "C1", 1, 5)
        self.assertEqual(AcceptanceRates(self.db, "2025-12-31").record("C1", "CHI", "DAL"),
                         (5, 5))


if __name__ == "__main__":
    unittest.main()
