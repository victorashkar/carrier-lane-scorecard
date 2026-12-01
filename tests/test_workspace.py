import tempfile
import unittest
from pathlib import Path

from lanescore.workspace import Workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Workspace(Path(folder.name) / "data")

    def test_sample_gives_a_database_and_lists_rejects(self):
        self.assertFalse(self.workspace.has_data())
        self.workspace.load_sample(500, 7)
        counts = self.workspace.row_counts()
        self.assertEqual((counts["shipments"], counts["carriers"]), (500, 8))
        self.assertEqual(len(self.workspace.rejects()), 5)
        self.assertTrue(self.workspace.stops.exists())

    def test_one_uploaded_file_replaces_only_that_file(self):
        self.workspace.load_sample(500, 7)
        before = self.workspace.row_counts()
        self.workspace.load_uploads({"holidays.csv": b"day\n2025-01-01\n"})
        after = self.workspace.row_counts()
        self.assertEqual(after.pop("holidays"), 1)
        before.pop("holidays")
        self.assertEqual(after, before)

    def test_failed_upload_keeps_the_old_data(self):
        self.workspace.load_sample(500, 7)
        before = self.workspace.row_counts()
        with self.assertRaisesRegex(ValueError, "holidays.csv has no column day"):
            self.workspace.load_uploads({"holidays.csv": b"date\n2025-01-01\n"})
        self.assertEqual(self.workspace.row_counts(), before)
        self.assertIn("day", (self.workspace.folder / "holidays.csv").read_text())

    def test_failed_rebuild_keeps_the_old_database(self):
        self.workspace.load_sample(500, 7)
        (self.workspace.folder / "rates.csv").unlink()
        with self.assertRaisesRegex(ValueError, "rates.csv is missing"):
            self.workspace.rebuild()
        self.assertEqual(self.workspace.row_counts()["shipments"], 500)
        self.assertEqual(list(self.workspace.folder.glob("new-*")), [])

    def test_stops_are_checked_when_they_are_uploaded(self):
        self.workspace.load_sample(100, 7)
        before = self.workspace.stops.read_bytes()
        header = b"\xef\xbb\xbfstop_id,x_km,y_km,weight_lb,service_min\n"
        with self.assertRaisesRegex(ValueError, "^stops.csv line 2: weight must be positive"):
            self.workspace.load_uploads({"stops.csv": header + b"A,1,1,-5,10\n"})
        self.assertEqual(self.workspace.stops.read_bytes(), before)
        self.workspace.load_uploads({"stops.csv": header + b"A,1,1,5,10\n"})

    def test_first_upload_must_be_complete(self):
        with self.assertRaisesRegex(ValueError, "carriers.csv is missing"):
            self.workspace.load_uploads({"holidays.csv": b"day\n"})
        self.assertFalse(self.workspace.has_data())

    def test_unexpected_names_are_refused(self):
        for name in ("notes.txt", "../carriers.csv", "freight.db"):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "unexpected file"):
                self.workspace.load_uploads({name: b""})
        with self.assertRaisesRegex(ValueError, "at least one"):
            self.workspace.load_uploads({})

    def test_number_too_large_for_the_database_is_rejected(self):
        self.workspace.load_sample(100, 7)
        rows = (self.workspace.folder / "carriers.csv").read_bytes()
        self.workspace.load_uploads(
            {"carriers.csv": rows + b"C9,Big,18," + b"9" * 30 + b"\n"})
        self.assertIn("carriers.csv", [r.file for r in self.workspace.rejects()])


if __name__ == "__main__":
    unittest.main()
