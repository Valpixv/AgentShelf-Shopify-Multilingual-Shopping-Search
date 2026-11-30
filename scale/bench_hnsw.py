"""HNSW recall / latency / throughput benchmark on ABO embeddings (+ labelled synthetic variants).

Index: FAISS IndexHNSWFlat (inner product on L2-normalised vectors == cosine), in-process.
(Docker was not available on the benchmark machine, so Postgres+pgvector was not used; see RESULTS.md.)

    python scale/bench_hnsw.py --sizes 146702,500000,1000000 --configs 32:200 --big-configs 16:100,32:200,48:400

Steps per (N, M, efConstruction):
  1. Base set = real ABO vectors minus 1,000 held-out real items (queries), topped up to N with
     synthetic variants: v' = normalise(v_parent + sigma * g), g ~ N(0, I). sigma is calibrated so the
     expected cosine(v', parent) equals the median real nearest-neighbour cosine (see --target-cos).
     Synthetic ids are >= n_real, so every result can be traced back to real vs synthetic.
  2. Exact ground truth: brute-force IndexFlatIP top-10 for (a) the 1,000 held-out ABO items
     ("similar item" queries) and (b) the 300 AgentShelf shopping queries (text -> item).
  3. Build HNSW (16 OpenMP threads), time it, record index size on disk and process RSS delta.
  4. Sweep efSearch: single-thread, one query at a time -> recall@10, p50/p95/mean latency.
  5. Concurrency test at a fixed efSearch: K Python threads, each issuing single-query searches
     (FAISS releases the GIL; 1 OpenMP thread per search) for a fixed duration -> QPS, p50/p95.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import threading
import time
from pathlib import Path

import faiss
import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "scale"
RESULTS = Path(__file__).resolve().parent / "results"
K = 10
PROC = psutil.Process()


def rss_mb() -> float:
    return PROC.memory_info().rss / 2**20


def normalise(x: np.ndarray) -> np.ndarray:
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return x


def calibrate_target_cos(real: np.ndarray, rng: np.random.Generator, n_probe: int = 2000) -> float:
    """Median cosine between a real item and its nearest *other* real item."""
    idx = rng.choice(len(real), n_probe, replace=False)
    flat = faiss.IndexFlatIP(real.shape[1])
    flat.add(real)
    D, _ = flat.search(real[idx], 2)
    return float(np.median(D[:, 1]))


def make_base(real: np.ndarray, n_total: int, sigma: float, rng: np.random.Generator,
              chunk: int = 200_000) -> tuple[np.ndarray, np.ndarray]:
    n_real = len(real)
    n_syn = max(0, n_total - n_real)
    base = np.empty((n_real + n_syn, real.shape[1]), dtype=np.float32)
    base[:n_real] = real
    parents = rng.integers(0, n_real, size=n_syn)
    for s in range(0, n_syn, chunk):
        p = parents[s:s + chunk]
        v = real[p] + sigma * rng.standard_normal((len(p), real.shape[1]), dtype=np.float32)
        base[n_real + s:n_real + s + len(p)] = normalise(v)
    return base, parents


def exact_knn(base: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, float]:
    flat = faiss.IndexFlatIP(base.shape[1])
    flat.add(base)
    t0 = time.perf_counter()
    D, I = flat.search(q, K)
    dt = time.perf_counter() - t0
    del flat
    return I, D, dt


def recall_at_k(found: np.ndarray, gt: np.ndarray) -> float:
    return float(np.mean([len(set(f) & set(g)) / K for f, g in zip(found, gt)]))


def recall_tie_aware(found_d: np.ndarray, gt_d: np.ndarray, eps: float = 1e-5) -> float:
    """A returned item counts as a hit if its similarity is >= the exact 10th-best similarity.
    ABO has many listings with identical text -> identical vectors, so the exact top-10 is not unique
    and id-set recall under-counts correct answers at the tie boundary."""
    thr = gt_d[:, K - 1:K] - eps
    return float(np.mean(np.minimum((found_d >= thr).sum(1), K) / K))


def sweep(index, q: np.ndarray, gt: np.ndarray, gt_d: np.ndarray, efs: list[int]) -> list[dict]:
    faiss.omp_set_num_threads(1)
    out = []
    for ef in efs:
        index.hnsw.efSearch = ef
        for i in range(min(50, len(q))):  # warm-up
            index.search(q[i:i + 1], K)
        lat = np.empty(len(q))
        found = np.empty((len(q), K), dtype=np.int64)
        found_d = np.full((len(q), K), -np.inf, dtype=np.float32)
        for i in range(len(q)):
            t0 = time.perf_counter()
            Dq, I = index.search(q[i:i + 1], K)
            lat[i] = time.perf_counter() - t0
            found[i] = I[0]
            found_d[i] = np.where(I[0] >= 0, Dq[0], -np.inf)
        out.append({"ef_search": ef, "recall_at_10": round(recall_at_k(found, gt), 4),
                    "recall_at_10_tie_aware": round(recall_tie_aware(found_d, gt_d), 4),
                    "p50_ms": round(float(np.percentile(lat, 50)) * 1e3, 3),
                    "p95_ms": round(float(np.percentile(lat, 95)) * 1e3, 3),
                    "mean_ms": round(float(lat.mean()) * 1e3, 3),
                    "single_thread_qps": round(len(q) / lat.sum(), 1)})
        print(f"    ef={ef:4d} recall@10={out[-1]['recall_at_10']:.4f} "
              f"(tie-aware {out[-1]['recall_at_10_tie_aware']:.4f}) p50={out[-1]['p50_ms']:.3f}ms "
              f"p95={out[-1]['p95_ms']:.3f}ms", flush=True)
    return out


def load_test(index, q: np.ndarray, ef: int, concurrencies: list[int], seconds: float) -> list[dict]:
    faiss.omp_set_num_threads(1)
    index.hnsw.efSearch = ef
    res = []
    for c in concurrencies:
        lats: list[list[float]] = [[] for _ in range(c)]
        stop = threading.Event()

        def worker(w: int) -> None:
            i = w
            rec = lats[w]
            while not stop.is_set():
                t0 = time.perf_counter()
                index.search(q[i % len(q):i % len(q) + 1], K)
                rec.append(time.perf_counter() - t0)
                i += c

        ths = [threading.Thread(target=worker, args=(w,)) for w in range(c)]
        t0 = time.perf_counter()
        for t in ths:
            t.start()
        time.sleep(seconds)
        stop.set()
        for t in ths:
            t.join()
        wall = time.perf_counter() - t0
        allv = np.array([x for l in lats for x in l])
        res.append({"clients": c, "ef_search": ef, "requests": int(len(allv)),
                    "qps": round(len(allv) / wall, 1),
                    "p50_ms": round(float(np.percentile(allv, 50)) * 1e3, 3),
                    "p95_ms": round(float(np.percentile(allv, 95)) * 1e3, 3),
                    "p99_ms": round(float(np.percentile(allv, 99)) * 1e3, 3)})
        print(f"    clients={c:3d} qps={res[-1]['qps']:9.1f} p50={res[-1]['p50_ms']:.3f}ms "
              f"p95={res[-1]['p95_ms']:.3f}ms", flush=True)
    return res


def batch_qps(index, q: np.ndarray, ef: int, threads: int) -> dict:
    faiss.omp_set_num_threads(threads)
    index.hnsw.efSearch = ef
    index.search(q[:100], K)
    t0 = time.perf_counter()
    reps = 5
    for _ in range(reps):
        index.search(q, K)
    dt = time.perf_counter() - t0
    return {"ef_search": ef, "omp_threads": threads, "batch_size": len(q), "qps": round(reps * len(q) / dt, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", default="emb_multilingual-e5-small.npy")
    ap.add_argument("--query-emb", default="queries_multilingual-e5-small.npy",
                    help="embeddings of data/queries.jsonl (text queries); skipped if missing")
    ap.add_argument("--sizes", default="146702,500000,1000000")
    ap.add_argument("--configs", default="32:200", help="M:efConstruction used at every size")
    ap.add_argument("--big-configs", default="16:100,32:200,48:400", help="extra configs at the largest size")
    ap.add_argument("--efs", default="10,16,32,64,128,256,512")
    ap.add_argument("--load-ef", type=int, default=64)
    ap.add_argument("--clients", default="1,2,4,8,16,32")
    ap.add_argument("--load-seconds", type=float, default=8.0)
    ap.add_argument("--n-queries", type=int, default=1000)
    ap.add_argument("--target-cos", type=float, default=0.0, help="0 = calibrate from data")
    ap.add_argument("--build-threads", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--out", default=str(RESULTS / "scale_report.json"))
    args = ap.parse_args()

    rng = np.random.default_rng(42)
    allreal = np.load(CACHE / args.emb).astype(np.float32)
    d = allreal.shape[1]
    perm = rng.permutation(len(allreal))
    q_idx, base_idx = perm[:args.n_queries], np.sort(perm[args.n_queries:])
    q_items = np.ascontiguousarray(allreal[q_idx])
    real = np.ascontiguousarray(allreal[base_idx])
    del allreal
    q_text = None
    if (CACHE / args.query_emb).exists():
        q_text = np.load(CACHE / args.query_emb).astype(np.float32)

    target = args.target_cos or calibrate_target_cos(real, rng)
    # E[cos(v + s g, v)] ~= 1 / sqrt(1 + s^2 d) for unit v  ->  s = sqrt((1/c^2 - 1) / d)
    sigma = float(np.sqrt((1 / target**2 - 1) / d))
    print(f"real base={len(real)} dim={d} queries={len(q_items)} text-queries={0 if q_text is None else len(q_text)}")
    print(f"synthetic: target cos(variant,parent)={target:.4f} sigma={sigma:.5f}")

    sizes = [int(s) for s in args.sizes.split(",")]
    small_cfg = [tuple(map(int, c.split(":"))) for c in args.configs.split(",")]
    big_cfg = [tuple(map(int, c.split(":"))) for c in args.big_configs.split(",")]
    efs = [int(e) for e in args.efs.split(",")]
    clients = [int(c) for c in args.clients.split(",")]

    report = {
        "meta": {"index": "faiss.IndexHNSWFlat (METRIC_INNER_PRODUCT, float32, in-process)",
                 "faiss_version": faiss.__version__, "embedding_file": args.emb, "dim": d,
                 "real_items_in_base": len(real), "held_out_item_queries": len(q_items),
                 "text_queries": 0 if q_text is None else len(q_text),
                 "synthetic": {"method": "normalise(v_parent + sigma*N(0,I)), parent uniform over real base",
                               "target_cos_to_parent": round(target, 4), "sigma": round(sigma, 6)},
                 "machine": {"cpu": platform.processor(), "logical_cpus": os.cpu_count(),
                             "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
                             "os": platform.platform(), "python": platform.python_version()},
                 "latency_note": "per-query latency = 1 query per search() call, 1 OpenMP thread, wall clock, "
                                 "in-process (no network / SQL overhead)"},
        "runs": []}

    for n in sizes:
        cfgs = big_cfg if n == max(sizes) else small_cfg
        base, parents = make_base(real, n, sigma, rng)
        syn_cos = float(np.mean(np.sum(base[len(real):len(real) + 5000] * real[parents[:5000]], axis=1))) \
            if len(parents) else None
        faiss.omp_set_num_threads(args.build_threads)
        gt_items, gt_items_d, gt_t = exact_knn(base, q_items)
        gt_text, gt_text_d, _ = exact_knn(base, q_text) if q_text is not None else (None, None, None)
        syn_frac = float(np.mean(gt_items >= len(real)))
        syn_frac_text = float(np.mean(gt_text >= len(real))) if gt_text is not None else None
        print(f"\n=== N={n:,} (synthetic {n - len(real):,}) exact kNN 1000q: {gt_t:.2f}s; "
              f"synthetic share of GT top-10: items={syn_frac:.3f} text={syn_frac_text}", flush=True)
        for M, efc in cfgs:
            gc.collect()
            faiss.omp_set_num_threads(args.build_threads)
            rss0 = rss_mb()
            index = faiss.IndexHNSWFlat(d, M, faiss.METRIC_INNER_PRODUCT)
            index.hnsw.efConstruction = efc
            t0 = time.perf_counter()
            index.add(base)
            build = time.perf_counter() - t0
            rss1 = rss_mb()
            path = CACHE / f"hnsw_n{n}_M{M}_efc{efc}.faiss"
            faiss.write_index(index, str(path))
            size_mb = path.stat().st_size / 2**20
            path.unlink()  # keep disk use bounded; rebuilt on demand
            print(f"  M={M} efC={efc}: build {build:.1f}s ({n / build:,.0f} vec/s, {args.build_threads} threads) "
                  f"index {size_mb:,.0f} MB, RSS +{rss1 - rss0:,.0f} MB", flush=True)
            run = {"n": n, "n_real": len(real), "n_synthetic": n - len(real), "M": M, "ef_construction": efc,
                   "build_seconds": round(build, 1), "build_threads": args.build_threads,
                   "build_vectors_per_sec": round(n / build, 0), "index_size_mb": round(size_mb, 1),
                   "raw_vectors_mb": round(n * d * 4 / 2**20, 1), "rss_delta_mb": round(rss1 - rss0, 1),
                   "exact_knn_seconds_1000q_16threads": round(gt_t, 2),
                   "synthetic_mean_cos_to_parent": None if syn_cos is None else round(syn_cos, 4),
                   "gt_synthetic_share_item_queries": round(syn_frac, 4),
                   "gt_synthetic_share_text_queries": None if syn_frac_text is None else round(syn_frac_text, 4)}
            print("  item->item queries (held-out ABO items):")
            run["sweep_item_queries"] = sweep(index, q_items, gt_items, gt_items_d, efs)
            if q_text is not None:
                print("  text->item queries (AgentShelf shopping queries):")
                run["sweep_text_queries"] = sweep(index, q_text, gt_text, gt_text_d, efs)
            if n == max(sizes) and (M, efc) == big_cfg[min(1, len(big_cfg) - 1)]:
                print(f"  concurrency test ef={args.load_ef}:")
                run["load_test"] = load_test(index, q_items, args.load_ef, clients, args.load_seconds)
                run["batch_throughput"] = batch_qps(index, q_items, args.load_ef, args.build_threads)
                print(f"  batch: {run['batch_throughput']}")
            report["runs"].append(run)
            Path(args.out).write_text(json.dumps(report, indent=2))
            del index
            gc.collect()
        del base, parents
        gc.collect()
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
