from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from calculator import MAX_MONTH

NonemptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Money = Annotated[Decimal, Field(ge=0, decimal_places=2)]


class ExpenseItem(BaseModel):
    id: NonemptyText
    name: NonemptyText
    category: NonemptyText
    quantity: Annotated[int, Field(strict=True, ge=1)]
    unit_price: Money
    due_month: Annotated[int, Field(strict=True, ge=0, le=MAX_MONTH)]
    recurring: bool
    enabled: bool


class PlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starting_savings: Money
    monthly_saving: Money
    items: list[ExpenseItem]
    annual_return_percent: Annotated[Decimal, Field(gt=-100, decimal_places=2)] = Decimal(6)
    gift_amount: Money = Decimal(0)
    gift_month: Annotated[int, Field(strict=True, ge=0, le=MAX_MONTH)] = 0

    @model_validator(mode="after")
    def check_item_ids(self):
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("Every expense must have its own ID.")
        return self

    def monthly_spend(self) -> list[Decimal]:
        """Expand enabled rows into spend from month 0 through the last expense."""
        spend = [Decimal(0)] * (MAX_MONTH + 1)
        last_month = 0
        for item in self.items:
            if not item.enabled:
                continue

            if item.recurring:
                end_month = item.due_month + item.quantity - 1
                if end_month > MAX_MONTH:
                    raise ValueError(f"{item.name} has installments after month {MAX_MONTH}.")
                for month in range(item.due_month, end_month + 1):
                    spend[month] += item.unit_price
            else:
                end_month = item.due_month
                spend[end_month] += item.quantity * item.unit_price
            last_month = max(last_month, end_month)

        return spend[:last_month + 1]
