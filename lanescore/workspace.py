"""The folder that holds the CSV files in use and the database made from them.

A load is prepared in a temporary folder and moved into place only when it
succeeds, so a bad file never destroys the data that was already there.
"""
import csv
import shutil
import tempfile
from pathlib import Path

from . import db
from .generate import generate, write_csv
from .load import FILES, Reject, load_directory
from .stops import read_stops

DATABASE = "freight.db"
REJECTS = "rejects.csv"
STOPS = "stops.csv"
INPUT_FILES = (*FILES, STOPS)


class Workspace:
    def __init__(self, folder):
        self.folder = Path(folder)

    @property
    def database(self):
        return self.folder / DATABASE

    @property
    def stops(self):
        return self.folder / STOPS

    def has_data(self):
        return self.database.exists()

    def connect(self):
        return db.connect(self.database)

    def load_sample(self, shipments, seed):
        """Replace everything with a generated data set."""
        with tempfile.TemporaryDirectory() as staging:
            generate(staging, shipments, seed)
            self._install(Path(staging))

    def load_uploads(self, uploads):
        """Use new content for some files and keep the current ones for the rest.

        `uploads` maps a file name to its bytes.
        """
        unknown = sorted(set(uploads) - set(INPUT_FILES))
        if unknown:
            raise ValueError(f"unexpected file {unknown[0]}; expected one of "
                             + ", ".join(INPUT_FILES))
        if not uploads:
            raise ValueError("choose at least one CSV file")
        with tempfile.TemporaryDirectory() as staging:
            staging = Path(staging)
            for name in INPUT_FILES:
                if name in uploads:
                    (staging / name).write_bytes(uploads[name])
                elif (self.folder / name).exists():
                    shutil.copy(self.folder / name, staging / name)
            if STOPS in uploads:
                read_stops(staging / STOPS)  # raises for a file the planner cannot use
            self._install(staging)

    def rebuild(self):
        """Read the CSV files in the folder again. Returns ({file: rows}, [Reject])."""
        return self._build(self.folder)

    def rejects(self):
        path = self.folder / REJECTS
        if not path.exists():
            return []
        with path.open(newline="", encoding="utf-8") as handle:
            return [Reject(r["file"], int(r["line"]), r["reason"])
                    for r in csv.DictReader(handle)]

    def row_counts(self):
        """{table: rows} of the loaded database."""
        connection = self.connect()
        try:
            return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table, _ in FILES.values()}
        finally:
            connection.close()

    def _install(self, staging):
        self._build(staging)
        self.folder.mkdir(parents=True, exist_ok=True)
        for path in staging.iterdir():
            shutil.move(str(path), self.folder / path.name)

    @staticmethod
    def _build(folder):
        """Make the database and the reject list from the CSV files in `folder`."""
        fresh = folder / f"new-{DATABASE}"
        connection = db.create(fresh)
        try:
            counts, rejects = load_directory(connection, folder)
        except ValueError:
            connection.close()
            fresh.unlink()
            raise
        connection.close()
        fresh.replace(folder / DATABASE)
        write_csv(folder / REJECTS, ["file", "line", "reason"],
                  [(r.file, r.line, r.reason) for r in rejects])
        return counts, rejects
