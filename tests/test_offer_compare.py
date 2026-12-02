import unittest

from lanescore.class_tariff import DiscountOffer, read_offers
from lanescore.offer_compare import break_even_discount, compare_offer, offer_total
from lanescore.offer_explain import reasons
from lanescore.tariffs import TariffBook
from tests.helpers import add_rate, add_shipment, make_db


class OfferCompareTests(unittest.TestCase):
    """C1's own tariff on CHI-DAL is $20.00 per 100 lb with a minimum density of 10 lb/ft3.
    The base tariff has class 70 at $50.00 and class 175 at $120.00, no minimum."""

    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)
        add_rate(self.db, "C1", 2000)
        add_rate(self.db, "C2", 2500, lane=("CHI", "MIA"))
        for freight_class, cents in (("70", 5000), ("175", 12000)):
            for lane in (("CHI", "DAL"), ("CHI", "MIA")):
                self.db.execute("INSERT INTO base_rates VALUES (?, ?, ?, 0, ?, 0)",
                                (*lane, freight_class, cents))
        self.db.execute("INSERT INTO discount_offers VALUES ('C1', 6000, 5000, NULL, NULL)")
        add_shipment(self.db, "A", weight=1000, volume=50)   # 20 lb/ft3, class 70
        add_shipment(self.db, "B", "C2", weight=500, volume=100)  # 5 lb/ft3, class 175
        add_shipment(self.db, "C", weight=100, volume=5)     # class 70, a small one
        add_shipment(self.db, "D", "C2", lane=("CHI", "MIA"))  # C1 has no tariff here
        self.base, self.offers = read_offers(self.db)
        self.rows = self.db.execute("SELECT * FROM shipments ORDER BY shipment_id").fetchall()

    def compare(self, offer=None):
        return compare_offer(self.rows, TariffBook(self.db), self.base,
                             offer or self.offers["C1"])

    def test_hand_computed_totals(self):
        result = self.compare()
        # tariff: A 10 x $20 = $200; B billed as 1,000 lb (100 ft3 x 10) = $200; C $20.
        # offer:  A $500 less 60 % = $200; B 5 x $120 less 60 % = $240; C $20, raised
        #         to the $50 absolute minimum.
        self.assertEqual([p.shipment_id for p in result.priced], ["A", "B", "C"])
        self.assertEqual([p.tariff_cents for p in result.priced], [20000, 20000, 2000])
        self.assertEqual([p.offer.linehaul_cents for p in result.priced], [20000, 24000, 5000])
        self.assertEqual((result.tariff_cents, result.offer_cents), (42000, 49000))
        self.assertEqual(result.lanes, ("CHI-DAL",))
        by_class = {t.freight_class: t for t in result.by_class()}
        self.assertEqual(by_class["70"].saving_cents, -3000)
        self.assertEqual(by_class["70"].at_absolute_minimum, 1)
        self.assertEqual(by_class["175"].saving_cents, -4000)

    def test_break_even_discount(self):
        # 1,100 x (1 - d) + 50 <= 420 needs d >= 66.36 %; whole basis points round up.
        result = self.compare()
        self.assertEqual(break_even_discount(result), 6637)
        self.assertLessEqual(offer_total(result, 6637), result.tariff_cents)
        self.assertGreater(offer_total(result, 6636), result.tariff_cents)
        self.assertEqual(offer_total(result, 6000), result.offer_cents)

    def test_absolute_minimum_can_rule_out_any_discount(self):
        # Three shipments at a $200 minimum are $600, more than the $420 of the tariff.
        result = self.compare(DiscountOffer("C1", 6000, 20000))
        self.assertIsNone(break_even_discount(result))

    def test_carrier_without_tariff_or_base_rates_prices_nothing(self):
        self.assertEqual(self.compare(DiscountOffer("C9", 6000, 0)).priced, ())
        self.db.execute("DELETE FROM base_rates WHERE dest = 'DAL'")
        self.base, _ = read_offers(self.db)
        self.assertIsNone(break_even_discount(self.compare()))

    def test_reasons_give_the_numbers_above(self):
        self.assertEqual(reasons(self.compare()), [
            "On 3 past shipments on 1 lane, C1's own tariff charges $420.00 in linehaul "
            "and the offer $490.00: the offer is $70.00 (16.7%) dearer.",
            "The offer would cost the same as the tariff at a discount of 66.37%; "
            "it offers 60.00%.",
            "The absolute minimum of $50.00 set the price of 1 small shipment."])
        fak = reasons(self.compare(DiscountOffer("C1", 6000, 5000, "70", "175")))
        self.assertIn("The FAK rule rated 1 shipment of class 175 or below as class 70.", fak)
        self.assertIn("No discount can match the tariff", reasons(
            self.compare(DiscountOffer("C1", 6000, 20000)))[1])


if __name__ == "__main__":
    unittest.main()
