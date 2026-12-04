import json
import unittest
from unittest.mock import patch

from ai import DraftUnavailable, draft_expenses
from main import suggest
from ai import DraftRequest
from fastapi import HTTPException


def draft_reply(**changes):
    return json.dumps({
        "clarification": None,
        "items": [{
            "name": "Venue deposit", "category": "Wedding", "quantity": 1,
            "unit_price": "1E+3", "due_month": 0, "recurring": False,
            "estimated_price": False, **changes,
        }],
    })


class DraftTests(unittest.TestCase):
    @patch("ai.complete", return_value=draft_reply())
    def test_user_price_and_month_zero(self, complete):
        draft = draft_expenses("Venue deposit 1,000 now")
        row = draft.model_dump(mode="json")["items"][0]
        self.assertEqual((row["unit_price"], row["due_month"], row["estimated_price"]), ("1000.00", 0, False))
        self.assertFalse(row["estimated_due_month"])
        complete.assert_called_once()

    @patch("ai.complete", return_value=draft_reply(due_month=None, estimated_price=True))
    def test_keeps_unknown_due_month_and_estimate_flag(self, complete):
        row = draft_expenses("Plan a wedding").items[0]
        self.assertIsNone(row.due_month)
        self.assertTrue(row.estimated_price)

    @patch("ai.complete")
    def test_conflicting_currency_asks_before_calling_model(self, complete):
        self.assertTrue(draft_expenses("My venue costs USD 200").clarification)
        complete.assert_not_called()

    @patch("ai.complete", return_value=draft_reply())
    def test_cad_equipment_is_not_a_currency_amount(self, complete):
        self.assertTrue(draft_expenses("I need CAD equipment for a business").items)

    @patch("ai.complete", return_value=draft_reply(due_month=3, estimated_price=True))
    def test_unmentioned_month_is_kept_and_marked_as_suggested(self, complete):
        for text in ("Small wedding in nine months", "Start a home baking business"):
            with self.subTest(text=text):
                row = draft_expenses(text).items[0]
                self.assertEqual(row.due_month, 3)
                self.assertTrue(row.estimated_due_month)

    @patch("ai.complete", return_value=draft_reply(due_month=24, estimated_price=True))
    def test_relative_years_are_kept_as_months(self, complete):
        self.assertEqual(draft_expenses("Buy a house in two years").items[0].due_month, 24)

    @patch("ai.complete", return_value=draft_reply(due_month=4, quantity=6, recurring=True))
    def test_spoken_month_is_kept(self, complete):
        row = draft_expenses("Sixty a month for six months from month four").items[0]
        self.assertEqual((row.due_month, row.quantity), (4, 6))

    @patch("ai.complete", side_effect=["not JSON", draft_reply()])
    def test_invalid_json_retries_once(self, complete):
        self.assertTrue(draft_expenses("Venue deposit 1000 now").items)
        self.assertEqual(complete.call_count, 2)

    @patch("ai.complete", return_value=draft_reply(due_month=60, quantity=2, recurring=True))
    def test_outside_horizon_is_rejected_after_retry(self, complete):
        with self.assertRaises(DraftUnavailable):
            draft_expenses("Recurring expense")
        self.assertEqual(complete.call_count, 2)

    @patch("ai.complete", side_effect=DraftUnavailable("LM Studio took too long."))
    def test_timeout_surfaces_without_retry(self, complete):
        with self.assertRaises(HTTPException) as raised:
            suggest(DraftRequest(text="Venue deposit 1000 now"))
        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("too long", raised.exception.detail)
        complete.assert_called_once()

    @patch("ai.complete", return_value=draft_reply(due_month=9, estimated_due_month=True))
    def test_model_suggestion_keeps_its_label_when_it_matches_a_goal_date(self, complete):
        row = draft_expenses("Our wedding is in month 9").items[0]
        self.assertEqual(row.due_month, 9)
        self.assertTrue(row.estimated_due_month)
