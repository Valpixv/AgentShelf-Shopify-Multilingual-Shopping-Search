# AgentShelf (Shopify): improved multilingual and mixed-language shopping search on Shopify's Catalog

**What it does, in one line:** AgentShelf adds a small intent layer on top of Shopify's Catalog search (through the official Shop MCP server) so that shopping requests in English, Mandarin, Cantonese and code-mixed speech ("black 波鞋 under $100") return products that actually match, and it benchmarks that against keyword search and Catalog search as-is.

**The research question:** how well do AI shopping agents understand what buyers want across languages, and can a small, cheap intent layer make them better?

AgentShelf runs on **Shopify's real Catalog through the official Shop MCP server**. It compares three systems on 300 shopping requests:

- **A** is keyword search (BM25 + jieba).
- **B** is Shopify Catalog search on the raw request.
- **C** is AgentShelf ("Catalog+ v3"): an intent parser turns the request into a structured search, the Catalog is searched several ways, results are fused and re-ranked with multilingual signals, and price, colour, material and exclusion constraints are checked with prices converted to CAD.

## The problem

AI agents are becoming a real shopping channel, and many shoppers don't search in English, or mix languages in one sentence. If an agent misreads "黑色波鞋" (Cantonese for "black sneakers") or ignores "under $100 CAD", the shopper gets the wrong products.

| Problem | Where it comes from |
|---|---|
| **AI agents are a growing commerce channel, and the Catalog is built for them.** On Shopify's Q3 2026 call: AI-driven traffic up about 2.6× and AI-channel orders up about 3.3×; Catalog-powered searches convert about twice as well as general AI search; the Catalog is "designed for agents". | Shopify Q3 2026 earnings call: [Motley Fool transcript](https://www.fool.com/earnings/call-transcripts/2026/11/03/shopify-shop-q3-2026-earnings-call-transcript/) · [Yahoo Finance](https://finance.yahoo.com/markets/stocks/articles/shopify-inc-shop-q3-2026-210823609.html) · [Investing.com](https://ca.investing.com/news/company-news/shopify-inc-shop-q3-2026-earnings-call-highlights-revenue-jumps-32-as-aidriven-commerce--4926815) |
| **The official way for agents to search is Shop MCP.** shopify.dev recommends the Shop MCP server (`https://mcp.shop.com/`, no API key) with tools such as `search_catalog`, `lookup_catalog`, `get_product` and `create_cart`. | Shopify agent docs: https://shopify.dev/docs/agents |
| **Discovery has to work across languages and understand intent, cheaply.** Shopify Engineering writes about its generative discovery model, cross-store product clustering, and turning open models into task experts; the earnings call also stressed the cost of AI features. | Shopify Engineering blog: https://shopify.engineering/ |
| **What we measured about the Catalog itself** (see "What we found about the Catalog" below): asking for CAD is only a hint, the price filter is applied in USD, and a Cantonese "black sneakers" query returns formal shoes and heels. | Measured in this project with live Shop MCP calls ([shop/](shop/), [data/runs/fetch_summary.json](data/runs/fetch_summary.json)) |

## Data: where everything comes from

