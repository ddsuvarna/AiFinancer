import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from ai import DraftUnavailable
from main import analyze, calculate
from plan import PlanInput


def sample_plan(*, starting=1000, gift=0, gift_month=0, due_month=2):
    return PlanInput(
        starting_savings=starting, monthly_saving=100, annual_return_percent=0,
        gift_amount=gift, gift_month=gift_month,
        items=[dict(id="venue", name="Venue", category="Wedding", quantity=1,
                    unit_price=1500, due_month=due_month, recurring=False, enabled=True)],
    )


def reply(*comments):
    return json.dumps({"comments": [
        {"finding_id": id, "explanation": explanation} for id, explanation in comments
    ]})


class AdviceTests(unittest.TestCase):
    @patch("ai.complete", return_value=reply(("shortfall", "Review which expenses can move.")))
    def test_shortfall_uses_the_calculators_amount_and_month(self, complete):
        plan = sample_plan()
        forecast = calculate(plan)
        card, = analyze(plan)
        self.assertEqual((card.amount, card.month), (forecast["shortfall"], 2))
        self.assertNotIn("200", complete.call_args.args[0][1]["content"])

    @patch("ai.complete", return_value=reply(("on_track", "Check prices again before committing.")))
    def test_on_track_uses_the_minimum_contribution(self, complete):
        plan = sample_plan(starting=2000)
        card, = analyze(plan)
        self.assertEqual(card.amount, calculate(plan)["minimum_monthly_saving"])
        self.assertEqual(card.amount_label, "Minimum monthly contribution")

    @patch("ai.complete", return_value=reply(
        ("shortfall", "Review expenses due ahead of the gift."),
        ("late_gift", "Check whether a flexible payment can move."),
    ))
    def test_gift_after_last_expense_is_a_verified_finding(self, complete):
        plan = sample_plan(gift=500, gift_month=3)
        self.assertTrue(calculate(plan)["gift_outside_forecast"])
        cards = analyze(plan)
        self.assertEqual((cards[1].amount, cards[1].month), ("500.00", 3))

    @patch("ai.complete", return_value=reply(
        ("shortfall", "Review the early payment."),
        ("late_gift", "Check when the gift will arrive."),
    ))
    def test_gift_can_arrive_after_shortfall_inside_forecast(self, complete):
        plan = sample_plan(starting=0, gift=500, gift_month=2, due_month=0)
        existing = plan.items[0].model_copy(update={"id": "later", "due_month": 2, "unit_price": 2000})
        plan.items.append(existing)
        self.assertFalse(calculate(plan)["gift_outside_forecast"])
        self.assertEqual(analyze(plan)[1].month, 2)

    @patch("ai.complete", side_effect=[
        reply(("invented", "A claim about the plan.")),
        reply(("shortfall", "Add 999 each month.")),
    ])
    def test_unverified_findings_and_model_figures_fail(self, complete):
        with self.assertRaises(HTTPException) as error:
            analyze(sample_plan())
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(complete.call_count, 2)

    @patch("ai.complete", side_effect=DraftUnavailable("LM Studio offline"))
    def test_model_outage_does_not_change_forecast(self, complete):
        plan = sample_plan()
        before = calculate(plan)
        with self.assertRaises(HTTPException) as error:
            analyze(plan)
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(calculate(plan), before)
        complete.assert_called_once()

    @patch("ai.complete", side_effect=[
        reply(("shortfall", "Explain that expenses can be moved.")),
        reply(("shortfall", "Check which expenses you can move.")),
    ])
    def test_meta_instruction_gets_retried(self, complete):
        card, = analyze(sample_plan())
        self.assertEqual(card.explanation, "Check which expenses you can move.")
        self.assertEqual(complete.call_count, 2)
