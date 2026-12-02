"""Routing guides once carriers' refusals of tenders are counted."""
from dataclasses import dataclass

from flask import Blueprint, render_template, request

from ..acceptance import AcceptanceRates
from ..explain import usd
from ..lane_guides import lane_guides
from ..money import format_usd
from ..stats import wilson_interval
from .charts import bars, rate_ranges
from .export import csv_download
from .inputs import money, whole_number
from .lane_page import compare_from_request
from .store import open_data

pages = Blueprint("tenders", __name__, url_prefix="/tenders")


@dataclass(frozen=True)
class TenderStudy:
    comparison: object  # lane_page.Comparison
    acceptance: AcceptanceRates
    refusal_cents: int
    premium_percent: int
    guides: list

    @property
    def query(self):
        return {**self.comparison.query, "refusal_cost": format_usd(self.refusal_cents),
                "spot_premium": self.premium_percent}


def _study():
    comparison = compare_from_request()
    refusal = money(request.args, "refusal_cost", "Cost of a refused tender", 4000, 100000)
    premium = whole_number(request.args, "spot_premium", "Spot premium", 30, 0, 500)
    with open_data() as connection:
        acceptance = AcceptanceRates(connection, comparison.as_of or "9999-12-31",
                                     comparison.prior_weight)
    return TenderStudy(comparison, acceptance, refusal, premium,
                       lane_guides(comparison.lanes, acceptance, refusal, premium * 100))


def _order(guide):
    return " > ".join(c.carrier_id for c in guide.order) or "spot"


@pages.get("/")
def index():
    study = _study()
    ranges = [(carrier_id, taken / offered, *wilson_interval(taken, offered),
               f"{carrier_id}: accepted {taken} of {offered} tenders")
              for carrier_id, (taken, offered) in study.acceptance.carriers().items()]
    changed = sorted((g for g in study.guides if g.saving_cents > 0.5),
                     key=lambda g: -g.saving_cents)
    savings = bars("Expected saving per load", [
        (f"{g.origin}-{g.dest}", g.saving_cents) for g in changed],
        max((g.saving_cents for g in changed), default=1), usd) if changed else None
    return render_template(
        "tenders.html", s=study, c=study.comparison, order=_order, changed=changed,
        acceptance_chart=rate_ranges("Share of tenders accepted", ranges) if ranges else None,
        savings_chart=savings)


@pages.get("/export.csv")
def export():
    study = _study()
    return csv_download("tender_guides.csv", [
        "origin", "dest", "shipments", "by_risk_cost", "by_effective_cost",
        "expected_usd_by_risk_cost", "expected_usd_by_effective_cost", "saving_usd",
        "reason"], [
        (g.origin, g.dest, g.shipments, _order(g.usual), _order(g.best),
         format_usd(round(g.usual.expected_cost_cents())),
         format_usd(round(g.best.expected_cost_cents())), format_usd(round(g.saving_cents)),
         g.reason) for g in study.guides])
