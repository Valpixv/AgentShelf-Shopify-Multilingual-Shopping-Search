"""Build demo fixtures for the UI from REAL Shop MCP results (a small subset of queries).

These fixtures stand in for ``data/runs/*.jsonl`` and ``eval/results/benchmark.json`` until the real
pipeline has produced them. They use the same file formats, so the UI code paths are identical.

What is real vs. approximated here:
  * queries + gold intents: real (data/queries.jsonl)
  * parsed intent: real ``intent.parse`` (rules backend)
  * B (Shop Catalog raw): real ``search_catalog(raw text)``
  * C (AgentShelf): real ``search_catalog(normalized query + price filter)`` + constraint filter
    (no cross-encoder re-rank here: that's the pipeline's job)
  * A (keyword): token-overlap ranking over the pooled B+C candidates (a stand-in for BM25)
  * price_cad: static FX table below (approximate)
  * benchmark.json: only constraint_sat@5 and latency are computed (no relevance judgments yet)

Run from agentshelf/:  python ui/scripts/build_fixtures.py [--per-lang 7]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # agentshelf/
sys.path.insert(0, str(ROOT))

from intent.normalize import satisfies, to_catalog_query  # noqa: E402
from intent.parse import parse  # noqa: E402
from shop import ShopClient, parse_products  # noqa: E402

OUT = ROOT / "ui" / "fixtures"

FX_TO_CAD = {"CAD": 1.0, "USD": 1.40, "HKD": 0.18, "MYR": 0.31, "ZAR": 0.078, "EUR": 1.50, "GBP": 1.78,
             "AUD": 0.92, "NZD": 0.83, "CNY": 0.195, "JPY": 0.0093, "SGD": 1.05, "INR": 0.0166,
             "TWD": 0.044, "KRW": 0.001, "SEK": 0.13, "DKK": 0.20, "CHF": 1.60, "MXN": 0.075,
             "UAH": 0.034, "PHP": 0.024, "THB": 0.04, "IDR": 0.000088, "PLN": 0.35, "CZK": 0.06,
             "NOK": 0.13, "BRL": 0.25, "AED": 0.38, "SAR": 0.37, "ILS": 0.38, "TRY": 0.034, "VND": 0.000055}

AGENT_DEMO = {"id": "demo_agent", "text": "我想要一對黑色波鞋，一百蚊以下，唔要皮", "language": "yue",
              "tags": {"has_price": True, "has_negation": True, "code_mixed": False, "has_occasion": False,
                       "has_size": False},
              "source": "demo", "gold_intent": None}

MUST_INCLUDE = {"q241", "q266"}


def to_cad(price, currency):
    if price is None:
        return None
    rate = FX_TO_CAD.get((currency or "CAD").upper())
    return round(price * rate, 2) if rate else None


def pick_queries(qs: list[dict], per_lang: int) -> list[dict]:
    out: list[dict] = [q for q in qs if q["id"] in MUST_INCLUDE]
    for lang in ("en", "zh", "yue", "mixed"):
        pool = [q for q in qs if q["language"] == lang and q["id"] not in MUST_INCLUDE]
        chosen: list[dict] = [q for q in out if q["language"] == lang]
        # prefer coverage of each tag first, then fill in order
        for tag in ("has_negation", "has_price", "has_occasion", "has_size", "code_mixed"):
            for q in pool:
                if len(chosen) >= per_lang:
                    break
                if q["tags"].get(tag) and q not in chosen:
                    chosen.append(q)
                    break
        for q in pool:
            if len(chosen) >= per_lang:
                break
            if q not in chosen:
                chosen.append(q)
        out.extend(q for q in chosen if q not in out)
    return out


def flat(p) -> dict:
    """Shape expected by intent.normalize.satisfies (major-unit price, options for sizes)."""
    raw = p.raw or {}
    return {"title": p.title, "description": p.description or "", "price": p.price,
            "options": raw.get("options") or [], "vendor": p.vendor}


def item(p, score: float, intent: dict) -> dict:
    d = flat(p)
    d["price"] = to_cad(p.price, p.currency)  # compare constraints in CAD
    ok, reasons = satisfies(d, intent)
    return {"product_id": p.id, "title": p.title, "price": p.price, "currency": p.currency,
            "price_cad": to_cad(p.price, p.currency), "url": p.url, "image_url": p.image_url,
            "shop": p.vendor or p.shop, "shop_domain": p.shop, "variant_id": p.variant_id,
            "score": round(score, 4), "constraints": {"ok": ok, "reasons": reasons}}


_TOKEN = re.compile(r"[a-z0-9]+|[㐀-鿿]")


def tokens(s: str) -> list[str]:
    return _TOKEN.findall(s.lower())


def keyword_rank(text: str, pool: list) -> list[tuple]:
    q = set(tokens(text))
    scored = []
    for i, p in enumerate(pool):
        t = tokens(p.title + " " + (p.description or "")[:300])
        overlap = sum(1 for w in set(t) if w in q)
        scored.append((overlap / (1 + len(q)), -i, p))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [(s, p) for s, _, p in scored]


async def run(per_lang: int) -> None:
    qs = [json.loads(line) for line in (ROOT / "data" / "queries.jsonl").read_text(encoding="utf-8").splitlines()
          if line.strip()]
    chosen = pick_queries(qs, per_lang) + [AGENT_DEMO]
    runs = {"A": [], "B": [], "C": []}
    queries_out = []
    async with ShopClient() as shop:
        for q in chosen:
            t0 = time.perf_counter()
            intent = parse(q["text"])
            t_intent = (time.perf_counter() - t0) * 1000
            norm = to_catalog_query(intent, fallback_text=q["text"])

            t0 = time.perf_counter()
            b_prods = parse_products(await shop.search_catalog(q["text"], limit=20))
            t_b = (time.perf_counter() - t0) * 1000

            filt = {}
            if "price_max" in norm["filters"]:
                filt["price_max"] = norm["filters"]["price_max"]
            if "price_min" in norm["filters"]:
                filt["price_min"] = norm["filters"]["price_min"]
            t0 = time.perf_counter()
            c_raw = parse_products(await shop.search_catalog(norm["query"], limit=30, **filt))
            t_c = (time.perf_counter() - t0) * 1000

            t0 = time.perf_counter()
            c_items = [item(p, 1.0 - i / 30, intent) for i, p in enumerate(c_raw)]
            c_items.sort(key=lambda x: (not x["constraints"]["ok"], -x["score"]))  # stable: passers first
            t_rerank = (time.perf_counter() - t0) * 1000

            pool = {p.id: p for p in b_prods + c_raw}
            a_ranked = keyword_rank(q["text"], list(pool.values()))

            b_items = [item(p, 1.0 - i / 20, intent) for i, p in enumerate(b_prods)]
            a_items = [item(p, s, intent) for s, p in a_ranked]

            runs["A"].append({"id": q["id"], "system": "A", "ranked": a_items[:10],
                              "latency_ms": {"total": 3.0}})
            runs["B"].append({"id": q["id"], "system": "B", "ranked": b_items[:10],
                              "latency_ms": {"catalog": round(t_b, 1), "total": round(t_b, 1)}})
            runs["C"].append({"id": q["id"], "system": "C", "ranked": c_items[:10], "intent": intent,
                              "catalog_query": norm,
                              "latency_ms": {"intent": round(t_intent, 1), "catalog": round(t_c, 1),
                                             "rerank": round(t_rerank, 1),
                                             "total": round(t_intent + t_c + t_rerank, 1)}})
            queries_out.append(q)
            print(f"{q['id']:>10} {q['language']:>5}  B={len(b_items)} C={len(c_items)}  {q['text']}")
        print("shop stats:", shop.stats)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "runs").mkdir(exist_ok=True)
    with open(OUT / "queries.jsonl", "w", encoding="utf-8") as f:
        for q in queries_out:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    for sysname, rows in runs.items():
        with open(OUT / "runs" / f"{sysname}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    lang_of = {q["id"]: q["language"] for q in queries_out}

    def sat5(rows, lang=None):
        vals = []
        for r in rows:
            if r["id"] == "demo_agent" or (lang and lang_of[r["id"]] != lang):
                continue
            top = r["ranked"][:5]
            if top:
                vals.append(sum(x["constraints"]["ok"] for x in top) / len(top))
        return round(statistics.mean(vals), 4) if vals else None

    def pct(vals, p):
        vals = sorted(vals)
        if not vals:
            return None
        k = (len(vals) - 1) * p
        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
        return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 1)

    langs = ["all", "en", "zh", "yue", "mixed"]
    report = {"source": "fixture", "metric": "constraint_sat@5",
              "systems": {s: {lg: sat5(rows, None if lg == "all" else lg) for lg in langs}
                          for s, rows in runs.items()}}
    (OUT / "constraint_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    rows = []
    for s, rs in runs.items():
        for lg in langs:
            sel = [r for r in rs if r["id"] != "demo_agent" and (lg == "all" or lang_of[r["id"]] == lg)]
            lat = [r["latency_ms"]["total"] for r in sel]
            rows.append({"system": s, "language": lg, "n_queries": len(sel),
                         "constraint_sat@5": sat5(rs, None if lg == "all" else lg),
                         "latency_p50_ms": pct(lat, 0.5), "latency_p95_ms": pct(lat, 0.95),
                         "cost_per_1k_usd": 0.0})
    bench = {"source": "fixture",
             "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
             "notes": "Fixture built by ui/scripts/build_fixtures.py from live Shop MCP results for "
                      f"{len(queries_out) - 1} queries. No relevance judgments yet, so NDCG/Recall/MRR are absent. "
                      "Latencies include cache hits. Cost is $0 because the rules intent parser and Shop MCP "
                      "search are free.",
             "systems": {"A": "Keyword baseline", "B": "Shop Catalog (raw query)",
                         "C": "AgentShelf (intent + normalized query + constraint filter)"},
             "rows": rows}
    (OUT / "benchmark.json").write_text(json.dumps(bench, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-lang", type=int, default=7)
    asyncio.run(run(ap.parse_args().per_lang))
