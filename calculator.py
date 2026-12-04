"""Project savings for one expense with a fixed monthly contribution."""

import argparse
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MAX_MONTH = 60


def validate_amount(label: str, amount: Decimal) -> None:
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{label} must be a finite, nonnegative amount.")
    numerator, denominator = amount.as_integer_ratio()
    if numerator * 100 % denominator:
        raise ValueError(f"{label} must be a whole number of cents.")


def project_monthly_balances(
    starting_savings: Decimal,
    monthly_saving: Decimal,
    monthly_spend: Sequence[Decimal],
) -> tuple[Decimal, ...]:
    """Return closing balances for a validated spend schedule starting at month 0."""
    validate_amount("Starting savings", starting_savings)
    validate_amount("Monthly saving", monthly_saving)

    balance = starting_savings
    balances = []
    for spend in monthly_spend:
        balance += monthly_saving
        balance -= spend
        balances.append(balance)
    return tuple(balances)


def project_balances(
    starting_savings: Decimal,
    monthly_saving: Decimal,
    expense: Decimal,
    due_month: int,
) -> tuple[Decimal, ...]:
    """Return closing balances from month 0 through a single expense month."""
    validate_amount("Expense", expense)
    if type(due_month) is not int or not 0 <= due_month <= MAX_MONTH:
        raise ValueError(f"Due month must be a whole number from 0 to {MAX_MONTH}.")

    monthly_spend = [Decimal(0)] * due_month + [expense]
    return project_monthly_balances(starting_savings, monthly_saving, monthly_spend)



def forecast(
    starting_savings: Decimal,
    monthly_saving: Decimal,
    monthly_spend: Sequence[Decimal],
    annual_return_percent: Decimal,
    gift_amount: Decimal,
    gift_month: int,
) -> tuple[tuple[Decimal, ...], Decimal]:
    """Project the plan and find the minimum level monthly contribution."""
    validate_amount("Starting savings", starting_savings)
    validate_amount("Monthly saving", monthly_saving)
    validate_amount("Gift amount", gift_amount)

    monthly_factor = (1 + annual_return_percent / 100) ** (Decimal(1) / 12)

    def simulate(contribution: Decimal) -> tuple[Decimal, ...]:
        balance = starting_savings
        balances = []
        for month, spend in enumerate(monthly_spend):
            if month:
                balance *= monthly_factor
            balance += contribution
            if month == gift_month:
                balance += gift_amount
            balance -= spend
            balance = balance.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            balances.append(balance)
        return tuple(balances)

    # Covering the largest month's spend with the contribution is sufficient
    # because a nonnegative balance stays nonnegative after growth.
    lower = 0
    upper = int(max(monthly_spend) * 100)
    while lower < upper:
        middle = (lower + upper) // 2
        if min(simulate(Decimal(middle).scaleb(-2))) < 0:
            lower = middle + 1
        else:
            upper = middle
    return simulate(monthly_saving), Decimal(lower).scaleb(-2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("starting_savings", type=Decimal)
    parser.add_argument("monthly_saving", type=Decimal)
    parser.add_argument("expense", type=Decimal)
    parser.add_argument("due_month", type=int, help="Months from now, where 0 is now")
    try:
        args = parser.parse_args()
        balances = project_balances(**vars(args))
    except InvalidOperation:
        parser.error("Amounts must be decimal numbers.")
    except ValueError as exc:
        parser.error(str(exc))

    for month, balance in enumerate(balances):
        print(f"Month {month:2}: {balance:,.2f}")

    lowest_balance = min(balances)
    if lowest_balance < 0:
        low_month = balances.index(lowest_balance)
        print(f"Shortfall: {-lowest_balance:,.2f} in month {low_month}")
    else:
        print("On track")


if __name__ == "__main__":
    main()
