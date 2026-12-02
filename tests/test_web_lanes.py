import csv
import io
import unittest

from lanescore.web.charts import spread
from tests.web_case import WebCase


class LanePageTests(WebCase):
    sample_shipments = 2000

    def test_list_links_to_every_lane(self):
        text = self.page("/lanes/", late_cost="99.50")
        self.assertEqual(text.count('href="/lanes/'), 40 + 2)  # plus menu and CSV
        self.assertIn("late_cost=99.5", text)

    def test_detail_explains_and_draws(self):
        text = self.page("/lanes/CHI/DAL")
        self.assertIn("has the lowest risk cost", text)
        self.assertIn("would come up by chance", text)
        self.assertRegex(text, r"\d+ of \d+</td>\s*<td class=\"num\">\d+\.\d%</td>")
        self.assertEqual(text.count("<svg"), 2)

    def test_late_cost_changes_the_export(self):
        def primaries(**query):
            text = self.page("/lanes/export.csv", **query)
            return [r["primary"] for r in csv.DictReader(io.StringIO(text))]

        free, dear = primaries(late_cost="0"), primaries(late_cost="5000")
        self.assertEqual(len(free), 40)
        self.assertNotEqual(free, dear)

    def test_cautious_rates_are_higher(self):
        def rate(method):
            text = self.page("/lanes/export.csv", method=method)
            return {r["origin"] + r["dest"]: float(r["late_rate"])
                    for r in csv.DictReader(io.StringIO(text))}

        blended, cautious = rate("blended"), rate("cautious")
        self.assertGreater(sum(cautious.values()), sum(blended.values()))
        self.assertNotEqual(rate("recent"), blended)
        self.assertIn("<option selected>recent</option>", self.page("/lanes/", method="recent"))
        self.assertIn("Late rate: &#39;bold&#39;", self.page("/lanes/", status=400, method="bold"))

    def test_wrong_input_names_the_field(self):
        for query, message in (
                ({"late_cost": "cheap"}, "Cost of a late delivery: &#39;cheap&#39;"),
                ({"late_cost": "-1"}, "must be from 0 to 10000.00"),
                ({"cost_per_day": "1e9"}, "Cost per day late: must be from 0"),
                ({"late_cost": "NaN"}, "is not an amount"),
                ({"prior_weight": "2.5"}, "Blending weight")):
            with self.subTest(query):
                self.assertIn(message, self.page("/lanes/", status=400, **query))

    def test_unknown_lane_and_date_before_any_shipment(self):
        self.assertIn("no shipments on lane AAA-BBB",
                      self.page("/lanes/AAA/BBB", status=400))
        self.assertIn("No shipments were shipped by 2020-01-01",
                      self.page("/lanes/", as_of="2020-01-01"))

    def test_late_cost_of_zero_still_draws(self):
        self.assertIn("<svg", self.page("/lanes/CHI/DAL", late_cost="0"))


class LabelTests(unittest.TestCase):
    def test_labels_that_would_overlap_are_moved_apart(self):
        self.assertEqual(spread([100, 10, 102], 14), [100, 10, 114])


if __name__ == "__main__":
    unittest.main()
