import random
import unittest

from lanescore.stats import blended_rate, fisher_exact, wilson_interval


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


class FisherTests(unittest.TestCase):
    def test_tea_tasting_by_hand(self):
        # 3 of 4 against 1 of 4. Of the comb(8, 4) = 70 ways to share 4 events, 16 give
        # 3:1, 16 give 1:3, 1 gives 4:0 and 1 gives 0:4; 36 ways give 2:2 and are more
        # likely than what was seen. p = 34 / 70.
        self.assertAlmostEqual(fisher_exact(3, 4, 1, 4), 34 / 70)

    def test_identical_groups_are_not_a_difference(self):
        self.assertAlmostEqual(fisher_exact(5, 20, 5, 20), 1.0)
        self.assertEqual(fisher_exact(0, 10, 0, 7), 1.0)
        self.assertEqual(fisher_exact(0, 0, 3, 7), 1.0)

    def test_large_clear_difference(self):
        self.assertLess(fisher_exact(30, 100, 5, 100), 0.0001)
        self.assertEqual(fisher_exact(1, 9, 8, 9), fisher_exact(8, 9, 1, 9))

    def test_rejects_impossible_counts(self):
        with self.assertRaises(ValueError):
            fisher_exact(5, 4, 0, 4)

    def test_rejects_equal_rates_about_5_percent_of_the_time_or_less(self):
        rng = random.Random(9)
        trials, rejected = 400, 0
        for _ in range(trials):
            a = sum(rng.random() < 0.2 for _ in range(30))
            b = sum(rng.random() < 0.2 for _ in range(25))
            rejected += fisher_exact(a, 30, b, 25) < 0.05
        self.assertLessEqual(rejected / trials, 0.06)
