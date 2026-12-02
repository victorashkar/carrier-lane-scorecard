import itertools
import random
import unittest

from lanescore.flow import FlowNetwork


def assignment_network(costs, capacity):
    """One unit per lane; costs[lane][carrier]; capacity[carrier]."""
    network = FlowNetwork()
    arcs = {}
    for lane, row in enumerate(costs):
        network.add_arc("source", ("lane", lane), 1, 0)
        for carrier, cost in enumerate(row):
            arcs[lane, carrier] = network.add_arc(("lane", lane), ("carrier", carrier), 1, cost)
    for carrier, room in enumerate(capacity):
        network.add_arc(("carrier", carrier), "sink", room, 0)
    return network, arcs


class FlowTests(unittest.TestCase):
    def test_takes_back_a_greedy_first_choice(self):
        # Lane 0 is cheapest with A, but lane 1 needs A far more: 10 + 2 beats 1 + 100.
        network, arcs = assignment_network([[1, 10], [2, 100]], [1, 1])
        self.assertEqual(network.send("source", "sink", 2), (2, 12))
        self.assertEqual([network.flow_on(arcs[lane, 0]) for lane in (0, 1)], [0, 1])

    def test_sends_what_fits_when_capacity_is_short(self):
        network, _ = assignment_network([[5], [7], [3]], [2])
        self.assertEqual(network.send("source", "sink", 3), (2, 8))

    def test_split_volume_on_one_arc(self):
        network = FlowNetwork()
        cheap = network.add_arc("s", "t", 4, 3)
        dear = network.add_arc("s", "t", 10, 5)
        self.assertEqual(network.send("s", "t", 6), (6, 4 * 3 + 2 * 5))
        self.assertEqual((network.flow_on(cheap), network.flow_on(dear)), (4, 2))

    def test_matches_trying_every_assignment(self):
        rng = random.Random(3)
        for _ in range(60):
            lanes, carriers = rng.randint(1, 5), rng.randint(1, 3)
            costs = [[rng.randint(1, 50) for _ in range(carriers)] for _ in range(lanes)]
            capacity = [rng.randint(0, 3) for _ in range(carriers)]
            network, _ = assignment_network(costs, capacity)
            sent, cost = network.send("source", "sink", lanes)
            best = None
            for choice in itertools.product(range(-1, carriers), repeat=lanes):
                used = [choice.count(c) for c in range(carriers)]
                served = lanes - choice.count(-1)
                if served != sent or any(u > room for u, room in zip(used, capacity)):
                    continue
                total = sum(costs[lane][c] for lane, c in enumerate(choice) if c >= 0)
                best = total if best is None else min(best, total)
            self.assertEqual(sent, min(lanes, sum(capacity)))
            self.assertEqual(cost, best, (costs, capacity))

    def test_negative_capacity_is_refused(self):
        with self.assertRaises(ValueError):
            FlowNetwork().add_arc("a", "b", -1, 0)


if __name__ == "__main__":
    unittest.main()
