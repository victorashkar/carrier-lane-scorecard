import unittest
from datetime import date

from lanescore.compare import LaneComparison, Option
from lanescore.audit import audit_invoices
from lanescore.scorecard import (
    DEFAULT_WEIGHTS, MEASURES, billing_accuracy, measure_carriers, price_index, score, scorecard,
)
from lanescore.tariffs import TariffBook
from lanescore.workdays import WorkCalendar
from tests.helpers import add_rate, add_shipment, make_db


def values(transit=None, in_full=None, billing=None, price=None):
    return {"transit": transit, "in_full": in_full, "billing": billing, "price": price}


class PointsTests(unittest.TestCase):
    def test_floor_target_and_between(self):
        in_full = MEASURES["in_full"]  # 0.50 to 0.95
        self.assertEqual([in_full.points(v) for v in (0.2, 0.5, 0.95, 1.0)], [0, 0, 100, 100])
        self.assertAlmostEqual(in_full.points(0.725), 50)

    def test_a_low_price_earns_more_points(self):
        price = MEASURES["price"]  # 1.15 down to 0.85
        self.assertAlmostEqual(price.points(1.0), 50)
        self.assertAlmostEqual(price.points(0.91), 80)


class ScoreTests(unittest.TestCase):
    def test_weighted_average_by_hand(self):
        # 100, 0, 100 and 50 points with weights 35, 25, 15, 25: 6250 / 100.
        _, total = score(values(0.98, 0.4, 1.0, 1.0), DEFAULT_WEIGHTS)
        self.assertAlmostEqual(total, 62.5)

    def test_missing_measure_is_left_out_instead_of_counting_as_zero(self):
        points, total = score(values(transit=0.98), DEFAULT_WEIGHTS)
        self.assertEqual((points["price"], total), (None, 100))

    def test_weights_decide_the_order(self):
        measured = {"C1": values(0.98, 0.5, 0.995, 1.15), "C2": values(0.60, 0.95, 0.9, 0.85),
                    "C3": values()}
        only = dict.fromkeys(MEASURES, 0)
        order = [s.carrier_id for s in scorecard(measured, {**only, "transit": 1})]
        self.assertEqual(order, ["C1", "C2", "C3"])
        order = [s.carrier_id for s in scorecard(measured, {**only, "price": 1})]
        self.assertEqual(order, ["C2", "C1", "C3"])

    def test_no_weight_at_all(self):
        self.assertIsNone(score(values(0.9), dict.fromkeys(MEASURES, 0))[1])


class MeasureTests(unittest.TestCase):
    def test_price_index_weighs_lanes_by_shipments(self):
        def lane(shipments, *freights):
            options = tuple(Option(f"C{n}", f, 0, f) for n, f in enumerate(freights, 1))
            return LaneComparison("CHI", "DAL", shipments, shipments, options, {})

        # C1: 100/110 on 30 shipments and 120/100 on 10; the lane of C1 alone is skipped.
        index = price_index([lane(30, 100.0, 120.0), lane(10, 120.0, 80.0), lane(99, 500.0)])
        self.assertAlmostEqual(index["C1"], (30 * 100 / 110 + 10 * 1.2) / 40)
        self.assertAlmostEqual(index["C2"], (30 * 120 / 110 + 10 * 0.8) / 40)

    def test_every_carrier_is_measured(self):
        connection = make_db()
        self.addCleanup(connection.close)
        add_rate(connection, "C1", 2000, transit=3)
        add_shipment(connection, "S1")
        for invoice, cents in (("I1", 22000), ("I2", 22000)):  # the second is a duplicate
            connection.execute("INSERT INTO invoices VALUES (?, 'S1', 'C1', ?)", (invoice, cents))
        book = TariffBook(connection)
        self.assertEqual(billing_accuracy(connection, audit_invoices(connection, book)),
                         {"C1": 0.5})
        measured = measure_carriers(
            connection, book, WorkCalendar([date(2025, 1, 1)]), [], "2025-12-31")
        self.assertEqual(measured, {"C1": values(1.0, 1.0, 0.5), "C2": values()})


if __name__ == "__main__":
    unittest.main()
