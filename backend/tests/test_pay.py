"""An opening's pay as words, per month or per year (2026-10-05)."""

from decimal import Decimal

from app.core import pay


def test_a_band_reads_the_way_it_was_typed() -> None:
    assert pay.band_words(25_000, 32_000, "MONTH") == "₹25,000 to ₹32,000 a month"
    assert pay.band_words(1_200_000, 1_850_000, "YEAR") == "12 to 18.5 LPA"
    # Whole lakhs keep their zeros: 20 LPA, not "2".
    assert pay.band_words(2_000_000, 3_000_000, "YEAR") == "20 to 30 LPA"
    assert pay.band_words(None, 40_000, "MONTH") == "up to ₹40,000 a month"
    assert pay.band_words(None, None, None) is None


def test_lakhs_are_the_rupees_alone() -> None:
    assert pay.band_words(8_000, 12_000, "MONTH", "AED") == "AED 8,000 to AED 12,000 a month"
    assert pay.band_words(None, 120_000, "YEAR", "USD") == "up to USD 120,000 a year"
    assert pay.amount_words(1_800_000, "YEAR", "INR") == "18 LPA"
    assert pay.amount_words(95_000, "YEAR", "GBP") == "GBP 95,000 a year"


def test_rupees_are_grouped_the_indian_way() -> None:
    assert [pay.indian_digits(n) for n in (999, 1_000, 25_000, 2_500_000, 99_999_000)] == [
        "999",
        "1,000",
        "25,000",
        "25,00,000",
        "9,99,99,000",
    ]


def test_a_month_and_a_year_meet_only_as_a_year() -> None:
    assert pay.yearly(25_000, "MONTH") == 300_000
    assert pay.as_lpa(25_000, "MONTH") == Decimal("3.00")
    assert pay.from_lpa(2.64, "MONTH") == 22_000
    assert pay.from_lpa(12.5, "YEAR") == 1_250_000
