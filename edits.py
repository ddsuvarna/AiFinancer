"""Validate conversational changes against a snapshot of the expense rows."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from ai import DraftItem, FOREIGN_CURRENCY, label_suggested_months, mentioned_due_months, request_suggestion
from calculator import MAX_MONTH
from plan import Money, NonemptyText

PROMPT = Path(__file__).parent / "prompts" / "edits.md"


class CurrentRow(BaseModel):
    id: NonemptyText
    name: str
    category: NonemptyText
    quantity: int | None
    unit_price: Money | None
    due_month: int | None
    recurring: bool
    enabled: bool


class EditRequest(BaseModel):
    mode: Literal["edit"]
    text: Annotated[NonemptyText, Field(max_length=2000)]
    items: list[CurrentRow]

    @model_validator(mode="after")
    def check_ids(self):
        if len({row.id for row in self.items}) != len(self.items):
            raise ValueError("Current expense IDs must be unique.")
        return self


class RowUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: NonemptyText
    name: Annotated[NonemptyText, Field(max_length=80)] | None = None
    category: Annotated[NonemptyText, Field(max_length=40)] | None = None
    quantity: Annotated[int, Field(strict=True, ge=1, le=9007199254740991)] | None = None
    unit_price: Annotated[Money, Field(max_digits=14)] | None = None
    due_month: Annotated[int, Field(strict=True, ge=0, le=MAX_MONTH)] | None = None
    recurring: Annotated[bool, Field(strict=True)] | None = None
    enabled: Annotated[bool, Field(strict=True)] | None = None

    @field_serializer("unit_price")
    def serialize_price(self, value):
        return format(value, ".2f") if value is not None else None


class EditProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    additions: Annotated[list[DraftItem], Field(max_length=14)]
    updates: Annotated[list[RowUpdate], Field(max_length=14)]
    removals: Annotated[list[NonemptyText], Field(max_length=14)]
    clarification: Annotated[NonemptyText, Field(max_length=240)] | None


def edit_expenses(request: EditRequest) -> EditProposal:
    if FOREIGN_CURRENCY.search(request.text):
        return EditProposal(additions=[], updates=[], removals=[],
                            clarification="This plan uses Indian rupees. What amounts should I use in INR?")

    current = {row.id: row for row in request.items}
    mentioned = mentioned_due_months(request.text)

    def check(proposal: EditProposal) -> EditProposal:
        if bool(proposal.clarification) == bool(proposal.additions or proposal.updates or proposal.removals):
            raise ValueError("Return changes or a clarification question.")
        ids = [update.id for update in proposal.updates] + proposal.removals
        if not set(ids) <= current.keys() or len(ids) != len(set(ids)):
            raise ValueError("Use each existing expense ID at most once. Copy IDs exactly from the current rows.")

        updates = []
        for update in proposal.updates:
            old = current[update.id]
            changes = {
                key: value for key in RowUpdate.model_fields
                if key != "id" and (value := getattr(update, key)) is not None and value != getattr(old, key)
            }
            if "due_month" in changes and update.due_month not in mentioned:
                raise ValueError("Only use a due month explicitly stated in the request, or ask which month to use.")

            merged = old.model_copy(update=changes)
            if merged.enabled and {"enabled", "due_month", "quantity", "recurring"} & changes.keys():
                if merged.due_month is not None and not 0 <= merged.due_month <= MAX_MONTH:
                    raise ValueError("An enabled expense needs a due month from 0 to 60.")
                if merged.recurring and (merged.due_month or 0) + (merged.quantity or 1) - 1 > MAX_MONTH:
                    raise ValueError("Recurring expense extends beyond month 60.")
            if changes:
                updates.append(RowUpdate(id=update.id, **changes))

        if not (proposal.clarification or proposal.additions or updates or proposal.removals):
            raise ValueError("The proposed updates match the current rows. Ask for clarification if necessary.")
        return proposal.model_copy(update={
            "updates": updates,
            "additions": label_suggested_months(proposal.additions, mentioned),
        })

    return request_suggestion([
        {"role": "system", "content": PROMPT.read_text(encoding="utf-8")},
        {"role": "user", "content": request.model_dump_json()},
    ], EditProposal, check)
