"""Shared helpers: paths, JSONL IO, product records, CAD-normalized constraint checks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from intent.normalize import satisfies

from .fx import to_cad

ROOT = Path(__file__).resolve().parent.parent          # agentshelf/
DATA = ROOT / "data"
RUNS = DATA / "runs"
QUERIES = DATA / "queries.jsonl"
DESC_CHARS = 500                                        # description kept per candidate record
TOP_K = 10


def read_jsonl(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def load_queries(path: Path = QUERIES) -> list[dict]:
    return read_jsonl(path)


def candidate_record(p: Any) -> dict:
    """Compact, JSON-safe candidate from a ``shop.Product`` (keeps what ranking and checks need)."""
    raw = p.raw or {}
    options = []
    for o in raw.get("options") or []:
        vals = [v.get("label") if isinstance(v, dict) else str(v) for v in (o.get("values") or [])]
        options.append({"name": o.get("name"), "values": [v for v in vals if v]})
    meta = raw.get("metadata") or {}
    desc = (p.description or "").replace("�", "")
    return {
        "product_id": p.id,
        "title": p.title,
        "description": desc[:DESC_CHARS],
        "top_features": list(meta.get("top_features") or [])[:5],
        "vendor": p.vendor,
        "shop": p.shop,
        "price": p.price,
        "currency": p.currency,
        "price_cad": to_cad(p.price, p.currency),
        "url": p.url,
        "image_url": p.image_url,
        "available": p.available,
        "options": options,
    }


def rerank_text(c: dict, max_chars: int = 600) -> str:
    """Document text for the cross-encoder / embeddings / BM25: title + description (+ features)."""
    parts = [c.get("title") or "", c.get("description") or "", " ".join(c.get("top_features") or [])]
    return " \n".join(x for x in parts if x)[:max_chars]


_SIZE_SUFFIX = re.compile(r"\s*\b(us|uk|eu|au|cn|jp)\b\.?$", re.I)


def satisfies_view(c: dict) -> dict:
    """Shape a candidate for ``intent.normalize.satisfies``: price is the CAD price, and
    option labels like "8 US" also get a bare "8" so a size "8" request can match."""
    opts = []
    for o in c.get("options") or []:
        vals = list(o.get("values") or [])
        vals += [_SIZE_SUFFIX.sub("", v) for v in vals if _SIZE_SUFFIX.search(v)]
        opts.append({"name": o.get("name"), "values": vals})
    return {
        "title": c.get("title") or "",
        "description": " ".join([c.get("description") or ""] + list(c.get("top_features") or [])),
        "vendor": c.get("vendor"),
        "price": c.get("price_cad"),
        "options": opts,
    }


def intent_in_cad(intent: dict) -> dict:
    """Copy of ``intent`` with price_min/max converted to CAD (unknown currency: left as is)."""
    out = dict(intent)
    cur = (intent.get("currency") or "CAD").upper()
    if cur != "CAD" and (intent.get("price_min") is not None or intent.get("price_max") is not None):
        lo, hi = to_cad(intent.get("price_min"), cur), to_cad(intent.get("price_max"), cur)
        if (intent.get("price_min") is None or lo is not None) and (intent.get("price_max") is None or hi is not None):
            out["price_min"], out["price_max"], out["currency"] = lo, hi, "CAD"
    return out


def has_hard_constraints(intent: dict) -> bool:
    a = intent.get("attributes") or {}
    return any([intent.get("price_min") is not None, intent.get("price_max") is not None,
                a.get("color"), a.get("material"), a.get("size"), intent.get("exclude")])


def check(c: dict, intent_cad: dict) -> str:
    """'pass' | 'fail' | 'unverifiable' for one candidate against a CAD-normalized intent.
    unverifiable = no check failed but at least one could not be verified (no CAD price,
    unknown currency, no size list)."""
    ok, reasons = satisfies(satisfies_view(c), intent_cad)
    if not ok:
        return "fail"
    if any(r.startswith("unverified") for r in reasons):
        return "unverifiable"
    return "pass"


def ranked_item(c: dict, score: float | None) -> dict:
    return {k: c.get(k) for k in ("product_id", "title", "price", "currency", "price_cad", "url",
                                  "image_url", "shop")} | {"score": None if score is None else round(float(score), 6)}
