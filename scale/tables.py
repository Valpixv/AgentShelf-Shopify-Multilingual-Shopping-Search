"""Print Markdown tables from scale/results/*.json (pasted into RESULTS.md so numbers are not hand-copied)."""
from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> None:
    rep = json.loads((RESULTS / "scale_report.json").read_text())
    print("### Build\n")
    print("| N (real + synthetic) | M | efConstruction | build s | vec/s | index MB | raw vectors MB | RSS +MB |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rep["runs"]:
        print(f"| {r['n']:,} ({r['n_real']:,} + {r['n_synthetic']:,}) | {r['M']} | {r['ef_construction']} | "
              f"{r['build_seconds']} | {r['build_vectors_per_sec']:,.0f} | {r['index_size_mb']:,.0f} | "
              f"{r['raw_vectors_mb']:,.0f} | {r['rss_delta_mb']:,.0f} |")
    for key, name in (("sweep_item_queries", "item → item (1,000 held-out ABO items)"),
                      ("sweep_text_queries", "text → item (300 AgentShelf shopping queries)")):
        print(f"\n### Recall@10 vs latency: {name}\n")
        print("| N | M / efC | efSearch | recall@10 | recall@10 (tie-aware) | p50 ms | p95 ms | 1-thread QPS |")
        print("|---|---|---|---|---|---|---|---|")
        for r in rep["runs"]:
            for s in r.get(key, []):
                print(f"| {r['n']:,} | {r['M']} / {r['ef_construction']} | {s['ef_search']} | {s['recall_at_10']:.3f} | {s.get('recall_at_10_tie_aware', float('nan')):.3f} | "
                      f"{s['p50_ms']:.2f} | {s['p95_ms']:.2f} | {s['single_thread_qps']:,.0f} |")
    for r in rep["runs"]:
        if "load_test" in r:
            print(f"\n### Concurrent clients (N={r['n']:,}, M={r['M']}, efC={r['ef_construction']}, "
                  f"efSearch={r['load_test'][0]['ef_search']})\n")
            print("| clients | requests | QPS | p50 ms | p95 ms | p99 ms |")
            print("|---|---|---|---|---|---|")
            for l in r["load_test"]:
                print(f"| {l['clients']} | {l['requests']:,} | {l['qps']:,.0f} | {l['p50_ms']:.2f} | "
                      f"{l['p95_ms']:.2f} | {l['p99_ms']:.2f} |")
            b = r["batch_throughput"]
            print(f"\nBatched (1 call, {b['batch_size']} queries, {b['omp_threads']} OpenMP threads): "
                  f"**{b['qps']:,.0f} QPS**")
    cl = RESULTS / "clusters.json"
    if cl.exists():
        c = json.loads(cl.read_text(encoding="utf-8"))
        print("\n### Near-duplicate clusters (real ABO items only)\n")
        print("| cosine ≥ | clusters (size ≥ 2) | items in them | catalog reduction | largest | "
              "same product_type edges | multi-language clusters | distinct products in top-10 |")
        print("|---|---|---|---|---|---|---|---|")
        for t in c["thresholds"]:
            print(f"| {t['threshold']} | {t['clusters_size_ge2']:,} | {t['items_in_dup_clusters']:,} "
                  f"({t['share_items_in_dup_clusters']:.1%}) | {t['catalog_reduction']:.1%} | {t['largest_cluster']} | "
                  f"{t['edge_same_product_type_share']:.1%} | {t['clusters_spanning_languages']} | "
                  f"{t['mean_distinct_products_in_top10']} |")


if __name__ == "__main__":
    main()
