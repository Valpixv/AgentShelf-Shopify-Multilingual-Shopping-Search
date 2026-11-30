"""Build the three ranked runs from the fetched candidates.

* A: BM25 (``baseline.bm25``) over the union of B and C candidates, raw query text.
* B: Shop Catalog order for the raw query, as returned. ``score`` = 1/rank (the Catalog
  exposes no score).
* C: Catalog candidates for the normalized query -> cross-encoder re-rank on
  (original query, title + description) -> hard-constraint partition using the *parsed*
  intent (rules parser; gold intents are only used for evaluation) with CAD prices.

Each run is ``data/runs/{A,B,C}.jsonl``:
``{"id", "system", "ranked": [{product_id,title,price,currency,price_cad,url,image_url,shop,score}], "latency_ms"}``
"""

from __future__ import annotations

import sys
import time

from baseline.bm25 import bm25_scores
from rank.constraints import constraint_partition

from .common import RUNS, TOP_K, ranked_item, read_jsonl, rerank_text, write_jsonl


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 3)


def load_candidates() -> tuple[dict[str, dict], dict[str, dict]]:
    b = {r["id"]: r for r in read_jsonl(RUNS / "candidates_B.jsonl")}
    c = {r["id"]: r for r in read_jsonl(RUNS / "candidates_C.jsonl")}
    return b, c


def _catalog_ms(rec: dict) -> float | None:
    """Real network time of the Catalog call; None when the response came from the disk cache
    (e.g. two queries normalizing to the same Catalog query), so cache hits don't flatter p50."""
    return rec.get("catalog_network_ms")


def union_pool(brec: dict, crec: dict) -> list[dict]:
    seen: set[str] = set()
    pool = []
    for c in (brec.get("products") or []) + (crec.get("products") or []):
        if c["product_id"] not in seen:
            seen.add(c["product_id"])
            pool.append(c)
    return pool


def run_A(queries: list[dict], B: dict, C: dict) -> list[dict]:
    rows = []
    for q in queries:
        t0 = time.perf_counter()
        pool = union_pool(B.get(q["id"], {}), C.get(q["id"], {}))
        pool_ms = _ms(t0)
        t1 = time.perf_counter()
        scores = bm25_scores(q["text"], [rerank_text(c) for c in pool])
        order = sorted(range(len(pool)), key=lambda i: (-scores[i], i))[:TOP_K]
        bm25_ms = _ms(t1)
        rows.append({"id": q["id"], "system": "A", "ranked": [ranked_item(pool[i], scores[i]) for i in order],
                     "pool_size": len(pool), "latency_ms": {"pool": pool_ms, "bm25": bm25_ms,
                                                            "total": round(pool_ms + bm25_ms, 3)}})
    return rows


def run_B(queries: list[dict], B: dict) -> list[dict]:
    rows = []
    for q in queries:
        rec = B.get(q["id"], {})
        prods = (rec.get("products") or [])[:TOP_K]
        cat = _catalog_ms(rec)
        rows.append({"id": q["id"], "system": "B",
                     "ranked": [ranked_item(c, 1.0 / (r + 1)) for r, c in enumerate(prods)],
                     "error": rec.get("error"),
                     "latency_ms": {"catalog": cat, "total": cat}})
    return rows


def run_C(queries: list[dict], C: dict, reranker, prior: dict[str, dict] | None = None) -> list[dict]:
    """``prior``: previous C rows by id; their measured re-rank time is reused when all scores are cached."""
    prior = prior or {}
    rows = []
    for n, q in enumerate(queries, 1):
        rec = C.get(q["id"], {})
        cands = rec.get("products") or []
        intent = rec.get("parsed_intent")
        lat = {"intent": (rec.get("latency_ms") or {}).get("intent"), "catalog": _catalog_ms(rec)}
        t0 = time.perf_counter()
        scores, info = reranker.score(q["text"], [rerank_text(c) for c in cands]) if cands else ([], {"computed": 0})
        rr_ms = _ms(t0)
        if cands and info["computed"] == 0 and prior.get(q["id"], {}).get("latency_ms", {}).get("rerank"):
            rr_ms = prior[q["id"]]["latency_ms"]["rerank"]  # cached scores: keep the real model time
        lat["rerank"] = rr_ms
        order = sorted(range(len(cands)), key=lambda i: (-scores[i], i))
        t1 = time.perf_counter()
        status = ["pass"] * len(cands)
        if intent is not None and cands:
            rr = order                                   # re-ranker order (indices into cands)
            pidx, st = constraint_partition([cands[i] for i in rr], intent)
            order = [rr[i] for i in pidx]
            for k, orig in enumerate(rr):
                status[orig] = st[k]
        lat["constraints"] = _ms(t1)
        lat["total"] = round(sum(v for v in lat.values() if v), 3)
        top = order[:TOP_K]
        rows.append({"id": q["id"], "system": "C",
                     "ranked": [ranked_item(cands[i], scores[i]) | {"constraint": status[i]} for i in top],
                     "query": rec.get("query"), "filters": rec.get("filters"), "error": rec.get("error"),
                     "rerank_model": reranker.model_name, "rerank_info": info, "latency_ms": lat})
        if info.get("computed"):
            print(f"[C {n}/{len(queries)}] {q['id']}: scored {info['computed']} pairs in {rr_ms:.0f} ms",
                  file=sys.stderr, flush=True)
    return rows


