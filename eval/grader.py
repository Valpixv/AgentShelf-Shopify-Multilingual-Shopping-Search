"""Independent constraint grader: did a product meet what the shopper asked for?

Written separately from system C's filter (``intent.normalize.satisfies``) so C is not graded by
its own code. Every constraint gets one of three verdicts:

  pass     the listing shows the product meets it
  fail     the listing shows the product breaks it
  unknown  the listing doesn't say (no price, no size list, colour/material not mentioned...)

Unknown is never silently counted as a pass. Metrics report a strict view (unknown = not met)
and a lenient view (unknown = met) side by side, plus the unknown rate, so you can see how much
missing product data inflates a score.

Constraints checked (from the intent JSON): category, audience, price (CAD), colour, size,
material, must-have terms, exclusions.
"""

from __future__ import annotations

import html
import re
from typing import Any

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"

# --------------------------------------------------------------------------- text helpers


def _clean(s: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).lower()


def listing_text(p: dict) -> str:
    """Everything the listing says about itself (title, description, features, vendor, option values)."""
    parts = [p.get("title"), p.get("description"), " ".join(p.get("top_features") or []), p.get("vendor"),
             p.get("product_type")]
    for o in p.get("options") or []:
        if isinstance(o, dict):
            parts.append(f"{o.get('name', '')}: " + " ".join(str(v) for v in o.get("values") or []))
    return _clean(" \n ".join(str(x) for x in parts if x))


def _word(term: str) -> re.Pattern:
    t = re.escape(term.lower()).replace(r"\ ", r"[\s\-]*")
    if re.search(r"[a-z0-9]", term.lower()):
        return re.compile(rf"(?<![a-z0-9]){t}(?:e?s)?(?![a-z0-9])")
    return re.compile(t)  # CJK: plain substring


def _plural_forms(term: str) -> list[str]:
    t = term.lower()
    forms = [t]
    if re.search(r"[a-z]f$", t):
        forms.append(t[:-1] + "ves")  # scarf -> scarves
    if re.search(r"[^aeiou]y$", t):
        forms.append(t[:-1] + "ies")  # pantie -> panties style
    return forms


def mentions(text: str, term: str) -> bool:
    return any(_word(f).search(text) for f in _plural_forms(term))


_NEG = r"(?:no|non|without|free of|not|zero|0%)"


def mentions_negated(text: str, term: str) -> bool:
    """'no leather', 'leather-free', 'without latex', 'non-leather'."""
    t = re.escape(term.lower()).replace(r"\ ", r"[\s\-]*")
    return bool(re.search(rf"{_NEG}[\s\-]+{t}|{t}[\s\-]*free", text))


# --------------------------------------------------------------------------- lexicons

# category head noun -> family. Two different families = the product is the wrong kind of thing.
CATEGORY_FAMILIES: dict[str, list[str]] = {
    "athletic shoes": ["sneaker", "trainer", "running shoe", "tennis shoe", "athletic shoe", "walking shoe", "runner", "running", "road running",
                       "波鞋", "运动鞋", "運動鞋", "跑鞋"],
    "boots": ["boot", "靴"],
    "sandals": ["sandal", "slide", "flip flop", "flip-flop", "涼鞋", "凉鞋"],
    "heels": ["high heel", "heels", "pump", "stiletto", "高跟"],
    "dress shoes": ["oxford", "loafer", "derby", "brogue", "dress shoe"],
    "slippers": ["slipper", "拖鞋"],
    "jackets": ["jacket", "coat", "parka", "raincoat", "anorak", "windbreaker", "blazer", "褸", "外套", "夹克", "夾克"],
    "dresses": ["dress", "gown", "sundress", "裙"],
    "tops": ["t-shirt", "tee", "shirt", "blouse", "top", "sweater", "hoodie", "crop top"],
    "bottoms": ["jeans", "pants", "trousers", "leggings", "sweatpants", "shorts", "skirt", "褲", "裤"],
    "swimwear": ["swimsuit", "bikini", "bathing suit", "swimwear", "one-piece", "泳衣"],
    "sleepwear": ["pajama", "pyjama", "jammies", "pj", "pjs", "sleepwear", "onesie", "睡衣"],
    "bags": ["backpack", "tote", "bag", "purse", "wallet", "背囊", "背包", "包"],
    "jewellery": ["necklace", "earring", "ring", "bracelet", "pendant", "hoop", "項鏈", "项链", "耳環", "耳环"],
    "bedding": ["sheet", "duvet", "comforter", "pillowcase", "床笠", "床單"],
    "rugs": ["rug", "mat", "carpet", "地毯"],
    "candles": ["candle", "蠟燭", "蜡烛"],
    "drinkware": ["mug", "cup", "water bottle", "tumbler", "bottle", "杯"],
    "skincare": ["sunscreen", "serum", "moisturizer", "moisturiser", "toner", "spf", "防曬", "防晒"],
    "makeup": ["lipstick", "nail polish", "gel polish", "口紅", "口红"],
    "fragrance": ["perfume", "fragrance", "cologne", "eau de", "香水"],
    "outdoor gear": ["tent", "帳篷", "帐篷"],
    "accessories": ["scarf", "beanie", "hat", "gloves", "belt", "sunglasses", "socks", "watch", "頸巾", "围巾"],
    "home textiles": ["blanket", "throw", "pillow", "cushion", "curtain", "毯", "枕"],
    "underwear": ["bra", "lingerie", "內衣", "内衣"],
}
# categories that only say "something for a purpose" can't be checked
UNCHECKABLE_CATEGORIES = {"gift", "bridesmaid gift", "clothing", "costume", "gifts", None, ""}