| Data | Source |
|---|---|
| **Products and search results** | Live from **Shopify's Global Catalog through the Shop MCP server** (`https://mcp.shop.com/`, MCP spec 2026-07-28). Calls are cached on disk; the candidate pools used for the benchmark are in `data/runs/candidates_*.jsonl`. A snapshot of the server's tool list is in [shop/tools_snapshot.json](shop/tools_snapshot.json). |
| **100 English queries** | Real shopping queries sampled from the **Amazon Shopping Queries Dataset (ESCI)**, https://github.com/amazon-science/esci-data (Apache-2.0), pulled by `query_id` in [data/build_queries.py](data/build_queries.py). |
| **100 Mandarin, 56 Cantonese and 44 code-mixed queries** | Written for this project, mostly as translations of ESCI queries (each keeps its ESCI source id) plus some original ones. Every query has a hand-written gold intent (category, attributes, price, audience, must-haves, exclusions). Native-speaker review guide: [data/REVIEW_GUIDE.md](data/REVIEW_GUIDE.md). |
| **Relevance labels** | 1,305 graded labels (0–3, ESCI-style rubric in [data/LABELING_RUBRIC.md](data/LABELING_RUBRIC.md)) for the 60-query dev set, plus blind labels for the 36-query locked test set. **Written by an LLM (Claude), judging a shuffled list with no system names.** A 20% human audit sample is prepared in [data/audit_sample.jsonl](data/audit_sample.jsonl) but not yet done. |
| **Exchange rates to CAD** | Bank of Canada Valet API, daily FX rates ([pipeline/fx.py](pipeline/fx.py)). |
| **Scale test catalog** | **Amazon Berkeley Objects (ABO)**, https://amazon-berkeley-objects.s3.amazonaws.com/index.html (CC BY-NC 4.0): 146,702 real product listings, plus clearly labelled synthetic variants up to 1M vectors. |
| **Models** | [opus-mt-zh-en](https://huggingface.co/Helsinki-NLP/opus-mt-zh-en) (translation), [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (embeddings), [mmarco-mMiniLMv2-L12-H384-v1](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) (cross-encoder). All open models, run on CPU. |

## Results

### Headline: Catalog+ v3 vs Shopify's own Catalog search (locked test set)

AgentShelf's current system C ("Catalog+ v3") keeps **Shopify's Catalog as the foundation** and improves on it:

1. **Three Shopify Catalog searches:** the shopper's exact words (that's B), a short intent query with a CAD price filter, and a full English rewrite. The rewrite comes from a Cantonese-to-Mandarin word map, a shopping glossary and the open opus-mt-zh-en translation model (`intent/translate.py`).
2. **Two signals that read across languages:** a keyword match between the English rewrite and each listing, and multilingual-e5-small embeddings comparing the original request with each listing (`pipeline/ranker.py`).
3. **Weighted rank fusion,** with separate weights for English and non-English requests, then verified constraint failures moved to the bottom.

Weights were picked on the 60 dev queries only (`eval/tune_v3.py`). The **locked test set** of 36 new Mandarin, Cantonese and mixed queries (`data/eval_split.json`) was chosen at random before any of this work and judged blind after the system was frozen.

| Locked test (36 queries) | NDCG@10 | Mandarin | Cantonese | Mixed | P@5 | Success@5 |
|---|---|---|---|---|---|---|
| B: Shopify Catalog, raw query | 0.787 | 0.753 | 0.843 | 0.765 | 0.656 | 0.833 |
| **C: Catalog+ v3** | **0.873** | **0.887** | 0.836 | **0.897** | **0.767** | **0.917** |

- **C vs B, NDCG@10:** +0.086 (95% CI +0.009 to +0.165), better on 21 queries and worse on 13.
- **Mandarin** +0.134 [+0.014, +0.281] and **mixed** +0.133 [+0.007, +0.270] are significant.
- **Cantonese is a tie** (−0.008 [−0.148, +0.113]). The large Cantonese gain on the dev set did not carry over to new queries.
- **All 300 queries, independent constraint grader:** success@5 is 62.0% vs B's 44.7% (+17.3 pp [+13.0, +22.0]), and the top result breaks a constraint 13.7% of the time vs 40.3%.
- **The extra rewrite search (R) got zero weight in tuning.** That's partly a blind spot: its new products weren't judged on the dev set, so the tuning couldn't reward them. It is wired in but switched off.
- **Labels:** the test-set labels were made by Claude, blind and without system names (`judge: claude-blind-test` in `data/judgments.jsonl`). A human audit is still the real check.

The tables below are earlier versions, kept for comparison.

### Earlier versions: relevance on the 60-query dev set (v1 C), 1,305 graded labels, pooled top-10 from A/B/C)

| System | NDCG@10 | Recall@10 | MRR@10 | P@5 | Constraint sat@5 v1* (all 300) | p50 latency |
|---|---|---|---|---|---|---|
| A: keyword (BM25) | 0.752 | 0.414 | 0.714 | 0.590 | 42.1% | 12 ms* |
| B: Shopify Catalog, raw query | 0.732 | 0.376 | 0.641 | 0.553 | 42.4% | 1,005 ms |
| **C: AgentShelf** | **0.821** | **0.517** | **0.747** | **0.713** | **73.1%** | 5,644 ms |

*A ranks only the cached candidate pool, with no network call.

*v1 used C's own constraint filter and counted listings that don't state a value as passing. Superseded by the independent grader below.

### Did the results match what the shopper asked for? (independent grader, all 300 queries, current C = Catalog+ v3)

