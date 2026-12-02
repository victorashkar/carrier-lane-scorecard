"""Claims to carriers for money billed but not owed, with the date to file them by.

A shipper can only claim an overcharge back within a filing window set by the
contract or the carrier's rules; after it the money is lost. The window here counts
from the delivery date and is the user's to set.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

DEFAULT_WINDOW_DAYS = 180


@dataclass(frozen=True)
class ClaimItem:
    finding: object  # audit.Finding with money to get back
    delivered: Optional[str]  # None when the shipment is unknown or never arrived
    deadline: Optional[str]  # last day to file; None when there is no delivery date
    days_left: Optional[int]  # from the report date; negative once the deadline passed

    @property
    def too_late(self):
        return self.days_left is not None and self.days_left < 0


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


def claim_items(findings, delivered, as_of, window_days=DEFAULT_WINDOW_DAYS):
    """ClaimItem for every finding with money to get back, the most urgent first.

    `delivered` maps shipment_id to its delivery date (ISO text or None).
    """
    today = date.fromisoformat(as_of)
    items = []
    for finding in findings:
        if finding.difference_cents <= 0:
            continue
        arrived = delivered.get(finding.shipment_id)
        deadline = days_left = None
        if arrived:
            last_day = date.fromisoformat(arrived) + timedelta(days=window_days)
            deadline, days_left = last_day.isoformat(), (last_day - today).days
        items.append(ClaimItem(finding, arrived, deadline, days_left))
    items.sort(key=lambda i: (i.deadline is not None, i.deadline or "", i.finding.invoice_id))
    return items


@dataclass(frozen=True)
class CarrierClaim:
    carrier_id: str
    items: tuple  # ClaimItem still in time
    late: tuple  # ClaimItem past the deadline

    @property
    def claim_cents(self):
        return sum(item.finding.difference_cents for item in self.items)

    @property
    def lost_cents(self):
        return sum(item.finding.difference_cents for item in self.late)

    @property
    def first_deadline(self):
        """The earliest deadline; None when a bill has none and should be filed now."""
        deadlines = [i.deadline for i in self.items]
        return None if None in deadlines else min(deadlines, default=None)


def by_carrier(items):
    """CarrierClaim per carrier, in carrier order."""
    grouped = {}
    for item in items:
        grouped.setdefault(item.finding.carrier_id, []).append(item)
    return [CarrierClaim(carrier_id, tuple(i for i in group if not i.too_late),
                         tuple(i for i in group if i.too_late))
            for carrier_id, group in sorted(grouped.items())]
