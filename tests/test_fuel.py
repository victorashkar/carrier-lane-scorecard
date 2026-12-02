import unittest

from lanescore.fuel import DieselPrices, FuelSchedule, read_fuel
from tests.helpers import make_db

# 10 % at $3.00, plus 0.25 % for every full 5 cents above it.
SCHEDULE = FuelSchedule(base_diesel_mills=3000, base_bp=1000, step_mills=50, step_bp=25)


class ScheduleTests(unittest.TestCase):
    def test_full_steps_above_the_base(self):
        # $3.870 is 87 cents above: 17 full steps of 5 cents, 17 x 0.25 = 4.25 points.
        self.assertEqual(SCHEDULE.surcharge_bp(3870), 1425)
        self.assertEqual(SCHEDULE.surcharge_bp(3049), 1000)  # not yet a full step
        self.assertEqual(SCHEDULE.surcharge_bp(3050), 1025)

    def test_below_the_base_steps_down_but_not_below_zero(self):
        self.assertEqual(SCHEDULE.surcharge_bp(2999), 975)  # one started step below
        self.assertEqual(SCHEDULE.surcharge_bp(1000), 0)


class DieselPriceTests(unittest.TestCase):
    def test_price_of_the_week_that_contains_the_day(self):
        prices = DieselPrices([("2025-03-10", 3700), ("2025-03-03", 3650)])
        self.assertIsNone(prices.on("2025-03-02"))
        self.assertEqual(prices.on("2025-03-03"), ("2025-03-03", 3650))
        self.assertEqual(prices.on("2025-03-09"), ("2025-03-03", 3650))
        self.assertEqual(prices.on("2025-12-31"), ("2025-03-10", 3700))
        self.assertFalse(DieselPrices([]))

    def test_read_from_the_database(self):
        connection = make_db()
        self.addCleanup(connection.close)
        connection.execute("INSERT INTO fuel_schedules VALUES ('C1', 3000, 1000, 50, 25)")
        connection.execute("INSERT INTO diesel_prices VALUES ('2025-03-03', 3650)")
        schedules, prices = read_fuel(connection)
        self.assertEqual(schedules, {"C1": SCHEDULE})
        self.assertEqual(prices.on("2025-03-04"), ("2025-03-03", 3650))


if __name__ == "__main__":
    unittest.main()
