import tempfile
import unittest
from pathlib import Path

from lanescore import db
from lanescore.compare import compare_all
from lanescore.generate import DESTS, ORIGINS, generate
from lanescore.load import FILES, load_file
from lanescore.reliability import LateRates
from lanescore.tariffs import TariffBook
from lanescore.workdays import calendar_from

AS_OF = "2025-12-31"


class GeneratedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        folder = Path(cls.temp.name)
        generate(folder, shipments=2000)
        cls.db = db.create()
        for name in FILES:
            if name != "invoices.csv":
                load_file(cls.db, folder / name)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.temp.cleanup()

    def compare(self, as_of=AS_OF):
        return compare_all(self.db, TariffBook(self.db), LateRates(self.db, as_of),
                           calendar_from(self.db), as_of=as_of)

    def test_every_lane_is_ranked_best_first(self):
        results = self.compare()
        self.assertEqual(len(results), len(ORIGINS) * len(DESTS))
        for lane in results:
            costs = [option.risk_cost_cents for option in lane.options]
            self.assertTrue(costs)
            self.assertEqual(costs, sorted(costs))

    def test_each_rated_carrier_is_either_ranked_or_explained(self):
        book = TariffBook(self.db)
        for lane in self.compare():
            seen = {o.carrier_id for o in lane.options} | set(lane.excluded)
            self.assertEqual(sorted(seen), book.carriers_on(lane.origin, lane.dest))

    def test_report_date_limits_the_shipments(self):
        early = sum(lane.shipments for lane in self.compare("2025-03-31"))
        self.assertLess(early, 2000)
        self.assertEqual(early, self.db.execute(
            "SELECT COUNT(*) FROM shipments WHERE ship_date <= '2025-03-31'").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
