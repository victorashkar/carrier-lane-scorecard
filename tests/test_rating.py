import unittest

from lanescore.rating import (
    NoPrice, RateBreak, Tariff, billable_weight, linehaul_cents, quote, rate_at_each_break,
    service_codes,
)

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


class QuoteTests(unittest.TestCase):
    tariff = Tariff("C1", tuple(BREAKS), 6500, 3, 1850, 10, {"LIFTGATE": 7500})

    def test_full_price_breakdown(self):
        # 20 ft3 x 10 = 200 lb billable -> $80.00 linehaul, 18.5 % fuel = $14.80.
        result = quote(self.tariff, 150, 20, ["LIFTGATE"])
        self.assertEqual(result.billable_lb, 200)
        self.assertEqual(result.linehaul_cents, 8000)
        self.assertEqual(result.fuel_cents, 1480)
        self.assertEqual(result.accessorial_cents, 7500)
        self.assertEqual(result.total_cents, 16980)

    def test_fuel_applies_to_the_minimum_charge(self):
        # 18.5 % of $65.00 = $12.025, rounded half up to $12.03.
        self.assertEqual(quote(self.tariff, 10, 1).fuel_cents, 1203)

    def test_unoffered_service_has_no_price(self):
        with self.assertRaises(NoPrice):
            quote(self.tariff, 150, 20, ["LIFTGATE", "HAZMAT"])


class HelperTests(unittest.TestCase):
    def test_service_codes(self):
        self.assertEqual(service_codes(""), [])
        self.assertEqual(service_codes("LIFTGATE;INSIDE"), ["LIFTGATE", "INSIDE"])

    def test_each_break_is_rated_at_its_own_weight(self):
        rated = rate_at_each_break(600, BREAKS)
        self.assertEqual([(r.rated_lb, r.cents) for r in rated],
                         [(600, 24000), (600, 18000), (1000, 20000)])


if __name__ == "__main__":
    unittest.main()
