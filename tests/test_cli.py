import contextlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lanescore.cli import main


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.data = cls.temp.name
        cls.db = str(Path(cls.data) / "freight.db")
        cls.run_cli("generate", "--data", cls.data, "--shipments", "1500")
        cls.loaded = cls.run_cli("load", "--data", cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @staticmethod
    def run_cli(*args):
        """(exit code, stdout, stderr)"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_load_reports_rejects(self):
        self.assertIn("15 rows rejected", self.loaded[1])

    def test_kpi_for_every_grouping(self):
        for group in ("carrier", "lane", "month", "carrier_lane", "all"):
            code, out, _ = self.run_cli("kpi", "--by", group, "--db", self.db)
            self.assertEqual(code, 0)
            self.assertIn("on time", out)

    def test_database_from_an_older_version_asks_for_a_new_load(self):
        old = str(Path(self.data) / "old.db")
        connection = sqlite3.connect(old)
        connection.execute("CREATE TABLE carriers (carrier_id TEXT)")
        connection.close()
        code, _, err = self.run_cli("kpi", "--db", old)
        self.assertEqual(code, 1)
        self.assertIn("made by an older version; run 'load' again", err)

    def test_tenders_list_acceptance_and_changed_lanes(self):
        code, out, _ = self.run_cli("tenders", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertIn("refusals counted", out)
        changed = out.split("reason")[1].strip().splitlines()
        everything = self.run_cli("tenders", "--all", "--db", self.db)[1]
        self.assertGreater(len(everything.split("reason")[1].strip().splitlines()),
                           len(changed))
        free = self.run_cli("tenders", "--refusal-cost", "0", "--db", self.db)[1]
        self.assertEqual(free.split("reason")[1].strip(), "")

    def test_offers_for_every_carrier_and_one(self):
        code, out, _ = self.run_cli("offers", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 9)
        code, out, _ = self.run_cli("offers", "--carrier", "C4", "--db", self.db)
        self.assertIn("The FAK rule rated", out)
        code, _, err = self.run_cli("offers", "--carrier", "C9", "--db", self.db)
        self.assertEqual((code, err.strip()), (1, "error: C9 has made no offer"))

    def test_award_keeps_capacity_and_explains_lanes(self):
        code, out, _ = self.run_cli("award", "--db", self.db, "--backup-share", "10")
        self.assertEqual(code, 0)
        for method in ("lane by lane", "regret", "cheapest"):
            self.assertIn(method, out)
        self.assertIn("10% is kept for a second carrier", out)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as err:
            main(["award", "--db", self.db, "--backup-share", "80"])
        self.assertIn("must be from 0 to 50", err.getvalue())

    def test_transit_lists_every_carrier(self):
        self.assertEqual(len(self.run_cli("transit", "--db", self.db)[1].splitlines()), 9)

    def test_compare_all_lanes_and_one_lane(self):
        self.assertEqual(len(self.run_cli("compare", "--db", self.db)[1].splitlines()), 41)
        code, out, _ = self.run_cli("compare", "--lane", "CHI-DAL", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertIn("CHI-DAL  1", out)

    def test_unknown_lane_is_an_error(self):
        code, _, err = self.run_cli("compare", "--lane", "AAA-BBB", "--db", self.db)
        self.assertEqual(code, 1)
        self.assertIn("AAA-BBB", err)

    def test_audit_and_routes(self):
        out = self.run_cli("audit", "--db", self.db)[1]
        self.assertIn("OVERCHARGE", out)
        self.assertIn("Claims as of 2025-12-31, filed within 180 days", out)
        late = self.run_cli("audit", "--window", "1", "--db", self.db)[1]
        self.assertRegex(late.split("Claims")[1], r"C\d +0 +0\.00 +now +[1-9]")
        self.assertIn("total", self.run_cli("routes", "--stops", f"{self.data}/stops.csv")[1])

    def test_stops_file_without_a_column(self):
        path = Path(self.data) / "short.csv"
        path.write_text("stop_id,x_km\nA,1\n")
        code, _, err = self.run_cli("routes", "--stops", str(path))
        self.assertEqual(code, 1)
        self.assertIn("weight_lb", err)

    def test_missing_database(self):
        code, _, err = self.run_cli("kpi", "--db", "no-such.db")
        self.assertEqual(code, 2)
        self.assertIn("generate", err)
        self.assertFalse(Path("no-such.db").exists())


if __name__ == "__main__":
    unittest.main()
