"""Validate AgentShelf query files against intent/schema.json and dataset rules.

usage:
    python data/validate.py                       # validates data/queries.jsonl (+ starter60.jsonl if present)
    python data/validate.py path/to/file.jsonl    # validate specific file(s); count targets only for queries.jsonl

Exit code 0 = all checks passed, 1 = errors found.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE.parent / "intent" / "schema.json"

LANGS = ("en", "zh", "yue", "mixed")
SOURCES = ("esci", "translated", "original")
TAG_KEYS = ("has_price", "has_negation", "code_mixed", "has_occasion", "has_size")

ROW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["id", "text", "language", "tags", "source", "esci_query_id",
                 "gold_intent", "needs_human_review"],
    "properties": {
        "id": {"type": "string", "pattern": r"^q\d{3}$"},
        "text": {"type": "string", "minLength": 1},
        "language": {"enum": list(LANGS)},
        "tags": {
            "type": "object",
            "additionalProperties": False,
            "required": list(TAG_KEYS),
            "properties": {k: {"type": "boolean"} for k in TAG_KEYS},
        },
        "source": {"enum": list(SOURCES)},
        "esci_query_id": {"type": ["integer", "null"]},
        "gold_intent": {"type": "object"},  # checked against schema.json separately
        "needs_human_review": {"type": "boolean"},
    },
}


def expected_tags(row: dict) -> dict:
    g = row["gold_intent"]
    attrs = g.get("attributes") or {}
    return {
        "has_price": g.get("price_min") is not None or g.get("price_max") is not None,
        "has_negation": len(g.get("exclude") or []) > 0,
        "code_mixed": row["language"] == "mixed",
        "has_occasion": g.get("occasion") is not None,
        "has_size": attrs.get("size") is not None,
    }


def lowercase_issues(g: dict) -> list[str]:
    out = []
    if g.get("category") and g["category"] != g["category"].lower():
        out.append("category not lowercase")
    for k in ("color", "material", "style"):
        v = (g.get("attributes") or {}).get(k)
        if v and v != v.lower():
            out.append(f"attributes.{k} not lowercase")
    if g.get("occasion") and g["occasion"] != g["occasion"].lower():
        out.append("occasion not lowercase")
    for k in ("must_have", "exclude"):
        for v in g.get(k) or []:
            if v != v.lower():
                out.append(f"{k} item {v!r} not lowercase")
    return out


def validate_file(path: Path, intent_v: Draft202012Validator, row_v: Draft202012Validator,
                  check_counts: bool) -> tuple[list[str], list[dict]]:
    errors: list[str] = []
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig") as f:  # tolerate a BOM added by Windows editors
        for ln, line in enumerate(f, 1):
            if not line.strip():
                errors.append(f"{path.name}:{ln}: blank line")
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                errors.append(f"{path.name}:{ln}: invalid JSON ({e})")

    ids = Counter(r.get("id") for r in rows)
    for i, c in ids.items():
        if c > 1:
            errors.append(f"{path.name}: duplicate id {i} x{c}")

    for r in rows:
        rid = r.get("id", "?")
        for e in row_v.iter_errors(r):
            errors.append(f"{rid}: row schema: {e.message} at {list(e.path)}")
        g = r.get("gold_intent")
        if not isinstance(g, dict):
            continue
        for e in intent_v.iter_errors(g):
            errors.append(f"{rid}: gold_intent: {e.message} at {list(e.path)}")
        if any(True for _ in row_v.iter_errors(r)):
            continue
        # language agreement
        if g.get("language") != r["language"]:
            errors.append(f"{rid}: gold_intent.language={g.get('language')} != row language={r['language']}")
        # tags derived from gold
        exp = expected_tags(r)
        for k in TAG_KEYS:
            if r["tags"][k] != exp[k]:
                errors.append(f"{rid}: tags.{k}={r['tags'][k]} but gold implies {exp[k]}")
        # price / currency
        pmin, pmax = g.get("price_min"), g.get("price_max")
        has_price = pmin is not None or pmax is not None
        if has_price and not g.get("currency"):
            errors.append(f"{rid}: price given but currency is null (default CAD)")
        if not has_price and g.get("currency"):
            errors.append(f"{rid}: currency set without a price")
        if pmin is not None and pmax is not None and pmin > pmax:
            errors.append(f"{rid}: price_min > price_max")
        if g.get("currency") and not (len(g["currency"]) == 3 and g["currency"].isupper()):
            errors.append(f"{rid}: currency {g['currency']!r} is not an ISO 4217 code")
        # all attribute keys present (schema allows omission; dataset requires explicit nulls)
        missing = {"color", "size", "material", "style"} - set(g.get("attributes", {}))
        if missing:
            errors.append(f"{rid}: attributes missing keys {sorted(missing)} (use null)")
        for msg in lowercase_issues(g):
            errors.append(f"{rid}: {msg}")
        # provenance
        if r["source"] == "esci" and r["esci_query_id"] is None:
            errors.append(f"{rid}: source=esci but esci_query_id is null")
        if r["source"] == "original" and r["esci_query_id"] is not None:
            errors.append(f"{rid}: source=original but esci_query_id set")
        if r["source"] == "esci" and r["language"] != "en":
            errors.append(f"{rid}: source=esci must be English")
        # review policy: non-English rows need native review until a reviewer clears them
        if r["language"] == "en" and r["needs_human_review"]:
            errors.append(f"{rid}: English rows should not need human review")

    if check_counts:
        lc = Counter(r.get("language") for r in rows)
        if len(rows) != 300:
            errors.append(f"expected 300 rows, got {len(rows)}")
        if lc["en"] != 100:
            errors.append(f"expected 100 en, got {lc['en']}")
        if lc["zh"] != 100:
            errors.append(f"expected 100 zh, got {lc['zh']}")
        if lc["yue"] + lc["mixed"] != 100:
            errors.append(f"expected 100 yue+mixed, got {lc['yue'] + lc['mixed']}")
        if lc["mixed"] < 30:
            errors.append(f"expected >= 30 mixed, got {lc['mixed']}")
    return errors, rows


def summary(rows: list[dict], title: str) -> str:
    cols = ["n", *TAG_KEYS, "esci", "translated", "original", "review"]
    lines = [title, f"{'lang':<7}" + "".join(f"{c:>14}" for c in cols)]
    for lang in (*LANGS, "TOTAL"):
        sub = rows if lang == "TOTAL" else [r for r in rows if r.get("language") == lang]
        vals = [len(sub)]
        vals += [sum(1 for r in sub if r.get("tags", {}).get(k)) for k in TAG_KEYS]
        vals += [sum(1 for r in sub if r.get("source") == s) for s in SOURCES]
        vals += [sum(1 for r in sub if r.get("needs_human_review"))]
        lines.append(f"{lang:<7}" + "".join(f"{v:>14}" for v in vals))
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    intent_v = Draft202012Validator(schema)
    row_v = Draft202012Validator(ROW_SCHEMA)

    paths = [Path(p) for p in argv] if argv else [HERE / "queries.jsonl"] + (
        [HERE / "starter60.jsonl"] if (HERE / "starter60.jsonl").exists() else [])
    all_ok = True
    loaded: dict[str, list[dict]] = {}
    for p in paths:
        errs, rows = validate_file(p, intent_v, row_v, check_counts=p.name == "queries.jsonl")
        loaded[p.name] = rows
        if p.name == "starter60.jsonl":
            lc = Counter(r.get("language") for r in rows)
            if len(rows) != 60 or lc["en"] != 20 or lc["zh"] != 20 or lc["yue"] + lc["mixed"] != 20:
                errs.append(f"starter60: expected 20 en / 20 zh / 20 yue+mixed, got {dict(lc)}")
            full = {r["id"]: r for r in loaded.get("queries.jsonl", [])}
            for r in rows:
                if full and full.get(r.get("id")) != r:
                    errs.append(f"starter60: {r.get('id')} differs from queries.jsonl (keep them in sync)")
        print(summary(rows, f"== {p.name}: {len(rows)} rows"))
        if errs:
            all_ok = False
            print(f"\n{len(errs)} error(s) in {p.name}:")
            for e in errs[:200]:
                print("  -", e)
        else:
            print(f"OK: {p.name} passed all checks\n")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
