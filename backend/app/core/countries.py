"""The countries an opening can be in, and the currency each pays in
(2026-10-07).

**A fixed list, not every country.** An opening's pay is stored in its
country's currency, so a country is offered only once its currency is known
here; the place within it is free text. The currency follows the country and
is never typed: the browser shows it, the server sets it (`currency_of`).
Kept for the payments that come later, which charge in a currency too.

Codes are ISO 3166-1 alpha-2 for countries and ISO 4217 for currencies.
"""

from dataclasses import dataclass

INDIA = "IN"
RUPEE = "INR"


@dataclass(frozen=True)
class Country:
    """One country an opening can be in."""

    name: str
    currency: str


COUNTRIES: dict[str, Country] = {
    INDIA: Country("India", RUPEE),
    "AE": Country("United Arab Emirates", "AED"),
    "SA": Country("Saudi Arabia", "SAR"),
    "QA": Country("Qatar", "QAR"),
    "KW": Country("Kuwait", "KWD"),
    "OM": Country("Oman", "OMR"),
    "BH": Country("Bahrain", "BHD"),
    "SG": Country("Singapore", "SGD"),
    "MY": Country("Malaysia", "MYR"),
    "US": Country("United States", "USD"),
    "GB": Country("United Kingdom", "GBP"),
    "CA": Country("Canada", "CAD"),
    "AU": Country("Australia", "AUD"),
    "NZ": Country("New Zealand", "NZD"),
    "DE": Country("Germany", "EUR"),
    "NL": Country("Netherlands", "EUR"),
    "IE": Country("Ireland", "EUR"),
    "FR": Country("France", "EUR"),
    "JP": Country("Japan", "JPY"),
}


def currency_of(country: str | None) -> str:
    """The currency an opening in `country` pays in. An opening with no
    country yet, or one from before countries (all in India), pays in rupees."""
    found = COUNTRIES.get((country or "").upper())
    return found.currency if found else RUPEE


def name_of(country: str | None) -> str:
    """The country's name as an opening's location writes it: "Pune, India"."""
    found = COUNTRIES.get((country or "").upper())
    return found.name if found else COUNTRIES[INDIA].name


# Country names said with "the": "in the United States", "the Netherlands".
_WITH_THE = ("United ", "Netherlands", "Philippines", "Bahamas", "Gambia", "Maldives")


def the(name: str) -> str:
    """A country's name as a sentence says it: "the United States", "India"."""
    with_the = name.startswith(_WITH_THE) or name.endswith(" Republic")
    return f"the {name}" if with_the else name
