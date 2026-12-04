"""Ask local LM Studio for validated expense suggestions."""

import json
import os
import re
from collections.abc import Callable
from contextlib import closing
from http.client import HTTPConnection, HTTPException as HTTPClientError
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_serializer, model_validator

from calculator import MAX_MONTH
from plan import Money, NonemptyText

PROMPT = Path(__file__).parent / "prompts" / "draft.md"
FOREIGN_CURRENCY = re.compile(r"[$€£¥]\s*\d|\b(?:USD|EUR|GBP|AUD|CAD|SGD|AED|JPY|CNY)\s*\d|\d\s*(?:USD|EUR|GBP|AUD|CAD|SGD|AED|JPY|CNY)\b", re.I)


MONTH_WORDS = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
MONTH_WORDS.update(twenty=20, thirty=30, forty=40, fifty=50, sixty=60)
NUMBER = (
    r"(?:\d+|(?:twenty|thirty|forty|fifty|sixty)[- ](?:one|two|three|four|five|six|seven|eight|nine)|"
    + "|".join(MONTH_WORDS) + ")"
)
RELATIVE_MONTHS = re.compile(
    rf"\bmonths?\s+({NUMBER})\b|\b(?:in|after|within)\s+({NUMBER})\s+(months?|years?)\b"
    rf"|\b({NUMBER})\s+(months?|years?)\s+from now\b"
)


def mentioned_due_months(text: str) -> set[int]:
    """Only accept month offsets that the goal text actually supplies."""
    text = text.lower()
    due_months = set()
    if re.search(r"\b(?:today|this month)\b|(?<!from )\bnow\b", text):
        due_months.add(0)
    if re.search(r"\bnext month\b", text):
        due_months.add(1)
    for direct, interval, unit, from_now, from_now_unit in RELATIVE_MONTHS.findall(text):
        number = direct or interval or from_now
        value = int(number) if number.isdecimal() else sum(MONTH_WORDS[word] for word in number.replace("-", " ").split())
        if (unit or from_now_unit).startswith("year"):
            value *= 12
        due_months.add(value)
    return due_months


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["draft"] = "draft"
    text: Annotated[NonemptyText, Field(max_length=2000)]


class DraftItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[NonemptyText, Field(max_length=80)]
    category: Annotated[NonemptyText, Field(max_length=40)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=9007199254740991)]
    unit_price: Annotated[Money, Field(max_digits=14)] | None
    due_month: Annotated[int, Field(strict=True, ge=0, le=MAX_MONTH)] | None
    recurring: Annotated[bool, Field(strict=True)]
    estimated_price: Annotated[bool, Field(strict=True)]
    estimated_due_month: Annotated[bool, Field(strict=True)] = False

    @field_serializer("unit_price")
    def serialize_price(self, value):
        return format(value, ".2f") if value is not None else None

    @model_validator(mode="after")
    def check_installments(self):
        if self.recurring and (self.due_month or 0) + self.quantity - 1 > MAX_MONTH:
            raise ValueError("Recurring expense extends beyond month 60.")
        return self


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[DraftItem], Field(max_length=14)]
    clarification: Annotated[NonemptyText, Field(max_length=240)] | None

    @model_validator(mode="after")
    def check_result(self):
        if bool(self.items) == bool(self.clarification):
            raise ValueError("Return expense items or one clarification question.")
        return self


class DraftUnavailable(Exception):
    """The configured local model did not supply a usable draft."""


def complete(
    messages: list[dict[str, str]],
    response_type: type[BaseModel],
    *,
    reasoning_effort: str | None = None,
) -> str:
    payload = {
        "model": os.getenv("LM_STUDIO_MODEL", "qwen/qwen3.5-9b"),
        "messages": messages,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": response_type.__name__, "strict": True, "schema": response_type.model_json_schema()},
        },
        "chat_template_kwargs": {"enable_thinking": False},
        "temperature": 0.2,
        "max_tokens": 2200,
        "stream": False,
    }
    if reasoning_effort is not None:
        payload["reasoning_effort"] = reasoning_effort
    try:
        port = int(os.getenv("LM_STUDIO_PORT", "1234"))
        with closing(HTTPConnection("127.0.0.1", port, timeout=90)) as connection:
            connection.request("POST", "/v1/chat/completions", json.dumps(payload),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise DraftUnavailable("LM Studio rejected the request. Check the loaded model and server settings.")
            data = json.loads(response.read())
    except TimeoutError as exc:
        raise DraftUnavailable("LM Studio took too long. Try again.") from exc
    except (OSError, HTTPClientError, ValueError) as exc:
        raise DraftUnavailable("Could not get a response from LM Studio. Check that the local server and model are running.") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    return content if isinstance(content, str) else ""


def request_suggestion[T: BaseModel](
    messages: list[dict[str, str]],
    response_type: type[T],
    check: Callable[[T], T] | None = None,
    *,
    reasoning_effort: str | None = None,
) -> T:
    for attempt in range(2):
        content = complete(messages, response_type, reasoning_effort=reasoning_effort)
        try:
            suggestion = response_type.model_validate_json(content)
            return check(suggestion) if check else suggestion
        except ValueError as exc:
            if attempt:
                raise DraftUnavailable("The model returned an invalid suggestion twice. Try clarifying your request.") from exc
            if isinstance(exc, ValidationError):
                issue = exc.errors(include_input=False, include_context=False, include_url=False)[0]
                location = ".".join(map(str, issue["loc"]))
                detail = f"{location} {issue['msg']}"
            else:
                detail = str(exc)
            messages.extend([
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"Return a corrected suggestion. Validation issue: {detail}"},
            ])
    raise AssertionError("Suggestion retry did not return or fail.")


def label_suggested_months(items: list[DraftItem], mentioned: set[int]) -> list[DraftItem]:
    return [
        item.model_copy(update={
            "estimated_due_month": item.due_month is not None
            and (item.estimated_due_month or item.due_month not in mentioned),
        })
        for item in items
    ]


def draft_expenses(text: str) -> Draft:
    if FOREIGN_CURRENCY.search(text):
        return Draft(items=[], clarification="This plan uses Indian rupees. What amounts should I use in INR?")

    draft = request_suggestion([
        {"role": "system", "content": PROMPT.read_text(encoding="utf-8")},
        {"role": "user", "content": text},
    ], Draft)
    draft.items = label_suggested_months(draft.items, mentioned_due_months(text))
    return draft
