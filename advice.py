"""Turn calculator findings into qualitative comments from local Qwen."""

import json
import re
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ai import request_suggestion
from plan import NonemptyText, PlanInput

PROMPT = Path(__file__).parent / "prompts" / "advice.md"


class Finding(BaseModel):
    id: str
    title: str
    context: str
    amount: Decimal | None = None
    amount_label: str | None = None
    month: int | None = None
    expense_name: str | None = None


class Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: NonemptyText
    explanation: Annotated[NonemptyText, Field(max_length=300)]


class Commentary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comments: Annotated[list[Comment], Field(min_length=1, max_length=3)]


class AdviceCard(BaseModel):
    title: str
    explanation: str
    amount: str | None
    amount_label: str | None
    month: int | None
    expense_name: str | None


def forecast_findings(plan: PlanInput, balances: Sequence[Decimal], minimum: Decimal) -> list[Finding]:
    first_shortfall = next((month for month, balance in enumerate(balances) if balance < 0), None)
    low_month = min(range(len(balances)), key=balances.__getitem__)
    largest = max(
        (item for item in plan.items if item.enabled and item.unit_price > 0),
        key=lambda item: item.quantity * item.unit_price,
        default=None,
    )

    if first_shortfall is not None:
        findings = [Finding(
            id="shortfall", title="Address the shortfall",
            context="The forecast goes below zero. Suggest reviewing monthly contributions or moving a flexible cost.",
            amount=-balances[low_month], amount_label="Largest shortfall", month=low_month,
        )]
    elif largest is not None:
        findings = [Finding(
            id="on_track", title="Keep the plan on track",
            context="The current assumptions cover the planned expenses. Actual prices may differ from these estimates.",
            amount=minimum, amount_label="Minimum monthly contribution",
        )]
    else:
        findings = [Finding(
            id="empty_plan", title="Add the costs you plan to cover",
            context="The plan has no positive enabled expenses. Suggest adding expected expenses and their due dates.",
        )]

    if plan.gift_amount > 0:
        if plan.gift_month >= len(balances):
            gift_context = "The gift arrives after the forecast's last month and cannot fund the expenses shown."
        elif first_shortfall is not None and plan.gift_month > first_shortfall:
            gift_context = "The gift arrives after the first shortfall. Suggest reviewing the timing of flexible expenses."
        else:
            gift_context = ""
        if gift_context:
            findings.append(Finding(
                id="late_gift", title="Check the gift timing", context=gift_context,
                amount=plan.gift_amount, amount_label="Expected gift", month=plan.gift_month,
            ))

    if largest is not None:
        findings.append(Finding(
            id="largest_expense", title="Review the largest expense",
            context="The plan has a largest enabled expense. Suggest checking its price or whether any part is flexible.",
            amount=largest.unit_price * largest.quantity, amount_label="Planned total", expense_name=largest.name,
        ))
    return findings


def explain_forecast(findings: list[Finding]) -> list[AdviceCard]:
    by_id = {finding.id: finding for finding in findings}
    required = {findings[0].id} | ({"late_gift"} & by_id.keys())

    def check(result: Commentary) -> Commentary:
        ids = {comment.finding_id for comment in result.comments}
        if not required <= ids <= by_id.keys() or len(ids) != len(result.comments):
            raise ValueError("Use the required finding IDs and any other offered IDs at most once.")
        if any(re.search(r"[\d₹$€£¥%]", comment.explanation) for comment in result.comments):
            raise ValueError("Use qualitative explanations without figures, currencies, or percentages.")
        if any(re.match(r"(?i)^(explain|tell|mention|describe)\b", comment.explanation) for comment in result.comments):
            raise ValueError("Address the reader directly instead of describing what to say.")
        return result

    result = request_suggestion([
        {"role": "system", "content": PROMPT.read_text(encoding="utf-8")},
        {"role": "user", "content": json.dumps({
            "required": sorted(required),
            "findings": [{"id": finding.id, "context": finding.context} for finding in findings],
        })},
    ], Commentary, check, reasoning_effort="none")
    cards = []
    for comment in result.comments:
        finding = by_id[comment.finding_id]
        cards.append(AdviceCard(
            title=finding.title,
            explanation=comment.explanation,
            amount=f"{finding.amount:.2f}" if finding.amount is not None else None,
            amount_label=finding.amount_label,
            month=finding.month,
            expense_name=finding.expense_name,
        ))
    return cards
