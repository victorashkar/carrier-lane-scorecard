import csv
import io
import unittest

from tests.web_case import WebCase


class TenderPageTests(WebCase):
    sample_shipments = 2000

    def rows(self, **query):
        return list(csv.DictReader(io.StringIO(self.page("/tenders/export.csv", **query))))

    def test_counting_refusals_never_costs_more(self):
        rows = self.rows()
        self.assertGreater(len(rows), 30)
        for row in rows:
            self.assertGreaterEqual(float(row["saving_usd"]), 0)
            self.assertAlmostEqual(float(row["expected_usd_by_risk_cost"])
                                   - float(row["expected_usd_by_effective_cost"]),
                                   float(row["saving_usd"]), delta=0.011)
        self.assertTrue(any(r["by_risk_cost"].split(" > ")[0]
                            != r["by_effective_cost"].split(" > ")[0] for r in rows))
        text = self.page("/tenders/")
        self.assertIn("Share of tenders accepted", text)
        self.assertIn("<svg", text)

    def test_free_refusals_keep_the_usual_order(self):
        for row in self.rows(refusal_cost="0"):
            self.assertEqual(row["by_risk_cost"], row["by_effective_cost"])

    def test_wrong_input(self):
        self.assertIn("Cost of a refused tender",
                      self.page("/tenders/", status=400, refusal_cost="-1"))
        self.assertIn("Spot premium: must be from 0 to 500",
                      self.page("/tenders/", status=400, spot_premium="900"))


class WithoutTendersTests(WebCase):
    sample_shipments = 300

    def test_page_says_every_load_is_taken(self):
        header = (self.workspace.folder / "tenders.csv").read_bytes().splitlines(True)[0]
        self.workspace.load_uploads({"tenders.csv": header})
        self.assertIn("No tender history is loaded", self.page("/tenders/"))


if __name__ == "__main__":
    unittest.main()
