import importlib.util
import io
import json
from pathlib import Path

import jsonschema
import pytest

from intent import llm as llm_mod
from intent.llm import LLMBackend, build_messages, extract_json, strict_schema
from intent.normalize import satisfies, to_catalog_query
from intent.parse import SCHEMA, parse, register_backend, validate
from intent.rules import cn_to_number, detect_language, parse_rules

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIXTURES = [json.loads(l) for l in (HERE / "fixtures.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def _load_eval():
    spec = importlib.util.spec_from_file_location("intent_eval", ROOT / "eval" / "intent_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- schema
def test_fixture_count_and_languages():
    assert len(FIXTURES) >= 40
    assert {r["language"] for r in FIXTURES} == {"en", "zh", "yue", "mixed"}


@pytest.mark.parametrize("row", FIXTURES, ids=[r["id"] for r in FIXTURES])
def test_gold_and_prediction_are_schema_valid(row):
    jsonschema.Draft202012Validator(SCHEMA).validate(row["gold_intent"])
    validate(parse(row["text"]))  # parse() also validates internally


@pytest.mark.parametrize("row", FIXTURES, ids=[r["id"] for r in FIXTURES])
def test_language_detection_on_fixtures(row):
    assert detect_language(row["text"]) == row["language"]


# --------------------------------------------------------------------------- key cases
def test_en_sneakers_price_negation():
    i = parse("black sneakers under $100, no leather")
    assert i["category"] == "sneakers"
    assert i["attributes"]["color"] == "black"
    assert i["attributes"]["material"] is None  # negated, must not leak into material
    assert (i["price_min"], i["price_max"], i["currency"]) == (None, 100, "CAD")
    assert i["exclude"] == ["leather"]
    assert i["language"] == "en"


def test_en_range_and_currency():
    i = parse("wireless headphones, $30-$60 USD")
    assert (i["price_min"], i["price_max"], i["currency"]) == (30, 60, "USD")
    i = parse("men's wool coat between $150 and $300")
    assert (i["price_min"], i["price_max"], i["audience"], i["attributes"]["material"]) == (150, 300, "men", "wool")


def test_en_free_suffix_and_not_too():
    assert parse("leather-free vegan backpack")["exclude"] == ["leather"]
    assert parse("hands-free phone holder")["exclude"] == []
    assert parse("dress, not too expensive")["exclude"] == []


def test_size_range_is_not_a_price():
    i = parse("size 8-10 sneakers")
    assert i["price_min"] is None and i["price_max"] is None
    assert i["attributes"]["size"] == "8"


def test_zh_mandarin():
    i = parse("我想买一双黑色运动鞋，一百元以下，不要皮的")
    assert i["language"] == "zh"
    assert (i["category"], i["attributes"]["color"], i["price_max"], i["exclude"]) == ("sneakers", "black", 100, ["leather"])
    i = parse("无线蓝牙耳机，不要白色")
    assert i["must_have"] == ["wireless", "bluetooth"]  # 无线 is not a negation
    assert i["exclude"] == ["white"]


def test_yue_cantonese_demo_query():
    i = parse("我想要一對黑色波鞋，一百蚊以下，唔要皮")
    assert i["language"] == "yue"
    assert i["category"] == "sneakers" and i["attributes"]["color"] == "black"
    assert i["price_max"] == 100 and i["currency"] == "CAD"
    assert i["exclude"] == ["leather"]


def test_yue_wedding_coat_and_you_mou_is_not_negation():
    i = parse("我想買件適合婚禮嘅淺色褸")
    assert (i["category"], i["attributes"]["color"], i["occasion"]) == ("coat", "light", "wedding")
    i = parse("有冇男裝冷衫，灰色，L碼")
    assert i["exclude"] == []
    assert (i["category"], i["audience"], i["attributes"]["size"]) == ("sweater", "men", "L")


def test_yue_chinese_numeral_range():
    i = parse("平啲嘅藍色牛仔褲，三十到六十蚊")
    assert (i["price_min"], i["price_max"]) == (30, 60)


def test_mixed_code_switching():
    i = parse("black 波鞋 under $100")
    assert i["language"] == "mixed"
    assert (i["category"], i["attributes"]["color"], i["price_max"]) == ("sneakers", "black", 100)
    i = parse("送俾阿媽嘅 birthday gift, budget 50")
    assert (i["occasion"], i["audience"], i["price_max"], i["category"]) == ("birthday gift", "women", 50, "gift")
    i = parse("有冇 minimalist 風格嘅 tote bag，唔要 logo")
    assert (i["category"], i["attributes"]["style"], i["exclude"]) == ("tote bag", "minimalist", ["logo"])


@pytest.mark.parametrize("s,v", [("一百", 100), ("兩百", 200), ("五十", 50), ("一百五", 150), ("百五", 150),
                                 ("一千二", 1200), ("二十五", 25), ("一百零五", 105), ("十", 10), ("两万", 20000)])
def test_cn_numerals(s, v):
    assert cn_to_number(s) == v


def test_hkd_currency():
    assert parse("HK$500以下嘅銀包")["currency"] == "HKD"
    assert parse("港幣 500 蚊以下嘅 blazer")["currency"] == "HKD"


# --------------------------------------------------------------------------- normalize
def test_to_catalog_query_keeps_exclude_out_of_query():
    q = to_catalog_query(parse("black sneakers under $100, no leather"))
    assert q["query"] == "black sneakers"
    assert "leather" not in q["query"]
    assert q["filters"] == {"price_max": 100, "currency": "CAD"}
    assert q["post_filter"] == {"exclude": ["leather"]}


def test_to_catalog_query_translates_cantonese():
    q = to_catalog_query(parse("我想買件適合婚禮嘅淺色褸"))
    assert q["query"] == "light-colored coat for wedding"
    assert q["filters"] == {}


def test_to_catalog_query_gift_and_flags():
    i = parse("送俾阿媽嘅 birthday gift, budget 50")
    assert to_catalog_query(i)["query"] == "women's birthday gift"
    assert to_catalog_query(i, include_audience=False)["query"] == "birthday gift"
    empty = parse("hello")
    assert to_catalog_query(empty, fallback_text="hello")["query"] == "hello"


INTENT = parse("black sneakers under $100, no leather")


def test_satisfies_pass():
    p = {"title": "Black Canvas Sneakers", "description": "Vegan, cotton upper", "price": {"amount": "79.00"}}
    assert satisfies(p, INTENT) == (True, [])


def test_satisfies_price_colour_exclude_failures():
    ok, reasons = satisfies({"title": "Black Leather Sneakers", "price": 80}, INTENT)
    assert not ok and any("leather" in r for r in reasons)
    ok, reasons = satisfies({"title": "White canvas sneakers", "price": 80}, INTENT)
    assert not ok and any("colour" in r for r in reasons)
    ok, reasons = satisfies({"title": "Black canvas sneakers", "price": "129.99"}, INTENT)
    assert not ok and any("price" in r for r in reasons)


def test_satisfies_negated_material_mentions_are_ok():
    assert satisfies({"title": "Black vegan leather sneakers", "price": 50}, INTENT)[0]
    assert satisfies({"title": "Black sneakers", "description": "100% leather-free", "price": 50}, INTENT)[0]


def test_satisfies_unknown_price_and_variants():
    ok, reasons = satisfies({"title": "Black sneakers"}, INTENT)
    assert ok and reasons == ["unverified: product has no price"]
    assert not satisfies({"title": "Black sneakers"}, INTENT, strict_unknown=True)[0]
    p = {"title": "Black sneakers", "variants": [{"price": "120"}, {"price": "95"}]}
    assert satisfies(p, INTENT)[0]  # some variant fits the budget


def test_satisfies_light_colour_and_size():
    intent = parse("我想買件適合婚禮嘅淺色褸 M碼")
    p = {"title": "Ivory wool coat", "options": [{"name": "Size", "values": ["S", "M", "L"]}]}
    assert satisfies(p, intent)[0]
    p2 = {"title": "Ivory wool coat", "options": [{"name": "Size", "values": ["XL"]}]}
    assert not satisfies(p2, intent)[0]


# --------------------------------------------------------------------------- llm backend (mocked)
GOOD = {"category": "sneakers", "attributes": {"color": "black", "size": None, "material": None, "style": None},
        "price_min": None, "price_max": 100, "currency": "CAD", "audience": None, "occasion": None,
        "must_have": [], "exclude": ["leather"], "language": "yue"}


def _resp(content: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


class FakeTransport:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def __call__(self, url, headers, payload, timeout):
        self.calls.append({"url": url, "headers": headers, "payload": payload})
        c = self.contents.pop(0)
        if isinstance(c, Exception):
            raise c
        return _resp(c)


def test_llm_success_and_request_shape():
    t = FakeTransport([json.dumps(GOOD)])
    b = LLMBackend(base_url="http://x/v1/", model="m", api_key="k", transport=t)
    assert b("我想要一對黑色波鞋，一百蚊以下，唔要皮") == GOOD
    call = t.calls[0]
    assert call["url"] == "http://x/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer k"
    rf = call["payload"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert call["payload"]["messages"][-1]["content"].startswith("我想要")
    assert b.last_meta["fallback"] is False


def test_llm_retry_then_success_with_fenced_output():
    bad = dict(GOOD, audience="grandma")  # not in enum
    t = FakeTransport([json.dumps(bad), "<think>hmm</think>```json\n" + json.dumps(GOOD) + "\n```"])
    b = LLMBackend(transport=t)
    assert b("x") == GOOD
    assert len(t.calls) == 2
    assert "invalid" in t.calls[1]["payload"]["messages"][-1]["content"]


def test_llm_falls_back_to_rules_after_retry():
    t = FakeTransport(["not json", json.dumps({"category": "x"})])
    b = LLMBackend(transport=t)
    out = b("black 波鞋 under $100")
    assert len(t.calls) == 2
    assert b.last_meta["fallback"] is True
    assert out == parse_rules("black 波鞋 under $100")


def test_llm_network_error_falls_back():
    b = LLMBackend(transport=FakeTransport([ConnectionError("down"), ConnectionError("down")]))
    assert b("black sneakers")["category"] == "sneakers"


def test_llm_env_config(monkeypatch):
    monkeypatch.setenv("AGENTSHELF_LLM_BASE_URL", "http://localhost:4000/v1")
    monkeypatch.setenv("AGENTSHELF_LLM_MODEL", "qwen3:8b")
    monkeypatch.setenv("AGENTSHELF_LLM_API_KEY", "sk-test")
    b = LLMBackend()
    assert (b.base_url, b.model, b.api_key) == ("http://localhost:4000/v1", "qwen3:8b", "sk-test")


def test_llm_default_transport_with_mocked_urlopen(monkeypatch):
    seen = {}

    class FakeHTTPResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout):
        seen["url"], seen["body"], seen["timeout"] = req.full_url, json.loads(req.data), timeout
        return FakeHTTPResponse(json.dumps(_resp(json.dumps(GOOD))).encode())

    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake_urlopen)
    b = LLMBackend(base_url="http://localhost:11434/v1", model="qwen3:4b", timeout=5)
    assert b("x") == GOOD
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["body"]["model"] == "qwen3:4b" and seen["timeout"] == 5


def test_strict_schema_and_fewshot_are_valid():
    s = strict_schema()
    assert "$schema" not in s
    assert set(s["properties"]["attributes"]["required"]) == {"color", "size", "material", "style"}
    msgs = build_messages("hi")
    langs = set()
    for m in msgs[2:-1:2]:  # assistant turns of the few-shot pairs
        ex = json.loads(m["content"])
        validate(ex)
        langs.add(ex["language"])
    assert langs == {"en", "zh", "yue", "mixed"}
    assert extract_json('prefix {"a": 1} suffix') == {"a": 1}


def test_pluggable_backend_registry():
    register_backend("const", lambda: (lambda text: dict(GOOD)))
    assert parse("anything", backend="const") == GOOD
    with pytest.raises(ValueError):
        parse("x", backend="nope")
    with pytest.raises(jsonschema.ValidationError):
        parse("x", backend=lambda t: {"category": "x"})


# --------------------------------------------------------------------------- eval script
def test_eval_scoring_and_report(tmp_path):
    ev = _load_eval()
    assert ev.score_field("price_max", {"price_max": 100.5}, {"price_max": 100}) == (1, 0, 0)  # within 1%
    assert ev.score_field("price_max", {"price_max": 102}, {"price_max": 100}) == (0, 1, 1)
    assert ev.score_field("exclude", {"exclude": ["Leather", "x"]}, {"exclude": ["leather"]}) == (1, 1, 0)
    assert ev.score_field("color", {"attributes": {"color": None}}, {"attributes": {"color": None}}) == (0, 0, 0)
    assert ev.score_field("category", {"category": "Coat"}, {"category": "coat"}) == (1, 0, 0)
    out = tmp_path / "r.json"
    assert ev.main(["--queries", str(HERE / "fixtures.jsonl"), "--out", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["schema_failures"] == 0
    assert set(rep["by_language"]) == {"all", "en", "zh", "yue", "mixed"}
    assert rep["by_language"]["all"]["n"] == len(FIXTURES)
