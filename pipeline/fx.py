"""Static currency conversion to CAD.

Shop Catalog offers come back in mixed currencies (USD, HKD, MYR, ZAR, ...)
even when ``context.currency = CAD`` is requested, so every price is converted
to CAD here before it is compared with a buyer's budget.

Source: Bank of Canada daily average exchange rates (Valet API, group
``FX_RATES_DAILY``), observation date **2026-11-25**, fetched 2026-11-26 from
https://www.bankofcanada.ca/valet/observations/group/FX_RATES_DAILY/json?recent=1
Units: Canadian dollars per one unit of foreign currency. Bank of Canada rates
are indicative only. Rates are frozen so runs are reproducible.

Currencies not in the table return ``None``: the price is then treated as
*unverifiable* rather than guessed.
"""

from __future__ import annotations

RATES_DATE = "2026-11-25"
RATES_SOURCE = "Bank of Canada FX_RATES_DAILY (Valet API), observation 2026-11-25"

# CAD per 1 unit of currency.
CAD_PER_UNIT: dict[str, float] = {
    "CAD": 1.0,
    "USD": 1.4219,
    "EUR": 1.5591,
    "GBP": 1.8619,
    "AUD": 0.9388,
    "NZD": 0.7784,
    "HKD": 0.1814,
    "CNY": 0.2130,
    "JPY": 0.008940,
    "KRW": 0.001057,
    "TWD": 0.04278,
    "SGD": 1.1014,
    "MYR": 0.3451,
    "THB": 0.04171,
    "IDR": 0.000078,
    "INR": 0.01542,
    "ZAR": 0.08069,
    "CHF": 1.7121,
    "SEK": 0.1387,
    "NOK": 0.1447,
    "PLN": 0.3484,
    "MXN": 0.07227,
    "BRL": 0.2432,
    "PEN": 0.4079,
    "TRY": 0.02800,
}


def rate_to_cad(currency: str | None) -> float | None:
    if not currency:
        return None
    return CAD_PER_UNIT.get(currency.strip().upper())


def to_cad(amount: float | int | None, currency: str | None) -> float | None:
    """Convert ``amount`` (major units) in ``currency`` to CAD. Unknown currency or amount -> None."""
    if amount is None:
        return None
    r = rate_to_cad(currency)
    if r is None:
        return None
    return round(float(amount) * r, 2)


def from_cad(amount_cad: float | int | None, currency: str | None) -> float | None:
    """Convert a CAD amount into ``currency``. Unknown currency -> None."""
    if amount_cad is None:
        return None
    r = rate_to_cad(currency)
    if r is None:
        return None
    return round(float(amount_cad) / r, 2)


def is_known(currency: str | None) -> bool:
    return rate_to_cad(currency) is not None


__all__ = ["CAD_PER_UNIT", "RATES_DATE", "RATES_SOURCE", "from_cad", "is_known", "rate_to_cad", "to_cad"]
