import unittest

from lanescore.reliability import CautiousLateRates, LateRates, RecentLateRates
from tests.helpers import add_shipment, make_db


class LateRatesTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def test_without_blending_it_is_the_observed_rate(self):
        for n in range(4):
            add_shipment(self.db, f"S{n}", delivered="2025-03-06" if n else "2025-03-09")
        rates = LateRates(self.db, "2025-12-31", prior_weight=0)
        self.assertEqual(rates.late_rate("C1", "CHI", "DAL"), 0.25)

    def test_short_history_is_pulled_towards_the_carrier_rate(self):
        for n in range(30):
            add_shipment(self.db, f"A{n}")
        add_shipment(self.db, "B", delivered="2025-03-09", lane=("CHI", "SEA"))
        rates = LateRates(self.db, "2025-12-31")
        estimate = rates.late_rate("C1", "CHI", "SEA")
        self.assertGreater(estimate, rates.carrier_rate("C1"))
        self.assertLess(estimate, 0.2)

    def test_unknown_lane_and_unknown_carrier_fall_back(self):
        add_shipment(self.db, "S1", carrier_id="C1")
        add_shipment(self.db, "S2", carrier_id="C2", delivered="2025-03-09")
        rates = LateRates(self.db, "2025-12-31")
        self.assertAlmostEqual(rates.late_rate("C1", "ATL", "MIA"), rates.carrier_rate("C1"))
        self.assertEqual(rates.late_rate("C9", "ATL", "MIA"), 0.5)

    def test_recent_shipments_count_more(self):
        # Half-life 10 days. The late one was due 20 days before the report date and
        # counts 1/4; the on-time one, 10 days before, counts 1/2. 0.25 / 0.75 = 1/3.
        add_shipment(self.db, "OLD", shipped="2025-12-08", promised="2025-12-11",
                     delivered="2025-12-15")
        add_shipment(self.db, "NEW", shipped="2025-12-18", promised="2025-12-21",
                     delivered="2025-12-19")
        recent = RecentLateRates(self.db, "2025-12-31", prior_weight=0, half_life_days=10)
        self.assertEqual(recent.history("C1", "CHI", "DAL"), (0.25, 0.75))
        self.assertAlmostEqual(recent.late_rate("C1", "CHI", "DAL"), 1 / 3)
        self.assertEqual(LateRates(self.db, "2025-12-31", 0).late_rate("C1", "CHI", "DAL"), 0.5)
        self.assertEqual(recent.days_when_late("C1"), 4.0)  # an average, so weights cancel

    def test_later_shipments_are_not_used(self):
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", shipped="2025-09-01", promised="2025-09-04",
                     delivered="2025-09-20")
        rates = LateRates(self.db, "2025-06-30", prior_weight=0)
        self.assertEqual(rates.history("C1", "CHI", "DAL"), (0, 1))

    def test_days_when_late_blends_with_all_carriers(self):
        add_shipment(self.db, "S1", carrier_id="C1", delivered="2025-03-08")  # 2 days
        add_shipment(self.db, "S2", carrier_id="C2", delivered="2025-03-12")  # 6 days
        add_shipment(self.db, "S3", carrier_id="C2", delivered=None)  # lost
        # Overall average (2 + 6) / 2 = 4; one case of 2 days with weight 10: 42 / 11.
        rates = LateRates(self.db, "2025-12-31", prior_weight=10)
        self.assertAlmostEqual(rates.days_when_late("C1"), 42 / 11)
        self.assertAlmostEqual(rates.days_when_late("C2"), 46 / 11)
        self.assertEqual(rates.days_when_late("C9"), 4)

    def test_no_history_at_all(self):
        self.assertEqual(LateRates(self.db, "2025-12-31").late_rate("C1", "CHI", "DAL"), 0.5)


class CautiousLateRatesTests(unittest.TestCase):
    def test_few_shipments_are_trusted_less_than_many(self):
        connection = make_db()
        self.addCleanup(connection.close)
        add_shipment(connection, "S1", lane=("CHI", "SEA"))
        for n in range(20):
            add_shipment(connection, f"A{n}")
        rates = CautiousLateRates(connection, "2025-12-31")
        # 0 late of n with z = 1.96: z^2 / (n + z^2)
        self.assertAlmostEqual(rates.late_rate("C1", "CHI", "SEA"), 3.8416 / 4.8416)
        self.assertAlmostEqual(rates.late_rate("C1", "CHI", "DAL"), 3.8416 / 23.8416)
        self.assertEqual(rates.late_rate("C1", "ATL", "MIA"), 1.0)


if __name__ == "__main__":
    unittest.main()
