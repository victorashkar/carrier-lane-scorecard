import unittest

from lanescore.control_chart import carrier_months, control_limits, judge_months
from tests.helpers import add_shipment, make_db


def signals(counts):
    return [m.signal for m in judge_months(counts)[1]]


class LimitTests(unittest.TestCase):
    def test_by_hand(self):
        # p = 0.2, n = 100: sqrt(0.16 / 100) = 0.04, three of them 0.12.
        low, high = control_limits(0.2, 100)
        self.assertAlmostEqual(low, 0.08)
        self.assertAlmostEqual(high, 0.32)

    def test_limits_stay_rates_and_narrow_with_more_shipments(self):
        self.assertEqual(control_limits(0.1, 10)[0], 0.0)
        self.assertLess(control_limits(0.2, 400)[1], control_limits(0.2, 100)[1])


class SignalTests(unittest.TestCase):
    def test_one_bad_month_stands_out(self):
        # 11 months of 10 % and one of 40 %: average 12.5 %, upper limit 22.4 %.
        counts = [(f"m{n:02d}", 100, 10) for n in range(11)] + [("m11", 100, 40)]
        average, months = judge_months(counts)
        self.assertAlmostEqual(average, 0.125)
        self.assertEqual(months[-1].signal, "later than chance explains")
        self.assertEqual(months[0].signal, "")

    def test_ordinary_variation_raises_nothing(self):
        counts = [("a", 100, 12), ("b", 100, 8), ("c", 100, 13), ("d", 100, 7)]
        self.assertEqual(signals(counts), ["", "", "", ""])

    def test_run_on_one_side(self):
        found = signals([(f"m{n:02d}", 100, 12) for n in range(8)]
                        + [(f"n{n:02d}", 100, 8) for n in range(8)])
        self.assertEqual(found[6:8], ["", "8 months in a row above average"])
        self.assertEqual(found[14:], ["", "8 months in a row below average"])

    def test_shift_in_two_of_three_months(self):
        # Average 160 / 800 = 20 %, one standard error sqrt(0.16 / 100) = 4 points, so
        # 11 % and 29 % are 2.25 standard errors out but inside the 3-error limits.
        found = signals([(name, 100, late) for name, late in zip(
            "abcdefgh", (20, 11, 11, 20, 20, 29, 20, 29))])
        self.assertEqual(found, [
            "", "", "2 of the last 3 months more than 2 standard errors below average",
            "", "", "", "", "2 of the last 3 months more than 2 standard errors above average"])

    def test_shift_in_four_of_five_months(self):
        # Average 19.4 %, one standard error 3.95 points: 26 % is 1.67 errors above.
        lates = (14, 14, 14, 14, 14, 26, 26, 20, 26, 26)
        found = signals([(f"m{n}", 100, late) for n, late in enumerate(lates)])
        self.assertEqual(found[-1], "4 of the last 5 months more than 1 standard error "
                                    "above average")
        self.assertEqual(found[4], "4 of the last 5 months more than 1 standard error "
                                   "below average")  # 14 % is 1.37 errors below
        self.assertEqual(found[-2], "")  # 3 of 5 so far

    def test_tiny_months_are_not_judged(self):
        self.assertEqual(signals([("a", 4, 0), ("b", 4, 4)]), ["", ""])

    def test_no_shipments(self):
        self.assertEqual(judge_months([("a", 0, 0)]), (None, []))

    def test_only_the_chosen_carrier_is_counted(self):
        connection = make_db()
        self.addCleanup(connection.close)
        add_shipment(connection, "S1", carrier_id="C1", delivered="2025-03-09")
        add_shipment(connection, "S2", carrier_id="C2")
        average, months = carrier_months(connection, "C1", "2025-12-31")
        self.assertEqual((average, months[0].name, months[0].due), (1.0, "2025-03", 1))


if __name__ == "__main__":
    unittest.main()
