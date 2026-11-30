import pytest

from pipeline.common import check, intent_in_cad, satisfies_view
from pipeline.fx import CAD_PER_UNIT, RATES_DATE, from_cad, is_known, rate_to_cad, to_cad


def test_identity_and_known_rates():
    assert to_cad(100, "CAD") == 100.0
    assert to_cad(100, "USD") == pytest.approx(142.19)
    assert to_cad(500, "HKD") == pytest.approx(90.70)
    assert to_cad(1000, "JPY") == pytest.approx(8.94)
    assert RATES_DATE == "2026-11-25"


def test_case_and_whitespace_insensitive():
    assert rate_to_cad(" usd ") == CAD_PER_UNIT["USD"]


def test_unknown_currency_is_unverifiable():
    assert to_cad(10, "XYZ") is None
    assert to_cad(10, None) is None
    assert to_cad(None, "USD") is None
    assert not is_known("XYZ")


def test_round_trip():
    for cur in ("USD", "HKD", "MYR", "EUR", "GBP", "AUD", "ZAR", "CNY", "SGD", "NZD"):
        assert from_cad(to_cad(250, cur), cur) == pytest.approx(250, rel=1e-3)


def test_all_rates_positive_and_plausible():
    assert all(0 < r < 3 for r in CAD_PER_UNIT.values())
    assert CAD_PER_UNIT["GBP"] > CAD_PER_UNIT["EUR"] > CAD_PER_UNIT["USD"] > 1 > CAD_PER_UNIT["AUD"]


def test_intent_prices_converted_to_cad():
    out = intent_in_cad({"price_min": None, "price_max": 500, "currency": "HKD"})
    assert out["currency"] == "CAD" and out["price_max"] == pytest.approx(90.70)
    assert intent_in_cad({"price_max": 50, "currency": "CAD"})["price_max"] == 50
    # unknown currency: left untouched
    assert intent_in_cad({"price_max": 50, "currency": "XYZ"})["currency"] == "XYZ"


def _intent(**kw):
    base = {"category": None, "attributes": {"color": None, "size": None, "material": None, "style": None},
            "price_min": None, "price_max": None, "currency": None, "audience": None, "occasion": None,
            "must_have": [], "exclude": [], "language": "en"}
    base.update(kw)
    return base


def test_check_uses_cad_price():
    intent = _intent(price_max=100, currency="CAD")
    cheap_usd = {"title": "shoe", "price": 60, "currency": "USD", "price_cad": to_cad(60, "USD")}   # 85.31 CAD
    dear_usd = {"title": "shoe", "price": 80, "currency": "USD", "price_cad": to_cad(80, "USD")}    # 113.75 CAD
    unknown = {"title": "shoe", "price": 80, "currency": "XYZ", "price_cad": None}
    assert check(cheap_usd, intent) == "pass"
    assert check(dear_usd, intent) == "fail"
    assert check(unknown, intent) == "unverifiable"


def test_size_labels_with_region_suffix_match():
    c = {"title": "sneaker", "price_cad": 50, "options": [{"name": "Shoe size", "values": ["8 US", "9 US"]}]}
    assert "8" in satisfies_view(c)["options"][0]["values"]
    size = lambda s: {"color": None, "size": s, "material": None, "style": None}  # noqa: E731
    assert check(c, _intent(attributes=size("8"))) == "pass"
    assert check(c, _intent(attributes=size("11"))) == "fail"
