import random
import unittest
from itertools import permutations

from lanescore.exact_stops import shortest_total_km
from lanescore.stops import Stop, Truck, plan, route_km, total_km
from tests.test_stops import random_stops


class ExactTests(unittest.TestCase):
    def test_matches_trying_every_order_with_one_truck(self):
        rng = random.Random(2)
        roomy = Truck(capacity_lb=10 ** 9, shift_min=10 ** 9)
        for _ in range(5):
            stops = random_stops(rng, 6)
            best = min(route_km(order) for order in permutations(stops))
            self.assertAlmostEqual(shortest_total_km(stops, roomy), best)

    def test_fast_plan_is_never_shorter_than_the_exact_one(self):
        rng = random.Random(3)
        truck = Truck(capacity_lb=6000)
        for _ in range(10):
            stops = random_stops(rng, 7)
            self.assertGreaterEqual(total_km(plan(stops, truck)) + 1e-9,
                                    shortest_total_km(stops, truck))

    def test_capacity_forces_separate_trips(self):
        stops = [Stop("A", 10, 0, 7000, 5), Stop("B", 10, 0, 7000, 5)]
        self.assertEqual(shortest_total_km(stops, Truck()), 40)

    def test_size_limit(self):
        with self.assertRaises(ValueError):
            shortest_total_km(random_stops(random.Random(1), 11), Truck())


if __name__ == "__main__":
    unittest.main()
