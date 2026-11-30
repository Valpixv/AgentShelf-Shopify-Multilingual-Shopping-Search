"""Fetch Shop Catalog top-K candidates for every query, two ways.

* B: the raw query text, as typed.
* C: the normalized query ``to_catalog_query(parse(text))`` (rules parser), with the
  parsed price range converted to CAD and sent as ``filters.price``.

Price filter note: the Catalog applies price filters "on a USD basis" (it converts our
CAD bound to USD, e.g. 100 CAD -> 70.30 USD) and offers still come back in mixed
currencies, some above the bound. So the filter is sent only as a recall hint (exact
CAD bound, converted from HKD/USD with ``pipeline.fx`` when the buyer used another
currency) and the real check happens afterwards on ``price_cad`` via ``satisfies``.

    python -m pipeline.fetch_candidates [--k 25] [--only B|C] [--min-interval 1.0]

Writes ``data/runs/candidates_{B,C}.jsonl``: one line per query
``{id, text, language, system, query, filters, n, total_count, messages, products[], error?, latency_ms}``.
Responses are cached in ``.cache/shop/`` by the shop client, so re-runs are free.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from intent.normalize import to_catalog_query
from intent.parse import parse
from shop import ShopClient, parse_products

from .common import RUNS, candidate_record, intent_in_cad, load_queries, read_jsonl, write_jsonl

COUNTRY, CURRENCY = "CA", "CAD"


def plan_requests(q: dict) -> dict[str, dict]:
    """{system: {"query", "filters", "intent_ms"}} for one query."""
    t0 = time.perf_counter()
    intent = parse(q["text"])
    cq = to_catalog_query(intent, fallback_text=q["text"])
    intent_ms = (time.perf_counter() - t0) * 1000
    filters: dict = {}
    ic = intent_in_cad({**intent, "currency": cq["filters"].get("currency") or intent.get("currency")})
    if ic.get("currency") == "CAD":
        if ic.get("price_min") is not None:
            filters["price_min"] = ic["price_min"]
        if ic.get("price_max") is not None:
            filters["price_max"] = ic["price_max"]
    return {"B": {"query": q["text"], "filters": {}, "intent_ms": 0.0},
            "C": {"query": cq["query"] or q["text"], "filters": filters, "intent_ms": round(intent_ms, 3),
                  "parsed_intent": intent}}


async def fetch(systems: list[str], k: int, min_interval: float, refresh: bool) -> dict[str, int]:
    queries = load_queries()
    out: dict[str, list[dict]] = {s: [] for s in systems}
    errors = {s: 0 for s in systems}
    # Network latency measured on the first (uncached) fetch is kept across cached re-runs.
    prior_ms: dict[str, dict[str, float]] = {}
    for s in systems:
        f = RUNS / f"candidates_{s}.jsonl"
        if f.exists():
            prior_ms[s] = {r["id"]: r.get("catalog_network_ms") for r in read_jsonl(f)}
    async with ShopClient(min_interval=min_interval, refresh=refresh) as shop:
        for n, q in enumerate(queries, 1):
            reqs = plan_requests(q)
            for s in systems:
                r = reqs[s]
                rec = {"id": q["id"], "text": q["text"], "language": q.get("language"), "system": s,
                       "query": r["query"], "filters": r["filters"]}
                if "parsed_intent" in r:
                    rec["parsed_intent"] = r["parsed_intent"]
                t0 = time.perf_counter()
                hits_before = shop.stats["cache_hits"]
                resp = None
                for attempt in range(3):
                    try:
                        resp = await shop.search_catalog(r["query"], country=COUNTRY, currency=CURRENCY,
                                                         limit=k, **r["filters"])
                        rec.pop("error", None)
                        break
                    except Exception as e:  # record and retry with backoff
                        rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
                        rec["attempts"] = attempt + 1
                        await asyncio.sleep(2.0 * (attempt + 1))
                if resp is not None:
                    prods = parse_products(resp)
                    rec.update(n=len(prods), total_count=(resp.get("pagination") or {}).get("total_count"),
                               messages=resp.get("messages", []),
                               products=[candidate_record(p) for p in prods])
                else:
                    errors[s] += 1
                    rec.update(n=0, products=[])
                rec["from_cache"] = shop.stats["cache_hits"] > hits_before
                catalog_ms = round((time.perf_counter() - t0) * 1000, 1)
                rec["catalog_network_ms"] = (prior_ms.get(s, {}).get(q["id"]) if rec["from_cache"]
                                             else catalog_ms)
                rec["latency_ms"] = {"intent": r["intent_ms"], "catalog": catalog_ms}
                out[s].append(rec)
                status = rec.get("error") or f"{rec['n']} products"
                print(f"[{n}/{len(queries)}] {q['id']} {s}: {status}", file=sys.stderr, flush=True)
        stats = dict(shop.stats)
    for s in systems:
        write_jsonl(RUNS / f"candidates_{s}.jsonl", out[s])
    summary = {"queries": len(queries), "errors": errors, "client_stats": stats, "k": k}
    print(json.dumps(summary), file=sys.stderr)
    (RUNS / "fetch_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--k", type=int, default=25)
    ap.add_argument("--only", choices=["B", "C"], default=None)
    ap.add_argument("--min-interval", type=float, default=1.0)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    errors = asyncio.run(fetch([a.only] if a.only else ["B", "C"], a.k, a.min_interval, a.refresh))
    return 1 if any(errors.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
