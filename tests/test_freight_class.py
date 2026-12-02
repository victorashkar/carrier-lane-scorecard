import unittest
from fractions import Fraction

from lanescore.freight_class import (CLASSES, check_class, class_for_density, density,
                                     freight_class)


class FreightClassTests(unittest.TestCase):
    def test_hand_computed_classes(self):
        for weight, volume, expected in (
                (1000, 20, "50"),    # 50.0 lb/ft3
                (1000, 21, "55"),    # 47.6
                (900, 60, "70"),     # 15.0, on the boundary: the denser class
                (899, 60, "85"),     # 14.98
                (450, 45, "92.5"),   # 10.0
                (400, 50, "100"),    # 8.0
                (300, 60, "175"),    # 5.0
                (100, 120, "400"),   # 0.83
        ):
            with self.subTest(weight=weight, volume=volume):
                self.assertEqual(freight_class(weight, volume), expected)
        self.assertEqual(class_for_density(Fraction(50)), "50")
        self.assertEqual(class_for_density(Fraction(45, 2)), "65")

    def test_lighter_freight_never_gets_a_lower_class(self):
        ranks = [CLASSES.index(class_for_density(Fraction(tenths, 10)))
                 for tenths in range(600, 0, -1)]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(len(set(ranks)), len(CLASSES))

    def test_density_is_exact(self):
        self.assertEqual(density(45, 3), 15)
        with self.assertRaises(ValueError):
            density(10, 0)

    def test_check_class(self):
        self.assertEqual(check_class(" 92.5 "), "92.5")
        with self.assertRaisesRegex(ValueError, "not a freight class"):
            check_class("90")


if __name__ == "__main__":
    unittest.main()
