"""The independent grader on hand-checked cases (several are real listings from the Catalog runs)."""

from eval.grader import FAIL, PASS, UNKNOWN, grade


def _status(product, intent, name):
    return next(c["status"] for c in grade(product, intent)["checks"] if c["constraint"] == name)


def intent(**kw):
    base = {"category": None, "attributes": {"color": None, "size": None, "material": None, "style": None},
            "price_min": None, "price_max": None, "currency": "CAD", "audience": None, "must_have": [], "exclude": []}
    attrs = kw.pop("attributes", {})
    base.update(kw)
    base["attributes"].update(attrs)
    return base


def test_running_shoe_is_not_heels_because_description_mentions_heel():
    p = {"title": "HOKA Women's Clifton 10", "description": "Road running shoe with a 8mm heel drop and soft foam."}
    assert _status(p, intent(category="running shoes"), "category") == PASS


def test_category_fails_only_on_title_evidence():
    p = {"title": "Women's Block Heel Pumps", "description": "Pairs with sneakers or boots."}
    assert _status(p, intent(category="sneakers"), "category") == FAIL
    assert _status({"title": "GENIAL", "description": ""}, intent(category="sneakers"), "category") == UNKNOWN


def test_cantonese_and_synonyms_count_as_same_category():
    assert _status({"title": "黑色波鞋 男女款"}, intent(category="sneakers"), "category") == PASS
    assert _status({"title": "Mens Waterproof Parka"}, intent(category="rain jacket"), "category") == PASS


def test_price_unknown_without_cad_price():
    assert _status({"title": "x", "price": 10, "currency": "USD"}, intent(price_max=20), "price") == UNKNOWN
    assert _status({"title": "x", "price_cad": 25.0}, intent(price_max=20), "price") == FAIL
    assert _status({"title": "x", "price_cad": 19.99}, intent(price_max=20), "price") == PASS


def test_colour_unknown_when_not_stated_fail_when_other_colour_named():
    i = intent(attributes={"color": "black"})
    assert _status({"title": "Classic Backpack"}, i, "colour") == UNKNOWN
    assert _status({"title": "Classic Backpack - Navy"}, i, "colour") == FAIL
    assert _status({"title": "Classic Backpack", "description": "Colour: Black"}, i, "colour") == PASS
    assert _status({"title": "Heather Grey Hoodie"}, intent(attributes={"color": "grey"}), "colour") == PASS


def test_size_from_options():
    i = intent(attributes={"size": "7"})
    assert _status({"title": "x", "options": [{"name": "Size", "values": ["6 US", "7 US", "8 US"]}]}, i, "size") == PASS
    assert _status({"title": "x", "options": [{"name": "Size", "values": ["9", "10"]}]}, i, "size") == FAIL
    assert _status({"title": "x"}, i, "size") == UNKNOWN


def test_exclusion_negated_mention_is_a_pass():
    i = intent(exclude=["leather"])
    assert _status({"title": "Vegan sneaker, no leather"}, i, "no leather") == PASS
    assert _status({"title": "Leather sneaker"}, i, "no leather") == FAIL
    assert _status({"title": "Canvas sneaker"}, i, "no leather") == PASS  # material stated, not leather
    assert _status({"title": "Sneaker"}, i, "no leather") == UNKNOWN


def test_audience():
    assert _status({"title": "Men's Side Split Short"}, intent(audience="women"), "audience") == FAIL
    assert _status({"title": "Unisex hoodie"}, intent(audience="women"), "audience") == PASS
    assert _status({"title": "Hoodie"}, intent(audience="women"), "audience") == UNKNOWN


def test_must_have_absent_is_unknown_not_fail():
    assert _status({"title": "Rain jacket"}, intent(must_have=["waterproof"]), "must: waterproof") == UNKNOWN
    assert _status({"title": "Waterproof rain jacket"}, intent(must_have=["waterproof"]), "must: waterproof") == PASS


def test_overall_status_and_na():
    assert grade({"title": "x"}, intent(category="gift"))["status"] == "n/a"
    g = grade({"title": "Black leather boot", "price_cad": 50}, intent(category="boots", price_max=100, exclude=["leather"]))
    assert g["status"] == FAIL


def test_irregular_plural():
    assert _status({"title": "Plain Cashmere Scarves - Ash Grey"}, intent(category="scarf"), "category") == PASS
