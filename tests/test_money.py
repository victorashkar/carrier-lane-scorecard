import unittest

from lanescore.money import divide_half_up, format_usd, readable_usd, to_cents, to_mills


class MoneyTests(unittest.TestCase):
    def test_parses_dollars_exactly(self):
        self.assertEqual(to_cents("0.29"), 29)
        self.assertEqual(to_cents(" 1200 "), 120000)

    def test_rejects_bad_amounts(self):
        for text in ("", "abc", "1.005", "NaN", "Infinity"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                to_cents(text)

    def test_fuel_prices_keep_three_decimals(self):
        self.assertEqual(to_mills("3.859"), 3859)
        with self.assertRaisesRegex(ValueError, "tenth-of-a-cent"):
            to_mills("3.8595")

    def test_format_round_trips(self):
        for cents in (0, 5, 99, 100, 123456):
            self.assertEqual(to_cents(format_usd(cents)), cents)
        self.assertEqual(format_usd(-5), "-0.05")

    def test_readable_amounts_group_thousands(self):
        self.assertEqual(readable_usd(410822491), "4,108,224.91")
        self.assertEqual(readable_usd(-99999), "-999.99")
        self.assertEqual(readable_usd(-123456), "-1,234.56")

    def test_half_rounds_up(self):
        self.assertEqual(divide_half_up(5, 10), 1)
        self.assertEqual(divide_half_up(4, 10), 0)
        self.assertEqual(divide_half_up(25, 10), 3)


if __name__ == "__main__":
    unittest.main()
