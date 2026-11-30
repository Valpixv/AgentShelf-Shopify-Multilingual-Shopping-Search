"""Intent -> Shop MCP ``search_catalog`` query, and product-vs-intent constraint checking.

``to_catalog_query(intent)`` returns::

    {"query": "women's black leather minimalist handbag", # English keywords
     "filters": {"price_min": 50, "price_max": 200, "currency": "CAD"},   # only keys that are set
     "post_filter": {"exclude": ["logo"]}}            # NOT sent to the Catalog; apply with satisfies()

Exclusions are deliberately kept out of the query string: keyword/semantic
search engines tend to *match* "leather" in "no leather" rather than avoid it.

``satisfies(product, intent)`` checks a product dict (Shop MCP / Storefront /
our cache shape, best effort) against the hard constraints: price range,
colour, material, size (when the product exposes sizes) and exclusions. It is
the basis of the constraint-satisfaction metric.
"""

from __future__ import annotations

import html
import re
from typing import Any, Iterable

from . import lexicon as L

# ---------------------------------------------------------------------------
# Query building
# ---------------------------------------------------------------------------
_AUDIENCE_WORD = {"women": "women's", "men": "men's", "kids": "kids", "baby": "baby", "unisex": "unisex"}
_COLOR_WORD = {"light": "light-colored", "dark": "dark-colored"}


def _dedupe_words(parts: Iterable[str]) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        words = p.split()
        if all(w in seen for w in words):
            continue
        out.append(p)
        seen.update(words)
    return " ".join(out)


def to_catalog_query(intent: dict, *, include_audience: bool = True, include_occasion: bool = True,
                     fallback_text: str | None = None) -> dict:
    attrs = intent.get("attributes") or {}
    category = intent.get("category")
    occasion = intent.get("occasion")
    parts: list[str] = []
    if include_audience and intent.get("audience"):
        parts.append(_AUDIENCE_WORD.get(intent["audience"], intent["audience"]))
    if attrs.get("color"):
        parts.append(_COLOR_WORD.get(attrs["color"], attrs["color"]))
    for key in ("material", "style"):
        if attrs.get(key):
            parts.append(attrs[key])
    if category in (None, "gift") and occasion and occasion.endswith("gift"):
        parts.append(occasion)  # "birthday gift" is the best query when no product type is known
        occasion = None
    elif category:
        parts.append(category)
    parts.extend(intent.get("must_have") or [])
    if include_occasion and occasion:
        parts.append("gift" if occasion == "gift" else f"for {occasion}")
    query = _dedupe_words(parts).strip()
    if not query and fallback_text:
        query = fallback_text.strip()

    filters: dict[str, Any] = {}
    if intent.get("price_min") is not None:
        filters["price_min"] = intent["price_min"]
    if intent.get("price_max") is not None:
        filters["price_max"] = intent["price_max"]
    if filters:
        filters["currency"] = intent.get("currency") or "CAD"
    return {"query": query, "filters": filters, "post_filter": {"exclude": list(intent.get("exclude") or [])}}


# ---------------------------------------------------------------------------
# Constraint checking
# ---------------------------------------------------------------------------
_LIGHT_WORDS = ["light", "pastel", "white", "off-white", "ivory", "cream", "beige", "nude", "blush", "sand",
                "light grey", "light gray", "light blue", "light pink", "pale", "champagne", "oatmeal"]
_DARK_WORDS = ["dark", "black", "navy", "charcoal", "burgundy", "maroon", "forest green", "espresso", "chocolate"]
_NEGATED_PREFIX = r"(?:faux|vegan|synthetic|imitation|fake|man-made|non-?|no|without|free of|plant-based|pu)"


def _surface_regex(surfaces: Iterable[str]) -> re.Pattern:
    alts = []
    for s in surfaces:
        if re.search(r"[㐀-鿿]", s):
            alts.append(re.escape(s))
        else:
            alts.append(rf"(?<![a-z0-9]){s}(?:e?s)?(?![a-z0-9])")
    return re.compile("|".join(alts) or r"(?!)")


def _term_surfaces(term: str) -> list[str]:
    """Canonical value -> all English/Chinese surface forms we know (multi-char CJK only)."""
    t = term.lower().strip()
    surfaces = {re.escape(t)}
    for table in (L.COLOR, L.MATERIAL, L.STYLE, L.MUST_HAVE, L.EXCLUDE_ONLY, L.CATEGORY):
        for v, ss in table.items():
            if v == t:
                surfaces.update(s for s in ss if not (len(s) == 1 and re.search(r"[㐀-鿿]", s)))
    if t == "grey":
        surfaces.add("gray")
    return sorted(surfaces, key=len, reverse=True)


def _to_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"\d+(?:[.,]\d+)?", v.replace(",", ""))
        return float(m.group(0)) if m else None
    if isinstance(v, dict):
        for k in ("amount", "value", "price"):
            if k in v:
                return _to_float(v[k])
    return None


