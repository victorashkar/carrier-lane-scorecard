import csv
import io
import unittest

from lanescore.class_tariff import read_offers
from lanescore.offer_compare import compare_offer
from lanescore.tariffs import TariffBook
from tests.web_case import WebCase


class OfferPageTests(WebCase):
    sample_shipments = 600

    def rows(self, **query):
        return list(csv.DictReader(io.StringIO(self.page("/offers/export.csv", **query))))

    def test_totals_match_the_calculation(self):
        connection = self.workspace.connect()
        self.addCleanup(connection.close)
        base, offers = read_offers(connection)
        shipments = connection.execute("SELECT * FROM shipments").fetchall()
        expected = compare_offer(shipments, TariffBook(connection), base, offers["C4"])
        text = self.page("/offers/", carrier="C4")
        self.assertIn("68.00% off the base tariff", text)
        self.assertIn("rated as class 70", text)
        self.assertIn(f"{expected.offer_cents // 100:,}.{expected.offer_cents % 100:02d}", text)
        self.assertIn("<svg", text)
        self.assertEqual(len(self.rows(carrier="C4")), len(expected.priced))

    def test_typed_terms_replace_the_filed_ones(self):
        filed = self.rows(carrier="C1")
        free = self.rows(carrier="C1", terms="typed", discount="100", minimum="0")
        self.assertTrue(all(r["offer_usd"] == "0.00" for r in free))
        cheaper = self.rows(carrier="C1", terms="typed", discount="80", minimum="95")
        for before, after in zip(filed, cheaper):
            self.assertLessEqual(float(after["offer_usd"]), float(before["offer_usd"]))
        fak = self.rows(carrier="C1", terms="typed", fak_class="70", fak_up_to="400")
        self.assertEqual({r["rated_class"] for r in fak}, {"70"})
        # Without terms=typed a new carrier starts from its filed terms.
        self.assertEqual(self.rows(carrier="C1", discount="100"), filed)

    def test_wrong_terms_are_named(self):
        for query, message in (
                ({"discount": "101"}, "Discount: must be from 0 to 100"),
                ({"discount": "lots"}, "Discount: &#39;lots&#39; is not a percentage"),
                ({"minimum": "-5"}, "Absolute minimum"),
                ({"fak_class": "70"}, "FAK: give both"),
                ({"fak_class": "90", "fak_up_to": "100"}, "FAK class: &#39;90&#39;"),
                ({"carrier": "C99"}, "Carrier: &#39;C99&#39;")):
            with self.subTest(query):
                self.assertIn(message, self.page("/offers/", status=400, terms="typed",
                                                 **query))


class WithoutOffersTests(WebCase):
    sample_shipments = 100

    def test_page_says_what_to_upload(self):
        header = (self.workspace.folder / "discounts.csv").read_bytes().splitlines(True)[0]
        self.workspace.load_uploads({"discounts.csv": header})
        self.assertIn("No discount offers are loaded", self.page("/offers/"))
        self.assertIn("No discount offers are loaded",
                      self.page("/offers/export.csv", status=400))


class NoDataTests(WebCase):
    def test_asks_for_data_first(self):
        self.assertIn("Load it on the Data page first", self.page("/offers/", status=400))


if __name__ == "__main__":
    unittest.main()
