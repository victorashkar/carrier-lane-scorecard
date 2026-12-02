import unittest

from lanescore.audit import audit_invoices, summarise
from lanescore.claims import claims_by_carrier
from lanescore.tariffs import TariffBook
from tests.helpers import add_rate, add_shipment, make_db


class AuditTests(unittest.TestCase):
    """S1 should cost $220.00: 10 cwt at $20.00 plus 10 % fuel."""

    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)
        add_rate(self.db, "C1", 2000)
        add_shipment(self.db, "S1")

    def bill(self, invoice_id, cents, shipment="S1", carrier="C1"):
        self.db.execute("INSERT INTO invoices VALUES (?, ?, ?, ?)",
                        (invoice_id, shipment, carrier, cents))

    def audit(self):
        return [(f.invoice_id, f.kind, f.difference_cents)
                for f in audit_invoices(self.db, TariffBook(self.db))]

    def test_correct_invoice_passes(self):
        self.bill("I1", 22000)
        self.assertEqual(self.audit(), [])

    def test_tolerance_edge(self):
        self.bill("I1", 22100)
        self.assertEqual(self.audit(), [])
        self.db.execute("UPDATE invoices SET billed_cents = 22101")
        self.assertEqual(self.audit(), [("I1", "OVERCHARGE", 101)])

    def test_lines_name_both_mistakes_on_one_bill(self):
        # Fuel $25.00 instead of $20.00, and a $100.00 liftgate nobody ordered.
        self.db.execute("INSERT INTO accessorials VALUES ('C1', 'LIFTGATE', 10000)")
        self.bill("I1", 32500)
        self.db.executemany("INSERT INTO invoice_lines VALUES ('I1', ?, ?)", [
            ("LINEHAUL", 20000), ("FUEL", 2500), ("LIFTGATE", 10000)])
        finding, = audit_invoices(self.db, TariffBook(self.db))
        self.assertEqual(finding.cause, "FUEL 5.00 too high (25.00 for 20.00); "
                                        "LIFTGATE billed but not owed (100.00)")
        replayed, = audit_invoices(self.db, TariffBook(self.db), use_lines=False)
        self.assertEqual(replayed.cause, "")

    def test_undercharge(self):
        self.bill("I1", 20000)
        self.assertEqual(self.audit(), [("I1", "UNDERCHARGE", -2000)])

    def test_second_invoice_for_a_shipment_is_a_duplicate(self):
        self.bill("I1", 22000)
        self.bill("I2", 22000)
        self.assertEqual(self.audit(), [("I2", "DUPLICATE", 22000)])

    def test_unknown_shipment(self):
        self.bill("I1", 5000, shipment="S9")
        self.assertEqual(self.audit(), [("I1", "NO_SHIPMENT", 5000)])

    def test_other_carriers_invoice_does_not_block_the_real_one(self):
        self.bill("I1", 22000, carrier="C2")
        self.bill("I2", 22000)
        self.assertEqual(self.audit(), [("I1", "WRONG_CARRIER", 22000)])

    def test_shipment_without_a_tariff(self):
        add_shipment(self.db, "S2", lane=("CHI", "SEA"))
        self.bill("I1", 5000, shipment="S2")
        self.assertEqual(self.audit(), [("I1", "NO_TARIFF", 0)])
        finding = audit_invoices(self.db, TariffBook(self.db))[0]
        self.assertIsNone(finding.expected_cents)

    def test_summary_adds_up_by_kind(self):
        self.bill("I1", 23000)
        self.bill("I2", 22000)
        self.bill("I3", 22000)
        findings = audit_invoices(self.db, TariffBook(self.db))
        self.assertEqual(summarise(findings), {"DUPLICATE": (2, 44000), "OVERCHARGE": (1, 1000)})

    def test_claims_leave_out_undercharges(self):
        add_shipment(self.db, "S2")
        add_shipment(self.db, "S3")
        self.bill("I1", 23000)  # 1000 over
        self.bill("I2", 22000)  # duplicate
        self.bill("I3", 21000, shipment="S2")  # 1000 under
        self.bill("I4", 22000, shipment="S3", carrier="C2")  # not C2's shipment
        findings = audit_invoices(self.db, TariffBook(self.db))
        self.assertEqual(claims_by_carrier(findings), {"C1": (1000, 22000), "C2": (0, 22000)})


if __name__ == "__main__":
    unittest.main()
