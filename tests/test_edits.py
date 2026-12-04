import json
import unittest
from unittest.mock import patch

from ai import DraftUnavailable
from edits import EditRequest, edit_expenses


def current_row(id="catering", **changes):
    return dict(id=id, name="Catering", category="Wedding", quantity=80,
                unit_price="350.00", due_month=8, recurring=False, enabled=True, **changes)


def proposal(updates=(), removals=(), clarification=None):
    return json.dumps(dict(additions=[], updates=list(updates),
                           removals=list(removals), clarification=clarification))


class EditTests(unittest.TestCase):
    def request(self, text, rows=None):
        return EditRequest(mode="edit", text=text, items=rows or [current_row()])

    @patch("ai.complete", return_value=proposal([dict(id="catering", due_month=4, unit_price="350")]))
    def test_move_does_not_reprice_or_replace_row(self, complete):
        result = edit_expenses(self.request("Move catering to month 4"))
        self.assertEqual(result.updates[0].model_dump(exclude_none=True), {"id": "catering", "due_month": 4})

    @patch("ai.complete", side_effect=[
        proposal([dict(id="catering", due_month=4)], removals=["invented"]),
        proposal([dict(id="catering", due_month=4)]),
    ])
    def test_invalid_id_retries_the_whole_batch(self, complete):
        result = edit_expenses(self.request("Move catering to month 4"))
        self.assertEqual(complete.call_count, 2)
        self.assertEqual(result.removals, [])
        self.assertEqual(result.updates[0].due_month, 4)

    @patch("ai.complete", return_value=proposal([dict(id="catering", enabled=False)], removals=["catering"]))
    def test_duplicate_target_cannot_be_applied(self, complete):
        with self.assertRaises(DraftUnavailable):
            edit_expenses(self.request("Remove catering"))
        self.assertEqual(complete.call_count, 2)

    @patch("ai.complete", return_value=proposal(clarification="Which deposit should I remove?"))
    def test_clarification_carries_no_changes(self, complete):
        result = edit_expenses(self.request("Remove the deposit"))
        self.assertEqual((result.additions, result.updates, result.removals), ([], [], []))
        self.assertIn("Which deposit", result.clarification)

    @patch("ai.complete", return_value=proposal([dict(id="catering", enabled=False, unit_price="120.50")]))
    def test_false_and_decimal_price_survive_validation(self, complete):
        result = edit_expenses(self.request("Exclude catering and set its price to 120.50"))
        patch_data = result.updates[0].model_dump(mode="json", exclude_none=True)
        self.assertEqual(patch_data, {"id": "catering", "enabled": False, "unit_price": "120.50"})

    @patch("ai.complete", return_value=proposal([dict(id="rent", due_month=60)]))
    def test_move_revalidates_remaining_installments(self, complete):
        row = current_row("rent")
        row.update(name="Rent", quantity=3, recurring=True)
        with self.assertRaises(DraftUnavailable):
            edit_expenses(self.request("Move rent to month 60", [row]))

    @patch("ai.complete", return_value=json.dumps({
        "additions": [dict(name="Honeymoon", category="Travel", quantity=1,
                           unit_price="25000", due_month=9, recurring=False, estimated_price=True)],
        "updates": [], "removals": [], "clarification": None,
    }))
    def test_added_item_keeps_a_suggested_month(self, complete):
        item, = edit_expenses(self.request("Add a honeymoon")).additions
        self.assertEqual(item.due_month, 9)
        self.assertTrue(item.estimated_due_month)
