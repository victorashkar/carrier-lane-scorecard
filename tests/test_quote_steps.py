import unittest
from dataclasses import replace

from lanescore.class_tariff import BaseTariff, DiscountOffer
from lanescore.quote_steps import offer_steps, quote_steps
from lanescore.rating import NoPrice, RateBreak, Tariff


def tariff(minimum=6500):
    return Tariff("C1", (RateBreak(0, 4000), RateBreak(500, 3000)), minimum, 2, 1850, 10,
                  {"LIFTGATE": 7500})


def results(*args, **kwargs):
    return {step.name: step.result for step in quote_steps(*args, **kwargs)}


class QuoteStepTests(unittest.TestCase):
    def test_deficit_weight_by_hand(self):
        # 48 ft3 x 10 = 480 lb. At 4.80 x $40 = $192, but as 500 lb: 5 x $30 = $150.
        # Fuel 18.5 % of $150 = $27.75. Total 150 + 27.75 + 75 = $252.75.
        steps = quote_steps(tariff(), 300, 48, ["LIFTGATE"])
        self.assertEqual([(s.name, s.result) for s in steps], [
            ("Billable weight", "480 lb"), ("Linehaul", "150.00"), ("Fuel surcharge", "27.75"),
            ("Liftgate", "75.00"), ("Total", "252.75")])
        self.assertIn("declared heavier than 480 lb because that would cost 192.00",
                      steps[1].working)

    def test_minimum_charge_has_its_own_step(self):
        shown = results(tariff(), 100, 1)
        self.assertEqual((shown["Linehaul"], shown["Minimum charge"]), ("40.00", "65.00"))
        self.assertEqual(shown["Total"], "77.03")  # 65 + 18.5 % = 77.025, half up
        self.assertNotIn("Minimum charge", results(tariff(minimum=0), 100, 1))

    def test_exact_break_declares_nothing_extra(self):
        self.assertNotIn("declared", quote_steps(tariff(), 500, 1)[1].working)

    def test_fuel_says_where_its_rate_came_from(self):
        self.assertIn("fixed rate", quote_steps(tariff(), 500, 1)[2].working)
        weekly = replace(tariff(), fuel_bp=2025, diesel=("2025-03-03", 3859))
        fuel = quote_steps(weekly, 500, 1)[2]
        self.assertEqual(fuel.working, "20.25 % of 150.00; the fuel table's rate for diesel "
                                       "at 3.859 USD in the week of 2025-03-03")
        self.assertEqual(fuel.result, "30.38")  # 30.375, half up

    def test_service_without_a_price(self):
        with self.assertRaises(NoPrice):
            quote_steps(tariff(), 100, 1, ["INSIDE"])


class OfferStepTests(unittest.TestCase):
    BASE = BaseTariff({"70": (RateBreak(0, 9000), RateBreak(500, 7000)),
                       "100": (RateBreak(0, 12000),)}, 18000)

    def steps(self, offer, weight, volume):
        return [(s.name, s.result) for s in offer_steps(self.BASE, offer, weight, volume)]

    def test_discount_by_hand(self):
        # 450 lb in 30 ft3 = 15 lb/ft3, class 70; 5 x $70 = $350 beats 4.5 x $90 = $405.
        # 72 % of $350 is $252, leaving $98.00.
        self.assertEqual(self.steps(DiscountOffer("C1", 7200, 9500), 450, 30), [
            ("Density", "15.00 lb/ft3"), ("Class", "70"), ("Gross charge", "350.00"),
            ("Discount", "-252.00"), ("Linehaul", "98.00")])

    def test_fak_and_both_minimums(self):
        # 100 lb in 12 ft3 = 8.33 lb/ft3, class 100, rated 70 by the FAK rule;
        # 1 x $90 is raised to the $180 base minimum; 70 % off leaves $54, below $95.
        offer = DiscountOffer("C1", 7000, 9500, "70", "100")
        steps = offer_steps(self.BASE, offer, 100, 12)
        self.assertEqual([(s.name, s.result) for s in steps], [
            ("Density", "8.33 lb/ft3"), ("Class", "100"), ("FAK", "70"),
            ("Gross charge", "180.00"), ("Discount", "-126.00"), ("Absolute minimum", "95.00"),
            ("Linehaul", "95.00")])
        self.assertIn("the base minimum charge", steps[3].working)


if __name__ == "__main__":
    unittest.main()
