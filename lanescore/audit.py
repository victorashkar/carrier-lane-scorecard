"""Freight invoice audit: recompute every charge from the tariff and compare."""
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from .billing_error import likely_cause
from .rating import NoPrice, quote


@dataclass(frozen=True)
class Finding:
    invoice_id: str
    shipment_id: str
    carrier_id: str  # who sent the invoice
    kind: str  # OVERCHARGE, UNDERCHARGE, DUPLICATE, NO_SHIPMENT, WRONG_CARRIER, NO_TARIFF
    billed_cents: int
    expected_cents: Optional[int]  # what should be paid; None if no tariff says
    cause: str = ""  # likely billing error of an over- or undercharge

    @property
    def difference_cents(self):
        """Billed above what is due. A bill that cannot be checked counts as neither."""
        if self.expected_cents is None:
            return 0
        return self.billed_cents - self.expected_cents


def audit_invoices(connection, book, tolerance_cents=100):
    """Findings in invoice order. Differences up to the tolerance are accepted."""
    query = """
        SELECT i.invoice_id, i.shipment_id AS billed_for, i.carrier_id AS billed_by,
               i.billed_cents, s.*
        FROM invoices i LEFT JOIN shipments s USING (shipment_id)
        ORDER BY i.invoice_id
    """
    findings = []
    already_billed = set()
    for row in connection.execute(query):
        cause = ""
        if row["shipment_id"] is None or row["carrier_id"] is None:
            kind, expected = "NO_SHIPMENT", 0
        elif row["billed_by"] != row["carrier_id"]:
            kind, expected = "WRONG_CARRIER", 0
        elif row["shipment_id"] in already_billed:
            kind, expected = "DUPLICATE", 0
        else:
            already_billed.add(row["shipment_id"])
            tariff = book.find(row["origin"], row["dest"], row["ship_date"]).get(row["carrier_id"])
            codes = [c for c in row["accessorials"].split(";") if c]
            expected = _expected_cents(tariff, row, codes)
            kind = _amount_kind(row["billed_cents"], expected, tolerance_cents)
            if kind in ("OVERCHARGE", "UNDERCHARGE"):
                cause = likely_cause(
                    row["billed_cents"], tariff,
                    book.other_periods(row["origin"], row["dest"], tariff),
                    row["weight_lb"], row["volume_ft3"], codes)
        if kind:
            findings.append(Finding(
                row["invoice_id"], row["billed_for"], row["billed_by"], kind,
                row["billed_cents"], expected, cause))
    return findings


def _expected_cents(tariff, row, codes):
    if tariff is None:
        return None
    try:
        return quote(tariff, row["weight_lb"], row["volume_ft3"], codes).total_cents
    except NoPrice:
        return None


def _amount_kind(billed, expected, tolerance):
    if expected is None:
        return "NO_TARIFF"
    if billed > expected + tolerance:
        return "OVERCHARGE"
    if billed < expected - tolerance:
        return "UNDERCHARGE"
    return None


def summarise(findings):
    """{kind: (count, net cents billed above what was expected)}"""
    counts, cents = Counter(), Counter()
    for finding in findings:
        counts[finding.kind] += 1
        cents[finding.kind] += finding.difference_cents
    return {kind: (counts[kind], cents[kind]) for kind in sorted(counts)}


def claims_by_carrier(findings):
    """{carrier: (overcharges, other bills not owed)} in cents, for claims to each carrier."""
    claims = {}
    for finding in findings:
        if finding.difference_cents > 0:
            over, not_owed = claims.get(finding.carrier_id, (0, 0))
            if finding.kind == "OVERCHARGE":
                over += finding.difference_cents
            else:
                not_owed += finding.difference_cents
            claims[finding.carrier_id] = over, not_owed
    return dict(sorted(claims.items()))
