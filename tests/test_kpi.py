import unittest

from lanescore.kpi import on_time
from tests.helpers import add_shipment, make_db


class KpiCase(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def overall(self, as_of="2025-12-31"):
        return on_time(self.db, "all", as_of)[0]


class OnTimeTests(KpiCase):
    def test_promised_day_counts_as_on_time(self):
        add_shipment(self.db, "S1", delivered="2025-03-06")
        add_shipment(self.db, "S2", delivered="2025-03-07")
        kpi = self.overall()
        self.assertEqual((kpi.due, kpi.on_time, kpi.on_time_rate), (2, 1, 0.5))

    def test_missing_shipment_is_open_then_late(self):
        add_shipment(self.db, "S1", delivered=None)
        on_due_day = self.overall("2025-03-06")
        self.assertEqual((on_due_day.due, on_due_day.open), (0, 1))
        self.assertIsNone(on_due_day.on_time_rate)
        day_after = self.overall("2025-03-07")
        self.assertEqual((day_after.due, day_after.on_time, day_after.open), (1, 0, 0))

    def test_report_date_hides_later_events(self):
        add_shipment(self.db, "S1", delivered="2025-03-05")
        self.assertEqual(self.overall("2025-03-04").open, 1)
        self.assertEqual(on_time(self.db, "all", "2025-03-01"), [])

    def test_grouping(self):
        add_shipment(self.db, "S1", carrier_id="C1")
        add_shipment(self.db, "S2", carrier_id="C2", delivered="2025-03-10")
        add_shipment(self.db, "S3", carrier_id="C2", lane=("CHI", "SEA"))
        rates = {k.group: k.on_time_rate for k in on_time(self.db, "carrier", "2025-12-31")}
        self.assertEqual(rates, {"C1": 1.0, "C2": 0.5})
        lanes = [k.group for k in on_time(self.db, "lane", "2025-12-31")]
        self.assertEqual(lanes, ["CHI-DAL", "CHI-SEA"])


if __name__ == "__main__":
    unittest.main()
