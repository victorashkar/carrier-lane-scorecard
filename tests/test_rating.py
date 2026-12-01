import unittest

from lanescore.rating import RateBreak, billable_weight, linehaul_cents

BREAKS = [RateBreak(0, 4000), RateBreak(500, 3000), RateBreak(1000, 2000)]


class LinehaulTests(unittest.TestCase):
    def test_plain_weight_break(self):
        # 200 lb = 2 cwt at $40.00
        self.assertEqual(linehaul_cents(200, BREAKS, 0), 8000)

    def test_deficit_weight_is_used_when_cheaper(self):
        # 480 lb at $40 = $192, but declared as 500 lb at $30 = $150.
        self.assertEqual(linehaul_cents(480, BREAKS, 0), 15000)

    def test_exactly_on_a_break(self):
        self.assertEqual(linehaul_cents(1000, BREAKS, 0), 20000)

    def test_minimum_charge(self):
        self.assertEqual(linehaul_cents(10, BREAKS, 6500), 6500)

    def test_charge_never_falls_as_weight_rises(self):
        charges = [linehaul_cents(w, BREAKS, 5000) for w in range(1, 2001)]
        self.assertEqual(charges, sorted(charges))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            linehaul_cents(100, [], 0)
        with self.assertRaises(ValueError):
            linehaul_cents(0, BREAKS, 0)


class BillableWeightTests(unittest.TestCase):
    def test_dense_freight_uses_actual_weight(self):
        self.assertEqual(billable_weight(900, 50, 10), 900)

    def test_bulky_freight_uses_volume(self):
        self.assertEqual(billable_weight(300, 50, 10), 500)


if __name__ == "__main__":
    unittest.main()
