"""Open the loaded data for one page."""
from contextlib import contextmanager

from flask import current_app

from .inputs import InputError


@contextmanager
def open_data():
    workspace = current_app.config["WORKSPACE"]
    if not workspace.has_data():
        raise InputError("No data is loaded yet. Load it on the Data page first.")
    connection = workspace.connect()
    try:
        yield connection
    finally:
        connection.close()
