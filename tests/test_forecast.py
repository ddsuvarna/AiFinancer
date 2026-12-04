import unittest
from decimal import Decimal as D

from calculator import forecast
from main import SingleExpenseInput, calculate
from plan import PlanInput


class ForecastTests(unittest.TestCase):
    def test_minimum_monthly_contribution_to_the_paisa(self):
        spend = [D(0), D(0), D(1500)]
        balances, minimum = forecast(D(1000), D(100), spend, D(0), D(0), 0)
        self.assertEqual(balances, (D(1100), D(1200), D(-200)))
        self.assertEqual(minimum, D("166.67"))
        self.assertLess(min(forecast(D(1000), D("166.66"), spend, D(0), D(0), 0)[0]), 0)
        self.assertGreaterEqual(min(forecast(D(1000), minimum, spend, D(0), D(0), 0)[0]), 0)

    def test_growth_order_and_month_zero_gift(self):
        balances, minimum = forecast(D(1000), D(100), [D(50), D(75)], D(6), D(50), 0)
        self.assertEqual(balances, (D("1100.00"), D("1130.35")))
        self.assertEqual(minimum, D(0))

    def test_late_gift_cannot_cover_earlier_shortfall(self):
        balances, minimum = forecast(D(0), D(0), [D(100), D(0)], D(0), D(200), 1)
        self.assertEqual(balances, (D(-100), D(100)))
        self.assertEqual(minimum, D(100))

    def test_bucket_boundaries_and_gift_outside_forecast(self):
        items = [
            dict(id=str(month), name="Expense", category="General", quantity=1,
                 unit_price=amount, due_month=month, recurring=False, enabled=True)
            for month, amount in [(3, 11), (4, 20), (12, 30), (13, 40), (60, 50)]
        ]
        response = calculate(PlanInput(
            starting_savings=D(0), monthly_saving=D(0), items=items,
            annual_return_percent=D(0), gift_amount=D(0)
        ))
        self.assertEqual(response["spend_buckets"], {"0-3": "11.00", "4-12": "50.00", "13+": "90.00"})
        self.assertEqual(len(response["balances"]), 61)

        plan = PlanInput(starting_savings=D(0), monthly_saving=D(0), items=[], gift_amount=D(50), gift_month=1)
        response = calculate(plan)
        self.assertTrue(response["gift_outside_forecast"])
        self.assertEqual(response["balances"], ["0.00"])
        self.assertEqual(response["minimum_monthly_saving"], "0.00")

    def test_recurring_expense_cannot_extend_beyond_month_60(self):
        plan = PlanInput(
            starting_savings=D(0), monthly_saving=D(0),
            items=[dict(id="rent", name="Rent", category="General", quantity=2,
                        unit_price=10, due_month=60, recurring=True, enabled=True)],
        )
        with self.assertRaisesRegex(ValueError, "after month 60"):
            plan.monthly_spend()

    def test_existing_one_expense_response(self):
        response = calculate(SingleExpenseInput(
            starting_savings=D(1000), monthly_saving=D(100), expense=D(1500), due_month=2
        ))
        self.assertEqual(response, {
            "balances": ["1,100.00", "1,200.00", "-200.00"],
            "shortfall": "200.00",
            "low_month": 2,
        })
