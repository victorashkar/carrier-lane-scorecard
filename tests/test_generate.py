import csv
import random
import tempfile
import unittest
from pathlib import Path

from lanescore import db
from lanescore.fuel import read_fuel
from lanescore.generate import delay_days, generate, true_late_probability
from lanescore.load import load_file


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

    def test_true_probability_matches_simulation(self):
        rng = random.Random(1)
        offer = {"delay": 0.4, "transit": 2}
        draws = 40000
        for standard in (2, 3, 4):
            late = sum(2 + delay_days(rng, 0.4) > standard for _ in range(draws)) / draws
            self.assertAlmostEqual(late, true_late_probability(offer, standard), delta=0.01)

    def test_too_slow_carrier_is_always_late(self):
        self.assertEqual(true_late_probability({"delay": 0.1, "transit": 4}, 3), 1.0)


if __name__ == "__main__":
    unittest.main()
