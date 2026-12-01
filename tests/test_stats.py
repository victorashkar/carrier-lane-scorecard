import random
import unittest

from lanescore.stats import blended_rate, wilson_interval


class WilsonTests(unittest.TestCase):
    def test_hand_worked_value(self):
        # Centre (0.8 + 0.19208) / 1.38416, margin from the published formula.
        low, high = wilson_interval(8, 10)
        self.assertAlmostEqual(low, 0.4902, places=4)
        self.assertAlmostEqual(high, 0.9433, places=4)

    def test_extremes_stay_in_range(self):
        low, high = wilson_interval(5, 5)
        self.assertEqual(high, 1.0)
        self.assertGreater(low, 0.5)
        self.assertEqual(wilson_interval(0, 5)[0], 0.0)

    def test_covers_the_true_rate_about_95_percent_of_the_time(self):
        rng = random.Random(11)
        covered = 0
        for _ in range(2000):
            hits = sum(rng.random() < 0.85 for _ in range(60))
            low, high = wilson_interval(hits, 60)
            covered += low <= 0.85 <= high
        self.assertGreater(covered / 2000, 0.93)
        self.assertLess(covered / 2000, 0.98)

    def test_invalid_counts(self):
        for successes, total in ((0, 0), (3, 2), (-1, 2)):
            with self.assertRaises(ValueError):
                wilson_interval(successes, total)


class BlendTests(unittest.TestCase):
    def test_no_data_gives_the_prior(self):
        self.assertEqual(blended_rate(0, 0, 0.2, 10), 0.2)
        self.assertEqual(blended_rate(0, 0, 0.2, 0), 0.2)

    def test_equal_weights_give_the_midpoint(self):
        self.assertAlmostEqual(blended_rate(4, 10, 0.2, 10), 0.3)

    def test_much_data_overrules_the_prior(self):
        self.assertAlmostEqual(blended_rate(4000, 10000, 0.1, 10), 0.4, places=3)


if __name__ == "__main__":
    unittest.main()
