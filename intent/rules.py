"""Deterministic, offline intent parser for EN / Mandarin / Cantonese / code-mixed text.

Pipeline (each stage *blanks out* the characters it consumed so later stages
cannot reuse them):

1. NFKC normalise + lowercase (full-width ＄１００ -> $100).
2. Detect language on the original text.
3. Extract prices (ranges, "under", "以下", "唔超過", "budget" ...), incl. Chinese numerals.
4. Extract sizes ("size 8", "M碼", "XL").
5. Find negation scopes ("no leather", "唔要皮", "冇香味", "leather-free") and map
   their contents to ``exclude``.
6. One longest-match-first scan over all lexicons (category, colour, material,
   style, must_have, audience, occasion) on what is left.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from . import lexicon as L

CJK_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")

# --------------------------------------------------------------------------
# Language detection
# --------------------------------------------------------------------------

def detect_language(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    has_cjk = bool(CJK_RE.search(t))
    # All-caps acronyms (SPF, UV, BB, XL) are loanwords in everyday Chinese, not code-mixing.
    latin = [w.lower() for w in LATIN_WORD_RE.findall(t) if not (w.isupper() and len(w) <= 4)]
    latin = [w for w in latin if w not in L.LATIN_IGNORE]
    if not has_cjk:
        return "en"
    if latin:
        return "mixed"
    if any(ch in L.CANTONESE_MARKERS for ch in t) or any(w in t for w in L.CANTONESE_WORDS):
        return "yue"
    if any(ch in L.MANDARIN_MARKERS for ch in t):
        return "zh"
    # No grammatical markers (e.g. "女裝涼鞋 9號"): Traditional script without Mandarin
    # particles is far more likely Hong Kong Cantonese than Taiwanese Mandarin in this domain.
    trad = sum(ch in L.TRADITIONAL_ONLY for ch in t)
    simp = sum(ch in L.SIMPLIFIED_ONLY for ch in t)
    return "yue" if trad > simp else "zh"


# --------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------
_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "萬": 10000, "万": 10000}
_CN_NUM_CHARS = "".join(_CN_DIGITS) + "".join(_CN_UNITS)
_EN_NUMS = {"ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
            "eighty": 80, "ninety": 90, "hundred": 100, "a hundred": 100, "one hundred": 100,
            "two hundred": 200, "three hundred": 300, "five hundred": 500, "a thousand": 1000}


def cn_to_number(s: str) -> float | None:
    """Convert Chinese numerals (一百, 兩百, 五十, 一百五, 千二, 一萬) to a number.

    Colloquial elision is supported: 一百五 = 150, 兩千三 = 2300, 百五 = 150.
    """
    if not s or any(ch not in _CN_NUM_CHARS for ch in s):
        return None
    total = 0
    section = 0
    num: int | None = None
    last_unit: int | None = None
    zero_seen = False
    for ch in s:
        if ch in _CN_DIGITS:
            d = _CN_DIGITS[ch]
            if d == 0:
                zero_seen = True
            num = d
        else:
            unit = _CN_UNITS[ch]
            if unit == 10000:
                section += num if num is not None else 0
                total += (section or 1) * 10000
                section = 0
                last_unit = 10000
            else:
                section += (num if num is not None else 1) * unit
                last_unit = unit
            num = None
            zero_seen = False
    if num is not None:
        if last_unit and last_unit >= 100 and not zero_seen and _is_elided(s):
            section += num * (last_unit // 10)
        else:
            section += num
    return float(total + section)


def _is_elided(s: str) -> bool:
    """True when the last char is a digit directly following a 百/千/萬 unit (一百五)."""
    return len(s) >= 2 and s[-1] in _CN_DIGITS and s[-2] in "百千萬万"


_NUM = r"(?:\d+(?:\.\d+)?(?:\s*(?:k(?![a-z])|千|萬|万))?|[零〇一二兩两三四五六七八九十百千萬万]+|(?:a |one |two |three |five )?hundred|a thousand|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"


def to_number(raw: str) -> float | None:
    s = raw.strip().lower()
    if s in _EN_NUMS:
        return float(_EN_NUMS[s])
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k|千|萬|万)?", s)
    if m:
        v = float(m.group(1))
        mult = {"k": 1000, "千": 1000, "萬": 10000, "万": 10000}.get(m.group(2) or "", 1)
        return v * mult
    return cn_to_number(s)


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------
_CUR_PRE = r"(?:(?:c|ca|us|hk)?\$|¥|cad\s*|usd\s*|hkd\s*|rmb\s*|港幣\s*|港币\s*|加幣\s*|加币\s*)?"
# Up to two stacked units, e.g. "100蚊加幣" ("100 bucks, Canadian") or "100 dollars CAD".
_CUR_POST = (r"(?:\s*(?:dollars?|bucks?|cad|usd|hkd|rmb|canadian|蚊雞|蚊|块钱|塊錢|元|块|塊|刀|港幣|港币|港元|加幣|加币|"
             r"加元|美金|美元|人民幣|人民币)){0,2}")


def _price(name: str) -> str:
    return rf"(?P<{name}_tok>(?<![a-z0-9.]){_CUR_PRE}(?P<{name}>{_NUM})(?![a-z0-9]){_CUR_POST})"


_P = _price("a")
_P2 = _price("b")

_CURRENCY_HINT = re.compile(r"\$|¥|dollar|buck|cad|usd|hkd|rmb|蚊|元|块|塊|港幣|港币|美金|美元|人民幣|人民币|加幣|加币")
_PRICE_KEYWORD = re.compile(r"(?:price|budget|between|cost|預算|预算|價錢|价钱|價格|价格|價位|价位)\W{0,3}\s*$")

# (regex, kind) evaluated in order; kind in {"range", "max", "min"}
_PRICE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"between\s+{_P}\s*(?:and|-|–|to)\s*{_P2}"), "range"),
    (re.compile(rf"{_P}\s*(?:-|–|~|〜|to|至|到)\s*{_P2}"), "range_check"),
    (re.compile(rf"(?:under|below|less than|cheaper than|no more than|not more than|nothing (?:over|above|more than)|"
                rf"not over|max(?:imum)?|up to|at most|within|<=?|budget(?: of| is| around| about|:)?|for under)"
                rf"\s*{_P}"), "max"),
    (re.compile(rf"{_P}\s*(?:or less|or under|or below|max|maximum|and under|tops|budget)"), "max"),
    (re.compile(rf"(?:唔超過|唔超过|不超過|不超过|唔多過|唔多过|低於|低于|少於|少于|最多|最貴|最贵|預算|预算|價錢|价钱|"
                rf"唔好超過|不要超過|不要超过|平過|便宜過|便宜过|低過|低过|少過|少过|唔貴過|唔贵过)\s*{_P}"), "max"),
    (re.compile(rf"{_P}\s*(?:或以下|以下|以內|以内|之內|之内|內|内|左右以下)"), "max"),
    (re.compile(rf"(?:over|above|more than|at least|min(?:imum)?|starting at|>=?)\s*{_P}"), "min"),
    (re.compile(rf"{_P}\s*(?:or more|and up|\+|plus)"), "min"),
    (re.compile(rf"(?:超過|超过|高於|高于|多過|多过|最少|至少)\s*{_P}"), "min"),
    (re.compile(rf"{_P}\s*(?:或以上|以上|起)"), "min"),
    # "around $200" / "二百元左右": treated as a budget ceiling (documented approximation)
    (re.compile(rf"(?:around|about|approximately|roughly|~)\s*{_P}"), "max"),
    (re.compile(rf"(?:大概|大約|大约|差唔多|差不多)\s*{_P}"), "max"),
    (re.compile(rf"{_P}\s*(?:左右|上下|咁上下)"), "max"),
]


def _currency_of(span: str) -> str | None:
    s = span.lower()
    if re.search(r"hkd|hk\$|港幣|港币|港元", s):
        return "HKD"
    if re.search(r"usd|us\$|美金|美元", s):
        return "USD"
    if re.search(r"rmb|¥|人民幣|人民币", s):
        return "CNY"
    if re.search(r"cad|c\$|ca\$|加幣|加币|加元|canadian", s):
        return "CAD"
    return None


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def extract_prices(text: str) -> tuple[dict, str]:
    out = {"price_min": None, "price_max": None, "currency": None}
    found = False
    for rx, kind in _PRICE_PATTERNS:
        pos = 0
        while True:
            m = rx.search(text, pos)
            if not m:
                break
            span = m.group(0)
            if kind == "range_check":
                # bare "8-10" could be a size; require a currency or a price keyword
                if not _CURRENCY_HINT.search(span) and not _PRICE_KEYWORD.search(text[max(0, m.start() - 15):m.start()]):
                    pos = m.start() + 1
                    continue
            a = to_number(m.group("a"))
            if a is None:
                pos = m.start() + 1
                continue
            if kind.startswith("range"):
                b = to_number(m.group("b"))
                if b is not None:
                    lo, hi = sorted((a, b))
                    out["price_min"], out["price_max"] = lo, hi
            elif kind == "max":
                if out["price_max"] is None:
                    out["price_max"] = a
            elif kind == "min":
                if out["price_min"] is None:
                    out["price_min"] = a
            cur = _currency_of(span)
            if cur and not out["currency"]:
                out["currency"] = cur
            found = True
            text = _blank(text, m.start(), m.end())
            pos = m.end()
    if found and not out["currency"]:
        out["currency"] = "CAD"  # schema default
    for k in ("price_min", "price_max"):
        if out[k] is not None and float(out[k]).is_integer():
            out[k] = int(out[k])
    return out, text


# --------------------------------------------------------------------------
# Sizes
# --------------------------------------------------------------------------
_SZ = r"(?:\d{1,2}(?:\.5)?|xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|small|medium|large)"
_SIZE_PATTERNS = [
    re.compile(rf"(?<![a-z])size\s*(?:us\s*|eu\s*|uk\s*)?(?P<s>{_SZ})(?![a-z0-9])"),
    re.compile(rf"(?<![a-z])(?:us|eu|uk)\s*(?P<s>\d{{1,2}}(?:\.5)?)(?![\d])"),
    re.compile(rf"(?<![a-z0-9])(?P<s>{_SZ})\s*(?:號|号|碼|码)"),
    re.compile(rf"(?:尺碼|尺码|碼數|码数|size)\s*(?P<s>{_SZ})(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9])(?P<s>xxs|xs|xl|xxl|xxxl|2xl|3xl|[2-6]t)(?![a-z0-9])"),
]
_SIZE_WORDS = {"plus size": "plus", "plus-size": "plus", "petite": "petite", "大碼": "plus", "大码": "plus",
               "加大碼": "plus", "小個子": "petite", "小个子": "petite",
               "細碼": "S", "细码": "S", "小碼": "S", "小码": "S", "中碼": "M", "中码": "M"}


def _norm_size(s: str) -> str:
    s = s.strip().lower()
    return {"small": "S", "medium": "M", "large": "L"}.get(s, s.upper())


def extract_size(text: str) -> tuple[str | None, str]:
    for rx in _SIZE_PATTERNS:
        m = rx.search(text)
        if m:
            return _norm_size(m.group("s")), _blank(text, m.start(), m.end())
    for w, v in _SIZE_WORDS.items():
        i = text.find(w)
        if i >= 0:
            return v, _blank(text, i, i + len(w))
    return None, text


# --------------------------------------------------------------------------
# Lexicon scanning
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Entry:
    surface: str
    field: str
    value: str
    extras: tuple = ()
    rx: re.Pattern | None = None


def _compile(surface: str) -> re.Pattern:
    if CJK_RE.search(surface):
        return re.compile(re.escape(surface))
    return re.compile(rf"(?<![a-z0-9]){surface}(?![a-z0-9])")


def _build_entries(include_exclude_only: bool) -> list[Entry]:
    entries: list[Entry] = []
    groups = [("category", L.CATEGORY), ("color", L.COLOR), ("material", L.MATERIAL), ("style", L.STYLE),
              ("must_have", L.MUST_HAVE), ("audience", L.AUDIENCE), ("occasion", L.OCCASION)]
    if include_exclude_only:
        groups.append(("exclude_only", L.EXCLUDE_ONLY))
    for field, table in groups:
        for value, surfaces in table.items():
            for s in surfaces:
                entries.append(Entry(s, field, value, (), _compile(s)))
    for s, cat, extras in L.CATEGORY_WITH_EXTRAS:
        entries.append(Entry(s, "category", cat, tuple(sorted(extras.items())), _compile(s)))
    for s in L.GIFT_CUES:
        entries.append(Entry(s, "gift_cue", "gift", (), _compile(s)))
    return entries


_ENTRIES = _build_entries(False)
_ENTRIES_NEG = _build_entries(True)


@dataclass
class Hit:
    start: int
    end: int
    entry: Entry


def scan(text: str, entries: list[Entry]) -> list[Hit]:
    """Longest-match-first, non-overlapping scan. Returns hits sorted by position."""
    cands: list[Hit] = []
    for e in entries:
        for m in e.rx.finditer(text):
            if m.end() > m.start():
                cands.append(Hit(m.start(), m.end(), e))
    # longer first; ties -> earlier; then prefer non-cue fields
    cands.sort(key=lambda h: (-(h.end - h.start), h.start, h.entry.field == "gift_cue"))
    taken = [False] * len(text)
    hits: list[Hit] = []
    for h in cands:
        if any(taken[h.start:h.end]):
            continue
        for i in range(h.start, h.end):
            taken[i] = True
        hits.append(h)
    hits.sort(key=lambda h: h.start)
    return hits


# --------------------------------------------------------------------------
# Negation
# --------------------------------------------------------------------------
_EN_NEG = re.compile(r"(?<![a-z])(?:no|without|not|avoid|don'?t want|do not want|nothing|exclude|excluding|minus|"
                     r"free of|except|zero)(?![a-z])\s*")
_EN_NEG_STOP = re.compile(r"[,.;!?、，。；！？㐀-鿿]|(?<![a-z])(?:but|under|below|over|above|for|in|with|"
                          r"size|budget|that|which|please|between|i|we|and want|max)(?![a-z])")
_EN_FREE = re.compile(r"(?<![a-z])([a-z]+)[- ]free(?![a-z])")
_FREE_NOT_NEG = {"hands", "tax", "duty", "cruelty", "care", "worry", "hassle", "gluten", "toll", "fee", "risk"}
_SKIP_AFTER_NEG = ("too ", "so ", "very ", "more ", "less ", "much ", "need", "matter", "problem")
_ZH_NEG = re.compile(r"(?:不想要|唔想要|不要(?!太)|唔要(?!太)|不含|唔含|唔好有|唔好係|唔好要|不能有|避免|除咗|除了|"
                     r"(?<!有)沒有|(?<!有)没有|(?<!有)冇|無(?![線线痕糖限印])|无(?![线痕糖限印]))")
_ZH_NEG_STOP = re.compile(r"[,.;!?，。；！？\s]|嘅|的|之|但|而且|要|，")
_EN_STOPWORDS = {"a", "an", "the", "any", "some", "real", "of", "or", "and", "too", "my"}


def _span_to_excludes(span: str) -> list[str]:
    vals: list[str] = []
    residual = span
    for h in scan(span, _ENTRIES_NEG):
        f = h.entry.field
        residual = _blank(residual, h.start, h.end)
        if f in ("audience", "occasion", "gift_cue"):
            continue
        if f == "category" and h.entry.extras:
            # e.g. 皮鞋 inside a negation -> exclude the material, not the category
            vals.append(dict(h.entry.extras).get("material", h.entry.value))
        else:
            vals.append(h.entry.value)
    if not vals:
        # Unknown English term: keep the user's own words (no lemmatisation), minus stopwords
        # and anything the lexicon already recognised (e.g. "women").
        words = [w for w in re.findall(r"[a-z][a-z'-]*", residual) if w not in _EN_STOPWORDS]
        if words:
            vals.append(" ".join(words[:3]))
    return vals


def extract_negations(text: str) -> tuple[list[str], str]:
    excludes: list[str] = []
    # "leather-free"
    for m in list(_EN_FREE.finditer(text)):
        if m.group(1) in _FREE_NOT_NEG:
            continue
        excludes.extend(_span_to_excludes(m.group(1)))
        text = _blank(text, m.start(), m.end())
    # English triggers
    pos = 0
    while True:
        m = _EN_NEG.search(text, pos)
        if not m:
            break
        rest = text[m.end():]
        if rest.startswith(_SKIP_AFTER_NEG) or not rest.strip():
            pos = m.end()
            continue
        stop = _EN_NEG_STOP.search(rest)
        end = m.end() + (stop.start() if stop else len(rest))
        span = text[m.end():end]
        vals = _span_to_excludes(span)
        if vals:
            excludes.extend(vals)
            text = _blank(text, m.start(), end)
        pos = m.end()
    # Chinese / Cantonese triggers
    pos = 0
    while True:
        m = _ZH_NEG.search(text, pos)
        if not m:
            break
        rest = text[m.end():]
        lead = len(rest) - len(rest.lstrip())
        stop = _ZH_NEG_STOP.search(rest, lead)
        end = m.end() + min(stop.start() if stop else len(rest), lead + 14)
        span = text[m.end():end]
        vals = _span_to_excludes(span)
        if vals:
            excludes.extend(vals)
            text = _blank(text, m.start(), end)
        pos = m.end()
    # dedupe, keep order
    seen, uniq = set(), []
    for v in excludes:
        if v not in seen:
            seen.add(v)
            uniq.append(v)
    return uniq, text


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------

def empty_intent(language: str = "en") -> dict:
    return {
        "category": None,
        "attributes": {"color": None, "size": None, "material": None, "style": None},
        "price_min": None,
        "price_max": None,
        "currency": None,
        "audience": None,
        "occasion": None,
        "must_have": [],
        "exclude": [],
        "language": language,
    }


_AUDIENCE_PRIORITY = {"baby": 0, "kids": 1, "unisex": 2, "women": 3, "men": 3}


def parse_rules(text: str) -> dict:
    lang = detect_language(text)
    intent = empty_intent(lang)
    t = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("‘", "'")

    prices, t = extract_prices(t)
    intent.update(prices)

    size, t = extract_size(t)
    intent["attributes"]["size"] = size

    excludes, t = extract_negations(t)

    hits = scan(t, _ENTRIES)
    first: dict[str, str] = {}
    must: list[str] = []
    audiences: list[str] = []
    occasions: list[str] = []
    gift_cue = False
    extras: dict[str, str] = {}
    for h in hits:
        f, v = h.entry.field, h.entry.value
        if f == "must_have":
            if v not in must:
                must.append(v)
        elif f == "audience":
            audiences.append(v)
        elif f == "occasion":
            occasions.append(v)
            if v in ("gift", "birthday gift"):
                gift_cue = True
        elif f == "gift_cue":
            gift_cue = True
        else:
            first.setdefault(f, v)
            if f == "category" and h.entry.extras and first[f] == v:
                for k, ev in h.entry.extras:
                    if k == "occasion":
                        occasions.append(ev)
                    else:
                        extras.setdefault(k, ev)

    intent["category"] = first.get("category")
    for attr in ("color", "material", "style"):
        intent["attributes"][attr] = first.get(attr) or extras.get(attr)

    if audiences:
        intent["audience"] = sorted(audiences, key=lambda a: _AUDIENCE_PRIORITY[a])[0]
        # "women" and "men" both present -> keep the first one mentioned (already first by sort stability)

    gift = gift_cue and ("gift" in occasions or "birthday gift" in occasions or _has_explicit_gift_verb(t))
    if "birthday gift" in occasions:
        occasions = ["birthday" if o == "birthday gift" else o for o in occasions]
        gift = True
    real = [o for o in occasions if o != "gift"]
    giftable = [o for o in real if o in L.GIFTABLE_OCCASIONS]
    if gift and giftable:
        intent["occasion"] = f"{giftable[0]} gift"  # "birthday gift", "mother's day gift"
    elif real:
        intent["occasion"] = real[0]
    elif gift:
        intent["occasion"] = "gift"
    if intent["category"] is None and intent["occasion"] and intent["occasion"].endswith("gift"):
        intent["category"] = "gift"  # gift-only request ("送俾阿媽嘅 birthday gift")

    # a positive mention must not also be excluded
    intent["must_have"] = must
    intent["exclude"] = [e for e in excludes if e not in must]
    return intent


def _has_explicit_gift_verb(t: str) -> bool:
    return bool(re.search(r"送|(?<![a-z])gifts?(?![a-z])|(?<![a-z])presents?(?![a-z])", t))
