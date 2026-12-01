"""On-time delivery KPIs.

Every shipment gets one status on the report date:
  ON_TIME  delivered on or before the promised date
  LATE     delivered after it, or still missing although it has passed
  OPEN     not delivered yet and not due yet; left out of every percentage
"""
from dataclasses import dataclass

# :as_of is the report date. A delivery after it is not known yet.
STATUS_SQL = """
    SELECT s.*,
           CASE
             WHEN delivered_date <= :as_of AND delivered_date <= promised_date THEN 'ON_TIME'
             WHEN delivered_date <= :as_of THEN 'LATE'
             WHEN promised_date < :as_of THEN 'LATE'
             ELSE 'OPEN'
           END AS status
    FROM shipments s
    WHERE ship_date <= :as_of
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
    in_full: int  # on time with every ordered piece
    carrier_fault: int  # late shipments that are not excused by weather or consignee
    late_days: int  # total calendar days late over all late shipments

    @property
    def on_time_rate(self):
        return self.on_time / self.due if self.due else None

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
        late = self.due - self.on_time
        return self.late_days / late if late else None


def on_time(connection, group_by, as_of):
    """One Kpi per group, in name order."""
    query = f"""
        SELECT {GROUPS[group_by]} AS name,
               SUM(status <> 'OPEN') AS due,
               SUM(status = 'ON_TIME') AS on_time,
               SUM(status = 'OPEN') AS still_open,
               SUM(status = 'ON_TIME' AND pieces_delivered >= pieces_ordered) AS in_full,
               SUM(status = 'LATE' AND exception_code NOT IN ('WEATHER', 'CONSIGNEE'))
                   AS carrier_fault,
               SUM(CASE WHEN status = 'LATE' THEN
                   julianday(MIN(COALESCE(delivered_date, :as_of), :as_of))
                   - julianday(promised_date) ELSE 0 END) AS late_days
        FROM ({STATUS_SQL})
        GROUP BY name ORDER BY name
    """
    return [
        Kpi(row["name"], row["due"], row["on_time"], row["still_open"], row["in_full"],
            row["carrier_fault"], int(row["late_days"]))
        for row in connection.execute(query, {"as_of": as_of})
    ]
