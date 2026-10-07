"""Salary amounts and the period they are paid in (2026-10-05).

An opening's pay is what the HR typed: whole units of its currency, per month
or per year. A cook is hired at "₹25,000 a month" and a developer at "18 LPA",
and each is shown back the way it was written. Lakhs (LPA) and the Indian
grouping are the rupee's alone (2026-10-07): a role in Dubai pays "AED 8,000 a
month". Anything that compares pay (the hike a candidate expects) works in a
year, so the two periods never meet.
"""

from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.core.countries import RUPEE

LAKH = 100_000
MONTHS_IN_A_YEAR = 12

# The most an opening may pay in a year, in its own currency: ₹9.99 crore,
# 999.99 LPA, which is also the most the old `salary_*_lpa` columns hold while
# they are still written. Above it is a typo, not a salary, in every currency
# offered (`countries.COUNTRIES`).
MAX_YEARLY_AMOUNT = 99_999_000


class SalaryPeriod(StrEnum):
    """What an opening's salary amounts are per."""

    MONTH = "MONTH"
    YEAR = "YEAR"


def yearly(rupees: int, period: str) -> int:
    """`rupees` per `period`, as rupees a year."""
    return rupees * MONTHS_IN_A_YEAR if period == SalaryPeriod.MONTH else rupees


def as_lpa(rupees: int, period: str) -> Decimal:
    """`rupees` per `period` in lakhs a year, to two places, for the old
    `salary_*_lpa` columns while a rollback could still read them."""
    return (Decimal(yearly(rupees, period)) / LAKH).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def from_lpa(lpa: float, period: str) -> int:
    """Lakhs a year (what the call's marking returns) as whole rupees per
    `period`: 2.64 LPA is ₹22,000 a month."""
    rupees = lpa * LAKH
    return round(rupees / MONTHS_IN_A_YEAR) if period == SalaryPeriod.MONTH else round(rupees)


def amount_words(rupees: int, period: str, currency: str = RUPEE) -> str:
    """One amount as an HR writes it: "₹25,000 a month", "18 LPA",
    "AED 8,000 a month", "USD 120,000 a year"."""
    if currency != RUPEE:
        return f"{currency} {rupees:,} {_per(period)}"
    if period == SalaryPeriod.MONTH:
        return f"₹{indian_digits(rupees)} a month"
    return f"{_lakhs(rupees)} LPA"


def band_words(
    minimum: int | None, maximum: int | None, period: str | None, currency: str = RUPEE
) -> str | None:
    """An opening's pay band as words: "₹25,000 to ₹32,000 a month",
    "12 to 15 LPA", "AED 8,000 to AED 12,000 a month", or `None` when it has
    none."""
    if maximum is None or period is None:
        return None
    if currency != RUPEE:
        top = f"{currency} {maximum:,} {_per(period)}"
        return f"{currency} {minimum:,} to {top}" if minimum is not None else f"up to {top}"
    if period == SalaryPeriod.MONTH:
        top = f"₹{indian_digits(maximum)} a month"
        return f"₹{indian_digits(minimum)} to {top}" if minimum is not None else f"up to {top}"
    top = f"{_lakhs(maximum)} LPA"
    return f"{_lakhs(minimum)} to {top}" if minimum is not None else f"up to {top}"


def indian_digits(rupees: int) -> str:
    """Grouped the Indian way: 2500000 is "25,00,000"."""
    digits = str(rupees)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *pairs, tail])


def _per(period: str) -> str:
    return "a month" if period == SalaryPeriod.MONTH else "a year"


def _lakhs(rupees: int) -> str:
    """1250000 is "12.5": lakhs with no trailing zeros."""
    text = f"{Decimal(rupees) / LAKH:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text
