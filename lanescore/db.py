"""Open SQLite databases that follow schema.sql."""
import re
import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path=":memory:"):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create(path=":memory:"):
    """A new, empty database. An existing file at `path` is replaced."""
    if path != ":memory:":
        Path(path).unlink(missing_ok=True)
    connection = connect(path)
    connection.executescript(SCHEMA.read_text(encoding="utf-8"))
    return connection


def is_current(connection):
    """False for a database made before schema.sql gained a table."""
    wanted = set(re.findall(r"CREATE TABLE (\w+)", SCHEMA.read_text(encoding="utf-8")))
    found = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    return wanted <= found
