import csv
import io
import unittest

from tests.web_case import WebCase


class ScorecardPageTests(WebCase):
    sample_shipments = 1000

    def rows(self, **query):
        return list(csv.DictReader(io.StringIO(self.page("/scorecard/export.csv", **query))))

    def test_all_carriers_from_best_to_worst(self):
        totals = [float(r["score"]) for r in self.rows()]
        self.assertEqual(len(totals), 8)
        self.assertEqual(totals, sorted(totals, reverse=True))
        self.assertIn("<svg", self.page("/scorecard/"))

    def test_only_price_counts_when_it_has_all_the_weight(self):
        rows = self.rows(transit="0", in_full="0", billing="0", price="100")
        for row in rows:
            self.assertAlmostEqual(float(row["score"]), float(row["price_points"]))
        prices = [float(r["price"]) for r in rows]
        self.assertEqual(prices, sorted(prices))

    def test_wrong_weights(self):
        self.assertIn("Weight of Price index: must be from 0 to 100",
                      self.page("/scorecard/", status=400, price="101"))
        self.assertIn("At least one weight", self.page(
            "/scorecard/", status=400, transit="0", in_full="0", billing="0", price="0"))

    def test_date_before_any_shipment_leaves_billing_only(self):
        row = self.rows(as_of="2020-01-01")[0]
        self.assertEqual((row["transit"], row["in_full"], row["price"]), ("", "", ""))


if __name__ == "__main__":
    unittest.main()
