import unittest

from lanescore.compare import LaneComparison, Option
from lanescore.lane_guides import lane_guides, spot_cost


class FixedAcceptance:
    def __init__(self, shares):
        self.shares = shares

    def rate(self, carrier_id, origin, dest):
        return self.shares[carrier_id]


LANE = LaneComparison("CHI", "DAL", 40, 40, (
    Option("A", 28000, 0.2, 30000), Option("B", 29000, 0.2, 31000)), {})


class LaneGuideTests(unittest.TestCase):
    def test_spot_is_the_lowest_risk_cost_plus_the_premium(self):
        self.assertAlmostEqual(spot_cost(LANE.options, 3000), 39000)

    def test_a_refusing_first_choice_is_moved_down(self):
        # A: 300 + 40 / 0.5 = 380; B: 310 + 40 / 0.95 = 352.11.
        guide, = lane_guides([LANE], FixedAcceptance({"A": 0.5, "B": 0.95}), 4000, 3000)
        self.assertEqual([c.carrier_id for c in guide.usual.order], ["A", "B"])
        self.assertEqual([c.carrier_id for c in guide.best.order], ["B", "A"])
        self.assertEqual(guide.reason,
                         "A has the lowest risk cost, $300.00, but accepts only 50%; with "
                         "$40.00 per refusal that is $380.00 a load, against $352.11 for B, "
                         "which accepts 95% of tenders")
        # Spot $390 takes 0.025 of the loads either way.
        # Usual: 150 + 20 refusals + 147.25 + 1 + 9.75 = 328.00
        # Best:  294.50 + 2 refusals + 7.50 + 1 + 9.75 = 314.75
        self.assertAlmostEqual(guide.usual.expected_cost_cents(), 32800)
        self.assertAlmostEqual(guide.best.expected_cost_cents(), 31475)
        self.assertAlmostEqual(guide.saving_cents, 1325)

    def test_same_first_choice(self):
        guide, = lane_guides([LANE], FixedAcceptance({"A": 0.9, "B": 0.9}), 4000, 3000)
        self.assertEqual(guide.reason, "A first either way: lowest risk cost, "
                                       "accepts 90% of tenders")
        self.assertAlmostEqual(guide.saving_cents, 0)

    def test_backups_in_another_order(self):
        lane = LaneComparison("CHI", "DAL", 40, 40, LANE.options + (
            Option("C", 28000, 0.2, 30500),), {})
        guide, = lane_guides([lane], FixedAcceptance({"A": 0.99, "B": 0.95, "C": 0.3}),
                             4000, 3000)
        # C: 305 + 40 / 0.3 = 438.33, more than spot 390 + 40, so it is dropped.
        self.assertEqual([c.carrier_id for c in guide.usual.order], ["A", "C", "B"])
        self.assertEqual([c.carrier_id for c in guide.best.order], ["A", "B"])
        self.assertTrue(guide.reason.endswith("; the backups are asked in another order"))

    def test_lane_without_options_is_skipped(self):
        empty = LaneComparison("CHI", "SEA", 3, 0, (), {"C1": "prices only 0 of 3 shipments"})
        self.assertEqual(lane_guides([empty], FixedAcceptance({}), 4000, 3000), [])


if __name__ == "__main__":
    unittest.main()
