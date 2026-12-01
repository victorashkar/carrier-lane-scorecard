import unittest
from datetime import date

from lanescore.compare import Settings, compare_lane
from lanescore.reliability import LateRates
from lanescore.tariffs import TariffBook
from lanescore.workdays import WorkCalendar
from tests.helpers import add_rate, add_shipment, make_db


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db(("C1", "C2", "C3"))
        self.addCleanup(self.db.close)

    def compare(self, **settings):
        shipments = self.db.execute("SELECT * FROM shipments ORDER BY shipment_id").fetchall()
        return compare_lane(
            shipments, TariffBook(self.db), LateRates(self.db, "2025-12-31", prior_weight=0),
            WorkCalendar([date(2025, 7, 4)]), "CHI", "DAL", Settings(**settings))

    def test_price_and_risk_are_worked_out(self):
        # 1000 lb at $20/cwt = $200 + 10 % fuel = $220. One of two late -> +$75.
        add_rate(self.db, "C1", 2000)
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", delivered="2025-03-10")
        best = self.compare().best
        self.assertEqual(best.average_freight_cents, 22000)
        self.assertEqual(best.late_rate, 0.5)
        self.assertEqual(best.risk_cost_cents, 29500)

    def test_late_cost_can_overturn_the_cheapest_price(self):
        add_rate(self.db, "C1", 2000)  # $220, always late
        add_rate(self.db, "C2", 2500)  # $275, never late
        add_shipment(self.db, "S1", carrier_id="C1", delivered="2025-03-10")
        add_shipment(self.db, "S2", carrier_id="C2")
        self.assertEqual(self.compare(late_cost_cents=0).best.carrier_id, "C1")
        self.assertEqual(self.compare(late_cost_cents=5000).best.carrier_id, "C1")
        self.assertEqual(self.compare(late_cost_cents=6000).best.carrier_id, "C2")

    def test_cost_per_day_uses_the_days_late(self):
        # $220 freight; one of two is 4 days late: + 0.5 x ($150 + 4 x $30) = $135.
        add_rate(self.db, "C1", 2000)
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", delivered="2025-03-10")
        best = self.compare(cost_per_day_cents=3000).best
        self.assertEqual(best.days_when_late, 4)
        self.assertEqual(best.per_day_cost_cents, 6000)
        self.assertEqual(best.risk_cost_cents, 35500)

    def test_cost_per_day_can_prefer_frequent_short_delays(self):
        # C1 is late twice as often, but by 1 day instead of 10.
        add_rate(self.db, "C1", 2000)
        add_rate(self.db, "C2", 2000)
        for n, delivered in enumerate(["2025-03-07", "2025-03-07"]):
            add_shipment(self.db, f"A{n}", carrier_id="C1", delivered=delivered)
        for n, delivered in enumerate(["2025-03-16", "2025-03-06"]):
            add_shipment(self.db, f"B{n}", carrier_id="C2", delivered=delivered)
        self.assertEqual(self.compare(late_cost_cents=10000).best.carrier_id, "C2")
        self.assertEqual(self.compare(late_cost_cents=0, cost_per_day_cents=10000)
                         .best.carrier_id, "C1")

    def test_carrier_too_slow_for_the_promise_is_excluded(self):
        # Monday to Thursday allows three working days.
        add_rate(self.db, "C1", 2000, transit=4)
        add_rate(self.db, "C2", 2500, transit=3)
        add_shipment(self.db, "S1")
        result = self.compare()
        self.assertEqual([o.carrier_id for o in result.options], ["C2"])
        self.assertIn("quoted transit", result.excluded["C1"])

    def test_low_coverage_is_excluded(self):
        add_rate(self.db, "C1", 2000, valid_to="2025-03-31")
        add_rate(self.db, "C2", 2500)
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", shipped="2025-05-05", promised="2025-05-08",
                     delivered="2025-05-08")
        self.assertIn("1 of 2", self.compare().excluded["C1"])

    def test_basket_holds_only_shipments_every_option_prices(self):
        self.db.execute("INSERT INTO accessorials VALUES ('C1', 'LIFTGATE', 1000)")
        add_rate(self.db, "C1", 2000)
        add_rate(self.db, "C2", 2500)
        for n in range(4):
            add_shipment(self.db, f"S{n}")
        add_shipment(self.db, "S4", accessorials="LIFTGATE", weight=9000)
        result = self.compare()
        self.assertEqual((result.shipments, result.basket), (5, 4))
        prices = {o.carrier_id: o.average_freight_cents for o in result.options}
        self.assertEqual(prices, {"C1": 22000, "C2": 27500})

    def test_lane_without_carriers(self):
        add_shipment(self.db, "S1")
        result = self.compare()
        self.assertIsNone(result.best)
        self.assertEqual(result.basket, 0)

    def test_equal_cost_is_ordered_by_carrier_id(self):
        add_rate(self.db, "C2", 2000)
        add_rate(self.db, "C1", 2000)
        add_shipment(self.db, "S1", carrier_id="C3")
        self.assertEqual([o.carrier_id for o in self.compare().options], ["C1", "C2"])


if __name__ == "__main__":
    unittest.main()
