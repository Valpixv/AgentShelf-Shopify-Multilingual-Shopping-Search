"""Regenerate everything in ``data/runs/``.

    cd agentshelf
    python -m pipeline.run_all                 # fetch (cached) -> A, B, C -> reports
    python -m pipeline.run_all --skip-fetch    # reuse candidates_{B,C}.jsonl
    python -m pipeline.run_all --systems A B   # skip the cross-encoder

Steps:
1. ``pipeline.fetch_candidates``: Shop Catalog top-25 for raw (B) and normalized (C) queries.
   Responses come from ``.cache/shop/`` when present (1 req/s otherwise).
2. ``pipeline.systems``: A (BM25 over B∪C), B (Catalog order), C (rerank + constraints).
   Cross-encoder scores are cached in ``.cache/rank/``.
3. ``pipeline.report``: constraint_report.json + latency_report.json + printed tables.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from . import report, systems
from .common import RUNS, load_queries


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--k", type=int, default=25, help="Catalog candidates per query")
    ap.add_argument("--min-interval", type=float, default=1.0)
    ap.add_argument("--systems", nargs="+", default=["A", "B", "C"], choices=["A", "B", "C"])
    ap.add_argument("--reranker", default=None, help="cross-encoder model id (default: rank.rerank.DEFAULT_MODEL)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if not a.skip_fetch:
        from .fetch_candidates import fetch
        errors = asyncio.run(fetch(["B", "C"], a.k, a.min_interval, refresh=False))
        print(f"fetch errors: {errors}", file=sys.stderr)

    queries = load_queries()
    B, C = systems.load_candidates()
    meta: dict = {}
    if "A" in a.systems:
        t0 = time.perf_counter()
        systems.write_run("A", systems.run_A(queries, B, C))
        meta["A_wall_s"] = round(time.perf_counter() - t0, 2)
    if "B" in a.systems:
        systems.write_run("B", systems.run_B(queries, B))
    if "C" in a.systems:
        from rank.rerank import DEFAULT_MODEL, Reranker
        rr = Reranker(a.reranker or DEFAULT_MODEL)
        prior_path = RUNS / "C.jsonl"
        prior = {r["id"]: r for r in systems.read_jsonl(prior_path)} if prior_path.exists() else {}
        t0 = time.perf_counter()
        systems.write_run("C", systems.run_C(queries, C, rr, prior))
        meta.update(C_wall_s=round(time.perf_counter() - t0, 2), reranker=rr.model_name,
                    reranker_load_ms=None if rr.load_ms is None else round(rr.load_ms))
    print(json.dumps(meta), file=sys.stderr)
    (RUNS / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return report.main()


if __name__ == "__main__":
    raise SystemExit(main())
