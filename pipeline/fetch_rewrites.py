"""Phase 2: a third Catalog search per non-English request, using the full English rewrite.

    python -m pipeline.fetch_rewrites [--k 25]

For English requests the rewrite is the request itself, so system B's list already covers it.
Writes data/runs/candidates_R.jsonl ({id, query, filters, products, catalog_network_ms}).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from intent.parse import parse
from intent.translate import is_cjk, rewrite_many
from shop import ShopClient, parse_products

from .common import RUNS, candidate_record, intent_in_cad, load_queries, write_jsonl
from .fetch_candidates import COUNTRY, CURRENCY


def price_filters(text: str) -> dict:
    ic = intent_in_cad(parse(text))
    f = {}
    if ic.get("currency") == "CAD":
        if ic.get("price_min") is not None:
            f["price_min"] = ic["price_min"]
        if ic.get("price_max") is not None:
            f["price_max"] = ic["price_max"]
    return f


async def fetch(k: int, min_interval: float) -> None:
    qs = [q for q in load_queries() if is_cjk(q["text"])]
    rws = rewrite_many([q["text"] for q in qs])
    rows = []
    async with ShopClient(min_interval=min_interval) as shop:
        for n, (q, rw) in enumerate(zip(qs, rws), 1):
            filters = price_filters(q["text"])
            rec = {"id": q["id"], "text": q["text"], "query": rw, "filters": filters}
            t0, hits = time.perf_counter(), shop.stats["cache_hits"]
            try:
                resp = await shop.search_catalog(rw, country=COUNTRY, currency=CURRENCY, limit=k, **filters)
                rec["products"] = [candidate_record(p) for p in parse_products(resp)]
            except Exception as e:  # noqa: BLE001
                rec.update(products=[], error=f"{type(e).__name__}: {str(e)[:200]}")
            rec["catalog_network_ms"] = None if shop.stats["cache_hits"] > hits else round((time.perf_counter() - t0) * 1000, 1)
            rows.append(rec)
            print(f"[{n}/{len(qs)}] {q['id']} {len(rec['products'])} products {rec.get('error', '')}", file=sys.stderr, flush=True)
    write_jsonl(RUNS / "candidates_R.jsonl", rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=25)
    ap.add_argument("--min-interval", type=float, default=0.5)
    a = ap.parse_args()
    asyncio.run(fetch(a.k, a.min_interval))


if __name__ == "__main__":
    main()
