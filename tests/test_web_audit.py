import csv
import io
import unittest
from datetime import date, timedelta

from tests.web_case import WebCase


class AuditPageTests(WebCase):
    sample_shipments = 1000

    def rows(self, **query):
        return list(csv.DictReader(io.StringIO(self.page("/audit/export.csv", **query))))

    def test_export_agrees_with_the_planted_errors(self):
        planted = csv.DictReader(io.StringIO(
            (self.workspace.folder / "truth_invoices.csv").read_text()))
        self.assertEqual({r["invoice_id"]: r["difference_usd"] for r in self.rows(tolerance="0")},
                         {r["invoice_id"]: r["difference_usd"] for r in planted})

    def test_fixed_fuel_rate_flags_invoices_billed_by_the_fuel_table(self):
        weekly, fixed = self.rows(), self.rows(fuel="fixed rate")
        self.assertGreater(len(fixed), 3 * len(weekly))
        self.assertIn("Fuel: &#39;diesel&#39;", self.page("/audit/", status=400, fuel="diesel"))

    def test_filter_and_tolerance(self):
        duplicates = self.rows(kind="DUPLICATE")
        self.assertEqual({r["finding"] for r in duplicates}, {"DUPLICATE"})
        self.assertLess(len(duplicates), len(self.rows()))
        self.assertLess(len(self.rows(tolerance="20")), len(self.rows()))

    def test_page_and_invoice_detail(self):
        text = self.page("/audit/")
        self.assertIn("Amount to claim back", text)
        finding = self.rows(kind="OVERCHARGE")[0]
        detail = self.page("/audit/" + finding["invoice_id"])
        self.assertIn(finding["billed_usd"], detail)
        self.assertIn(finding["expected_usd"], detail)
        self.assertIn("Likely cause: " + finding["likely_cause"], detail)

    def test_invoice_lines_show_where_a_bill_is_wrong(self):
        planted = csv.DictReader(io.StringIO(
            (self.workspace.folder / "truth_invoices.csv").read_text()))
        invoice_id = next(r["invoice_id"] for r in planted if r["error"] == "FUEL")
        detail = self.page("/audit/" + invoice_id)
        self.assertIn("lines against the tariff", detail)
        self.assertIn('<tr class="flag"><td>FUEL</td>', detail)
        self.assertNotIn('<tr class="flag"><td>LINEHAUL</td>', detail)
        self.assertIn("Likely cause: FUEL", detail)

    def test_claim_file_holds_everything_to_claim_from_a_carrier(self):
        text = self.page("/audit/")
        self.assertIn("Claims to file, as of", text)
        carrier = self.rows(kind="OVERCHARGE")[0]["carrier_id"]
        rows = list(csv.DictReader(io.StringIO(self.page(f"/audit/claims/{carrier}.csv"))))
        owed = [r for r in self.rows() if r["carrier_id"] == carrier
                and float(r["difference_usd"]) > 0]
        self.assertEqual(sorted(r["invoice_id"] for r in rows),
                         sorted(r["invoice_id"] for r in owed))
        deadlines = [r["file_by"] for r in rows if r["file_by"]]
        self.assertEqual(deadlines, sorted(deadlines))

    def test_a_short_window_makes_claims_too_late(self):
        carrier = self.rows(kind="OVERCHARGE")[0]["carrier_id"]
        rows = list(csv.DictReader(io.StringIO(
            self.page(f"/audit/claims/{carrier}.csv", window="30", as_of="2025-12-31"))))
        for row in rows:
            if row["delivered"]:
                self.assertEqual(int(row["days_left"]),
                                 (date.fromisoformat(row["delivered"]) + timedelta(days=30)
                                  - date(2025, 12, 31)).days)
        self.assertTrue(any(int(r["days_left"]) < 0 for r in rows if r["days_left"]))
        self.assertIn("nothing to claim from C99", self.page("/audit/claims/C99.csv", status=400))

    def test_wrong_input(self):
        self.assertIn("Filing window: must be from 1",
                      self.page("/audit/", status=400, window="0"))
        self.assertIn("Tolerance", self.page("/audit/", status=400, tolerance="-5"))
        self.assertIn("Finding", self.page("/audit/", status=400, kind="ODD"))
        self.assertIn("no invoice X1", self.page("/audit/X1", status=400))


class OddInvoiceTests(WebCase):
    sample_shipments = 100

    def test_unknown_shipment_and_missing_tariff(self):
        folder = self.workspace.folder
        rates = (folder / "rates.csv").read_bytes().splitlines(True)[0]
        shipment = (folder / "shipments.csv").read_text().splitlines()[1].split(",")
        bills = ("invoice_id,shipment_id,carrier_id,billed_usd\nI1,S999,C1,10.00\n"
                 f"I2,{shipment[0]},{shipment[1]},10.00\n")
        self.workspace.load_uploads({"rates.csv": rates, "invoices.csv": bills.encode()})
        self.assertIn("unknown", self.page("/audit/"))
        self.assertIn("S999 is not in the data", self.page("/audit/I1"))
        self.assertIn("no tariff on this lane", self.page("/audit/I2"))


if __name__ == "__main__":
    unittest.main()
