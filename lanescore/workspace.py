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
from .report import diesel_note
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
        """The database, made again from the CSV files if an older version made it."""
        connection = db.connect(self.database)
        if not db.is_current(connection):
            connection.close()
            self.rebuild()
            connection = db.connect(self.database)
        return connection

    def load_sample(self, shipments, seed, diesel="synthetic"):
        """Replace everything with a generated data set (see generate() for `diesel`)."""
        with tempfile.TemporaryDirectory() as staging:
            generate(staging, shipments, seed, diesel)
            self._install(Path(staging))

    def load_uploads(self, uploads, add=False):
        """Use new content for some files and keep the current ones for the rest.

        `uploads` maps a file name to its bytes. With `add`, the rows of an uploaded
        file are added below those of the loaded file of the same name, so a month
        can be added to a year; rows already loaded are rejected as duplicates.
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
                current = self.folder / name
                if name in uploads and add and current.exists():
                    (staging / name).write_bytes(_rows_added(name, current.read_bytes(),
                                                             uploads[name]))
                elif name in uploads:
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

    def diesel_note(self):
        """Where the loaded diesel prices come from, in a sentence."""
        connection = self.connect()
        try:
            return diesel_note(connection)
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


def _rows_added(name, loaded, new):
    """The loaded CSV with the data rows of `new` below it; both must have the same header."""
    try:
        old_header, _, _ = loaded.decode("utf-8-sig").partition("\n")
        new_header, _, rows = new.decode("utf-8-sig").partition("\n")
    except UnicodeDecodeError:
        raise ValueError(f"{name} is not UTF-8 text; save it as CSV UTF-8") from None
    if new_header.strip() != old_header.strip():
        raise ValueError(f"{name}: the columns differ from the loaded file "
                         f"({new_header.strip()} against {old_header.strip()})")
    if not loaded.endswith(b"\n"):
        loaded += b"\n"
    return loaded + rows.encode("utf-8")
