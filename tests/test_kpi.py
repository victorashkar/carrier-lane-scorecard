import unittest

from lanescore.kpi import latest_date, on_time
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

    def test_early_arrival_is_not_counted_before_its_promised_date(self):
        # Counting S1 but not the equally undecided S2 would show 100 %.
        add_shipment(self.db, "S1", delivered="2025-03-04")
        add_shipment(self.db, "S2", delivered=None)
        kpi = self.overall("2025-03-05")
        self.assertEqual((kpi.due, kpi.open), (0, 2))
        self.assertEqual(self.overall("2025-03-07").on_time_rate, 0.5)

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


class ServiceDetailTests(KpiCase):
    def test_otif_needs_every_piece(self):
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", received=3)
        kpi = self.overall()
        self.assertEqual((kpi.on_time_rate, kpi.otif_rate), (1.0, 0.5))

    def test_delivery_window_counts_early_freight_as_a_miss(self):
        add_shipment(self.db, "S1", delivered="2025-03-04")  # 2 days early
        add_shipment(self.db, "S2", delivered="2025-03-05")  # 1 day early
        add_shipment(self.db, "S3", delivered="2025-03-07")  # late
        add_shipment(self.db, "S4", delivered="2025-03-06", received=3)

        def window(early_days):
            k = on_time(self.db, "all", "2025-12-31", early_days)[0]
            return k.on_time_rate, k.in_window_rate, k.otif_rate

        self.assertEqual(window(None), (0.75, 0.75, 0.5))
        self.assertEqual(window(2), (0.75, 0.75, 0.5))
        self.assertEqual(window(1), (0.75, 0.5, 0.25))
        self.assertEqual(window(0), (0.75, 0.25, 0.0))

    def test_weather_is_excused_but_still_counts_as_late(self):
        add_shipment(self.db, "S1")
        add_shipment(self.db, "S2", delivered="2025-03-10", reason="WEATHER")
        add_shipment(self.db, "S3", delivered="2025-03-10", reason="CARRIER")
        kpi = self.overall()
        self.assertAlmostEqual(kpi.on_time_rate, 1 / 3)
        self.assertEqual(kpi.carrier_on_time_rate, 0.5)

    def test_average_days_late(self):
        add_shipment(self.db, "S1", delivered="2025-03-08")  # 2 days late
        add_shipment(self.db, "S2", delivered=None)  # 4 days late on the report date
        add_shipment(self.db, "S3")
        self.assertEqual(self.overall("2025-03-10").average_days_late, 3)

    def test_lost_shipment_is_late_but_not_in_the_average_delay(self):
        add_shipment(self.db, "S1", delivered="2025-03-08")  # 2 days late
        add_shipment(self.db, "S2", delivered=None)
        thirty_days_on = self.overall("2025-04-05")
        self.assertEqual((thirty_days_on.lost, thirty_days_on.average_days_late), (0, 16))
        day_after = self.overall("2025-04-06")
        self.assertEqual((day_after.lost, day_after.average_days_late), (1, 2))
        self.assertEqual(day_after.on_time_rate, 0)

    def test_no_late_shipments(self):
        add_shipment(self.db, "S1")
        self.assertIsNone(self.overall().average_days_late)

    def test_unrecorded_piece_count_is_not_in_full(self):
        add_shipment(self.db, "S1")
        self.db.execute("UPDATE shipments SET pieces_delivered = NULL")
        kpi = self.overall()
        self.assertEqual((kpi.on_time_rate, kpi.otif_rate), (1.0, 0.0))

    def test_range_needs_due_shipments(self):
        add_shipment(self.db, "S1", delivered=None)
        self.assertIsNone(self.overall("2025-03-06").on_time_range)
        # Wilson for 0 of 1 with z = 1.96: the upper end is z^2 / (1 + z^2) = 0.7935
        low, high = self.overall("2025-03-07").on_time_range
        self.assertEqual(low, 0)
        self.assertAlmostEqual(high, 0.7935, places=4)


class LatestDateTests(KpiCase):
    def test_last_shipping_or_delivery_day(self):
        self.assertIsNone(latest_date(self.db))
        add_shipment(self.db, "S1", shipped="2025-03-03", delivered="2025-03-06")
        self.assertEqual(latest_date(self.db), "2025-03-06")
        add_shipment(self.db, "S2", shipped="2025-03-10", promised="2025-03-13", delivered=None)
        self.assertEqual(latest_date(self.db), "2025-03-10")


if __name__ == "__main__":
    unittest.main()
