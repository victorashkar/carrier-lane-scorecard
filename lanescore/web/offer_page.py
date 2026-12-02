"""Try a carrier's discount offer against its own tariff, and change its terms."""
from dataclasses import replace

from flask import Blueprint, render_template, request

from ..class_tariff import read_offers
from ..freight_class import CLASSES
from ..money import format_usd
from ..offer_compare import break_even_discount, compare_offer
from ..offer_explain import reasons
from ..tariffs import TariffBook
from .charts import paired_bars
from .export import csv_download
from .inputs import InputError, money, one_of, percentage
from .store import open_data

pages = Blueprint("offers", __name__, url_prefix="/offers")
TERMS = ("carrier", "discount", "minimum", "fak_class", "fak_up_to")


def _offer(offers):
    """The chosen carrier's offer with the terms typed into the form."""
    carriers = sorted(offers)
    offer = offers[one_of(request.args, "carrier", "Carrier", carriers, carriers[0])]
    if request.args.get("terms") != "typed":  # the terms in discounts.csv
        return offer
    fak_class = one_of(request.args, "fak_class", "FAK class", ("", *CLASSES), "") or None
    fak_up_to = one_of(request.args, "fak_up_to", "FAK up to class", ("", *CLASSES), "") or None
    if (fak_class is None) != (fak_up_to is None):
        raise InputError("FAK: give both the class and the highest class it applies to, "
                         "or neither")
    return replace(
        offer,
        discount_bp=percentage(request.args, "discount", "Discount", offer.discount_bp),
        absolute_min_cents=money(request.args, "minimum", "Absolute minimum",
                                 offer.absolute_min_cents, 100000),
        fak_class=fak_class, fak_up_to=fak_up_to)


def _comparison():
    with open_data() as connection:
        base, offers = read_offers(connection)
        if not offers or not base:
            return None
        offer = _offer(offers)
        shipments = connection.execute(
            "SELECT * FROM shipments ORDER BY shipment_id").fetchall()
        return offers, compare_offer(shipments, TariffBook(connection), base, offer)


@pages.get("/")
def index():
    found = _comparison()
    if found is None:
        return render_template("offers.html", comparison=None)
    offers, comparison = found
    by_class = comparison.by_class()
    chart = paired_bars("Linehaul by freight class", ("own tariff", "offer"), [
        (f"class {t.freight_class}", t.tariff_cents, t.offer_cents) for t in by_class],
        lambda cents: format_usd(round(cents)))
    return render_template(
        "offers.html", comparison=comparison, carriers=sorted(offers), classes=CLASSES,
        offer=comparison.offer, filed=offers[comparison.offer.carrier_id], by_class=by_class,
        break_even=break_even_discount(comparison), reasons=reasons(comparison), chart=chart,
        query={name: request.args.get(name, "") for name in (*TERMS, "terms")})


@pages.get("/export.csv")
def export():
    found = _comparison()
    if found is None:
        raise InputError("No discount offers are loaded.")
    _, comparison = found
    rows = [(p.shipment_id, p.lane, p.weight_lb, p.volume_ft3, p.offer.density_class,
             p.offer.rated_class, format_usd(p.tariff_cents), format_usd(p.offer.gross_cents),
             format_usd(p.offer.discount_cents), format_usd(p.offer.linehaul_cents),
             int(p.offer.absolute_minimum_applied)) for p in comparison.priced]
    return csv_download(
        f"offer_{comparison.offer.carrier_id}.csv",
        ["shipment_id", "lane", "weight_lb", "volume_ft3", "density_class", "rated_class",
         "tariff_usd", "base_gross_usd", "discount_usd", "offer_usd", "absolute_minimum"],
        rows)