AUDIENCE_WORDS = {
    "women": ["women", "woman", "womens", "women's", "ladies", "lady", "female", "girls'", "wmns", "her", "女"],
    "men": ["men", "mens", "men's", "man", "male", "gents", "him", "男"],
    "kids": ["kids", "kid", "children", "child", "boys", "girls", "youth", "junior", "toddler", "兒童", "儿童", "童"],
    "baby": ["baby", "infant", "newborn", "toddler", "嬰兒", "婴儿", "bb"],
}
UNISEX = ["unisex", "gender neutral", "all genders"]

COLOURS = ["black", "white", "red", "blue", "navy", "green", "olive", "yellow", "orange", "pink", "fuchsia", "purple",
           "violet", "grey", "gray", "brown", "beige", "tan", "khaki", "camel", "cream", "ivory", "gold", "silver",
           "rose gold", "champagne", "burgundy", "maroon", "teal", "turquoise", "coral", "multicolor", "multi",
           "off-white", "charcoal"]
COLOUR_ALIASES = {"grey": ["grey", "gray", "charcoal", "heather"], "gray": ["grey", "gray", "charcoal"],
                  "fuchsia": ["fuchsia", "fuschia", "magenta", "hot pink"], "off-white": ["off-white", "off white", "ivory",
                                                                                        "cream", "ecru"],
                  "light blue": ["light blue", "sky blue", "baby blue", "pale blue"], "red": ["red", "crimson", "scarlet"],
                  "khaki": ["khaki", "tan", "beige"], "camel": ["camel", "tan"],
                  "light": ["white", "cream", "ivory", "beige", "light", "pastel", "nude", "champagne", "blush"],
                  "pink": ["pink", "blush", "rose"]}

MATERIALS = ["leather", "suede", "cotton", "wool", "polyester", "nylon", "silk", "linen", "denim", "canvas", "rubber",
             "plastic", "glass", "ceramic", "stainless steel", "steel", "metal", "wood", "bamboo", "microfiber",
             "fleece", "latex", "nitrile", "silicone", "vinyl", "pu", "faux leather", "vegan leather", "mesh",
             "gold plated", "sterling silver", "acrylic", "down", "cashmere"]


# --------------------------------------------------------------------------- price


def _price_cad(p: dict) -> float | None:
    v = p.get("price_cad")
    if v is not None:
        return float(v)
    if (p.get("currency") or "").upper() == "CAD" and p.get("price") is not None:
        return float(p["price"])
    return None


# --------------------------------------------------------------------------- checks


def _family_of(text: str) -> set[str]:
    return {fam for fam, words in CATEGORY_FAMILIES.items() if any(mentions(text, w) for w in words)}


def check_category(title: str, text: str, category: str | None) -> tuple[str, str] | None:
    """Pass if the listing names the category (or a word of the same family). Fail only when the
    *title* clearly names a different kind of product: descriptions mention other things too
    ("heel drop" on a running shoe, "pairs well with jeans")."""
    if not category or category.lower() in UNCHECKABLE_CATEGORIES:
        return None
    cat = category.lower()
    want = _family_of(cat)
    if mentions(title, cat) or mentions(title, cat.split()[-1]) or (want and _family_of(title) & want):
        return PASS, f"is a {cat}"
    title_fams = _family_of(title)
    if want and title_fams and not (title_fams & want):
        return FAIL, f"asked for {cat}, title says {', '.join(sorted(title_fams))}"
    if mentions(text, cat) or mentions(text, cat.split()[-1]) or (want and _family_of(text) & want):
        return PASS, f"description says {cat}"
    return UNKNOWN, f"can't tell if it's a {cat}"


