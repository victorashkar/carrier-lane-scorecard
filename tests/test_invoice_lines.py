import unittest

from lanescore.invoice_lines import (FUEL, LINEHAUL, expected_lines, line_differences,
                                     lines_cause)
from lanescore.rating import Quote

# Linehaul $150.00, fuel 18.5 % = $27.75, liftgate $75.00: $252.75.
DUE = expected_lines(Quote("C1", 480, 15000, 2775, 7500, 2), {"LIFTGATE": 7500})


class InvoiceLineTests(unittest.TestCase):
    def test_expected_lines_add_up_to_the_quote(self):
        self.assertEqual(DUE, {LINEHAUL: 15000, FUEL: 2775, "LIFTGATE": 7500})
        self.assertEqual(sum(DUE.values()), 25275)

    def test_correct_bill_has_no_cause(self):
        self.assertEqual(lines_cause(25275, dict(DUE), DUE), "")

    def test_two_mistakes_on_one_bill_are_both_named(self):
        # Fuel at 20.5 % ($30.75, $3.00 too high) and a residential fee nobody ordered.
        billed = {LINEHAUL: 15000, FUEL: 3075, "LIFTGATE": 7500, "RESIDENTIAL": 9500}
        self.assertEqual(lines_cause(35075, billed, DUE),
                         "FUEL 3.00 too high (30.75 for 27.75); "
                         "RESIDENTIAL billed but not owed (95.00)")
        self.assertEqual(sum(d.difference_cents for d in line_differences(billed, DUE)),
                         35075 - 25275)

    def test_missing_fee_and_wrong_sum(self):
        billed = {LINEHAUL: 14000, FUEL: 2775}
        self.assertEqual(lines_cause(16000, billed, DUE),
                         "LINEHAUL 10.00 too low (140.00 for 150.00); "
                         "LIFTGATE not billed (75.00); "
                         "lines add up to 167.75, not the billed 160.00")


if __name__ == "__main__":
    unittest.main()
