"""Load the sample or the user's own CSV files, and show what was rejected."""
from flask import Blueprint, current_app, redirect, render_template, request, send_file, url_for

from ..load import FILES, OPTIONAL
from ..workspace import INPUT_FILES, REJECTS, STOPS
from .inputs import InputError, whole_number

pages = Blueprint("data", __name__, url_prefix="/data")
REJECTS_SHOWN = 50
COLUMNS = {name: list(columns) for name, (_, columns) in FILES.items()}
COLUMNS[STOPS] = ["stop_id", "x_km", "y_km", "weight_lb", "service_min"]


@pages.get("/")
def index():
    return _page()


def _page(error=None):
    workspace = current_app.config["WORKSPACE"]
    loaded = workspace.has_data()
    return render_template(
        "data.html", error=error, columns=COLUMNS, optional=OPTIONAL, rejects_shown=REJECTS_SHOWN,
        counts=workspace.row_counts() if loaded else None, rejects=workspace.rejects(),
        diesel_note=workspace.diesel_note() if loaded else None)


@pages.post("/sample")
def load_sample():
    try:
        shipments = whole_number(request.form, "shipments", "Shipments", 12000, 100, 50000)
        seed = whole_number(request.form, "seed", "Seed", 7, 0, 10 ** 6)
    except InputError as error:
        return _page(error), 400
    diesel = "eia" if request.form.get("real_diesel") == "on" else "synthetic"
    current_app.config["WORKSPACE"].load_sample(shipments, seed, diesel)
    return redirect(url_for("data.index"))


@pages.post("/upload")
def upload():
    files = {f.filename: f.read() for f in request.files.getlist("files") if f.filename}
    try:
        current_app.config["WORKSPACE"].load_uploads(files, add=request.form.get("add") == "on")
    except ValueError as error:
        return _page(error), 400
    return redirect(url_for("data.index"))


@pages.get("/files/<name>")
def download(name):
    path = current_app.config["WORKSPACE"].folder / name
    if name not in (*INPUT_FILES, REJECTS) or not path.exists():
        raise InputError(f"there is no file {name}; load data first")
    return send_file(path.resolve(), as_attachment=True)
