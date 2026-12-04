import hashlib
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from lanescore.generate import generate
from lanescore.generate_invoices import PriceLists, billed_charges, correct_bill


def breaks(*rates):
    return [{"min_weight_lb": str(w), "rate_per_cwt_usd": r, "min_charge_usd": "80.00"}
            for w, r in zip((0, 500, 1000), rates)]


# One carrier on one lane, small enough to price by hand.
PRICES = PriceLists(
    breaks={("C1", "ATL", "BOS", "2025-01-01"): breaks("20.00", "16.40", "13.60"),
            ("C1", "ATL", "BOS", "2025-07-01"): breaks("21.00", "17.20", "14.30")},
    fees={("C1", "LIFTGATE"): Decimal("75.00"), ("C1", "RESIDENTIAL"): Decimal("95.00")},
    densities={"C1": 10},
    fuel_tables={"C1": {"base_diesel_usd": "3.00", "base_pct": "10.00", "step_usd": "0.05",
                        "step_pct": "0.25"}},
    diesel={"2025-03-10": Decimal("3.62"), "2025-06-30": Decimal("2.90")})


def shipment(**changes):
    row = {"carrier_id": "C1", "origin": "ATL", "dest": "BOS", "ship_date": "2025-03-12",
           "weight_lb": "600", "volume_ft3": "40", "accessorials": "LIFTGATE"}
    row.update(changes)
    return row

# SHA-256 of the invoice files that generate(shipments=2000, seed=3) wrote before the
# invoice step was split out of generate.py. The split must not change a single byte.
DIGESTS = {
    "synthetic": {
        "invoices.csv": "fc31a2382652fc8bdf06041b580228defbf314105d3be42b6791d341529bcfca",
        "invoice_lines.csv": "0949c346be38f13ba623665dffc13f415537aef678b1b25d57cedd6b0206a77d",
        "truth_invoices.csv": "15a5e74481f2e87891b44bb8b6a4f4e3bf5eb21283f12942b10a800808e06197",
    },
    "eia": {
        "invoices.csv": "1faa5212643f7ae7d6211dbb6dc6fddbc40edecca904271decb3232fcd4ee5f7",
        "invoice_lines.csv": "d6fc4a63a72e86dcd44a39e1a8c5dd555e6accb0b406d4b9e8f04a229c47be31",
        "truth_invoices.csv": "ec6f370d940af44b02942f047f206ee5967d6e5d8b530ef0cc509334e30b018c",
    },
}


class CorrectBillTests(unittest.TestCase):
    def test_cheapest_break_fuel_and_fee(self):
        bill = correct_bill(shipment(), PRICES)
        # 600 lb: 120.00 at the first break, 98.40 at 500 lb, 136.00 rated as 1,000 lb.
        # Diesel $3.62 is 12 whole steps of 5 cents over $3.00: 10 % + 12 x 0.25 % = 13 %.
        # Fuel 98.40 x 13 % = 12.792, rounded to 12.79.
        self.assertEqual(bill.charges, {"LINEHAUL": Decimal("98.40"), "FUEL": Decimal("12.79"),
                                        "LIFTGATE": Decimal("75.00")})
        self.assertEqual(bill.fuel_pct, Decimal("13.00"))
        self.assertEqual(bill.first_break_usd, Decimal("120.00"))
        self.assertEqual(bill.total, Decimal("186.19"))

    def test_bulky_freight_is_rated_at_minimum_density(self):
        # 80 ft3 x 10 lb/ft3 = 800 lb counts instead of 600: 800 x 16.40 / 100 = 131.20.
        bill = correct_bill(shipment(volume_ft3="80", accessorials=""), PRICES)
        self.assertEqual(bill.charges["LINEHAUL"], Decimal("131.20"))
        self.assertEqual(list(bill.charges), ["LINEHAUL", "FUEL"])

    def test_july_tariff_minimum_charge_and_cheaper_diesel(self):
        # Shipped Tuesday 1 July: the July tariff and the diesel price of Monday 30 June.
        # $2.90 is under the base price: 10 % - 2 x 0.25 % = 9.5 %.
        bill = correct_bill(shipment(ship_date="2025-07-01", weight_lb="100", volume_ft3="5",
                                     accessorials="LIFTGATE;RESIDENTIAL"), PRICES)
        # 100 lb x 21.00 / 100 = 21.00, under the 80.00 minimum charge.
        self.assertEqual(bill.charges["LINEHAUL"], Decimal("80.00"))
        self.assertEqual(bill.fuel_pct, Decimal("9.50"))
        self.assertEqual(bill.charges["FUEL"], Decimal("7.60"))
        self.assertEqual(bill.total, Decimal("257.60"))


class PlantedErrorTests(unittest.TestCase):
    def billed(self, error, **changes):
        return billed_charges(correct_bill(shipment(**changes), PRICES), error, PRICES.fees)

    def test_no_error_and_duplicate_bill_the_correct_lines(self):
        for error in ("", "DUPLICATE"):
            charges, total = self.billed(error)
            self.assertEqual(charges, correct_bill(shipment(), PRICES).charges)
            self.assertEqual(total, Decimal("186.19"))

    def test_fuel_two_points_too_high(self):
        charges, total = self.billed("FUEL")
        self.assertEqual(charges["FUEL"], Decimal("14.76"))  # 98.40 x 15 %
        self.assertEqual(total, Decimal("188.16"))

    def test_weight_discount_forgotten(self):
        charges, total = self.billed("FIRST_BREAK")
        self.assertEqual(charges["LINEHAUL"], Decimal("120.00"))
        self.assertEqual(charges["FUEL"], Decimal("15.60"))  # 120.00 x 13 %
        self.assertEqual(total, Decimal("210.60"))

    def test_extra_liftgate(self):
        charges, total = self.billed("EXTRA_FEE")
        self.assertEqual(charges["LIFTGATE"], Decimal("150.00"))  # billed twice
        self.assertEqual(total, Decimal("261.19"))
        charges, total = self.billed("EXTRA_FEE", accessorials="")
        self.assertEqual(charges["LIFTGATE"], Decimal("75.00"))  # never asked for
        self.assertEqual(total, Decimal("186.19"))

    def test_typing_error_keeps_the_lines(self):
        charges, total = self.billed("TYPO")
        self.assertEqual(charges, correct_bill(shipment(), PRICES).charges)
        self.assertEqual(total, Decimal("176.19"))

    def test_correct_bill_is_not_changed(self):
        bill = correct_bill(shipment(), PRICES)
        billed_charges(bill, "FIRST_BREAK", PRICES.fees)
        self.assertEqual(bill.total, Decimal("186.19"))


class InvoiceFilesTests(unittest.TestCase):
    def test_invoice_files_are_unchanged(self):
        for diesel, digests in DIGESTS.items():
            with tempfile.TemporaryDirectory() as folder:
                generate(folder, shipments=2000, seed=3, diesel=diesel)
                for name, digest in digests.items():
                    data = (Path(folder) / name).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), digest, (diesel, name))


if __name__ == "__main__":
    unittest.main()
