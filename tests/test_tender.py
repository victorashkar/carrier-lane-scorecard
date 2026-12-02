import random
import unittest
from itertools import permutations

from lanescore.tender import Candidate, Guide, by_cost, by_effective_cost, effective_cost

CHEAP = Candidate("A", 30000, 0.5)    # $300, accepts half the tenders
STEADY = Candidate("B", 31000, 0.95)  # $310, accepts almost all


class GuideTests(unittest.TestCase):
    def test_hand_computed_expected_cost(self):
        # A first: 0.5 x 300 + 0.5 x 40 refusal, then B gets 0.5 x 0.95 of the loads
        # at 310 and refuses 0.5 x 0.05; spot takes 0.025 at 500.
        guide = Guide((CHEAP, STEADY), 4000, 50000)
        self.assertEqual([(c, round(s, 4)) for c, s in guide.shares()],
                         [("A", 0.5), ("B", 0.475), ("SPOT", 0.025)])
        self.assertAlmostEqual(guide.expected_refusals(), 0.525)
        # 15000 + 14725 + 1250 + 0.525 x 4000 = 33075
        self.assertAlmostEqual(guide.expected_cost_cents(), 33075)
        # B first: 0.95 x 310 + 0.05 x 40, then A 0.025 at 300, spot 0.025 at 500.
        self.assertAlmostEqual(Guide((STEADY, CHEAP), 4000, 50000).expected_cost_cents(),
                               29450 + 200 + 750 + 100 + 1250)

    def test_refusals_change_the_first_choice(self):
        # Effective cost: A 300 + 40 / 0.5 = 380, B 310 + 40 / 0.95 = 352.11.
        self.assertAlmostEqual(effective_cost(CHEAP, 4000), 38000)
        self.assertEqual([c.carrier_id for c in by_cost([CHEAP, STEADY], 4000, 50000).order],
                         ["A", "B"])
        self.assertEqual(
            [c.carrier_id for c in by_effective_cost([CHEAP, STEADY], 4000, 50000).order],
            ["B", "A"])
        # Free refusals: the order is by cost again.
        self.assertEqual(
            [c.carrier_id for c in by_effective_cost([CHEAP, STEADY], 0, 50000).order],
            ["A", "B"])

    def test_carrier_not_worth_asking_is_left_out(self):
        rare = Candidate("R", 20000, 0.05)  # 200 + 40 / 0.05 = 1000 > spot 500 + 40
        guide = by_effective_cost([rare, STEADY], 4000, 50000)
        self.assertEqual([c.carrier_id for c in guide.order], ["B"])
        self.assertEqual(by_effective_cost([Candidate("Z", 100, 0.0)], 4000, 50000).order, ())

    def test_no_order_or_subset_is_cheaper(self):
        rng = random.Random(3)
        for _ in range(200):
            candidates = [Candidate(f"C{n}", rng.uniform(200, 500) * 100, rng.uniform(0, 1))
                          for n in range(rng.randint(1, 4))]
            refusal, spot = rng.uniform(0, 100) * 100, rng.uniform(300, 700) * 100
            best = by_effective_cost(candidates, refusal, spot).expected_cost_cents()
            for size in range(len(candidates) + 1):
                for order in permutations(candidates, size):
                    cost = Guide(order, refusal, spot).expected_cost_cents()
                    self.assertLessEqual(best, cost + 1e-6)
            self.assertLessEqual(best, by_cost(candidates, refusal, spot).expected_cost_cents()
                                 + 1e-6)


if __name__ == "__main__":
    unittest.main()
