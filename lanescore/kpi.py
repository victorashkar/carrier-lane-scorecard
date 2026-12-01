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

    @property
    def on_time_rate(self):
        return self.on_time / self.due if self.due else None


def on_time(connection, group_by, as_of):
    """One Kpi per group, in name order."""
    query = f"""
        SELECT {GROUPS[group_by]} AS name,
               SUM(status <> 'OPEN') AS due,
               SUM(status = 'ON_TIME') AS on_time,
               SUM(status = 'OPEN') AS still_open
        FROM ({STATUS_SQL})
        GROUP BY name ORDER BY name
    """
    return [
        Kpi(row["name"], row["due"], row["on_time"], row["still_open"])
        for row in connection.execute(query, {"as_of": as_of})
    ]