# --------------------------------------------------------------------------- Catalog+ (C v2)
# Shopify's Catalog search is the base. AgentShelf only adds evidence on top of it:
#   L_B  Catalog order for the shopper's exact words (system B)         weight 1.0
#   L_I  Catalog order for the parsed-intent query + CAD price filter   weight 0.6
#   L_T  BM25 of the full original request over the union of both lists weight 0.4
# fused with weighted reciprocal-rank fusion (k = 60). Weights are fixed a priori, not tuned
# on the judged queries. Then items with a *verified* constraint failure (over budget in CAD,
# another colour named, an excluded material present; checked with the parsed intent, never the
# gold one) move below every item without one. "Unverifiable" costs nothing. With no parsed
# constraints and the same query text, the output is just B's order.
FUSION_K = 60
FUSION_W = {"B": 1.0, "I": 0.6, "T": 0.4}
# Non-English requests: the Catalog reads Chinese/Cantonese poorly (README, system B by language),
# so the Catalog search with AgentShelf's translated query is the anchor and the raw-text search
# becomes supporting evidence. Still Shopify's ranking either way; only the query differs.
FUSION_W_NON_EN = {"B": 0.6, "I": 1.0, "T": 0.4}


def _rrf(lists: dict[str, list[str]], weights: dict[str, float], k: int = FUSION_K) -> dict[str, float]:
    score: dict[str, float] = {}
    for name, ids in lists.items():
        w = weights.get(name, 0.0)
        for r, pid in enumerate(ids, 1):
            score[pid] = score.get(pid, 0.0) + w / (k + r)
    return score


def catalog_plus(text: str, brec: dict, crec: dict, intent: dict | None, *, demote: bool = True,
                 use_intent_list: bool = True, use_bm25: bool = True, language_aware: bool = True
                 ) -> tuple[list[dict], list[str], dict]:
    """Returns (ranked candidates, constraint status per returned item, latency ms)."""
    from rank.constraints import constraint_partition

    lat: dict = {}
    b_list = brec.get("products") or []
    i_list = (crec.get("products") or []) if use_intent_list else []
    pool = union_pool({"products": b_list}, {"products": i_list})
    by_id = {c["product_id"]: c for c in pool}
    lists = {"B": [c["product_id"] for c in b_list], "I": [c["product_id"] for c in i_list]}
    t0 = time.perf_counter()
    if use_bm25 and pool:
        sc = bm25_scores(text, [rerank_text(c) for c in pool])
        lists["T"] = [pool[i]["product_id"] for i in sorted(range(len(pool)), key=lambda i: (-sc[i], i)) if sc[i] > 0]
    lat["bm25"] = _ms(t0)
    lang = (intent or {}).get("language") or "en"
    fused = _rrf(lists, FUSION_W_NON_EN if (language_aware and lang != "en") else FUSION_W)
    order = sorted(by_id, key=lambda pid: (-fused.get(pid, 0.0), pid))
    t1 = time.perf_counter()
    status = {pid: "pass" for pid in order}
    if demote and intent is not None and order:
        cands = [by_id[pid] for pid in order]
        _, st = constraint_partition(cands, intent)
        status = dict(zip(order, st))
        order = [pid for pid in order if status[pid] != "fail"] + [pid for pid in order if status[pid] == "fail"]
    lat["constraints"] = _ms(t1)
    return [by_id[pid] | {"_fused": fused.get(pid, 0.0)} for pid in order], [status[pid] for pid in order], lat


def run_C2(queries: list[dict], B: dict, C: dict, **variant) -> list[dict]:
    rows = []
    for q in queries:
        brec, crec = B.get(q["id"], {}), C.get(q["id"], {})
        intent = crec.get("parsed_intent")
        ranked, status, lat = catalog_plus(q["text"], brec, crec, intent, **variant)
        lat = {"intent": (crec.get("latency_ms") or {}).get("intent"), "catalog": _catalog_ms(brec),
               "catalog_intent": _catalog_ms(crec), **lat}
        lat["total"] = round(sum(v for v in lat.values() if v), 3)
        top = ranked[:TOP_K]
        rows.append({"id": q["id"], "system": "C",
                     "ranked": [ranked_item(c, c["_fused"]) | {"constraint": status[i]} for i, c in enumerate(top)],
                     "query": crec.get("query"), "filters": crec.get("filters"),
                     "method": "catalog_plus", "variant": variant or None,
                     "latency_ms": lat})
    return rows


def write_run(system: str, rows: list[dict]) -> None:
    write_jsonl(RUNS / f"{system}.jsonl", rows)
