import unittest
from dataclasses import replace

from lanescore.billing_error import likely_cause
from lanescore.rating import RateBreak, Tariff

TARIFF = Tariff("C1", (RateBreak(0, 4000), RateBreak(500, 3000)), 6500, 2, 1800, 10,
                {"LIFTGATE": 7512, "INSIDE": 9000})
LAST_YEAR = replace(TARIFF, breaks=(RateBreak(0, 3800), RateBreak(500, 2800)))


class LikelyCauseTests(unittest.TestCase):
    """600 lb, 10 ft3: linehaul 6 x $30 = $180, fuel 18 % = $32.40, total $212.40."""

    def cause(self, billed, weight=600, volume=10, codes=()):
        return likely_cause(billed, TARIFF, [LAST_YEAR], weight, volume, codes)

    def test_correct_invoice_has_no_cause(self):
        self.assertEqual(self.cause(21240), "")

    def test_weight_break_forgotten(self):
        # 6 x $40 = $240, fuel $43.20
        self.assertEqual(self.cause(28320), "weight break discount not applied")

    def test_fuel_rate(self):
        # 20 % of $180 = $36.00
        self.assertEqual(self.cause(21600),
                         "fuel surcharge billed at 20.00 % instead of 18.00 %")

    def test_fuel_rate_off_a_weekly_rate_that_is_not_a_quarter_point(self):
        # The fuel table gave 15.60 %; billed at 17.60 %: 17.6 % of $180 = $31.68.
        weekly = replace(TARIFF, fuel_bp=1560, diesel=("2025-03-03", 3600))
        self.assertEqual(likely_cause(18000 + 3168, weekly, [], 600, 10, ()),
                         "fuel surcharge billed at 17.60 % instead of 15.60 %")

    def test_fees(self):
        self.assertEqual(self.cause(21240 + 7512), "LIFTGATE fee billed but not ordered")
        self.assertEqual(self.cause(21240, codes=["LIFTGATE"]),
                         "LIFTGATE fee ordered but not billed")

    def test_tariff_of_another_period(self):
        # 6 x $28 = $168, fuel $30.24
        self.assertEqual(self.cause(19824), "priced with the tariff of another period")

    def test_density_not_applied(self):
        # 200 lb in 60 ft3 is billable at 600 lb; at 200 lb: 2 x $40 = $80, fuel $14.40
        self.assertEqual(self.cause(9440, weight=200, volume=60),
                         "actual weight used instead of minimum density")

    def test_round_amount_and_unexplained(self):
        self.assertEqual(self.cause(21240 - 1000), "off by a round amount, possibly a typing error")
        self.assertEqual(self.cause(21240 + 1237), "")


if __name__ == "__main__":
    unittest.main()
