import unittest

from lanescore.compare import LaneComparison, Option
from lanescore.explain import explain_lane


def lane(*options, shipments=10, basket=10):
    return LaneComparison("CHI", "DAL", shipments, basket, options, {})


# With a late cost of $150: 200 + 0.5 x 150 = 275 and 220 + 0.1 x 150 = 235.
CHEAP_LATE = Option("C1", 20000.0, 0.5, 27500.0)
DEAR_PUNCTUAL = Option("C2", 22000.0, 0.1, 23500.0)


class ExplainTests(unittest.TestCase):
    def test_figures_in_the_sentences(self):
        sentences = explain_lane(lane(DEAR_PUNCTUAL, CHEAP_LATE), 15000)
        self.assertEqual(sentences, [
            "C2 has the lowest risk cost: $220.00 average freight plus $15.00 for an estimated "
            "10.0% of deliveries being late.",
            "C1 charges $20.00 less freight, but its late deliveries cost $60.00 more.",
            "The second choice, C1, costs $40.00 more per shipment.",
            "It stays the first choice while a late delivery costs more than $50.00; the cost used "
            "here is $150.00.",
        ])

    def test_upper_limit(self):
        cheap_first = lane(Option("C1", 20000.0, 0.5, 22000.0),
                           Option("C2", 22000.0, 0.1, 22400.0))
        self.assertIn("less than $50.00", " ".join(explain_lane(cheap_first, 4000)))

    def test_carrier_that_is_cheaper_and_more_punctual(self):
        sentences = explain_lane(lane(Option("C1", 20000.0, 0.1, 21500.0), Option(
            "C2", 22000.0, 0.1, 23500.0)), 15000)
        self.assertIn("It stays the first choice whatever a late delivery costs.", sentences)

    def test_single_and_no_carrier_and_small_basket(self):
        self.assertIn("no second carrier", explain_lane(lane(CHEAP_LATE), 15000)[1])
        self.assertEqual(explain_lane(lane(), 15000), ["No carrier qualifies on CHI-DAL."])
        self.assertIn("3 of 10 shipments", explain_lane(lane(CHEAP_LATE, basket=7), 15000)[-1])


if __name__ == "__main__":
    unittest.main()
