import csv
import io
from contextlib import closing

from tests.web_case import WebCase


class AwardPageTests(WebCase):
    sample_shipments = 2000

    def test_page_compares_three_awards_and_explains_lanes(self):
        text = self.page("/award/")
        for method in ("lane by lane", "regret", "cheapest"):
            self.assertIn(f"<td>{method}</td>", text)
        self.assertIn("is full;", text)
        self.assertIn("<svg", text)
        self.assertIn("synthetic", text)

    def test_export_keeps_every_limit_and_every_shipment(self):
        rows = list(csv.DictReader(io.StringIO(self.page("/award/export.csv", capacity="80"))))
        self.assertEqual(sum(int(r["shipments"]) for r in rows), 2000)
        with closing(self.workspace.connect()) as connection:
            weekly = dict(connection.execute("SELECT * FROM capacity").fetchall())
        awarded = {}
        for r in rows:
            if r["carrier_id"]:
                awarded[r["carrier_id"]] = awarded.get(r["carrier_id"], 0) + int(r["shipments"])
        for carrier_id, count in awarded.items():
            self.assertLessEqual(count, weekly[carrier_id] * 0.8 * 52.2)

    def test_backup_share_splits_lanes(self):
        rows = list(csv.DictReader(io.StringIO(
            self.page("/award/export.csv", backup_share="20", capacity="1000"))))
        alone = [r for r in rows if "only carrier" in r["reason"]]
        self.assertEqual([r for r in rows if "20% is kept" not in r["reason"]], alone)
        self.assertEqual(len(rows), 40 * 2 - len(alone))

    def test_short_capacity_leaves_freight_unassigned(self):
        text = self.page("/award/", capacity="10")
        self.assertIn("have no carrier with room left", text)
        lane_by_lane, regret = text.split("<td>lane by lane</td>")[1].split("<td>regret</td>")
        self.assertRegex(lane_by_lane, r"\d+ more served")  # it ignores the limits
        self.assertNotIn("served", regret.split("</tr>")[0])

    def test_wrong_input_names_the_field(self):
        for query, message in (({"backup_share": "60"}, "Share kept for a second carrier"),
                               ({"capacity": "lots"}, "Capacity: &#39;lots&#39;"),
                               ({"award": "random"}, "Award to list"),
                               ({"late_cost": "-3"}, "Cost of a late delivery")):
            with self.subTest(query):
                self.assertIn(message, self.page("/award/", status=400, **query))


class AwardWithoutCapacityTests(WebCase):
    sample_shipments = 500

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.workspace.folder / "capacity.csv").unlink()
        cls.workspace.rebuild()

    def test_missing_capacity_file_is_explained(self):
        text = self.page("/award/")
        self.assertIn("No capacity.csv is loaded", text)
        self.assertIn("<td>none</td>", text.replace('<td class="num">none</td>', "<td>none</td>"))


class AwardWithoutDataTests(WebCase):
    def test_asks_for_data_first(self):
        self.assertIn("No data is loaded yet", self.page("/award/", status=400))
