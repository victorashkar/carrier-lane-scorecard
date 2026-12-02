import unittest

from lanescore.class_tariff import class_linehaul, read_offers
from lanescore.rating import quote
from lanescore.money import format_usd
from lanescore.tariffs import TariffBook
from tests.web_case import WebCase


class QuotePageTests(WebCase):
    sample_shipments = 300

    def test_page_shows_what_the_tariff_charges(self):
        connection = self.workspace.connect()
        self.addCleanup(connection.close)
        tariffs = TariffBook(connection).find("CHI", "DAL", "2025-08-04")
        text = self.page("/quote/", lane="CHI-DAL", shipped="2025-08-04", weight="480",
                         volume="20", service="LIFTGATE")
        for tariff in tariffs.values():
            total = quote(tariff, 480, 20, ["LIFTGATE"]).total_cents
            self.assertIn(f"{tariff.carrier_id}: {format_usd(total)}</summary>", text)

    def test_discount_offers_are_worked_out_too(self):
        text = self.page("/quote/", lane="CHI-DAL", shipped="2025-08-04", weight="900",
                         volume="60")
        connection = self.workspace.connect()
        self.addCleanup(connection.close)
        base, offers = read_offers(connection)
        for carrier_id in TariffBook(connection).find("CHI", "DAL", "2025-08-04"):
            price = class_linehaul(base["CHI", "DAL"], offers[carrier_id], 900, 60)
            self.assertIn(f"{carrier_id}: {format_usd(price.linehaul_cents)} against", text)
        self.assertIn("<td>Class</td><td>from the density scale</td><td class=\"num\">70</td>",
                      text)

    def test_tariff_date_matters(self):
        old = self.page("/quote/", lane="CHI-DAL", shipped="2025-06-30")
        new = self.page("/quote/", lane="CHI-DAL", shipped="2025-07-01")
        self.assertNotEqual(old, new)
        self.assertIn("No carrier has a price", self.page("/quote/", shipped="2030-01-01"))

    def test_wrong_input_names_the_field(self):
        for query, message in (
                ({"weight": "0"}, "Weight: must be from 1 to 45000"),
                ({"volume": "big"}, "Volume: &#39;big&#39;"),
                ({"lane": "XXX"}, "Lane: &#39;XXX&#39;"),
                ({"service": "CRANE"}, "Service: &#39;CRANE&#39;"),
                ({"shipped": "2025-13-01"}, "Ship date")):
            with self.subTest(query):
                self.assertIn(message, self.page("/quote/", status=400, **query))


class NoTariffTests(WebCase):
    sample_shipments = 100

    def test_header_only_rates(self):
        header = (self.workspace.folder / "rates.csv").read_bytes().splitlines(True)[0]
        self.workspace.load_uploads({"rates.csv": header})
        self.assertIn("No tariffs are loaded", self.page("/quote/"))


if __name__ == "__main__":
    unittest.main()
