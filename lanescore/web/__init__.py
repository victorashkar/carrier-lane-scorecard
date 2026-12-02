"""The web pages: create_app() builds them around one workspace folder."""
from flask import Flask, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from ..money import format_usd, readable_usd
from ..report import DATA_NOTE, percent
from ..workspace import Workspace
from . import (audit_page, award_page, data_page, kpi_page, lane_page, offer_page,
               quote_page, scorecard_page, stops_page, tender_page)
from .inputs import InputError

MAX_UPLOAD_BYTES = 32 * 1024 * 1024
PAGES = [("data.index", "Data"), ("kpi.index", "On-time KPIs"), ("kpi.months", "Months"),
         ("kpi.transit", "Transit"),
         ("lanes.index", "Lanes"), ("award.index", "Award"),
         ("tenders.index", "Tenders"), ("quote.index", "Quote"),
         ("offers.index", "Offers"),
         ("audit.index", "Invoice audit"),
         ("scorecard.index", "Scorecard"), ("stops.index", "Stops")]


def create_app(folder="data"):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.config["WORKSPACE"] = Workspace(folder)
    for module in (audit_page, award_page, data_page, kpi_page, lane_page, offer_page,
                   quote_page, scorecard_page, stops_page, tender_page):
        app.register_blueprint(module.pages)
    app.jinja_env.filters.update(usd=readable_usd, amount=format_usd, percent=percent)

    @app.context_processor
    def layout():
        return {"pages": PAGES, "data_note": DATA_NOTE}

    @app.get("/")
    def home():
        return redirect(url_for("data.index"))

    @app.before_request
    def same_site_only():
        """A page on another site must not be able to change the loaded data."""
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and origin != request.host_url.rstrip("/"):
            return render_template("error.html", message="request came from another site"), 403
        return None

    @app.errorhandler(InputError)
    def wrong_input(error):
        return render_template("error.html", message=str(error)), 400

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {404: "There is no such page.",
                    413: f"The files are larger than {MAX_UPLOAD_BYTES // 1024 ** 2} MB."}
        message = messages.get(error.code, error.description)
        return render_template("error.html", message=message), error.code

    return app