`python -m eval.constraint_eval` grades every top-5 result against the hand-written intent with `eval/grader.py`, which is written separately from C's filter. It checks category, audience, price in CAD, colour, size, material, must-haves and exclusions. Each check is **pass**, **fail** or **unknown** (the listing doesn't say); unknown is never silently counted as a pass. Raw numbers: [eval/results/constraints_v2.json](eval/results/constraints_v2.json).

| System | Strict sat@5 | Lenient sat@5 | Unknown@5 | Success@5 | Success + relevant@5 | Top-1 violation |
|---|---|---|---|---|---|---|
| A: keyword (BM25) | 31.0% | 61.2% | 30.2% | 51.3% | 45.8% | 39.3% |
| B: Shopify Catalog, raw query | 26.1% | 58.7% | 32.6% | 44.7% | 40.6% | 40.3% |
| **C: AgentShelf (Catalog+ v3)** | **43.4%** | **83.7%** | 40.3% | **62.0%** | **58.3%** | **13.7%** |

- **Strict** counts unknown as not met; **lenient** counts it as met. **Success@5**: at least one top-5 result passes every check. **Success + relevant** also requires that result to be judged relevant (starter-60 only). **Top-1 violation**: the first result breaks a stated constraint.
- **C vs B (paired, 95% bootstrap CI):** strict +17.3 pp [14.0, 20.7], success +17.3 pp [13.0, 22.0], top-1 violations −26.7 pp [−32.7, −21.0].
- **C vs A:** strict +12.4 pp [9.3, 15.6], success +10.7 pp [7.0, 14.7], top-1 violations −25.7 pp [−31.3, −20.0].
- **Unknown is high for every system (30–40%):** many listings don't state colour, material or sizes, so part of every strict score is "can't tell", not "wrong". C has the most unknowns because it pushes known failures out of the top 5.
- The first version of C (v1) reached 52.3% success@5 on this grader; its own filter had claimed 73.1%, which overstated its advantage.

**NDCG@10 by language, 60-query dev set, first version of C (v1)** (kept for comparison; v3 was tuned on this set, so its dev numbers are not reported as results):

| | English | Mandarin | Cantonese | Mixed |
|---|---|---|---|---|
| B (Catalog) | 0.815 | 0.712 | 0.604 | 0.737 |
| C v1 (AgentShelf) | 0.760 | 0.847 | **0.888** | 0.821 |

- On the dev set, v1's biggest effect was on Cantonese (+0.28 NDCG@10 over both baselines, p = 0.009, n = 10). On the locked test set, the current v3 ties B on Cantonese and wins on Mandarin and mixed (see the headline table).
- On English, v1 was slightly worse than both baselines (not significant).
- Most of v1's gain came from the intent layer and constraint checks, not re-ranking: in an ablation, re-ranking alone slightly lowered constraint satisfaction (56.8% vs 59.1%).

Full tables, significance tests and caveats are in [eval/RESULTS.md](eval/RESULTS.md).

### What we found about the Catalog
- Asking for CAD is only a hint: results come back in USD, HKD, MYR, GBP and other currencies.
- The price filter is applied in USD, so items over a CAD budget still come back. AgentShelf checks prices itself after converting to CAD, using Bank of Canada rates.
- Searching for 黑色波鞋 ("black sneakers" in Cantonese) returns formal shoes and heels; AgentShelf's intent layer fixes this.

### Scale test (1M vectors, CPU laptop)
FAISS HNSW (M=32) on 146,702 real Amazon Berkeley Objects products plus 853,298 clearly labelled synthetic variants, using multilingual-e5-small embeddings:
- **147k real products:** text-query recall@10 is **0.967** (ef=256).
- **1M vectors:** recall@10 is **0.923**, with search latency p50 1.2 ms / p95 1.7 ms.
- **Throughput:** about 10,400 QPS with 8 clients.

Details and limits are in [scale/RESULTS.md](scale/RESULTS.md).

### Intent parser (rules backend, 300 queries)
Micro F1 is **0.84** overall (en 0.85 / zh 0.80 / yue 0.85 / mixed 0.87). Price and currency extraction scores 1.00. The weak fields are style, must-have and category.

## Final test pass (2026-11-30)

