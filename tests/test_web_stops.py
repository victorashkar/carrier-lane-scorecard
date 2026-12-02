import csv
import io
import unittest

from tests.web_case import WebCase


class StopsPageTests(WebCase):
    sample_shipments = 100

    def test_every_stop_is_on_the_map_and_in_the_export_once(self):
        text = self.page("/stops/")
        self.assertEqual(text.count("<circle"), 40)
        rows = list(csv.DictReader(io.StringIO(self.page("/stops/export.csv"))))
        self.assertEqual(sorted(r["stop_id"] for r in rows), [f"T{n:02d}" for n in range(1, 41)])

    def test_schedule_keeps_every_window(self):
        rows = list(csv.DictReader(io.StringIO(self.page("/stops/export.csv"))))
        windowed = [r for r in rows if r["close_min"]]
        self.assertGreater(len(windowed), 5)
        for row in windowed:
            self.assertLessEqual(float(row["arrive_min"]), int(row["close_min"]))
            self.assertAlmostEqual(float(row["wait_min"]),
                                   max(0, int(row["open_min"]) - float(row["arrive_min"])),
                                   delta=0.06)
        self.assertIn("take deliveries only in a window", self.page("/stops/"))

    def test_smaller_truck_needs_more_routes(self):
        def routes(**query):
            rows = csv.DictReader(io.StringIO(self.page("/stops/export.csv", **query)))
            return len({r["route"] for r in rows})

        self.assertGreater(routes(capacity="4000"), routes(capacity="12000"))

    def test_impossible_and_wrong_input(self):
        self.assertIn("more than one truck carries (500 lb)",
                      self.page("/stops/", status=400, capacity="500"))
        self.assertIn("Speed: must be from 5 to 120", self.page("/stops/", status=400, speed="0"))


class UploadedStopsTests(WebCase):
    sample_shipments = 100
    HEADER = b"stop_id,x_km,y_km,weight_lb,service_min\n"

    def test_empty_bad_and_oversized_files(self):
        stops = self.workspace.stops
        stops.write_bytes(self.HEADER)
        self.assertIn("holds no stops", self.page("/stops/"))
        stops.write_bytes(self.HEADER + b"A,1,1,heavy,5\n")
        self.assertIn("line 2", self.page("/stops/", status=400))
        stops.write_bytes(self.HEADER + b"".join(b"S%d,1,1,10,5\n" % n for n in range(201)))
        self.assertIn("201 stops are more", self.page("/stops/", status=400))

    def test_one_stop_at_the_terminal(self):
        self.workspace.stops.write_bytes(self.HEADER + b"A,0,0,10,5\n")
        self.assertIn("1 route for 1 stop, 0.0 km", self.page("/stops/"))


class NoStopsFileTests(WebCase):
    def test_message(self):
        self.assertIn("no stops.csv yet", self.page("/stops/", status=400))


if __name__ == "__main__":
    unittest.main()
