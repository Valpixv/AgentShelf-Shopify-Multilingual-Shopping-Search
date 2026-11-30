import numpy as np
import pytest

from rank.constraints import constraint_partition
from rank.session import session_rerank, session_vector

# Toy catalogue: two "styles" in a 3-d embedding space.
EMB = {
    "minimal_tee": [1.0, 0.0, 0.0],
    "minimal_bag": [0.9, 0.1, 0.0],
    "minimal_shoe": [0.95, 0.0, 0.05],
    "loud_tee": [0.0, 1.0, 0.0],
    "loud_bag": [0.1, 0.9, 0.0],
}
# Relevance prefers the loud items slightly.
ITEMS = [
    {"product_id": "loud_tee", "score": 5.0},
    {"product_id": "loud_bag", "score": 4.8},
    {"product_id": "minimal_tee", "score": 4.5},
    {"product_id": "minimal_bag", "score": 4.4},
    {"product_id": "minimal_shoe", "score": 4.0},
]


def ids(xs):
    return [x["product_id"] for x in xs]


def test_no_clicks_keeps_relevance_order():
    assert ids(session_rerank(ITEMS, EMB, clicked=[], alpha=0.5)) == ids(ITEMS)


def test_clicks_on_minimal_items_promote_minimal_items():
    out = session_rerank(ITEMS, EMB, clicked=["minimal_tee", "minimal_bag"], alpha=0.3)
    assert set(ids(out)[:3]) == {"minimal_tee", "minimal_bag", "minimal_shoe"}
    assert out[0]["session_sim"] > 0.9
    assert out[0]["relevance"] in (4.5, 4.4, 4.0)


def test_alpha_one_is_pure_relevance_and_alpha_zero_pure_session():
    assert ids(session_rerank(ITEMS, EMB, ["minimal_tee"], alpha=1.0)) == ids(ITEMS)
    assert ids(session_rerank(ITEMS, EMB, ["loud_bag"], alpha=0.0))[:2] == ["loud_bag", "loud_tee"]


def test_blended_score_formula():
    out = session_rerank(ITEMS, EMB, ["minimal_tee"], alpha=0.7)
    rel = np.array([i["score"] for i in ITEMS])
    rel_n = (rel - rel.min()) / (rel.max() - rel.min())
    sims = np.array([np.dot(np.array(EMB[i["product_id"]]) / np.linalg.norm(EMB[i["product_id"]]), [1, 0, 0])
                     for i in ITEMS])
    sim_n = (sims - sims.min()) / (sims.max() - sims.min())
    expected = dict(zip(ids(ITEMS), 0.7 * rel_n + 0.3 * sim_n))
    for o in out:
        assert o["score"] == pytest.approx(expected[o["product_id"]], abs=1e-5)


def test_session_vector_is_unit_mean_and_ignores_unknown():
    v = session_vector(["minimal_tee", "loud_tee", "nope"], EMB)
    assert np.linalg.norm(v) == pytest.approx(1.0)
    assert v[0] == pytest.approx(v[1])
    assert session_vector(["nope"], EMB) is None


def test_items_without_embedding_and_exclude_clicked():
    items = ITEMS + [{"product_id": "mystery", "score": 10.0}]
    out = session_rerank(items, EMB, ["minimal_tee"], alpha=0.5, exclude_clicked=True)
    assert "minimal_tee" not in ids(out)
    assert next(o for o in out if o["product_id"] == "mystery")["session_sim"] is None


def test_bad_alpha():
    with pytest.raises(ValueError):
        session_rerank(ITEMS, EMB, [], alpha=1.5)


def test_constraint_partition_pushes_failures_down_without_deleting():
    intent = {"category": None, "attributes": {"color": "black", "size": None, "material": None, "style": None},
              "price_min": None, "price_max": 100, "currency": "CAD", "audience": None, "occasion": None,
              "must_have": [], "exclude": ["leather"], "language": "en"}
    cands = [
        {"title": "Black leather sneaker", "price_cad": 80},        # fail: leather
        {"title": "White canvas sneaker", "price_cad": 50},         # fail: colour
        {"title": "Black canvas sneaker", "price_cad": 70},         # pass
        {"title": "Black knit sneaker", "price_cad": None},         # unverifiable price
        {"title": "Black vegan leather sneaker", "price_cad": 90},  # pass (negated leather)
    ]
    order, status = constraint_partition(cands, intent)
    assert status == ["fail", "fail", "pass", "unverifiable", "pass"]
    assert order == [2, 4, 3, 0, 1]
