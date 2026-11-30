"""Near-duplicate clustering of the real ABO listings by embedding similarity.

Inspired by Shopify Engineering's "Cross-store product clustering" post: link two listings when
cosine(emb_a, emb_b) >= threshold among each item's top-k ANN neighbours, then take connected
components (union-find). Real items only (no synthetic vectors).

    python scale/cluster.py --thresholds 0.95,0.97,0.98 --examples-threshold 0.97

Writes scale/results/clusters.json (stats per threshold + examples + diversity effect on top-10).
"""
from __future__ import annotations

import argparse
import collections
import json
import time
from pathlib import Path

import faiss
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "scale"
RESULTS = Path(__file__).resolve().parent / "results"


def components(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    parent = np.arange(n)

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for x, y in zip(a.tolist(), b.tolist()):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)
    return np.array([find(i) for i in range(n)])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", default="emb_multilingual-e5-small.npy")
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--thresholds", default="0.95,0.97,0.98,0.99")
    ap.add_argument("--examples-threshold", type=float, default=0.97)
    ap.add_argument("--n-examples", type=int, default=8)
    args = ap.parse_args()

    rows = [json.loads(l) for l in (CACHE / "abo_items.jsonl").open(encoding="utf-8")]
    X = np.load(CACHE / args.emb).astype(np.float32)
    n, d = X.shape
    t0 = time.perf_counter()
    index = faiss.IndexHNSWFlat(d, 32, faiss.METRIC_INNER_PRODUCT)
    index.hnsw.efConstruction = 200
    index.add(X)
    index.hnsw.efSearch = 128
    D, I = index.search(X, args.k + 1)
    knn_s = time.perf_counter() - t0
    print(f"self-kNN graph for {n} items: {knn_s:.1f}s")

    ptype = np.array([r["product_type"] for r in rows])
    lang = np.array([r["lang"] for r in rows])
    country = np.array([r["country"] or "" for r in rows])
    src = np.repeat(np.arange(n), args.k + 1)
    dst, sim = I.ravel(), D.ravel()
    keep = (dst >= 0) & (dst != src)
    src, dst, sim = src[keep], dst[keep], sim[keep]

    # Diversity: distinct clusters among the top-10 neighbours of 1,000 random items (self excluded).
    rng = np.random.default_rng(0)
    probe = rng.choice(n, 1000, replace=False)

    out = {"items": n, "embedding_file": args.emb, "knn": {"k": args.k, "index": "HNSW M=32 efC=200 efSearch=128",
                                                           "seconds": round(knn_s, 1)},
           "nn1_cosine_percentiles": {str(p): round(float(np.percentile(D[:, 1], p)), 4) for p in (5, 25, 50, 75, 95)},
           "thresholds": []}
    for thr in [float(t) for t in args.thresholds.split(",")]:
        m = sim >= thr
        comp = components(n, src[m], dst[m])
        sizes = collections.Counter(comp.tolist())
        multi = {c: s for c, s in sizes.items() if s > 1}
        in_multi = sum(multi.values())
        e_same_type = float(np.mean(ptype[src[m]] == ptype[dst[m]])) if m.any() else None
        cross_lang = sum(1 for c in multi if len(set(lang[comp == c])) > 1) if len(multi) < 20000 else None
        hist = collections.Counter(min(s, 50) if s < 10 else (10 if s < 50 else 50) for s in multi.values())
        top10 = I[probe, 1:11]
        distinct = np.mean([len(set(comp[t[t >= 0]].tolist())) for t in top10])
        stats = {"threshold": thr, "edges": int(m.sum()), "clusters_size_ge2": len(multi),
                 "items_in_dup_clusters": in_multi, "share_items_in_dup_clusters": round(in_multi / n, 4),
                 "unique_products_after_merge": len(sizes),
                 "catalog_reduction": round(1 - len(sizes) / n, 4),
                 "largest_cluster": max(multi.values()) if multi else 0,
                 "size_histogram": {("10-49" if k == 10 else "50+" if k == 50 else str(k)): v
                                    for k, v in sorted(hist.items())},
                 "edge_same_product_type_share": None if e_same_type is None else round(e_same_type, 4),
                 "clusters_spanning_languages": cross_lang,
                 "mean_distinct_products_in_top10": round(float(distinct), 2)}
        print(json.dumps(stats))
        if abs(thr - args.examples_threshold) < 1e-9:
            ex_rng = np.random.default_rng(1)
            cand = [c for c, s in multi.items() if 3 <= s <= 12]
            ml = [c for c in cand if len(set(lang[comp == c])) > 1]
            picks = list(ex_rng.choice(ml, min(3, len(ml)), replace=False)) if ml else []
            rest = [c for c in cand if c not in set(picks)]
            picks += list(ex_rng.choice(rest, args.n_examples - len(picks), replace=False))
            big = max(multi, key=multi.get)
            examples = []
            for c in picks + [big]:
                mem = np.where(comp == c)[0]
                examples.append({"size": int(len(mem)), "largest": bool(c == big),
                                 "members": [{"item_id": rows[i]["item_id"], "lang": rows[i]["lang"],
                                              "country": rows[i]["country"], "product_type": rows[i]["product_type"],
                                              "name": rows[i]["name"][:120]} for i in mem[:6]]})
            stats["examples"] = examples
        out["thresholds"].append(stats)
    out["mean_distinct_products_in_top10_note"] = (
        "For 1,000 random items, how many distinct near-duplicate clusters appear among their 10 nearest "
        "neighbours. 10.0 = no duplicates in the list; lower = duplicates crowd the results, which is what "
        "collapsing clusters would fix.")
    (RESULTS / "clusters.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", RESULTS / "clusters.json")


if __name__ == "__main__":
    main()
