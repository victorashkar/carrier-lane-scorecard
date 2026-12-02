"""Price one shipment with every carrier on a lane."""
from datetime import date

from flask import Blueprint, render_template, request

from ..class_tariff import read_offers
from ..kpi import latest_date
from ..money import format_usd
from ..quote_steps import offer_steps, quote_steps
from ..rating import NoPrice, quote
from ..tariffs import TariffBook
from ..workdays import calendar_from
from .charts import stacked_bars
from .inputs import iso_date, one_of, whole_number
from .store import open_data

pages = Blueprint("quote", __name__, url_prefix="/quote")


def _offers(tariffs, calendar, shipped, weight, volume, codes):
    """(offers from cheap to dear, {carrier: why there is no price})"""
    offers, without_price = [], {}
    for carrier_id, tariff in tariffs.items():
        try:
            price = quote(tariff, weight, volume, codes)
        except NoPrice as reason:
            without_price[carrier_id] = str(reason)
            continue
        offers.append({
            "carrier": carrier_id, "price": price,
            "steps": quote_steps(tariff, weight, volume, codes),
            "arrives": calendar.add_workdays(date.fromisoformat(shipped), tariff.transit_days),
        })
    offers.sort(key=lambda offer: (offer["price"].total_cents, offer["carrier"]))
    return offers, without_price


def _discount_offers(offers, base, offered, weight, volume):
    """[(carrier, own linehaul, steps under its discount offer)] for the priced carriers."""
    rows = []
    for offer in offered:
        carrier_offer = offers.get(offer["carrier"])
        if carrier_offer and base:
            try:
                steps = offer_steps(base, carrier_offer, weight, volume)
            except NoPrice:
                continue
            rows.append((offer["carrier"], offer["price"].linehaul_cents, steps))
    return rows


@pages.get("/")
def index():
    with open_data() as connection:
        book, calendar = TariffBook(connection), calendar_from(connection)
        services = [row["code"] for row in connection.execute(
            "SELECT DISTINCT code FROM accessorials ORDER BY code")]
        last_day = latest_date(connection)
        base_tariffs, discount_offers = read_offers(connection)
    lanes = [f"{origin}-{dest}" for origin, dest in book.lanes()]
    if not lanes:
        return render_template("quote.html", lanes=lanes)
    lane = one_of(request.args, "lane", "Lane", lanes, lanes[0])
    shipped = iso_date(request.args, "shipped", "Ship date", last_day or date.today().isoformat())
    weight = whole_number(request.args, "weight", "Weight", 750, 1, 45000)
    volume = whole_number(request.args, "volume", "Volume", 60, 1, 4000)
    codes = [one_of({"service": code}, "service", "Service", services, "")
             for code in request.args.getlist("service")]
    tariffs = book.find(*lane.split("-", 1), shipped)
    offers, without_price = _offers(tariffs, calendar, shipped, weight, volume, codes)
    discounted = _discount_offers(discount_offers, base_tariffs.get(tuple(lane.split("-", 1))),
                                  offers, weight, volume)
    chart = stacked_bars("Price by carrier", ("linehaul", "fuel and fees"), [
        (offer["carrier"], offer["price"].linehaul_cents,
         offer["price"].fuel_cents + offer["price"].accessorial_cents)
        for offer in offers], format_usd)
    return render_template(
        "quote.html", lanes=lanes, services=services, lane=lane, shipped=shipped, weight=weight,
        volume=volume, codes=codes, offers=offers, without_price=without_price, chart=chart,
        discounted=discounted)
