import unittest

from lanescore.audit import Finding
from lanescore.claims import by_carrier, claim_items

FINDINGS = [
    Finding("I1", "S1", "C1", "OVERCHARGE", 23000, 22000),   # 10.00 over
    Finding("I2", "S2", "C1", "UNDERCHARGE", 21000, 22000),  # nothing to claim
    Finding("I3", "S3", "C1", "DUPLICATE", 22000, 0),
    Finding("I4", "S9", "C2", "NO_SHIPMENT", 5000, 0),
    Finding("I5", "S5", "C2", "NO_TARIFF", 5000, None),      # cannot be checked
]
DELIVERED = {"S1": "2025-03-05", "S2": "2025-03-05", "S3": "2025-07-01", "S5": "2025-01-02"}


class ClaimTests(unittest.TestCase):
    def test_deadline_counts_from_delivery(self):
        # 5 March + 180 days = 1 September; 1 July + 180 days = 28 December.
        items = claim_items(FINDINGS, DELIVERED, "2025-08-31", 180)
        self.assertEqual([(i.finding.invoice_id, i.deadline, i.days_left) for i in items], [
            ("I4", None, None), ("I1", "2025-09-01", 1), ("I3", "2025-12-28", 119)])

    def test_late_items_are_lost_not_claimed(self):
        items = claim_items(FINDINGS, DELIVERED, "2025-09-02", 180)
        first, second = by_carrier(items)
        self.assertEqual((first.carrier_id, first.claim_cents, first.lost_cents),
                         ("C1", 22000, 1000))
        self.assertEqual(first.first_deadline, "2025-12-28")
        self.assertEqual((second.carrier_id, second.claim_cents, second.first_deadline),
                         ("C2", 5000, None))

    def test_a_bill_without_delivery_date_makes_the_claim_urgent(self):
        findings = FINDINGS + [Finding("I6", "S8", "C1", "NO_SHIPMENT", 4000, 0)]
        first = by_carrier(claim_items(findings, DELIVERED, "2025-08-31", 180))[0]
        self.assertEqual((first.claim_cents, first.first_deadline), (27000, None))

    def test_the_deadline_day_itself_is_still_in_time(self):
        item, = [i for i in claim_items(FINDINGS, DELIVERED, "2025-09-01", 180)
                 if i.finding.invoice_id == "I1"]
        self.assertEqual(item.days_left, 0)
        self.assertFalse(item.too_late)


if __name__ == "__main__":
    unittest.main()
