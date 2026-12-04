from decimal import Decimal, DecimalException
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from advice import AdviceCard, explain_forecast, forecast_findings
from ai import Draft, DraftRequest, DraftUnavailable, draft_expenses
from calculator import forecast, project_balances
from edits import EditProposal, EditRequest, edit_expenses
from plan import PlanInput

app = FastAPI()
PAGE = Path(__file__).parent / "static" / "index.html"


class SingleExpenseInput(BaseModel):
    starting_savings: Decimal
    monthly_saving: Decimal
    expense: Decimal
    due_month: int


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(PAGE)


@app.post("/api/suggest")
def suggest(inputs: DraftRequest | EditRequest) -> Draft | EditProposal:
    try:
        if isinstance(inputs, EditRequest):
            return edit_expenses(inputs)
        return draft_expenses(inputs.text)
    except DraftUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def project_plan(inputs: PlanInput) -> tuple[tuple[Decimal, ...], Decimal, list[Decimal]]:
    try:
        spend = inputs.monthly_spend()
        balances, minimum = forecast(
            inputs.starting_savings,
            inputs.monthly_saving,
            spend,
            inputs.annual_return_percent,
            inputs.gift_amount,
            inputs.gift_month,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DecimalException as exc:
        raise HTTPException(status_code=422, detail="Enter money amounts and a rate within the supported range.") from exc
    return balances, minimum, spend


@app.post("/api/analyze")
def analyze(inputs: PlanInput) -> list[AdviceCard]:
    balances, minimum, _ = project_plan(inputs)
    try:
        return explain_forecast(forecast_findings(inputs, balances, minimum))
    except DraftUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/calculate")
def calculate(inputs: PlanInput | SingleExpenseInput) -> dict:
    details = {}
    try:
        if isinstance(inputs, PlanInput):
            balances, minimum, spend = project_plan(inputs)
            details = {
                "minimum_monthly_saving": f"{minimum:,.2f}",
                "spend_buckets": {
                    "0-3": f"{sum(spend[:4]):,.2f}",
                    "4-12": f"{sum(spend[4:13]):,.2f}",
                    "13+": f"{sum(spend[13:]):,.2f}",
                },
                "gift_outside_forecast": bool(inputs.gift_amount and inputs.gift_month >= len(spend)),
            }
        else:
            balances = project_balances(**inputs.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DecimalException as exc:
        raise HTTPException(status_code=422, detail="Enter money amounts and a rate within the supported range.") from exc

    lowest = min(balances)
    return {
        "balances": [f"{balance:,.2f}" for balance in balances],
        "shortfall": f"{-lowest:,.2f}" if lowest < 0 else None,
        **({"lowest_balance": f"{lowest:,.2f}"} if details else {}),
        "low_month": balances.index(lowest),
        **details,
    }
