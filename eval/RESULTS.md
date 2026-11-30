# AgentShelf relevance benchmark: results

Produced by `python eval/benchmark.py run` (raw numbers in `eval/results/benchmark.json`).

**Read the caveats first.** The relevance labels were written by an LLM (Claude), not by people.
A human audit of 20% of them is still pending (`data/audit_sample.jsonl`, `eval/kappa.py`).
Only the 60 starter queries were judged, so per-language groups hold 10–20 queries.

## Setup

| | |
|---|---|
| Queries | `data/starter60.jsonl`: 60 queries (20 en, 20 zh, 10 yue, 10 mixed) |
| Systems | **A**: BM25 (jieba) over the pooled Catalog candidates · **B**: Shopify Catalog search as-is · **C**: intent layer + Catalog + cross-encoder re-rank + CAD constraint partition |
| Pool | Union of the top 10 from A, B and C, deduplicated by `product_id`. That gives 1,305 (query, product) pairs. Every top-10 item is judged (0 unjudged). |
| Labels | Graded 0–3, ESCI-style (`data/LABELING_RUBRIC.md`). The judge saw a shuffled list with no system names. |
| Label distribution | 0: 32 · 1: 469 · 2: 369 · 3: 435. 57 of the 60 queries have at least one item with rel ≥ 2. |
| Metrics | NDCG@10/@5 (linear gain, IDCG taken from all judged items), and Recall@10, MRR@10 and P@5 with relevant = rel ≥ 2. Each number is a mean over the 60 queries, and queries with no relevant item score 0. Cross-checked against `ranx` 0.3.21: max abs diff 4e-5. |

## Overall (60 queries)

| System | NDCG@10 | NDCG@5 | Recall@10 | MRR@10 | P@5 | Constraint sat@5 (starter60) | Constraint sat@5 (full 300) | p50 latency | p95 latency | $ / 1k queries (compute) |
|---|---|---|---|---|---|---|---|---|---|---|
| A (BM25) | 0.752 | 0.740 | 0.414 | 0.714 | 0.590 | 43.7% | 42.1% | 12 ms | 18 ms | $0.0009 |
| B (Catalog) | 0.732 | 0.722 | 0.376 | 0.641 | 0.553 | 42.2% | 42.4% | 1,005 ms | 1,113 ms | $0 (remote) |
| **C (intent + rerank)** | **0.821** | **0.797** | **0.517** | **0.747** | **0.713** | **82.2%** | **73.1%** | 5,644 ms | 7,953 ms | $0.297 |

Constraint satisfaction is the strict rate from `data/runs/constraint_report.json`: passing items divided by all top-5 items. The verifiable-only rates are in the JSON (C: 83.5% / 81.4%).

## NDCG@10 by language

| Language (n) | A | B | C | C − B (p) | C − A (p) |
|---|---|---|---|---|---|
| en (20) | 0.802 | **0.815** | 0.760 | −0.054 (0.55) | −0.042 (0.53) |
| zh (20) | 0.729 | 0.712 | **0.847** | +0.134 (0.15) | +0.118 (0.19) |
| yue (10) | 0.610 | 0.604 | **0.888** | **+0.284 (0.009)** | **+0.278 (0.009)** |
| mixed (10) | **0.841** | 0.737 | 0.821 | +0.084 (0.41) | −0.020 (0.81) |

The per-language Recall@10, MRR@10, P@5 and constraint-sat values are in `benchmark.json` → `systems.<S>.<lang>`.

## Paired significance (overall, n = 60)

The p-values come from a two-sided paired randomization test (10,000 sign flips); the paired t-test agrees to within about 0.01. The CI is a 95% bootstrap interval on the mean per-query difference. No correction is made for multiple comparisons.

| Comparison | Metric | Mean diff | 95% CI | p (rand.) | W / L / T |
|---|---|---|---|---|---|
| C vs B | NDCG@10 | +0.088 | [−0.007, 0.182] | 0.075 | 39 / 18 / 3 |
| C vs B | Recall@10 | +0.141 | see JSON | **0.049** | |
| C vs B | MRR@10 | +0.106 | see JSON | 0.150 | |
| C vs A | NDCG@10 | +0.068 | [−0.013, 0.151] | 0.108 | 38 / 18 / 4 |
| C vs A | Recall@10 | +0.103 | see JSON | 0.130 | |
| C vs A | MRR@10 | +0.033 | see JSON | 0.633 | |

How to read this: C wins on every metric overall. On relevance (NDCG, MRR), though, the gain is directional, with p between 0.07 and 0.15 at n = 60. The only clearly significant results are:

- C vs B on Recall@10.
- C vs both A and B on Cantonese (yue) NDCG@10 and Recall@10, with p ≤ 0.02 even at n = 10.

The large gain in constraint satisfaction (about 42% → 82% on starter60) is the strongest effect here, but it comes from the rule-based constraint checker, not from these labels. On English queries, C is slightly worse than B and A on NDCG@10. That gap is not significant, but it should be reported.

## Cost estimate

CPU only; no GPU and no hosted LLM. Cost per query is the mean wall-clock time of the local CPU-bound stages, multiplied by the price of an **AWS c7i.xlarge (4 vCPU, us-east-1, on-demand, assumed $0.1785/h; check current pricing)**. This assumes the whole instance is busy for that time, because the torch thread count was not recorded.

- **C:** intent 2.9 + rerank 5,983 + constraints 5.0 ≈ 5,991 ms per query → **≈ $0.30 per 1k queries**. Almost all of it is the cross-encoder re-rank of 25 candidates (`mmarco-mMiniLMv2-L12`).
- **A:** about 17.5 ms per query → **≈ $0.001 per 1k**.
- **B:** the work happens in Shopify's remote Catalog API, so our compute cost is $0.

None of these include the one-off model load (about 21 s) or network egress.

## Caveats

1. **LLM-generated labels.** Claude judged every pair in one pass, without system names, using the rubric. The 20% human audit (260 pairs, stratified by query) has not been done yet. Treat the numbers as provisional until `python eval/kappa.py` reports agreement. Quadratic-weighted κ ≥ 0.6 is the bar.
2. **Small sample.** 60 queries in total and 10 per Cantonese or code-mixed group. Per-language differences other than yue are not significant.
3. **Pool depth 10, and pooled from these three systems only.** Recall is relative to the pool, not to the full Catalog. Products no system returned are invisible.
4. **Rubric choices that move numbers:**
   - Attributes that cannot be checked from the listing (size availability, "free shipping", "not high-waisted" when rise isn't stated, no-drill when installation isn't stated) were capped at 2, not penalized to 1.
   - Prices within about 15% of a limit count as minor misses (2).
   - Listings with an unknown currency were judged on everything except price.
   - Several queries have no item rated 3 (for example the SPF-100 sunscreen and champagne satin dress queries), and the SPF-100 query has no relevant item at all.
5. **Latency is not apples-to-apples.** B and C include the live Catalog network call (about 1 s). C's p50 is dominated by CPU re-ranking. A only ranks the cached pool.
6. **Single judge, single pass.** No repeated-judgment consistency check was run.

## Reproduce

```bash
pip install -r requirements-eval.txt
python eval/benchmark.py pool --out-dir <tmp>/pool --key <tmp>/pool_key.json   # blind batches for a judge
python eval/benchmark.py ingest --labels-dir <tmp>/labels --key <tmp>/pool_key.json
python eval/benchmark.py run
python eval/kappa.py sample      # audit sample (already written)
python eval/kappa.py             # agreement once human_rel is filled in
python -m pytest eval/tests -q
```
