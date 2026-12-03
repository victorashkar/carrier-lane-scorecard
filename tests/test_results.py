import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from lanescore.cli import main
from lanescore.compare import LaneComparison, Option
from lanescore.results import changed, lines, measure, picks
from lanescore.tariffs import TariffBook
from tests.helpers import add_rate, add_shipment, make_db


def two_carriers_two_weeks():
    """C1 and C2 on CHI-DAL, both always on time; C1 moved both shipments.

    1,000 lb at $10.00 (C1) and $10.10 (C2) a hundredweight: linehaul $100.00 and
    $101.00. C1's fuel is 10 % at $3.000 plus 0.5 % a 5-cent step; C2's stays 10 %.
      diesel $3.000: C1 $100 + $10 = $110.00   C2 $101 + $10.10 = $111.10
      diesel $3.500: C1 $100 + $15 = $115.00   C2 $111.10
    One shipment in each week: C1 averages $112.50, so C2 is first. If every week
    cost $3.000, C1 would be first; at $3.500 C2 stays first.
    """
    connection = make_db()
    add_rate(connection, "C1", 1000)
    add_rate(connection, "C2", 1010)
    connection.execute("INSERT INTO fuel_schedules VALUES ('C1', 3000, 1000, 50, 50)")
    connection.execute("INSERT INTO fuel_schedules VALUES ('C2', 3000, 1000, 50, 0)")
    connection.executemany("INSERT INTO diesel_prices VALUES (?, ?)",
                           [("2025-03-03", 3000), ("2025-03-10", 3500)])
    add_shipment(connection, "S1", shipped="2025-03-03", promised="2025-03-06",
                 delivered="2025-03-06")
    add_shipment(connection, "S2", shipped="2025-03-10", promised="2025-03-13",
                 delivered="2025-03-13")
    return connection


class ResultsByHandTests(unittest.TestCase):
    def setUp(self):
        self.connection = two_carriers_two_weeks()
        self.addCleanup(self.connection.close)

    def test_one_diesel_price_for_every_week(self):
        book = TariffBook(self.connection, diesel_mills=3000)
        self.assertEqual(book.find("CHI", "DAL", "2025-03-10")["C1"].fuel_bp, 1000)
        weekly = TariffBook(self.connection)
        self.assertEqual(weekly.find("CHI", "DAL", "2025-03-10")["C1"].fuel_bp, 1500)

    def test_measure(self):
        r = measure(self.connection)
        self.assertEqual((r.weeks, r.low_mills, r.high_mills, r.mean_mills), (2, 3000, 3500, 3250))
        # Fuel on C1's two bills: $10 + $15 weekly, $10 + $10 at $3.000, $15 + $15 at $3.500.
        self.assertEqual(r.fuel, (2500, 22500, 2))
        self.assertEqual(r.fuel_low[0], 2000)
        self.assertEqual(r.fuel_high[0], 3000)
        self.assertEqual(r.changed_low, [("CHI-DAL", "C2", "C1")])
        self.assertEqual(r.changed_high, [])
        self.assertEqual(r.picks.not_cheapest, ())  # no late deliveries: price decides
        text = "\n".join(lines(r))
        self.assertIn("$3.000: 1 of 1 lanes (CHI-DAL C2 to C1)", text)
        self.assertIn("$25.00 of $225.00, 11.1% of the bill", text)

    def test_no_diesel_prices_is_refused(self):
        self.connection.execute("DELETE FROM diesel_prices")
        with self.assertRaisesRegex(ValueError, "no diesel prices"):
            measure(self.connection)


class PicksTests(unittest.TestCase):
    def test_extra_freight_against_late_cost_avoided(self):
        # A late delivery costs $150. On A-B, C1 costs $400 freight and is late 10 %
        # ($15 a shipment); C2 costs $380 and is late 30 % ($45). C1 is first.
        # Over 10 shipments: $20 x 10 = $200 more freight, $30 x 10 = $300 late cost avoided.
        c1 = Option("C1", 40000, 0.10, 41500)
        c2 = Option("C2", 38000, 0.30, 42500)
        cheap_first = LaneComparison("C", "D", 5, 5, (c2, c1), {})
        empty = LaneComparison("E", "F", 3, 0, (), {})
        result = picks([LaneComparison("A", "B", 10, 10, (c1, c2), {}), cheap_first, empty])
        self.assertEqual(result.lanes, 2)
        self.assertEqual(result.not_cheapest, (("A-B", "C1", "C2"),))
        self.assertAlmostEqual(result.extra_freight_cents, 20000)
        self.assertAlmostEqual(result.late_cost_avoided_cents, 30000)

    def test_changed(self):
        self.assertEqual(changed({"A-B": "C1", "C-D": "C2"}, {"A-B": "C1", "C-D": "C3"}),
                         [("C-D", "C2", "C3")])


class ResultsCommandTests(unittest.TestCase):
    def test_command_on_the_sample_with_real_diesel(self):
        with tempfile.TemporaryDirectory() as folder:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["generate", "--data", folder, "--shipments", "1500",
                                       "--diesel", "eia"]), 0)
                self.assertEqual(main(["load", "--data", folder]), 0)
                self.assertEqual(main(["results", "--db", str(Path(folder) / "freight.db")]), 0)
            text = out.getvalue()
        self.assertIn("real U.S. weekly averages", text)
        self.assertIn("53 weekly diesel prices from $3.451 to $3.868", text)
        self.assertIn("first choice is not the cheapest carrier", text)


if __name__ == "__main__":
    unittest.main()
