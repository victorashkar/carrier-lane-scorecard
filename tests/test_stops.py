import random
import tempfile
import unittest
from pathlib import Path

from lanescore.stops import (
    Stop, Truck, fits, nearest_stop_routes, plan, read_stops, route_km, route_minutes,
    savings_routes, total_km, two_opt,
)


def random_stops(rng, count):
    return [Stop(f"T{n}", rng.uniform(-40, 40), rng.uniform(-40, 40),
                 rng.randint(100, 3000), rng.randint(10, 30)) for n in range(count)]


class RouteMathTests(unittest.TestCase):
    def test_distance_and_time_of_a_triangle(self):
        route = [Stop("A", 3, 0, 100, 10), Stop("B", 3, 4, 100, 20)]
        self.assertEqual(route_km(route), 12)  # 3 + 4 + 5
        self.assertEqual(route_minutes(route, Truck(speed_kmh=60)), 42)

    def test_two_opt_removes_a_crossing(self):
        a, b, c, d = (Stop(n, x, y, 1, 1) for n, x, y in
                      (("A", 0, 10), ("B", 10, 10), ("C", 10, 0), ("D", 5, 0)))
        crossed = [a, c, b, d]
        fixed = two_opt(crossed)
        self.assertLess(route_km(fixed), route_km(crossed))
        self.assertAlmostEqual(route_km(fixed), 40)


class PlanTests(unittest.TestCase):
    def test_neighbours_share_a_truck(self):
        stops = [Stop("A", 20, 0, 100, 10), Stop("B", 21, 0, 100, 10)]
        self.assertEqual(len(plan(stops)), 1)

    def test_weight_limit_splits_them(self):
        stops = [Stop("A", 20, 0, 7000, 10), Stop("B", 21, 0, 7000, 10)]
        self.assertEqual(len(plan(stops)), 2)

    def test_shift_length_splits_them(self):
        stops = [Stop("A", 20, 0, 1, 250), Stop("B", 21, 0, 1, 250)]
        self.assertEqual(len(plan(stops)), 2)

    def test_impossible_stop_is_reported(self):
        with self.assertRaisesRegex(ValueError, "BIG"):
            plan([Stop("BIG", 1, 1, 99999, 10)])

    def test_stop_too_far_for_one_shift_is_reported_with_its_time(self):
        # 90 km out and back at 45 km/h is 240 minutes, plus 30 at the stop.
        with self.assertRaisesRegex(ValueError, "stop FAR needs 270 minutes"):
            plan([Stop("FAR", 90, 0, 1, 30)], Truck(shift_min=269))

    def test_no_stops(self):
        self.assertEqual(plan([]), [])

    def test_random_plans_visit_each_stop_once_within_limits(self):
        rng = random.Random(5)
        truck = Truck()
        for count in (1, 2, 10, 45):
            stops = random_stops(rng, count)
            routes = plan(stops, truck)
            visited = sorted(s.stop_id for route in routes for s in route)
            self.assertEqual(visited, sorted(s.stop_id for s in stops))
            self.assertTrue(all(fits(route, truck) for route in routes))
            self.assertLessEqual(total_km(routes), total_km(savings_routes(stops, truck)) + 1e-9)


class ReadStopsTests(unittest.TestCase):
    def read(self, *rows):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "stops.csv"
            path.write_text("\n".join(("stop_id,x_km,y_km,weight_lb,service_min",) + rows))
            return read_stops(path)

    def test_reads_rows(self):
        self.assertEqual(self.read("A,1.5,-2,300,10"), [Stop("A", 1.5, -2.0, 300, 10)])

    def test_bad_rows_name_the_line(self):
        for bad in ("A,1,1,10,5", "B,nan,1,10,5", "B,1,1,0,5", "B,1,1,10,-5", "B,1,1"):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "line 3"):
                self.read("A,1,1,10,5", bad)


class NearestStopTests(unittest.TestCase):
    def test_takes_the_closest_next_stop(self):
        # On a line at 1, -2 and 5 km: 1, then -2 (3 away, not 5), then 5.
        stops = [Stop("far", 5, 0, 100, 0), Stop("left", -2, 0, 100, 0),
                 Stop("near", 1, 0, 100, 0)]
        routes = nearest_stop_routes(stops, Truck())
        self.assertEqual([[s.stop_id for s in r] for r in routes], [["near", "left", "far"]])
        self.assertEqual(total_km(routes), 1 + 3 + 7 + 5)

    def test_weight_limit_opens_a_new_route_and_impossible_stop_is_refused(self):
        stops = [Stop("a", 1, 0, 60, 0), Stop("b", 2, 0, 60, 0)]
        self.assertEqual(len(nearest_stop_routes(stops, Truck(capacity_lb=100))), 2)
        with self.assertRaisesRegex(ValueError, "stop a weighs 60 lb"):
            nearest_stop_routes(stops, Truck(capacity_lb=50))


if __name__ == "__main__":
    unittest.main()
