import csv
import random
import tempfile
import unittest
from datetime import date
from pathlib import Path

from lanescore import db
from lanescore.acceptance import AcceptanceRates
from lanescore.class_tariff import read_offers
from lanescore.fuel import read_fuel
from lanescore.generate import delay_days, generate, true_late_probability
from lanescore.load import load_file
from lanescore.money import to_cents


class GenerateTests(unittest.TestCase):
    def folder(self, **options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        generate(folder.name, **options)
        return Path(folder.name)

    def test_same_seed_gives_identical_files(self):
        first = self.folder(shipments=300, seed=3)
        second = self.folder(shipments=300, seed=3)
        names = sorted(p.name for p in first.iterdir())
        self.assertEqual(names, sorted(p.name for p in second.iterdir()))
        for name in names:
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)

    def test_only_planted_rows_are_rejected(self):
        folder = self.folder(shipments=1000)
        connection = db.create()
        self.addCleanup(connection.close)
        for name in ("carriers.csv", "capacity.csv", "accessorials.csv", "rates.csv"):
            self.assertEqual(load_file(connection, folder / name)[1], [])
        loaded, rejects = load_file(connection, folder / "shipments.csv")
        self.assertEqual(loaded, 1000)
        self.assertEqual(len(rejects), 10)

    def test_truth_covers_every_rated_lane(self):
        folder = self.folder(shipments=10)

        def lanes(name):
            with (folder / name).open(newline="") as handle:
                return {(r["carrier_id"], r["origin"], r["dest"]) for r in csv.DictReader(handle)}

        self.assertEqual(lanes("truth_late.csv"), lanes("rates.csv"))

    def test_fuel_tables_give_the_fixed_rate_at_the_starting_price(self):
        folder = self.folder(shipments=10)
        connection = db.create()
        self.addCleanup(connection.close)
        for name in ("carriers.csv", "fuel_schedules.csv", "diesel_prices.csv"):
            self.assertEqual(load_file(connection, folder / name)[1], [])
        schedules, prices = read_fuel(connection)
        fixed = dict(connection.execute("SELECT carrier_id, fuel_bp FROM carriers").fetchall())
        self.assertEqual({c: t.surcharge_bp(3600) for c, t in schedules.items()}, fixed)
        self.assertEqual(prices.on("2025-01-01")[0], "2024-12-30")  # the week of 1 January
        self.assertEqual(prices.on("2025-12-31")[0], "2025-12-29")

    def test_base_tariff_covers_every_lane_and_class(self):
        folder = self.folder(shipments=10)
        connection = db.create()
        self.addCleanup(connection.close)
        for name in ("carriers.csv", "rates.csv", "base_rates.csv", "discounts.csv"):
            self.assertEqual(load_file(connection, folder / name)[1], [])
        base, offers = read_offers(connection)
        lanes = set(connection.execute("SELECT DISTINCT origin, dest FROM rates").fetchall())
        self.assertEqual(set(base), {tuple(lane) for lane in lanes})
        for tariff in base.values():
            class_100 = tariff.breaks_by_class["100"][0].cents_per_cwt
            self.assertLess(tariff.breaks_by_class["70"][0].cents_per_cwt, class_100)
            self.assertGreater(tariff.breaks_by_class["175"][0].cents_per_cwt, class_100)
        self.assertEqual(sorted(offers), [f"C{n}" for n in range(1, 9)])

    def test_invoice_lines_add_up_except_for_typing_errors(self):
        folder = self.folder(shipments=3000)

        def rows(name):
            with (folder / name).open(newline="") as handle:
                return list(csv.DictReader(handle))

        listed = {}
        for line in rows("invoice_lines.csv"):
            listed[line["invoice_id"]] = listed.get(line["invoice_id"], 0) + to_cents(
                line["amount_usd"])
        typos = {r["invoice_id"] for r in rows("truth_invoices.csv") if r["error"] == "TYPO"}
        invoices = rows("invoices.csv")
        self.assertEqual(set(listed), {r["invoice_id"] for r in invoices})
        for invoice in invoices:
            gap = listed[invoice["invoice_id"]] - to_cents(invoice["billed_usd"])
            self.assertEqual(gap, 1000 if invoice["invoice_id"] in typos else 0)

    def test_tender_history_estimates_the_true_acceptance(self):
        folder = self.folder(shipments=6000)
        connection = db.create()
        self.addCleanup(connection.close)
        for name in ("carriers.csv", "tenders.csv"):
            self.assertEqual(load_file(connection, folder / name)[1], [])
        rates = AcceptanceRates(connection, "2025-12-31", prior_weight=0)
        with (folder / "truth_acceptance.csv").open(newline="") as handle:
            truth = list(csv.DictReader(handle))
        accepted = sum(rates.record(r["carrier_id"], r["origin"], r["dest"])[0] for r in truth)
        self.assertEqual(accepted, 6000)  # one acceptance per shipment
        for carrier_id in ("C1", "C6"):
            rows = [r for r in truth if r["carrier_id"] == carrier_id]
            offered = sum(rates.record(carrier_id, r["origin"], r["dest"])[1] for r in rows)
            # Accepted / offered estimates the acceptance rate averaged over the loads.
            expected = sum(rates.record(carrier_id, r["origin"], r["dest"])[0]
                           / float(r["acceptance"]) for r in rows)
            self.assertAlmostEqual(offered / expected, 1, delta=0.05)

    def test_true_probability_matches_simulation(self):
        rng = random.Random(1)
        offer = {"carrier_id": "C1", "delay": 0.4, "transit": 2}
        draws = 40000
        for standard in (2, 3, 4):
            late = sum(2 + delay_days(rng, 0.4) > standard for _ in range(draws)) / draws
            self.assertAlmostEqual(late, true_late_probability(offer, standard), delta=0.01)

    def test_too_slow_carrier_is_always_late(self):
        self.assertEqual(true_late_probability({"carrier_id": "C1", "delay": 0.1, "transit": 4}, 3),
                         1.0)

    def test_worsening_carrier_is_late_more_often_from_july(self):
        offer = {"carrier_id": "C2", "delay": 0.2, "transit": 2}
        self.assertEqual(true_late_probability(offer, 3, date(2025, 6, 30)), 0.1)
        self.assertEqual(true_late_probability(offer, 3), 0.25)  # 0.2 x 2.5 / 2
        folder = self.folder(shipments=6000)
        with (folder / "shipments.csv").open(newline="") as handle:
            rows = [r for r in csv.DictReader(handle) if r["carrier_id"] == "C2"
                    and r["delivered_date"] and not r["shipment_id"].startswith("BAD")]

        def late_share(first_half):
            chosen = [r for r in rows if (r["ship_date"] < "2025-07-01") == first_half]
            return sum(r["delivered_date"] > r["promised_date"] for r in chosen) / len(chosen)

        # Less than 2.5 times, because shipments of a too-slow offer were always late.
        self.assertGreater(late_share(False), 1.3 * late_share(True))


if __name__ == "__main__":
    unittest.main()
