import csv
import io
import unittest

from tests.web_case import WebCase


class EmptyKpiPageTests(WebCase):
    def test_without_data_the_page_says_what_to_do(self):
        self.assertIn("Load it on the Data page", self.page("/kpi/", status=400))


class KpiPageTests(WebCase):
    sample_shipments = 500

    def test_each_grouping_has_a_chart_and_a_table(self):
        for by in ("carrier", "lane", "month", "carrier_lane", "all"):
            with self.subTest(by):
                text = self.page("/kpi/", by=by)
                self.assertIn("<svg", text)
                self.assertIn("On time in full", text)

    def test_export_holds_every_group_and_its_counts_add_up(self):
        rows = list(csv.DictReader(io.StringIO(self.page("/kpi/export.csv", by="carrier"))))
        self.assertEqual([r["carrier"] for r in rows], [f"C{n}" for n in range(1, 9)])
        self.assertEqual(sum(int(r["due"]) + int(r["not_due_yet"]) for r in rows), 500)

    def test_delivery_window_adds_a_column_and_lowers_otif(self):
        self.assertNotIn("In window", self.page("/kpi/"))
        self.assertIn("In window", self.page("/kpi/", early_days="0"))

        def otif(**query):
            text = self.page("/kpi/export.csv", by="all", **query)
            return float(next(csv.DictReader(io.StringIO(text)))["otif_rate"])

        self.assertLess(otif(early_days="0"), otif())

    def test_transit_page(self):
        text = self.page("/kpi/transit")
        self.assertIn("<svg", text)
        self.assertIn("Kept its quote", text)
        self.assertIn("Report date", self.page("/kpi/transit", status=400, as_of="x"))
        self.assertIn("No quoted arrival has passed", self.page("/kpi/transit", as_of="2020-01-01"))

    def test_months_page_for_each_carrier(self):
        for carrier in ("C1", "C8"):
            self.assertIn(f"Monthly late rate of {carrier}",
                          self.page("/kpi/months", carrier=carrier))
        self.assertIn("Carrier: &#39;C99&#39;", self.page("/kpi/months", status=400, carrier="C99"))
        self.assertIn("No shipments of C1 are due", self.page("/kpi/months", as_of="2020-01-01"))

    def test_transit_and_months_downloads_match_their_pages(self):
        transit = list(csv.DictReader(io.StringIO(self.page("/kpi/transit.csv"))))
        self.assertEqual(len(transit), 8)
        for r in transit:
            self.assertGreaterEqual(int(r["shipments"]), int(r["quote_too_slow_for_promise"]))
        self.assertIn('href="/kpi/transit.csv?as_of=', self.page("/kpi/transit"))
        months = list(csv.DictReader(io.StringIO(self.page("/kpi/months.csv", carrier="C2"))))
        self.assertEqual({r["carrier_id"] for r in months}, {"C2"})
        for r in months:
            self.assertAlmostEqual(float(r["late_rate"]), int(r["late"]) / int(r["due"]))
            self.assertLessEqual(float(r["lower_limit"]), float(r["upper_limit"]))
        self.assertIn("Carrier: &#39;C99&#39;", self.page("/kpi/months.csv", status=400,
                                                         carrier="C99"))

    def test_date_before_the_first_shipment(self):
        self.assertIn("No shipments were shipped by 2020-01-01",
                      self.page("/kpi/", as_of="2020-01-01"))

    def test_wrong_input_names_the_field(self):
        self.assertIn("Report date: &#39;soon&#39; is not a date",
                      self.page("/kpi/", status=400, as_of="soon"))
        self.assertIn("Group by", self.page("/kpi/", status=400, by="colour"))


class ShipmentlessTests(WebCase):
    sample_shipments = 100

    def test_files_with_headers_only(self):
        folder = self.workspace.folder
        self.workspace.load_uploads({
            name: (folder / name).read_bytes().splitlines(True)[0]
            for name in ("shipments.csv", "invoices.csv")})
        self.assertIn("No shipments were shipped", self.page("/kpi/"))


if __name__ == "__main__":
    unittest.main()