def check_audience(title: str, text: str, audience: str | None) -> tuple[str, str] | None:
    """Pass if the listing says who it's for; fail only when the title names a different audience."""
    if not audience or audience == "unisex":
        return None
    if any(mentions(text, w) for w in UNISEX):
        return PASS, "unisex"
    want = AUDIENCE_WORDS.get(audience, [audience])
    if any(mentions(text, w) for w in want):
        return PASS, f"for {audience}"
    others = [a for a, ws in AUDIENCE_WORDS.items() if a != audience and any(mentions(title, w) for w in ws)]
    # kids vs baby overlap ("toddler"), so only a clearly different audience fails
    if others and not (audience in ("kids", "baby") and set(others) <= {"kids", "baby"}):
        return FAIL, f"title says {', '.join(others)}, not {audience}"
    return UNKNOWN, f"doesn't say it's for {audience}"


def check_price(p: dict, lo: float | None, hi: float | None) -> tuple[str, str] | None:
    if lo is None and hi is None:
        return None
    price = _price_cad(p)
    if price is None:
        return UNKNOWN, "no CAD price"
    if hi is not None and price > hi + 1e-9:
        return FAIL, f"CAD {price:.2f} > {hi:g}"
    if lo is not None and price < lo - 1e-9:
        return FAIL, f"CAD {price:.2f} < {lo:g}"
    return PASS, f"CAD {price:.2f}"


def check_colour(title: str, text: str, colour: str | None) -> tuple[str, str] | None:
    if not colour:
        return None
    parts = [c.strip() for c in re.split(r"\band\b|/|&", colour.lower()) if c.strip()]
    ok = all(any(mentions(text, a) for a in COLOUR_ALIASES.get(c, [c])) for c in parts)
    if ok:
        return PASS, f"{colour}"
    named = [c for c in COLOURS if mentions(title, c)]
    if named:
        return FAIL, f"listing says {', '.join(named[:3])}, not {colour}"
    return UNKNOWN, f"colour not stated (wanted {colour})"


def _sizes(p: dict) -> list[str]:
    out = []
    for o in p.get("options") or []:
        if isinstance(o, dict) and re.search(r"size|尺", str(o.get("name", "")), re.I):
            for v in o.get("values") or []:
                v = str(v).lower().strip()
                out.append(v)
                out.append(re.sub(r"\s*\b(us|uk|eu|au|cn|jp|women's|men's|w|m)\b\.?", "", v).strip())
    return [s for s in out if s]


def check_size(p: dict, size: str | None) -> tuple[str, str] | None:
    if not size:
        return None
    sizes = _sizes(p)
    s = str(size).lower().strip()
    if not sizes:
        return UNKNOWN, "no size list"
    if s in sizes or any(re.fullmatch(rf"{re.escape(s)}(\.0)?", x) for x in sizes):
        return PASS, f"size {size} offered"
    return FAIL, f"size {size} not in {', '.join(sorted(set(sizes))[:6])}"


def check_material(text: str, material: str | None) -> tuple[str, str] | None:
    if not material:
        return None
    if mentions(text, material) and not mentions_negated(text, material):
        return PASS, f"{material}"
    named = [m for m in MATERIALS if m != material and mentions(text, m)]
    if named:
        return FAIL, f"listing says {', '.join(named[:3])}, not {material}"
    return UNKNOWN, f"material not stated (wanted {material})"


def check_must(text: str, term: str) -> tuple[str, str]:
    if mentions(text, term) and not mentions_negated(text, term):
        return PASS, f"has {term}"
    if mentions_negated(text, term):
        return FAIL, f"says no {term}"
    return UNKNOWN, f"doesn't mention {term}"


def check_exclude(text: str, term: str) -> tuple[str, str]:
    if mentions_negated(text, term):
        return PASS, f"says no {term}"
    if mentions(text, term):
        return FAIL, f"contains {term}"
    # absence only proves something for materials the listing would normally state
    if term in MATERIALS and any(mentions(text, m) for m in MATERIALS):
        return PASS, f"materials listed, no {term}"
    return UNKNOWN, f"doesn't say whether it has {term}"


def grade(product: dict, intent: dict) -> dict[str, Any]:
    """Per-constraint verdicts for one product against one (CAD-normalized) intent."""
    text = listing_text(product)
    title = _clean(product.get("title"))
    a = intent.get("attributes") or {}
    checks: list[dict] = []

    def add(name: str, res):
        if res:
            checks.append({"constraint": name, "status": res[0], "detail": res[1]})

    add("category", check_category(title, text, intent.get("category")))
    add("audience", check_audience(title, text, intent.get("audience")))
    add("price", check_price(product, intent.get("price_min"), intent.get("price_max")))
    add("colour", check_colour(title, text, a.get("color")))
    add("size", check_size(product, a.get("size")))
    add("material", check_material(text, a.get("material")))
    for m in intent.get("must_have") or []:
        add(f"must: {m}", check_must(text, m))
    for x in intent.get("exclude") or []:
        add(f"no {x}", check_exclude(text, x))

    statuses = [c["status"] for c in checks]
    overall = "n/a" if not checks else FAIL if FAIL in statuses else UNKNOWN if UNKNOWN in statuses else PASS
    return {"status": overall, "checks": checks}
