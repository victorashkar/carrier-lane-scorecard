import unittest

from lanescore.class_tariff import BaseTariff, DiscountOffer, class_linehaul
from lanescore.rating import NoPrice, RateBreak

# Class 70 and 100 on one lane: 0-499 lb and 500 lb and up. Minimum charge $180.
BASE = BaseTariff({
    "70": (RateBreak(0, 9000), RateBreak(500, 7000)),
    "100": (RateBreak(0, 12000), RateBreak(500, 9500)),
}, 18000)


class ClassLinehaulTests(unittest.TestCase):
    def test_hand_computed_discount(self):
        # 1,000 lb in 60 ft3 is 16.7 lb/ft3: class 70. 10 cwt x $70.00 = $700.00;
        # 72 % off leaves $196.00, above the $95 absolute minimum.
        price = class_linehaul(BASE, DiscountOffer("C1", 7200, 9500), 1000, 60)
        self.assertEqual((price.density_class, price.rated_class), ("70", "70"))
        self.assertEqual((price.gross_cents, price.discount_cents, price.linehaul_cents),
                         (70000, 50400, 19600))
        self.assertFalse(price.absolute_minimum_applied)

    def test_deficit_weight_in_the_base_tariff(self):
        # 450 lb, 30 ft3 (15 lb/ft3, class 70): 4.5 x $90 = $405 against 5 x $70 = $350.
        price = class_linehaul(BASE, DiscountOffer("C1", 0, 0), 450, 30)
        self.assertEqual((price.rated_lb, price.gross_cents), (500, 35000))

    def test_base_minimum_then_absolute_minimum(self):
        # 100 lb, class 70: 1 x $90 = $90, raised to the $180 base minimum;
        # 70 % off is $54, raised to the $95 absolute minimum.
        price = class_linehaul(BASE, DiscountOffer("C1", 7000, 9500), 100, 6)
        self.assertEqual((price.gross_cents, price.discount_cents), (18000, 12600))
        self.assertEqual(price.linehaul_cents, 9500)
        self.assertTrue(price.absolute_minimum_applied)

    def test_fak_rates_a_range_of_classes_as_one(self):
        # 1,000 lb in 120 ft3 is 8.3 lb/ft3: class 100. FAK 70 up to class 100.
        offer = DiscountOffer("C1", 0, 0, fak_class="70", fak_up_to="100")
        price = class_linehaul(BASE, offer, 1000, 120)
        self.assertEqual((price.density_class, price.rated_class), ("100", "70"))
        self.assertEqual(price.gross_cents, 70000)
        # A FAK that stops at class 85 leaves class 100 alone.
        narrow = DiscountOffer("C1", 0, 0, fak_class="70", fak_up_to="85")
        self.assertEqual(class_linehaul(BASE, narrow, 1000, 120).gross_cents, 95000)

    def test_bigger_discount_never_costs_more(self):
        charges = [class_linehaul(BASE, DiscountOffer("C1", bp, 9500), weight, volume)
                   .linehaul_cents
                   for weight, volume in ((80, 5), (600, 40), (3000, 150))
                   for bp in range(0, 10001, 500)]
        for start in range(0, len(charges), 21):
            run = charges[start:start + 21]
            self.assertEqual(run, sorted(run, reverse=True))

    def test_class_without_rates(self):
        with self.assertRaisesRegex(NoPrice, "class 400"):
            class_linehaul(BASE, DiscountOffer("C1", 7000, 9500), 50, 100)


if __name__ == "__main__":
    unittest.main()
