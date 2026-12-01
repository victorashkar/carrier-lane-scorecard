import random
import unittest

from lanescore.compare import Option
from lanescore.sensitivity import Reign, best_by_late_cost, safe_range


def option(carrier_id, freight, late):
    return Option(carrier_id, freight, late, freight)


class ReignTests(unittest.TestCase):
    def test_two_carriers_cross_where_the_extra_freight_is_paid_back(self):
        # $20 dearer, 40 points more punctual: 2000 / 0.4 = 5000 cents.
        reigns = best_by_late_cost([option("C1", 20000, 0.5), option("C2", 22000, 0.1)])
        self.assertEqual(reigns, [Reign(0.0, "C1"), Reign(5000.0, "C2")])
        self.assertEqual(safe_range(reigns, "C1"), (0.0, 5000.0))
        self.assertEqual(safe_range(reigns, "C2"), (5000.0, None))

    def test_dearer_and_later_carrier_is_never_best(self):
        reigns = best_by_late_cost([option("C1", 20000, 0.2), option("C2", 22000, 0.3)])
        self.assertEqual(reigns, [Reign(0.0, "C1")])
        self.assertIsNone(safe_range(reigns, "C2"))

    def test_carrier_skipped_by_a_lower_line(self):
        # C2 would pass C1 at 10000, but C3 already does so at 5000.
        reigns = best_by_late_cost([
            option("C1", 20000, 0.5), option("C2", 23000, 0.2), option("C3", 22000, 0.1)])
        self.assertEqual([r.carrier_id for r in reigns], ["C1", "C3"])

    def test_equal_freight_goes_to_the_more_punctual(self):
        reigns = best_by_late_cost([option("C1", 20000, 0.5), option("C2", 20000, 0.1)])
        self.assertEqual(reigns, [Reign(0.0, "C2")])

    def test_no_options(self):
        self.assertEqual(best_by_late_cost([]), [])

    def test_agrees_with_trying_every_late_cost(self):
        rng = random.Random(4)
        for _ in range(50):
            options = [option(f"C{n}", rng.uniform(20000, 40000), rng.random())
                       for n in range(6)]
            reigns = best_by_late_cost(options)
            for late_cost in range(0, 100000, 1700):
                expected = min(options, key=lambda o: o.average_freight_cents
                               + o.late_rate * late_cost).carrier_id
                reign = [r for r in reigns if r.from_late_cost_cents <= late_cost][-1]
                self.assertEqual(reign.carrier_id, expected)


if __name__ == "__main__":
    unittest.main()