Run before publishing: 169 unit tests plus the Shop MCP smoke test, the 300-query intent eval (unchanged: micro F1 0.84), live Cantonese, English and mixed searches through `pipeline.query`, and the `/`, `/search`, `/benchmark` and `/agent` pages. Bugs found and fixed:

* **Cantonese prices were missed in two common phrasings.** "100蚊加幣以下" (two stacked units: "100 bucks, Canadian, or less") and "低過100蚊" ("lower than 100 bucks") gave no price limit. The price grammar now allows two stacked currency units and the 低過 / 少過 / 唔貴過 comparatives. The intent eval is unchanged (price F1 was already 1.00 on the 300 queries, which don't use these forms).
* **The live-search CLI misread flags and broke Chinese output on Windows.** `python -m pipeline.query --help` ran a product search for "help", output piped on Windows was cp1252 (Chinese text broke), and a request typed in the UI as `--serve` would have started a server process. The CLI now handles `-h/--help`, always writes UTF-8, and takes the request after `--`, which the UI uses.
* **The UI's headline numbers were out of date.** The home page showed the dev-set numbers of the first version of C (NDCG@10 0.821 vs 0.732), although `data/runs/C.jsonl` now holds Catalog+ v3; on the locked test set v1 scores only 0.462. The headline now reads the locked test results (C 0.873 vs B 0.787, success@5 91.7% vs 83.3%), and the dev-set table is labelled as v1.
* **Shared search links with free text failed.** `/search?q=<text>` only accepted benchmark ids and showed a 404 error otherwise; any other text now runs as a live search.

## Honest caveats
- **The relevance labels were generated by an LLM (Claude),** judging blind to which system returned each item. A 20% human audit is pending: see `data/audit_sample.jsonl` and `eval/kappa.py`.
- **v1 constraint satisfaction favoured C,** because C's last stage used the same checker that graded it. The v2 grader (`eval/grader.py`) is separate, but it follows similar rules, so some shared bias may remain; the human audit is the real check.
- **The re-ranker is a smaller multilingual MiniLM cross-encoder,** because bge-reranker-v2-m3 was too slow on CPU. Switch with `--reranker BAAI/bge-reranker-v2-m3`.
- **The scale test uses FAISS, not pgvector** (Docker wasn't available), so the timings leave out database and network overhead.
- **The Chinese and Cantonese queries still need a native-speaker review:** see `data/REVIEW_GUIDE.md`.

## Layout
| Folder | Contents |
|---|---|
| `shop/` | Shop MCP client (stateless spec 2026-07-28), disk cache, batch fetch |
| `intent/` | Intent schema, rules and LLM parsers, Catalog query normalizer, constraint checker |
| `data/` | Queries, gold intents, relevance judgments, labelling rubric, `runs/` (candidates and A/B/C rankings) |
| `pipeline/` | Currency conversion to CAD, fetch, the three systems, `run_all.py` |
| `rank/` | Cross-encoder re-ranker, constraint stage, session re-ranking |
| `baseline/` | BM25 |
| `eval/` | Intent F1, the relevance benchmark (ranx), kappa |
| `scale/` | ABO embedding and HNSW recall/latency benchmark |
| `ui/` | Next.js demo: `/search`, `/benchmark`, `/agent` |

## Run
```
python -m pip install -r requirements.txt
python -m pytest intent/tests pipeline/tests rank/tests eval/tests   # 169 tests
python -m pytest shop/test_smoke.py                                  # live Shop MCP smoke test
python -m pipeline.run_all --skip-fetch      # rebuild A/B/C from cached candidates
python eval/benchmark.py                      # relevance metrics
cd ui && npm install && npm run build && npm start
```

**Live search for any typed request.** `python -m pipeline.query "<request>"` runs A/B/C live against Shopify's Catalog (Shop MCP), using the same code as the benchmark, and prints JSON. The UI's `/search` and `/agent` call it for any text that isn't a benchmark query, and label the results **live**. For a responsive demo, keep the re-ranker loaded in a second terminal:

```
python -m pipeline.query --serve      # warm model on 127.0.0.1:8770; pipeline.query uses it when running
python -m pipeline.query -- "黑色波鞋 100蚊加幣以下"
```

*Independent portfolio project. Not affiliated with or endorsed by Shopify. Product data shown comes from Shopify's public Catalog through Shop MCP and belongs to the respective merchants.*
