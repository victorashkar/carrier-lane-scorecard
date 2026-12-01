import csv
import tempfile
import unittest
from pathlib import Path

from lanescore.compare import LaneComparison, Option
from lanescore.report import routing_guide, write_report
from tests.helpers import add_shipment, make_db

CHEAP_LATE = Option("C1", 20000.0, 0.5, 27500.0)
DEAR_PUNCTUAL = Option("C2", 22000.0, 0.1, 23500.0)


def lane(*options):
    return LaneComparison("CHI", "DAL", 10, 10, options, {})


class RoutingGuideTests(unittest.TestCase):
    def test_note_explains_a_dearer_choice(self):
        row = routing_guide([lane(DEAR_PUNCTUAL, CHEAP_LATE)])[0]
        self.assertEqual(row[3:5], ("C2", "C1"))
        self.assertEqual(row[-1], "C1 is cheaper but late more often")

    def test_only_one_carrier(self):
        row = routing_guide([lane(CHEAP_LATE)])[0]
        self.assertEqual(row[3:5], ("C1", ""))
        self.assertEqual(row[-1], "also the lowest freight cost")

    def test_no_carrier(self):
        self.assertEqual(routing_guide([lane()])[0][-1], "no carrier qualifies")


class WriteReportTests(unittest.TestCase):
    def test_files_hold_the_results(self):
        connection = make_db()
        self.addCleanup(connection.close)
        add_shipment(connection, "S1")
        with tempfile.TemporaryDirectory() as folder:
            report, guide = write_report(Path(folder) / "new", connection,
                                         [lane(DEAR_PUNCTUAL)], [], "2025-12-31")
            text = report.read_text(encoding="utf-8")
            self.assertIn("| C1 | 1 | 100.0% |", text)
            self.assertIn("synthetic", text)
            with guide.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["primary"], "C2")
        self.assertEqual(rows[0]["risk_cost_usd"], "235.00")


if __name__ == "__main__":
    unittest.main()
