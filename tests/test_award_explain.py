import unittest

from lanescore.award import LaneDemand, by_regret, cheapest, lane_by_lane
from lanescore.award_explain import capacity_value, lane_rows
from tests.test_award import TWO_LANES


class LaneRowTests(unittest.TestCase):
    def test_full_carrier_is_named_with_the_extra_cost(self):
        rows = lane_rows(cheapest(TWO_LANES, {"A": 10}), TWO_LANES, {"A": 10}, 0.0)
        self.assertEqual([r.reason for r in rows], [
            "all to A, the lowest risk cost",
            "A is full; 10 went to B at $10.00 more each"])
        self.assertEqual([(r.risk_cost_cents, r.above_best_cents) for r in rows],
                         [(100000, 0), (110000, 10000)])

    def test_backup_share_is_given_as_the_reason(self):
        lane = [LaneDemand("X", "Y", 20, {"A": 100, "B": 350})]
        row, = lane_rows(lane_by_lane(lane, 0.25), lane, {}, 0.25)
        self.assertEqual(row.split, {"A": 15, "B": 5})
        self.assertEqual(row.reason,
                         "25% is kept for a second carrier; 5 went to B at $2.50 more each")

    def test_lane_with_one_carrier_cannot_keep_a_share(self):
        lane = [LaneDemand("X", "Y", 9, {"A": 100})]
        row, = lane_rows(cheapest(lane, {}, 0.3), lane, {}, 0.3)
        self.assertEqual(row.reason, "all to A, the only carrier that qualifies")

    def test_unassigned_shipments_are_counted(self):
        # A's 5 go to lane 1; then both lanes can only use B, and the larger lane is first.
        limits = {"A": 5, "B": 5}
        first, second = lane_rows(by_regret(TWO_LANES, limits), TWO_LANES, limits, 0.0)
        self.assertEqual((first.split, first.unassigned), ({"A": 5}, 5))
        self.assertEqual(first.reason, "5 have no carrier with room left")
        self.assertEqual(second.reason, "A is full; 5 went to B at $10.00 more each; "
                                        "5 have no carrier with room left")


class CapacityValueTests(unittest.TestCase):
    def test_one_more_shipment_a_week_moves_one_from_the_dearer_carrier(self):
        # Over one week, one more shipment for A takes one off B on lane 2: $10 saved.
        self.assertEqual(capacity_value(TWO_LANES, {"A": 10, "B": 50}, 0.0, 1.0), {"A": 1000})
        # Over three weeks it is three more shipments.
        self.assertEqual(capacity_value(TWO_LANES, {"A": 10}, 0.0, 3.0), {"A": 3000})

    def test_no_value_while_freight_is_left_over(self):
        self.assertEqual(capacity_value(TWO_LANES, {"A": 5, "B": 5}, 0.0, 1.0), {})


if __name__ == "__main__":
    unittest.main()
