import random
import unittest

from lanescore.award import (
    LaneDemand, by_regret, cheapest, demands_from, lane_by_lane, limits_for,
    most_for_one_carrier, weekly_capacity, weeks_of_history)
from lanescore.compare import LaneComparison, Option
from tests.helpers import add_shipment, make_db

# Two lanes that both want carrier A, which can take only 10 shipments.
#   lane 1: 10 shipments, A $100, B $130   (losing A costs $30 each)
#   lane 2: 10 shipments, A $100, B $110   (losing A costs $10 each)
TWO_LANES = [LaneDemand("X", "Y1", 10, {"A": 10000, "B": 13000}),
             LaneDemand("X", "Y2", 10, {"A": 10000, "B": 11000})]


def random_demands(rng):
    carriers = ["A", "B", "C", "D"]
    return [LaneDemand("O", f"D{n}", rng.randint(1, 30),
                       {c: rng.randint(50, 200) for c in rng.sample(carriers, rng.randint(1, 4))})
            for n in range(rng.randint(1, 8))]


class HandCheckedTests(unittest.TestCase):
    def test_lane_by_lane_ignores_the_limit(self):
        award = lane_by_lane(TWO_LANES)
        self.assertEqual(award.load(), {"A": 20})
        self.assertEqual(award.cost_cents(TWO_LANES), 20 * 10000)

    def test_carrier_goes_where_losing_it_costs_most(self):
        for method in (by_regret, cheapest):
            with self.subTest(method.__name__):
                award = method(TWO_LANES, {"A": 10})
                self.assertEqual(award.shipments, {("X", "Y1"): {"A": 10},
                                                   ("X", "Y2"): {"B": 10}})
                # 10 x $100 + 10 x $110
                self.assertEqual(award.cost_cents(TWO_LANES), 210000)

    def test_regret_can_miss_the_cheapest_award(self):
        # A and B take one shipment each; C has no limit. Regret first gives lane 2
        # to A ($50 at stake), then lane 3 must take B at $60 and lane 1 falls to C:
        # $30 + $60 + $50 = $140. Lane 1 to B, 2 to C, 3 to A: $10 + $80 + $20 = $110.
        demands = [LaneDemand("X", "Y1", 1, {"B": 1000, "A": 3000, "C": 5000}),
                   LaneDemand("X", "Y2", 1, {"A": 3000, "C": 8000}),
                   LaneDemand("X", "Y3", 1, {"A": 2000, "B": 6000})]
        limits = {"A": 1, "B": 1}
        regret = by_regret(demands, limits)
        self.assertEqual(regret.shipments, {("X", "Y1"): {"C": 1}, ("X", "Y2"): {"A": 1},
                                            ("X", "Y3"): {"B": 1}})
        self.assertEqual(regret.cost_cents(demands), 14000)
        self.assertEqual(cheapest(demands, limits).cost_cents(demands), 11000)

    def test_backup_share_is_rounded_in_favour_of_the_backup(self):
        lane = LaneDemand("X", "Y", 7, {"A": 100, "B": 200})
        self.assertEqual(most_for_one_carrier(lane, 0.10), 6)
        self.assertEqual(lane_by_lane([lane], 0.10).shipments[("X", "Y")], {"A": 6, "B": 1})
        alone = LaneDemand("X", "Y", 7, {"A": 100})
        self.assertEqual(most_for_one_carrier(alone, 0.5), 7)

    def test_short_capacity_leaves_shipments_unassigned(self):
        for method in (by_regret, cheapest):
            with self.subTest(method.__name__):
                award = method(TWO_LANES, {"A": 5, "B": 5})
                self.assertEqual(sum(award.unassigned.values()), 10)
                self.assertEqual(award.load(), {"A": 5, "B": 5})

    def test_weekly_limits_become_whole_shipments(self):
        self.assertEqual(limits_for({"A": 3, "B": 0}, 52.0 / 7 * 3), {"A": 66, "B": 0})

    def test_demands_take_rounded_risk_costs(self):
        comparison = LaneComparison("X", "Y", 9, 8, (Option("A", 100.0, 0.1, 115.5),), {})
        self.assertEqual(demands_from([comparison, LaneComparison("X", "Z", 2, 0, (), {})]),
                         [LaneDemand("X", "Y", 9, {"A": 116})])

    def test_capacity_and_period_come_from_the_database(self):
        connection = make_db()
        self.addCleanup(connection.close)
        self.assertEqual(weeks_of_history(connection, "2025-12-31"), 0.0)
        connection.execute("INSERT INTO capacity VALUES ('C1', 12)")
        add_shipment(connection, "S1", shipped="2025-03-03", promised="2025-03-06")
        add_shipment(connection, "S2", shipped="2025-03-17", promised="2025-03-20",
                     delivered="2025-03-20")
        self.assertEqual(weekly_capacity(connection), {"C1": 12})
        self.assertEqual(weeks_of_history(connection, "2025-03-16"), 2.0)  # 3 to 16 March


class InvariantTests(unittest.TestCase):
    def test_every_award_keeps_the_rules(self):
        rng = random.Random(5)
        for _ in range(200):
            demands = random_demands(rng)
            limits = {c: rng.randint(0, 60) for c in "ABC"}  # D has no limit
            share = rng.choice([0.0, 0.1, 0.3])
            unlimited = lane_by_lane(demands, share).cost_cents(demands)
            costs = {}
            for method in (by_regret, cheapest):
                award = method(demands, limits, share)
                for carrier_id, count in award.load().items():
                    self.assertLessEqual(count, limits.get(carrier_id, count))
                for demand in demands:
                    split = award.shipments.get(demand.lane, {})
                    self.assertEqual(sum(split.values()) + award.unassigned.get(demand.lane, 0),
                                     demand.shipments)
                    for count in split.values():
                        self.assertLessEqual(count, most_for_one_carrier(demand, share))
                costs[method.__name__] = (sum(award.unassigned.values()),
                                          award.cost_cents(demands))
            # The cheapest award serves at least as many shipments, and when it serves
            # the same number it costs no more; with nothing left over it can never
            # beat the award that ignores the limits.
            self.assertLessEqual(costs["cheapest"][0], costs["by_regret"][0])
            if costs["cheapest"][0] == costs["by_regret"][0]:
                self.assertLessEqual(costs["cheapest"][1], costs["by_regret"][1])
            if costs["cheapest"][0] == 0:
                self.assertGreaterEqual(costs["cheapest"][1], unlimited)


if __name__ == "__main__":
    unittest.main()
