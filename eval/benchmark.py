"""AgentShelf relevance benchmark.

Subcommands
-----------
pool    Build the blind judging pool for the starter-60 queries (union of the
        top-10 from systems A, B and C, deduplicated by product_id), shuffle it
        per query with a fixed seed, hide system names, and dump it in batches
        of plain text for the judge. A key file maps the blind item numbers
        back to product ids.
ingest  Read the judge's label files (``qid<TAB>item<TAB>rel<TAB>note``),
        map them back through the key file, check that every pooled item has
        exactly one label, and write ``data/judgments.jsonl``.
run     Compute NDCG@10, NDCG@5, Recall@10, MRR@10 and P@5 per system, overall
        and per language, paired significance tests, and merge in constraint
        satisfaction, latency and cost. Writes ``eval/results/benchmark.json``
        and ``eval/RESULTS.md``.

The metric code is implemented here (numpy only) so it works on any Python;
when ``ranx`` is importable, ``run`` cross-checks the per-system means against
it and records the result in ``meta.ranx_crosscheck``.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RUNS = DATA / "runs"
RESULTS = ROOT / "eval" / "results"
SYSTEMS = ("A", "B", "C")
SYSTEM_NAMES = {
    "A": "BM25 (jieba) over the pooled Catalog candidates",
    "B": "Shopify Catalog search as-is",
    "C": "Intent layer + Catalog + cross-encoder re-rank + CAD constraint partition",
}
LANGS = ("en", "zh", "yue", "mixed")
REL_THRESHOLD = 2  # rel >= 2 (Exact or Substitute) counts as relevant
POOL_DEPTH = 10
POOL_SEED = 20261126

# Cost assumption (documented in RESULTS.md). On-demand Linux price of an AWS
# c7i.xlarge (4 vCPU, 8 GiB) in us-east-1; check current pricing before quoting.
INSTANCE = {"name": "AWS c7i.xlarge (4 vCPU, us-east-1, on-demand)", "usd_per_hour": 0.1785, "vcpus": 4}


# ----------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------
def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_queries(path: Path = DATA / "starter60.jsonl") -> dict[str, dict]:
    return {q["id"]: q for q in read_jsonl(path)}


def load_run(system: str, qids: set[str] | None = None, depth: int = POOL_DEPTH) -> dict[str, list[dict]]:
    out = {}
    for r in read_jsonl(RUNS / f"{system}.jsonl"):
        if qids is None or r["id"] in qids:
            out[r["id"]] = r["ranked"][:depth]
    return out


def load_descriptions() -> dict[str, dict]:
    desc: dict[str, dict] = {}
    for s in ("B", "C"):
        for r in read_jsonl(RUNS / f"candidates_{s}.jsonl"):
            for p in r["products"]:
                desc.setdefault(p["product_id"], p)
    return desc


def clean_text(s: str | None, limit: int = 300) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


# ----------------------------------------------------------------------------
# Pool
# ----------------------------------------------------------------------------
def build_pool(queries: dict[str, dict], depth: int = POOL_DEPTH) -> dict[str, dict[str, dict]]:
    """{qid: {product_id: item}} = union of top-`depth` across A, B, C."""
    pool: dict[str, dict[str, dict]] = {q: {} for q in queries}
    for s in SYSTEMS:
        for qid, ranked in load_run(s, set(queries), depth).items():
            for p in ranked:
                pool[qid].setdefault(p["product_id"], p)
    return pool


def blind_order(qid: str, pids: list[str], seed: int = POOL_SEED) -> list[str]:
    pids = sorted(pids)  # remove any system-order information first
    random.Random(f"{seed}:{qid}").shuffle(pids)
    return pids


def fmt_intent(gi: dict) -> str:
    parts = [f"category={gi.get('category')}"]
    for k, v in (gi.get("attributes") or {}).items():
        if v:
            parts.append(f"{k}={v}")
    if gi.get("price_min") is not None:
        parts.append(f"price>={gi['price_min']} {gi.get('currency', '')}")
    if gi.get("price_max") is not None:
        parts.append(f"price<={gi['price_max']} {gi.get('currency', '')}")
    for k in ("audience", "occasion"):
        if gi.get(k):
            parts.append(f"{k}={gi[k]}")
    if gi.get("must_have"):
        parts.append(f"must_have={gi['must_have']}")
    if gi.get("exclude"):
        parts.append(f"exclude={gi['exclude']}")
    return "; ".join(parts)


def cmd_pool(args) -> None:
    queries = load_queries()
    pool = build_pool(queries)
    desc = load_descriptions()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key: dict[str, dict[str, str]] = {}
    qids = list(queries)
    rng = random.Random(POOL_SEED)
    rng.shuffle(qids)  # query order also shuffled
    batches = [qids[i : i + args.per_batch] for i in range(0, len(qids), args.per_batch)]
    for b, chunk in enumerate(batches, 1):
        lines = []
        for qid in chunk:
            q = queries[qid]
            order = blind_order(qid, list(pool[qid]))
            key[qid] = {str(i): pid for i, pid in enumerate(order, 1)}
            lines.append(f"=== {qid} [{q['language']}] {q['text']}")
            lines.append(f"    gold: {fmt_intent(q['gold_intent'])}")
            for i, pid in enumerate(order, 1):
                it = pool[qid][pid]
                d = desc.get(pid, {})
                price = f"{it['price_cad']:.2f} CAD" if it.get("price_cad") is not None else f"UNKNOWN-CAD ({it.get('price')} {it.get('currency')})"
                feats = "; ".join(d.get("top_features") or [])
                text = clean_text((feats + " | " if feats else "") + (d.get("description") or ""), args.desc_chars)
                lines.append(f"  {i}. {it['title']} | {price} | {it.get('shop')}")
                if text:
                    lines.append(f"     {text}")
        (out_dir / f"batch_{b:02d}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    Path(args.key).write_text(json.dumps(key, indent=1), encoding="utf-8")
    n = sum(len(v) for v in pool.values())
    print(f"pool: {len(queries)} queries, {n} items, {len(batches)} batches -> {out_dir}")


def cmd_ingest(args) -> None:
    key = json.loads(Path(args.key).read_text(encoding="utf-8"))
    labels: dict[tuple[str, str], tuple[int, str]] = {}
    for f in sorted(Path(args.labels_dir).glob("labels_*.tsv")):
        for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                sys.exit(f"{f.name}:{ln}: bad line {line!r}")
            qid, item, rel = parts[0].strip(), parts[1].strip(), int(parts[2])
            note = parts[3].strip() if len(parts) > 3 else ""
            if rel not in (0, 1, 2, 3):
                sys.exit(f"{f.name}:{ln}: rel out of range")
            if item not in key.get(qid, {}):
                sys.exit(f"{f.name}:{ln}: unknown item {qid}/{item}")
            if (qid, item) in labels:
                sys.exit(f"{f.name}:{ln}: duplicate label {qid}/{item}")
            labels[(qid, item)] = (rel, note)
    missing = [(q, i) for q, items in key.items() for i in items if (q, i) not in labels]
    if missing:
        sys.exit(f"{len(missing)} pooled items unlabelled, e.g. {missing[:5]}")
    rows = []
    for qid in sorted(key):
        for item in sorted(key[qid], key=int):
            rel, note = labels[(qid, item)]
            rows.append({"qid": qid, "product_id": key[qid][item], "rel": rel, "judge": "claude", "note": note})
    with open(DATA / "judgments.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} judgments; distribution {dict(sorted(Counter(r['rel'] for r in rows).items()))}")


# ----------------------------------------------------------------------------
# Metrics (linear-gain NDCG, as ranx "ndcg"; relevant = rel >= REL_THRESHOLD)
# ----------------------------------------------------------------------------
def dcg(gains: list[float], k: int) -> float:
    return float(sum(g / math.log2(i + 2) for i, g in enumerate(gains[:k])))


def ndcg_at_k(ranked: list[str], qrels: dict[str, int], k: int) -> float:
    gains = [qrels.get(d, 0) for d in ranked]
    ideal = sorted(qrels.values(), reverse=True)
    idcg = dcg(ideal, k)
    return 0.0 if idcg == 0 else dcg(gains, k) / idcg


def recall_at_k(ranked: list[str], qrels: dict[str, int], k: int, thr: int = REL_THRESHOLD) -> float:
    rel = {d for d, r in qrels.items() if r >= thr}
    if not rel:
        return 0.0
    return len(rel & set(ranked[:k])) / len(rel)


def precision_at_k(ranked: list[str], qrels: dict[str, int], k: int, thr: int = REL_THRESHOLD) -> float:
    return sum(1 for d in ranked[:k] if qrels.get(d, 0) >= thr) / k


def rr_at_k(ranked: list[str], qrels: dict[str, int], k: int = 10, thr: int = REL_THRESHOLD) -> float:
    for i, d in enumerate(ranked[:k], 1):
        if qrels.get(d, 0) >= thr:
            return 1.0 / i
    return 0.0


METRICS = {
    "ndcg@10": lambda r, q: ndcg_at_k(r, q, 10),
    "ndcg@5": lambda r, q: ndcg_at_k(r, q, 5),
    "recall@10": lambda r, q: recall_at_k(r, q, 10),
    "mrr@10": lambda r, q: rr_at_k(r, q, 10),
    "p@5": lambda r, q: precision_at_k(r, q, 5),
}


def per_query_scores(run: dict[str, list[str]], qrels: dict[str, dict[str, int]]) -> dict[str, dict[str, float]]:
    """{metric: {qid: score}} over every qid in qrels (missing run -> empty list)."""
    return {m: {q: f(run.get(q, []), qrels[q]) for q in qrels} for m, f in METRICS.items()}


# ----------------------------------------------------------------------------
# Significance
# ----------------------------------------------------------------------------
def paired_randomization(x: np.ndarray, y: np.ndarray, n_perm: int = 10000, seed: int = 0) -> float:
    """Two-sided paired randomization (sign-flip) test on mean difference."""
    d = np.asarray(x, float) - np.asarray(y, float)
    obs = abs(d.mean())
    if np.allclose(d, 0):
        return 1.0
    rng = np.random.default_rng(seed)
    signs = rng.choice([-1.0, 1.0], size=(n_perm, d.size))
    perm = np.abs((signs * d).mean(axis=1))
    return float((np.sum(perm >= obs - 1e-12) + 1) / (n_perm + 1))


def paired_t(x: np.ndarray, y: np.ndarray) -> float:
    from scipy import stats

    d = np.asarray(x, float) - np.asarray(y, float)
    if np.allclose(d, d[0]):
        return 1.0 if np.allclose(d, 0) else 0.0
    return float(stats.ttest_rel(x, y).pvalue)


def bootstrap_ci(d: np.ndarray, n: int = 10000, seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, d.size, size=(n, d.size))
    means = d[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


# ----------------------------------------------------------------------------
# Run
# ----------------------------------------------------------------------------
def load_qrels(path: Path = DATA / "judgments.jsonl") -> dict[str, dict[str, int]]:
    qrels: dict[str, dict[str, int]] = defaultdict(dict)
    for j in read_jsonl(path):
        qrels[j["qid"]][j["product_id"]] = int(j["rel"])
    return dict(qrels)


def ranx_crosscheck(runs, qrels, means) -> dict:
    try:
        from ranx import Qrels, Run, evaluate
    except Exception as e:  # pragma: no cover - environment dependent
        return {"available": False, "reason": f"{type(e).__name__}: {e}"}
    # graded qrels for NDCG; binary qrels (rel >= REL_THRESHOLD -> 1) for recall/MRR/precision
    rq = Qrels({q: dict(d) for q, d in qrels.items()})
    rb = Qrels({q: {d: int(r >= REL_THRESHOLD) for d, r in dd.items()} for q, dd in qrels.items()})
    pairs = {"ndcg@10": ("ndcg@10", rq), "ndcg@5": ("ndcg@5", rq), "recall@10": ("recall@10", rb),
             "mrr@10": ("mrr@10", rb), "p@5": ("precision@5", rb)}
    diffs = {}
    for s, run in runs.items():
        # ranx sorts by score: strictly decreasing synthetic scores keep the system's rank order
        rr = Run({q: {d: float(len(lst) - i) for i, d in enumerate(lst)} for q, lst in run.items() if q in qrels})
        for ours, (m, qr) in pairs.items():
            diffs[f"{s}:{ours}"] = abs(float(evaluate(qr, rr, m)) - means[s][ours])
    return {"available": True, "max_abs_diff": round(max(diffs.values()), 6), "compared": list(pairs)}


def latency_cost() -> dict:
    lat = json.loads((RUNS / "latency_report.json").read_text(encoding="utf-8"))
    meta = json.loads((RUNS / "run_meta.json").read_text(encoding="utf-8"))
    # CPU-bound local stages per system (Catalog calls are remote network waits, not our CPU).
    cpu_stages = {"A": ["pool", "bm25"], "B": [], "C": ["intent", "rerank", "constraints"]}
    per_hour_per_vcpu = INSTANCE["usd_per_hour"] / INSTANCE["vcpus"]
    out = {}
    for s in SYSTEMS:
        cpu_ms = sum(lat[s][st]["mean"] for st in cpu_stages[s])
        # Conservative: the whole 4-vCPU instance is busy for the stage's wall time
        # (torch / BM25 thread count was not recorded), so cost = wall_s x instance $/s.
        usd_per_1k = cpu_ms / 1000 * 1000 * INSTANCE["usd_per_hour"] / 3600
        out[s] = {
            "latency_p50_ms": lat[s]["total"]["p50"],
            "latency_p95_ms": lat[s]["total"]["p95"],
            "latency_mean_ms": lat[s]["total"]["mean"],
            "stages": {k: v for k, v in lat[s].items() if k != "total"},
            "local_cpu_wall_ms_per_query": round(cpu_ms, 2),
            "usd_per_1k_queries_compute": round(usd_per_1k, 4),
        }
    return {"systems": out, "run_meta": meta, "instance": INSTANCE, "usd_per_vcpu_hour": per_hour_per_vcpu}


def constraint_sat() -> dict:
    cr = json.loads((RUNS / "constraint_report.json").read_text(encoding="utf-8"))
    starter = set(load_queries())
    out = {}
    for s in SYSTEMS:
        pq = cr["per_query"][s]
        sub = {q: v for q, v in pq.items() if q in starter}

        def agg(d):
            p = sum(v["pass"] for v in d.values())
            fl = sum(v["fail"] for v in d.values())
            it = sum(v["items"] for v in d.values())
            return {
                "queries": len(d),
                "csr_strict": round(100 * p / it, 1) if it else None,
                "csr_verifiable": round(100 * p / (p + fl), 1) if p + fl else None,
            }

        out[s] = {
            "starter60": agg(sub),
            "full300": {k: cr["systems"][s]["overall"][k] for k in ("queries", "csr_strict", "csr_verifiable")},
            "full300_by_language": {lg: cr["systems"][s]["by_language"][lg]["csr_strict"] for lg in cr["systems"][s]["by_language"]},
        }
    return out


def cmd_run(args) -> None:
    queries = load_queries()
    qrels = load_qrels()
    missing = set(queries) - set(qrels)
    if missing:
        sys.exit(f"no judgments for {sorted(missing)[:5]}...")
    runs = {s: {q: [p["product_id"] for p in lst] for q, lst in load_run(s, set(queries)).items()} for s in SYSTEMS}
    # every top-10 item must be judged (pool covers depth 10)
    unjudged = sum(1 for s in SYSTEMS for q, lst in runs[s].items() for d in lst if d not in qrels[q])
    scores = {s: per_query_scores(runs[s], qrels) for s in SYSTEMS}
    groups = {"overall": list(queries)} | {lg: [q for q in queries if queries[q]["language"] == lg] for lg in LANGS}

    systems_out: dict = {s: {} for s in SYSTEMS}
    for s in SYSTEMS:
        for g, qs in groups.items():
            systems_out[s][g] = {m: round(float(np.mean([scores[s][m][q] for q in qs])), 4) for m in METRICS}
            systems_out[s][g]["n_queries"] = len(qs)
    means = {s: systems_out[s]["overall"] for s in SYSTEMS}

    cs = constraint_sat()
    lc = latency_cost()
    for s in SYSTEMS:
        o = systems_out[s]["overall"]
        o["constraint_sat@5_starter60"] = cs[s]["starter60"]["csr_strict"]
        o["constraint_sat@5_verifiable_starter60"] = cs[s]["starter60"]["csr_verifiable"]
        o["constraint_sat@5_full300"] = cs[s]["full300"]["csr_strict"]
        o["constraint_sat@5_verifiable_full300"] = cs[s]["full300"]["csr_verifiable"]
        o["latency_p50_ms"] = lc["systems"][s]["latency_p50_ms"]
        o["latency_p95_ms"] = lc["systems"][s]["latency_p95_ms"]
        o["usd_per_1k_queries_compute"] = lc["systems"][s]["usd_per_1k_queries_compute"]
        for lg in LANGS:
            systems_out[s][lg]["constraint_sat@5_full300"] = cs[s]["full300_by_language"].get(lg)

    sig: dict = {}
    for a, b in (("C", "B"), ("C", "A"), ("B", "A")):
        key = f"{a}_vs_{b}"
        sig[key] = {}
        for g, qs in groups.items():
            sig[key][g] = {}
            for m in ("ndcg@10", "ndcg@5", "recall@10", "mrr@10", "p@5"):
                x = np.array([scores[a][m][q] for q in qs])
                y = np.array([scores[b][m][q] for q in qs])
                d = x - y
                lo, hi = bootstrap_ci(d)
                sig[key][g][m] = {
                    "mean_diff": round(float(d.mean()), 4),
                    "ci95_bootstrap": [round(lo, 4), round(hi, 4)],
                    "p_randomization": round(paired_randomization(x, y), 4),
                    "p_ttest": round(paired_t(x, y), 4),
                    "wins": int((d > 0).sum()),
                    "losses": int((d < 0).sum()),
                    "ties": int((d == 0).sum()),
                }

    jl = read_jsonl(DATA / "judgments.jsonl")
    dist = Counter(j["rel"] for j in jl)
    n_rel_q = sum(1 for q in qrels if any(r >= REL_THRESHOLD for r in qrels[q].values()))
    meta = {
        "n_queries": len(queries),
        "query_set": "data/starter60.jsonl",
        "n_judgments": len(jl),
        "label_distribution": {str(k): dist.get(k, 0) for k in range(4)},
        "queries_with_relevant": n_rel_q,
        "unjudged_in_top10": unjudged,
        "judge": "claude (LLM), blind to system; human audit of 20% pending",
        "pool": f"union of top-{POOL_DEPTH} of A, B, C, dedup by product_id",
        "relevance_threshold": REL_THRESHOLD,
        "ndcg_gain": "linear (rel), log2 discount; IDCG from all judged items of the query",
        "zero_relevant_queries": "score 0 on recall/mrr/p@5 for all systems (ranx convention)",
        "significance": "two-sided paired randomization (10k sign flips) + paired t-test; bootstrap 95% CI on mean diff; no multiple-comparison correction",
        "systems": SYSTEM_NAMES,
        "cost": {
            "instance": INSTANCE,
            "method": "mean wall-clock ms of local CPU-bound stages per query x instance $/s, assuming the whole instance is occupied (thread count not recorded). Catalog API calls are remote and not charged. Excludes one-off model load.",
        },
        "latency_stages": {s: lc["systems"][s]["stages"] for s in SYSTEMS},
        "constraint_sat": cs,
        "ranx_crosscheck": ranx_crosscheck(runs, qrels, means),
    }
    out = {"systems": systems_out, "significance": sig, "meta": meta}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "benchmark.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({s: systems_out[s]["overall"] for s in SYSTEMS}, indent=1))
    print(json.dumps({k: v["overall"]["ndcg@10"] for k, v in sig.items()}, indent=1))
    print("ranx:", meta["ranx_crosscheck"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pool")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--per-batch", type=int, default=4)
    p.add_argument("--desc-chars", type=int, default=300)
    i = sub.add_parser("ingest")
    i.add_argument("--labels-dir", required=True)
    i.add_argument("--key", required=True)
    sub.add_parser("run")
    a = ap.parse_args(argv)
    {"pool": cmd_pool, "ingest": cmd_ingest, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
