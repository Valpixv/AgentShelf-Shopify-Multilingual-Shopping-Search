"""Run A/B/C live for one free-text request, against Shopify's Catalog via the Shop MCP server.

    python -m pipeline.query "waterproof winter jacket for men under $150, no fur"

Uses exactly the benchmark code path: rules intent parser -> Catalog search for the raw text (B)
and the normalized query with CAD price filter (C) -> BM25 over the union (A) -> cross-encoder
re-rank + hard-constraint partition (C). Catalog responses go through the shop client's disk
cache, so repeating a query is free; ``catalog_network_ms`` is null on a cache hit.

Prints one JSON object on stdout: {"intent", "results": {"A","B","C"}, "meta"}. Logs go to stderr.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

from shop import ShopClient, parse_products

from . import systems
from .common import TOP_K, candidate_record, ranked_item
from .fetch_candidates import COUNTRY, CURRENCY, plan_requests

K = 25
DAEMON_PORT = 8770
_EMBEDDER = None


def get_embedder():
    """multilingual-e5-small, loaded once per process (the daemon keeps it warm)."""
    global _EMBEDDER
    if _EMBEDDER is None:
        from .ranker import Embedder

        _EMBEDDER = Embedder()
        _EMBEDDER.query("warm up")
    return _EMBEDDER


def chosen_weights():
    """Weights picked on the dev queries by eval/tune_v3.py (English vs non-English)."""
    import math
    from pathlib import Path

    from .ranker import RankerConfig, Weights

    f = Path(__file__).resolve().parents[1] / "eval" / "results" / "tune_v3.json"
    if not f.exists():
        return RankerConfig()
    ch = json.loads(f.read_text())["chosen"]
    mk = lambda d: Weights(**{k: (math.inf if v is None else v) for k, v in d.items()})  # noqa: E731
    return RankerConfig(en=mk(ch["en"]), non_en=mk(ch["non_en"]))


def get_reranker():
    """Kept for callers of the v1 pipeline."""
    from rank.rerank import DEFAULT_MODEL, Reranker

    return Reranker(DEFAULT_MODEL)


async def _fetch(shop: ShopClient, req: dict) -> dict:
    rec: dict = {"query": req["query"], "filters": req["filters"]}
    hits = shop.stats["cache_hits"]
    t0 = time.perf_counter()
    try:
        resp = await shop.search_catalog(req["query"], country=COUNTRY, currency=CURRENCY, limit=K, **req["filters"])
        prods = parse_products(resp)
        rec.update(products=[candidate_record(p) for p in prods], n=len(prods))
    except Exception as e:  # surface the failure in the UI instead of crashing
        rec.update(products=[], n=0, error=f"{type(e).__name__}: {str(e)[:300]}")
    ms = round((time.perf_counter() - t0) * 1000, 1)
    cached = shop.stats["cache_hits"] > hits
    rec["from_cache"] = cached
    rec["catalog_network_ms"] = None if cached else ms
    rec["latency_ms"] = {"intent": req["intent_ms"], "catalog": ms}
    return rec


async def run(text: str) -> dict:
    t_all = time.perf_counter()
    from intent.translate import is_cjk, rewrite

    from .ranker import rank

    q = {"id": "live", "text": text}
    reqs = plan_requests(q)
    t0 = time.perf_counter()
    rw = rewrite(text) if is_cjk(text) else text
    rewrite_ms = round((time.perf_counter() - t0) * 1000, 1)
    cfg = chosen_weights()
    w = cfg.en if reqs["C"]["parsed_intent"].get("language", "en") == "en" else cfg.non_en
    async with ShopClient(min_interval=0.0) as shop:
        b_rec = await _fetch(shop, reqs["B"])  # sequential: the client opens its session lazily
        c_rec = await _fetch(shop, reqs["C"])
        # the rewrite search only runs when the chosen weights use it (dev tuning gave it 0)
        r_rec = (await _fetch(shop, {"query": rw, "filters": reqs["C"]["filters"], "intent_ms": 0.0})
                 if rw != text and w.R else None)
    intent = reqs["C"]["parsed_intent"]
    c_rec["parsed_intent"] = intent
    B, C = {"live": b_rec}, {"live": c_rec}

    a_row = systems.run_A([q], B, C)[0]
    b_row = systems.run_B([q], B)[0]
    emb = get_embedder()
    t1 = time.perf_counter()
    lists = {"B": b_rec.get("products") or [], "I": c_rec.get("products") or [],
             "R": (r_rec or {}).get("products") or []}
    ranked, status = rank(text, rw, lists, intent, w, emb)
    rank_ms = round((time.perf_counter() - t1) * 1000, 1)
    c_row = {"id": "live", "system": "C", "intent": intent, "rewrite": rw, "query": c_rec.get("query"),
             "filters": c_rec.get("filters"), "weights": w.as_dict(),
             "ranked": [ranked_item(c, c["_score"]) | {"constraint": status[k]} for k, c in enumerate(ranked[:TOP_K])],
             "latency_ms": {"intent": reqs["C"]["intent_ms"], "rewrite": rewrite_ms, "catalog": b_rec["latency_ms"]["catalog"],
                            "catalog_intent": c_rec["latency_ms"]["catalog"],
                            "catalog_rewrite": (r_rec or {}).get("latency_ms", {}).get("catalog"), "rerank": rank_ms}}
    c_row["latency_ms"]["total"] = round(sum(v for v in c_row["latency_ms"].values() if v), 1)
    for row, rec in ((b_row, b_rec), (c_row, c_rec)):
        row["from_cache"] = rec["from_cache"]
    load_ms = 0
    # grade every shown result with the independent grader (same one the benchmark uses)
    from eval.grader import grade

    from .common import intent_in_cad

    full = {p["product_id"]: p for p in (b_rec.get("products") or []) + (c_rec.get("products") or []) + lists["R"]}
    ic = intent_in_cad(intent)
    for row in (a_row, b_row, c_row):
        for item in row.get("ranked") or []:
            g = grade({**item, **full.get(item["product_id"], {})}, ic)
            item["constraints"] = {"ok": g["status"] == "pass", "status": g["status"], "checks": g["checks"],
                                   "reasons": [f"{c['status']}: {c['detail']}" for c in g["checks"] if c["status"] != "pass"]}
    return {
        "intent": intent,
        "results": {"A": a_row, "B": b_row, "C": c_row},
        "meta": {
            "catalog": "Shop MCP search_catalog (live; disk-cached on repeat)",
            "b_from_cache": b_rec["from_cache"],
            "c_from_cache": c_rec["from_cache"],
            "ranker": "Catalog+ v3 (B + intent + rewrite searches, BM25 on rewrite, e5 embeddings)",
            "rewrite": rw,
            "load_ms": load_ms,
            "wall_ms": round((time.perf_counter() - t_all) * 1000),
        },
    }


def serve(port: int = DAEMON_PORT) -> None:
    """Keep the re-ranker warm: `python -m pipeline.query --serve`. Localhost only."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    from intent.translate import rewrite

    get_embedder()
    rewrite("热身 warm up")  # load the MT model
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            n = int(self.headers.get("content-length") or 0)
            text = json.loads(self.rfile.read(n) or b"{}").get("text", "").strip()
            if not text:
                self.send_response(400)
                self.end_headers()
                return
            with lock:
                out = asyncio.run(run(text))
            out["meta"]["served_by"] = "pipeline.query daemon (warm model)"
            body = json.dumps(out, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    print(f"pipeline.query daemon on 127.0.0.1:{port} (model warm)", file=sys.stderr, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def _via_daemon(text: str) -> dict | None:
    import urllib.request

    try:
        req = urllib.request.Request(f"http://127.0.0.1:{DAEMON_PORT}/", data=json.dumps({"text": text}).encode(),
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except OSError:
        return None


USAGE = 'usage: python -m pipeline.query [--] "<request>"  |  python -m pipeline.query --serve'


def main() -> None:
    # Windows pipes default to cp1252; the JSON carries Chinese text, so always emit UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args[:1] == ["--"]:
        args = args[1:]  # everything after "--" is the request, even if it looks like a flag
    elif args[:1] == ["--serve"]:
        serve()
        return
    elif args[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return
    text = " ".join(args).strip()
    if not text:
        print(USAGE, file=sys.stderr)
        raise SystemExit(2)
    out = _via_daemon(text) or asyncio.run(run(text))
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
