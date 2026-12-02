"""Every figure in docs/WORKED_EXAMPLE.md, computed by the program."""
import unittest
from pathlib import Path

from lanescore import db
from lanescore.audit import audit_invoices
from lanescore.award import LaneDemand, by_regret, cheapest, lane_by_lane
from lanescore.award_explain import capacity_value
from lanescore.compare import compare_all
from lanescore.explain import chance_of_gap
from lanescore.acceptance import AcceptanceRates
from lanescore.claims import by_carrier, claim_items
from lanescore.class_tariff import read_offers
from lanescore.kpi import on_time
from lanescore.lane_guides import lane_guides
from lanescore.load import load_directory
from lanescore.offer_compare import break_even_discount, compare_offer, offer_total
from lanescore.rating import quote_shipment
from lanescore.reliability import LateRates
from lanescore.sensitivity import best_by_late_cost
from lanescore.stops import Truck, plan, read_stops, route_km, route_minutes
from lanescore.tariffs import TariffBook
from lanescore.transit import transit_records
from lanescore.workdays import calendar_from

FOLDER = Path(__file__).parent.parent / "docs" / "worked_example"
AS_OF = "2025-12-31"


class WorkedExampleTests(unittest.TestCase):
    def setUp(self):
        self.db = db.create()
        self.addCleanup(self.db.close)
        _, rejects = load_directory(self.db, FOLDER)
        self.assertEqual(rejects, [])
        self.book = TariffBook(self.db)

    def test_prices(self):
        tariffs = self.book.find("CHI", "DAL", "2025-03-03")
        prices = {s["shipment_id"]: [quote_shipment(tariffs[c], s).total_cents
                                     for c in ("A1", "B1")]
                  for s in self.db.execute("SELECT * FROM shipments")}
        self.assertEqual(prices, {"S1": [16500, 19200], "S2": [19800, 23040],
                                  "S3": [31680, 36000], "S4": [12150, 12400]})

    def test_fuel_by_the_week(self):
        self.db.execute("INSERT INTO fuel_schedules VALUES ('A1', 3000, 1000, 50, 25)")
        self.db.execute("INSERT INTO diesel_prices VALUES ('2025-03-03', 3870)")
        tariff = TariffBook(self.db).find("CHI", "DAL", "2025-03-03")["A1"]
        s1 = self.db.execute("SELECT * FROM shipments WHERE shipment_id = 'S1'").fetchone()
        self.assertEqual(tariff.fuel_bp, 1425)
        self.assertEqual(quote_shipment(tariff, s1).total_cents, 17138)

    def test_service(self):
        a1, b1 = on_time(self.db, "carrier", AS_OF)
        self.assertEqual((a1.on_time, a1.in_full, a1.late_days), (1, 1, 4))
        self.assertEqual((b1.on_time, b1.in_full), (2, 1))
        kept = [r.kept for r in transit_records(
            self.db, self.book, calendar_from(self.db), AS_OF)]
        self.assertEqual(kept, [1, 2])
        self.assertEqual(on_time(self.db, "all", AS_OF, early_days=0)[0].early, 2)

    def test_late_rates(self):
        rates = LateRates(self.db, AS_OF)
        self.assertEqual(rates.overall, 0.25)
        self.assertAlmostEqual(rates.carrier_rate("A1"), 0.2917, places=4)
        self.assertAlmostEqual(rates.late_rate("A1", "CHI", "DAL"), 0.3264, places=4)
        self.assertAlmostEqual(rates.late_rate("B1", "CHI", "DAL"), 0.1736, places=4)

    def test_ranking_and_break_even(self):
        lane, = compare_all(self.db, self.book, LateRates(self.db, AS_OF),
                            calendar_from(self.db), as_of=AS_OF)
        self.assertEqual([o.carrier_id for o in lane.options], ["A1", "B1"])
        self.assertEqual([o.average_freight_cents for o in lane.options], [20032.5, 22660])
        self.assertEqual([round(o.risk_cost_cents) for o in lane.options], [24928, 25264])
        a1, b1 = best_by_late_cost(lane.options)
        self.assertEqual((a1.carrier_id, b1.carrier_id), ("A1", "B1"))
        self.assertEqual(round(b1.from_late_cost_cents), 17198)
        self.assertEqual([o.record for o in lane.options], [(1, 2), (0, 2)])
        self.assertEqual(chance_of_gap(*lane.options), 1.0)

    def test_invoices(self):
        findings = audit_invoices(self.db, self.book)
        self.assertEqual([(f.invoice_id, f.kind, f.difference_cents, f.cause)
                          for f in findings], [
            ("I2", "OVERCHARGE", 6600, "LINEHAUL 60.00 too high (240.00 for 180.00); "
                                       "FUEL 6.00 too high (24.00 for 18.00)"),
            ("I5", "DUPLICATE", 36000, "")])
        replayed = audit_invoices(self.db, self.book, use_lines=False)[0]
        self.assertEqual(replayed.cause, "weight break discount not applied")

        delivered = dict(self.db.execute("SELECT shipment_id, delivered_date FROM shipments"))
        items = claim_items(findings, delivered, AS_OF, 180)
        self.assertEqual([(i.finding.invoice_id, i.deadline, i.days_left) for i in items],
                         [("I5", "2025-09-01", -121), ("I2", "2025-09-06", -116)])
        in_time = claim_items(findings, delivered, "2025-09-01", 180)
        self.assertEqual(by_carrier(in_time)[0].claim_cents, 6600)
        self.assertEqual(by_carrier(in_time)[1].claim_cents, 36000)

    def test_stops(self):
        route, = plan(read_stops(FOLDER / "stops.csv"))
        self.assertIn([s.stop_id for s in route], (["N", "NE", "E"], ["E", "NE", "N"]))
        self.assertAlmostEqual(route_km(route), 40)
        self.assertAlmostEqual(route_minutes(route, Truck()), 98.33, places=2)

    def test_award(self):
        lanes = [LaneDemand("X", "L1", 1, {"A": 30, "B": 10, "C": 50}),
                 LaneDemand("X", "L2", 1, {"A": 30, "C": 80}),
                 LaneDemand("X", "L3", 1, {"A": 20, "B": 60})]
        limits = {"A": 1, "B": 1}
        self.assertEqual(lane_by_lane(lanes).cost_cents(lanes), 60)
        regret = by_regret(lanes, limits)
        self.assertEqual(regret.cost_cents(lanes), 140)
        self.assertEqual(regret.shipments[("X", "L1")], {"C": 1})
        best = cheapest(lanes, limits)
        self.assertEqual(best.cost_cents(lanes), 110)
        self.assertEqual([best.shipments[("X", lane)] for lane in ("L1", "L2", "L3")],
                         [{"B": 1}, {"C": 1}, {"A": 1}])
        self.assertEqual(capacity_value(lanes, limits, 0.0, 1.0), {"A": 50, "B": 10})

    def test_discount_offer(self):
        base, offers = read_offers(self.db)
        shipments = self.db.execute("SELECT * FROM shipments ORDER BY shipment_id").fetchall()
        result = compare_offer(shipments, self.book, base, offers["A1"])
        self.assertEqual([(p.offer.density_class, p.offer.gross_cents, p.offer.linehaul_cents,
                           p.tariff_cents) for p in result.priced], [
            ("65", 40000, 12000, 15000), ("250", 64000, 19200, 18000),
            ("65", 72000, 21600, 28800), ("70", 15000, 6000, 6500)])
        self.assertEqual((result.offer_cents, result.tariff_cents), (58800, 68300))
        self.assertEqual(offer_total(result, 6460), 68304)
        self.assertEqual(break_even_discount(result), 6461)

    def test_tender_acceptance(self):
        acceptance = AcceptanceRates(self.db, AS_OF)
        self.assertAlmostEqual(acceptance.rate("A1", "CHI", "DAL"), 0.5850, places=4)
        self.assertAlmostEqual(acceptance.rate("B1", "CHI", "DAL"), 0.7685, places=4)
        lanes = compare_all(self.db, self.book, LateRates(self.db, AS_OF),
                            calendar_from(self.db), as_of=AS_OF)
        guide, = lane_guides(lanes, acceptance, 4000, 3000)
        self.assertAlmostEqual(guide.usual.spot_cents, 32407, places=0)
        self.assertEqual([c.carrier_id for c in guide.usual.order], ["A1", "B1"])
        self.assertEqual([c.carrier_id for c in guide.best.order], ["B1", "A1"])
        self.assertIn("$317.66 a load, against $304.69 for B1", guide.reason)
        self.assertAlmostEqual(guide.usual.expected_cost_cents(), 27798, places=0)
        self.assertAlmostEqual(guide.best.expected_cost_cents(), 27215, places=0)


if __name__ == "__main__":
    unittest.main()