def product_price_range(p: dict) -> tuple[float | None, float | None]:
    """Best-effort (min, max) price from several product shapes. Cents fields are converted."""
    prices: list[float] = []
    for k in ("price", "min_price", "max_price"):
        x = _to_float(p.get(k))
        if x is not None:
            prices.append(x)
    for k in ("price_range", "priceRange"):
        pr = p.get(k)
        if isinstance(pr, dict):
            for kk in ("min", "max", "minVariantPrice", "maxVariantPrice"):
                x = _to_float(pr.get(kk))
                if x is not None:
                    prices.append(x)
    for k in ("price_cents", "priceCents"):
        x = _to_float(p.get(k))
        if x is not None:
            prices.append(x / 100)
    for var in p.get("variants") or []:
        if isinstance(var, dict):
            x = _to_float(var.get("price"))
            if x is not None:
                prices.append(x)
    if not prices:
        return None, None
    return min(prices), max(prices)


def _strip_html(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s))


def product_text(p: dict) -> str:
    chunks: list[str] = []
    for k in ("title", "name", "description", "body_html", "descriptionHtml", "product_type", "productType",
              "vendor", "color", "material"):
        v = p.get(k)
        if isinstance(v, str):
            chunks.append(v)
    tags = p.get("tags")
    if isinstance(tags, str):
        chunks.append(tags)
    elif isinstance(tags, list):
        chunks.extend(str(t) for t in tags)
    for o in p.get("options") or []:
        if isinstance(o, dict):
            chunks.extend(str(x) for x in (o.get("values") or []))
    for var in p.get("variants") or []:
        if isinstance(var, dict) and isinstance(var.get("title"), str):
            chunks.append(var["title"])
    return _strip_html(" \n ".join(chunks)).lower()


def product_sizes(p: dict) -> list[str]:
    sizes: list[str] = []
    for k in ("sizes", "size"):
        v = p.get(k)
        if isinstance(v, list):
            sizes.extend(str(x) for x in v)
        elif isinstance(v, (str, int, float)):
            sizes.append(str(v))
    for o in p.get("options") or []:
        if isinstance(o, dict) and str(o.get("name", "")).lower() in ("size", "shoe size", "尺碼", "尺码"):
            sizes.extend(str(x) for x in (o.get("values") or []))
    for var in p.get("variants") or []:
        if not isinstance(var, dict):
            continue
        for so in var.get("selectedOptions") or var.get("selected_options") or []:
            if isinstance(so, dict) and str(so.get("name", "")).lower() == "size":
                sizes.append(str(so.get("value")))
    return [s.strip().lower() for s in sizes if s and str(s).strip()]


def _mentions(text: str, term: str, *, ignore_negated: bool = False) -> bool:
    surfaces = _term_surfaces(term)
    if ignore_negated:
        core = "|".join(surfaces)
        text = re.sub(rf"{_NEGATED_PREFIX}[\s-]*(?:{core})", " ", text)
        text = re.sub(rf"(?:{core})[\s-]*free", " ", text)
    return bool(_surface_regex(surfaces).search(text))


def _color_ok(text: str, color: str) -> bool:
    if color == "light":
        return any(_surface_regex([re.escape(w)]).search(text) for w in _LIGHT_WORDS)
    if color == "dark":
        return any(_surface_regex([re.escape(w)]).search(text) for w in _DARK_WORDS)
    return _mentions(text, color)


def satisfies(product: dict, intent: dict, *, strict_unknown: bool = False) -> tuple[bool, list[str]]:
    """Check a product against the intent's hard constraints.

    Returns ``(ok, reasons)``. ``reasons`` lists every failed check; checks that
    could not be verified (e.g. no price on the product) are reported with an
    ``unverified:`` prefix and only fail the product when ``strict_unknown``.
    """
    reasons: list[str] = []
    failed = False
    attrs = intent.get("attributes") or {}
    text = product_text(product)

    pmin, pmax = intent.get("price_min"), intent.get("price_max")
    if pmin is not None or pmax is not None:
        lo, hi = product_price_range(product)
        if lo is None:
            reasons.append("unverified: product has no price")
            failed |= strict_unknown
        else:
            if pmax is not None and lo > float(pmax):
                reasons.append(f"price {lo:g} > max {pmax:g}")
                failed = True
            if pmin is not None and hi < float(pmin):
                reasons.append(f"price {hi:g} < min {pmin:g}")
                failed = True

    color = attrs.get("color")
    if color and not _color_ok(text, color):
        reasons.append(f"colour '{color}' not found")
        failed = True

    material = attrs.get("material")
    if material and not _mentions(text, material, ignore_negated=True):
        reasons.append(f"material '{material}' not found")
        failed = True

    size = attrs.get("size")
    if size:
        sizes = product_sizes(product)
        if not sizes:
            reasons.append("unverified: product lists no sizes")
            failed |= strict_unknown
        elif size.lower() not in sizes:
            reasons.append(f"size {size} not offered")
            failed = True

    for ex in intent.get("exclude") or []:
        if _mentions(text, ex, ignore_negated=True):
            reasons.append(f"contains excluded '{ex}'")
            failed = True

    return (not failed), reasons
