"""Batch-fetch Catalog results for a query file.

    python -m shop.fetch --queries data/queries.jsonl --out data/results_raw.jsonl [--limit 10]

Input: JSONL lines with at least ``{"id", "text"}`` (other fields are ignored).
Output: one JSONL line per query::

    {"id", "text", "params", "n", "total_count", "products": [Product...], "messages", "response"}

``response`` is the untouched ``search_catalog`` document. Failed queries are
written with an ``"error"`` field so a run never aborts half-way. Responses are
served from ``.cache/shop/`` when present (``--refresh`` to re-fetch).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

from .client import ShopClient, parse_products


def read_queries(path: Path) -> list[dict]:
    queries = []
    with path.open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            q = json.loads(line)
            if "text" not in q:
                raise ValueError(f"{path}:{i}: missing 'text'")
            q.setdefault("id", str(i))
            queries.append(q)
    return queries


async def run(args: argparse.Namespace) -> int:
    queries = read_queries(Path(args.queries))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    params = {"country": args.country, "currency": args.currency, "limit": args.limit}
    errors = 0
    async with ShopClient(use_cache=not args.no_cache, refresh=args.refresh,
                          min_interval=args.min_interval) as shop:
        with out.open("w", encoding="utf-8") as f:
            for n, q in enumerate(queries, 1):
                rec = {"id": q["id"], "text": q["text"], "params": params}
                t0 = time.perf_counter()
                try:
                    resp = await shop.search_catalog(q["text"], **params)
                    prods = parse_products(resp)
                    rec.update(n=len(prods),
                               total_count=(resp.get("pagination") or {}).get("total_count"),
                               products=[p.to_dict() for p in prods],
                               messages=resp.get("messages", []),
                               response=resp)
                except Exception as e:  # keep going; record the failure
                    errors += 1
                    rec["error"] = f"{type(e).__name__}: {e}"
                rec["elapsed_s"] = round(time.perf_counter() - t0, 3)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                status = rec.get("error") or f"{rec['n']} results"
                print(f"[{n}/{len(queries)}] {q['id']}: {status}", file=sys.stderr)
        print(f"done: {len(queries)} queries, {errors} errors, stats={shop.stats} -> {out}", file=sys.stderr)
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queries", default="data/queries.jsonl")
    ap.add_argument("--out", default="data/results_raw.jsonl")
    ap.add_argument("--limit", type=int, default=10, help="results per query (1-50)")
    ap.add_argument("--country", default="CA")
    ap.add_argument("--currency", default="CAD")
    ap.add_argument("--min-interval", type=float, default=1.0, help="seconds between network calls")
    ap.add_argument("--refresh", action="store_true", help="ignore cached responses and re-fetch")
    ap.add_argument("--no-cache", action="store_true", help="disable the disk cache entirely")
    args = ap.parse_args(argv)
    if not Path(args.queries).exists():
        ap.error(f"queries file not found: {args.queries}")
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
