import random
import tempfile
import unittest
from pathlib import Path

from lanescore.stops import (
    Stop, Truck, arrivals, fits, late_stops, nearest_stop_routes, plan, read_stops, route_km,
    route_minutes, savings_routes, total_km, two_opt,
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


class WindowTests(unittest.TestCase):
    """At 60 km/h a kilometre takes a minute. A opens at 30 and closes at 40;
    B closes at 25."""

    TRUCK = Truck(speed_kmh=60)
    A = Stop("A", 10, 0, 100, 10, open_min=30, close_min=40)
    B = Stop("B", 20, 0, 100, 5, close_min=25)

    def test_early_truck_waits(self):
        # A at 10, waits until 30, leaves at 40, back at 50.
        self.assertEqual(arrivals([self.A], self.TRUCK), ([10.0], 50.0))
        self.assertEqual(route_minutes([self.A], self.TRUCK), 50)

    def test_order_decides_whether_a_window_is_kept(self):
        # A then B: B is reached at 40 + 10 = 50, after it closes at 25.
        self.assertEqual(late_stops([self.A, self.B], self.TRUCK), [self.B])
        self.assertFalse(fits([self.A, self.B], self.TRUCK))
        # B then A: B at 20, leaves 25, A at 35 inside its window, back at 45 + 10 = 55.
        self.assertEqual(arrivals([self.B, self.A], self.TRUCK), ([20.0, 35.0], 55.0))
        self.assertTrue(fits([self.B, self.A], self.TRUCK))

    def test_planner_joins_them_in_the_order_that_works(self):
        route, = plan([self.A, self.B], self.TRUCK)
        self.assertEqual([s.stop_id for s in route], ["B", "A"])

    def test_two_opt_keeps_windows(self):
        # The crossing from RouteMathTests: uncrossed is 40 km instead of 50.3, but it
        # reaches C at minute 32 instead of 25.1, after C closes at 26.
        a, b, c, d = (Stop(n, x, y, 1, 1, close_min=26 if n == "C" else None)
                      for n, x, y in (("A", 0, 10), ("B", 10, 10), ("C", 10, 0), ("D", 5, 0)))
        kept = two_opt([a, c, b, d], self.TRUCK)
        self.assertEqual([s.stop_id for s in kept], ["A", "C", "B", "D"])
        self.assertAlmostEqual(route_km(two_opt([a, c, b, d], Truck(speed_kmh=1000))), 40)

    def test_stop_that_closes_too_early_is_named(self):
        with self.assertRaisesRegex(ValueError, "stop B closes at minute 25"):
            plan([Stop("B", 30, 0, 100, 5, close_min=25)], self.TRUCK)


class WindowFileTests(unittest.TestCase):
    def read(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "stops.csv"
        path.write_text(text, encoding="utf-8")
        return read_stops(path)

    def test_window_columns_are_optional_and_may_be_blank(self):
        header = "stop_id,x_km,y_km,weight_lb,service_min"
        self.assertIsNone(self.read(header + "\nA,1,1,100,10\n")[0].close_min)
        a, b = self.read(header + ",open_min,close_min\nA,1,1,100,10,60,180\nB,1,1,100,10,,\n")
        self.assertEqual((a.open_min, a.close_min), (60, 180))
        self.assertEqual((b.open_min, b.close_min), (0, None))

    def test_window_that_closes_before_it_opens(self):
        with self.assertRaisesRegex(ValueError, "line 2: a delivery window must not"):
            self.read("stop_id,x_km,y_km,weight_lb,service_min,open_min,close_min\n"
                      "A,1,1,100,10,180,60\n")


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
