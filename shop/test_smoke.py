"""Live smoke test against https://mcp.shop.com/ (network; cached after first run).

    python -m shop.test_smoke          # or: python -m pytest shop/test_smoke.py -s
"""

from __future__ import annotations

import asyncio
import sys

from shop.client import ShopClient

QUERIES = ["black sneakers", "黑色波鞋"]


async def _run() -> dict[str, list]:
    out = {}
    async with ShopClient() as shop:
        for q in QUERIES:
            products = await shop.search(q, limit=3)
            out[q] = products
            print(f"\n== {q!r}: {len(products)} results")
            for i, p in enumerate(products, 1):
                price = f"{p.price:.2f} {p.currency}" if p.price is not None else "n/a"
                print(f"  {i}. {p.title} | {price} | {p.vendor}")
        print(f"\nstats: {shop.stats}")
    return out


def test_search_smoke() -> None:
    results = asyncio.run(_run())
    for q, products in results.items():
        assert products, f"no results for {q!r}"
        assert all(p.id and p.title for p in products)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    test_search_smoke()
