import tempfile
import unittest
from pathlib import Path

from lanescore import db
from lanescore.load import Reject, load_file

CARRIERS = "carrier_id,name,fuel_pct,min_density_lb_ft3\nC1,Carrier One,18.5,10\n"
HEADER = (
    "shipment_id,carrier_id,origin,dest,ship_date,promised_date,delivered_date,"
    "weight_lb,volume_ft3,pieces_ordered,pieces_delivered,accessorials,exception_code\n"
)
GOOD = "S1,C1,CHI,DAL,2025-03-03,2025-03-06,2025-03-05,500,20,4,4,,\n"


class LoadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = db.create()
        self.addCleanup(self.db.close)
        self.load("carriers.csv", CARRIERS)

    def load(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return load_file(self.db, path)

    def test_percentage_becomes_basis_points(self):
        self.assertEqual(self.db.execute("SELECT fuel_bp FROM carriers").fetchone()[0], 1850)

    def test_good_row_is_loaded(self):
        self.assertEqual(self.load("shipments.csv", HEADER + GOOD), (1, []))

    def test_blank_delivery_is_null(self):
        row = GOOD.replace("2025-03-05", "").replace(",4,4,", ",4,,")
        self.load("shipments.csv", HEADER + row)
        stored = self.db.execute("SELECT * FROM shipments").fetchone()
        self.assertIsNone(stored["delivered_date"])
        self.assertIsNone(stored["pieces_delivered"])

    def test_each_kind_of_bad_row_is_rejected_with_its_line(self):
        bad = {
            "duplicate id": GOOD,
            "unknown carrier": GOOD.replace("S1,C1", "S2,C9"),
            "negative weight": GOOD.replace("S1", "S3").replace(",500,", ",-500,"),
            "text weight": GOOD.replace("S1", "S4").replace(",500,", ",heavy,"),
            "impossible date": GOOD.replace("S1", "S5").replace("2025-03-03", "2025-02-30"),
            "delivered before shipped": GOOD.replace("S1", "S6").replace("2025-03-05", "2025-03-01"),
            "short row": "S7,C1,CHI\n",
        }
        for label, row in bad.items():
            with self.subTest(label):
                self.db.execute("DELETE FROM shipments")
                loaded, rejects = self.load("shipments.csv", HEADER + GOOD + row)
                self.assertEqual(loaded, 1)
                self.assertEqual([r.line for r in rejects], [3])
                self.assertTrue(rejects[0].reason)

    def test_row_with_more_values_than_columns_is_rejected(self):
        # "LIFTGATE,RESIDENTIAL" was typed without quotes, so the row has 14 values
        # for 13 columns. Loading it would drop the residential fee and store
        # RESIDENTIAL as the delay reason instead of CARRIER.
        row = GOOD.replace("S1", "S2").replace(",4,4,,", ",4,4,LIFTGATE,RESIDENTIAL,CARRIER")
        loaded, rejects = self.load("shipments.csv", HEADER + GOOD + row)
        self.assertEqual(loaded, 1)
        self.assertEqual(rejects, [Reject("shipments.csv", 3,
                                          "14 values for 13 columns; quote any value "
                                          "that contains a comma")])
        self.assertEqual([r[0] for r in self.db.execute("SELECT shipment_id FROM shipments")],
                         ["S1"])

    def test_unquoted_comma_in_a_name_is_named_as_the_reason(self):
        loaded, rejects = self.load("carriers.csv", (
            "carrier_id,name,fuel_pct,min_density_lb_ft3\nC2,Acme, Inc,18.5,10\n"))
        self.assertEqual(loaded, 0)
        self.assertEqual([r.reason for r in rejects], [
            "5 values for 4 columns; quote any value that contains a comma"])

    def test_empty_values_after_the_last_column_are_ignored(self):
        # Spreadsheets often save blank cells to the right of the table as trailing
        # commas. The values still line up, so the row is kept.
        loaded, rejects = self.load("carriers.csv", (
            "carrier_id,name,fuel_pct,min_density_lb_ft3\nC3,Carrier Three,18.5,10,,\n"))
        self.assertEqual((loaded, rejects), (1, []))

    def test_missing_column_stops_the_load(self):
        with self.assertRaisesRegex(ValueError, "weight_lb"):
            self.load("shipments.csv", HEADER.replace("weight_lb,", "") + GOOD)

    def test_reasons_name_the_broken_rule(self):
        rows = (GOOD + GOOD + GOOD.replace("S1,C1", "S2,C9")
                + GOOD.replace("S1", "S3").replace(",500,", ",-500,")
                + GOOD.replace("S1", "S4").replace(",4,4,", ",4,-1,"))
        _, rejects = self.load("shipments.csv", HEADER + rows)
        self.assertEqual([r.reason for r in rejects], [
            "duplicate: a row with the same key was already loaded",
            "unknown carrier C9",
            "breaks the rule weight_lb > 0",
            "breaks the rule pieces_delivered >= 0"])

    def test_excel_byte_order_mark_is_ignored(self):
        self.assertEqual(self.load("shipments.csv", "\ufeff" + HEADER + GOOD), (1, []))

    def test_capacity_file_may_be_left_out(self):
        self.assertEqual(load_file(self.db, self.folder / "capacity.csv"), (0, []))
        loaded, rejects = self.load("capacity.csv",
                                    "carrier_id,shipments_per_week\nC1,40\nC1,50\nC2,10\n")
        self.assertEqual(loaded, 1)
        self.assertEqual([r.reason for r in rejects],
                         ["duplicate: a row with the same key was already loaded",
                          "unknown carrier C2"])

    def test_discount_offers_check_class_and_fak_pair(self):
        loaded, rejects = self.load("discounts.csv", (
            "carrier_id,discount_pct,absolute_min_usd,fak_class,fak_up_to_class\n"
            "C1,72.5,95,70,100\n"
            "C1,70,95,,\n"
            "C2,70,95,,\n"))
        self.assertEqual(loaded, 1)
        self.assertEqual(self.db.execute("SELECT discount_bp, fak_up_to FROM discount_offers")
                         .fetchone()[:], (7250, "100"))
        self.db.execute("DELETE FROM discount_offers")
        _, rejects = self.load("discounts.csv", (
            "carrier_id,discount_pct,absolute_min_usd,fak_class,fak_up_to_class\n"
            "C1,70,95,70,\n"
            "C1,70,95,90,100\n"
            "C1,101,95,,\n"))
        self.assertEqual([r.reason for r in rejects], [
            "breaks the rule (fak_class IS NULL) = (fak_up_to IS NULL)",
            "fak_class: '90' is not a freight class; use one of "
            "50, 55, 60, 65, 70, 85, 92.5, 100, 125, 175, 250, 300, 400",
            "breaks the rule discount_bp BETWEEN 0 AND 10000"])

    def test_invoice_lines_name_an_unknown_invoice(self):
        self.load("shipments.csv", HEADER + GOOD)
        self.load("invoices.csv", "invoice_id,shipment_id,carrier_id,billed_usd\nI1,S1,C1,10\n")
        loaded, rejects = self.load("invoice_lines.csv", (
            "invoice_id,charge,amount_usd\nI1,LINEHAUL,9\nI1,FUEL,1\nI2,FUEL,1\n"))
        self.assertEqual(loaded, 2)
        self.assertEqual([r.reason for r in rejects], ["unknown invoice I2"])

    def test_tender_answers_are_yes_or_no(self):
        loaded, rejects = self.load("tenders.csv", (
            "carrier_id,origin,dest,tender_date,accepted\n"
            "C1,CHI,DAL,2025-03-03,Yes\nC1,CHI,DAL,2025-03-03,no\nC1,CHI,DAL,2025-03-03,1\n"))
        self.assertEqual(loaded, 2)
        self.assertEqual([r.reason for r in rejects], ["accepted: '1' is not yes or no"])

    def test_missing_and_unreadable_files_are_named(self):
        with self.assertRaisesRegex(ValueError, "rates.csv is missing"):
            load_file(self.db, self.folder / "rates.csv")
        (self.folder / "holidays.csv").write_bytes(b"day\n\xff\xfe\n")
        with self.assertRaisesRegex(ValueError, "holidays.csv is not UTF-8"):
            load_file(self.db, self.folder / "holidays.csv")


if __name__ == "__main__":
    unittest.main()
