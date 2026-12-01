"""On-time delivery KPIs.

Every shipment gets one status on the report date:
  OPEN     its promised date has not passed yet; left out of every percentage
  ON_TIME  delivered on or before the promised date
  LATE     delivered after it, or still missing

Shipments that arrive before a promised date in the future stay OPEN as well.
Counting them at once would add the early arrivals of a month but not its late
ones, so the newest month would always look too good.

Some receivers also refuse or fine early freight. With a delivery window, an ON_TIME
shipment that came too many days early is counted as EARLY and is not in full.
"""
from dataclasses import dataclass

from .stats import wilson_interval

# :as_of is the report date. Nothing that happens after it can change a status.
STATUS_SQL = """
    SELECT s.*,
           CASE
             WHEN promised_date >= :as_of THEN 'OPEN'
             WHEN delivered_date <= promised_date THEN 'ON_TIME'
             ELSE 'LATE'
           END AS status
    FROM shipments s
    WHERE ship_date <= :as_of
"""

EARLY_SQL = """
    (status = 'ON_TIME' AND :early_days IS NOT NULL
     AND julianday(promised_date) - julianday(delivered_date) > :early_days)
"""

# A shipment still undelivered this long after its promised date is presumed lost. It
# stays late, but is left out of the average delay: it is a claim, not a 200-day delay.
LOST_AFTER_DAYS = 30
LOST_SQL = f"""
    (status = 'LATE' AND COALESCE(delivered_date, '9999-12-31') > :as_of
     AND julianday(:as_of) - julianday(promised_date) > {LOST_AFTER_DAYS})
"""

# Calendar days late so far; 0 for a shipment that is not late, or lost.
DAYS_LATE_SQL = f"""
    CASE WHEN status = 'LATE' AND NOT {LOST_SQL}
         THEN julianday(MIN(COALESCE(delivered_date, :as_of), :as_of)) - julianday(promised_date)
         ELSE 0 END
"""

GROUPS = {
    "carrier": "carrier_id",
    "lane": "origin || '-' || dest",
    "month": "substr(promised_date, 1, 7)",
    "carrier_lane": "carrier_id || ' ' || origin || '-' || dest",
    "all": "'ALL'",
}


@dataclass(frozen=True)
class Kpi:
    group: str
    due: int
    on_time: int
    open: int
    early: int  # on time, but before the delivery window opens
    in_full: int  # in the window with every ordered piece; an unrecorded count is not in full
    carrier_fault: int  # late shipments that are not excused by weather or consignee
    late_days: int  # total calendar days late over the late shipments that are not lost
    lost: int  # late shipments presumed lost

    @property
    def on_time_rate(self):
        return self.on_time / self.due if self.due else None

    @property
    def in_window_rate(self):
        """Neither late nor too early."""
        return (self.on_time - self.early) / self.due if self.due else None

    @property
    def on_time_range(self):
        """95 % range for the true on-time rate, or None without due shipments."""
        return wilson_interval(self.on_time, self.due) if self.due else None

    @property
    def otif_rate(self):
        """On time in full."""
        return self.in_full / self.due if self.due else None

    @property
    def carrier_on_time_rate(self):
        """On-time rate after removing delays the carrier could not control."""
        counted = self.on_time + self.carrier_fault
        return self.on_time / counted if counted else None

    @property
    def average_days_late(self):
        late = self.due - self.on_time - self.lost
        return self.late_days / late if late else None


def on_time(connection, group_by, as_of, early_days=None, carrier_id=None):
    """One Kpi per group, in name order.

    The delivery window opens `early_days` calendar days before the promised date;
    None means that no delivery is too early. `carrier_id` limits the shipments to one
    carrier.
    """
    query = f"""
        SELECT {GROUPS[group_by]} AS name,
               SUM(status <> 'OPEN') AS due,
               SUM(status = 'ON_TIME') AS on_time,
               SUM(status = 'OPEN') AS still_open,
               SUM({EARLY_SQL}) AS early,
               SUM(status = 'ON_TIME' AND NOT {EARLY_SQL}
                   AND COALESCE(pieces_delivered, 0) >= pieces_ordered) AS in_full,
               SUM(status = 'LATE' AND exception_code NOT IN ('WEATHER', 'CONSIGNEE'))
                   AS carrier_fault,
               SUM({DAYS_LATE_SQL}) AS late_days,
               SUM({LOST_SQL}) AS lost
        FROM ({STATUS_SQL})
        WHERE :carrier_id IS NULL OR carrier_id = :carrier_id
        GROUP BY name ORDER BY name
    """
    return [
        Kpi(row["name"], row["due"], row["on_time"], row["still_open"], row["early"],
            row["in_full"], row["carrier_fault"], int(row["late_days"]), row["lost"])
        for row in connection.execute(query, {
            "as_of": as_of, "early_days": early_days, "carrier_id": carrier_id})
    ]


def latest_date(connection):
    """The last day on which anything happened, as an ISO date; None without shipments.

    Used as the report date when the user gives none.
    """
    return connection.execute(
        "SELECT MAX(MAX(ship_date, COALESCE(delivered_date, ship_date))) FROM shipments"
    ).fetchone()[0]
