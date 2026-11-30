# ui/: AgentShelf demo web app

Next.js 16 (App Router, TypeScript) + Tailwind 4 + shadcn/ui. Four pages:

| Page | What it shows |
|---|---|
| `/` | Pitch, headline numbers (read from the benchmark file), links |
| `/search` | Pick a benchmark query (filter by language / tag) or type one. Parsed intent JSON (with gold-label comparison), then systems A (keyword), B (Shop Catalog raw), C (AgentShelf) side by side with pass/fail constraint badges |
| `/benchmark` | Metric matrix (system × language), a sortable table with every metric, and a per-query table. Click a query to see the three lists |
| `/agent` | Chat demo: message → intent → search → results → "add to cart". **Play Cantonese demo** runs `我想要一對黑色波鞋，一百蚊以下，唔要皮` then `加 8 號入購物車`. It never calls checkout |

## Run

```bash
cd agentshelf/ui
npm install
npm run dev          # http://localhost:3000
# or
npm run build && npm run start
npm run lint
```

Python is needed only for typed queries (`python -m intent.parse`, and later `python -m pipeline.query`). Use the same interpreter and requirements as the rest of `agentshelf/`.

## Environment variables (all optional)

| Var | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `../data` | Where `queries.jsonl` and `runs/{A,B,C}.jsonl` live |
| `AGENTSHELF_ROOT` | parent of `DATA_DIR` | Working dir for `python -m ...`. `eval/results/benchmark.json` is read from here |
| `PYTHON` | `python` (Windows) / `python3` | Interpreter for the subprocess calls |
| `PIPELINE_TIMEOUT_MS` | `90000` | Timeout for `python -m pipeline.query` |
| `AGENTSHELF_ENABLE_CART` | unset | Set to `1` to let `/api/cart` call `python -m shop.cart` (not built yet). Otherwise the cart is a stub that returns `demo: cart not created` and shows the `create_cart` arguments it would have sent |

## Data: real files first, fixtures as fallback

Each API route reads the real pipeline output first and falls back to `ui/fixtures/` (same format). Badges in the UI show which one you are looking at (`pipeline data` / `fixture` / `live`).

| Data | Real path | Fixture |
|---|---|---|
| Queries + gold intents | `data/queries.jsonl` (300) | `fixtures/queries.jsonl` (28 + the agent demo query) |
| Ranked runs | `data/runs/{A,B,C}.jsonl` | `fixtures/runs/{A,B,C}.jsonl` |
| Constraint report | `data/runs/constraint_report.json` | `fixtures/constraint_report.json` |
| Benchmark metrics | `eval/results/benchmark.json` | `fixtures/benchmark.json` |

Runs are merged per system: real rows override fixture rows with the same `id`, so the scripted agent query (`demo_agent`) keeps working after the real runs land.

**Fixtures are built from real data.** `python ui/scripts/build_fixtures.py` (run from `agentshelf/`) takes 28 queries from `data/queries.jsonl` (7 per language) plus the agent demo query. B = live `search_catalog(raw text)`. C = `intent.parse` → `to_catalog_query` → `search_catalog` with a price filter → `satisfies()` constraint filter (no cross-encoder). A = token-overlap ranking over the pooled B+C candidates, a stand-in for BM25. Prices are converted to CAD with a static FX table. Only constraint-sat@5 and latency are computed because no relevance labels exist yet.

### Formats the UI accepts
- Run row: `{"id","system","ranked":[{"product_id","title","price","currency","price_cad","url","image_url","shop","score"}],"latency_ms":{...}}`. Optional extras it uses: `intent` (on C rows), `catalog_query`, and per item `constraints:{ok,reasons[]}`, `relevance` (0–3, coloured stripe), `variant_id` and `shop_domain` (needed for add-to-cart). Without `constraints`, a TypeScript copy of `intent/normalize.py::satisfies` checks title and CAD price.
- `benchmark.json`: either `{"rows":[{"system","language", <metric>: number, ...}]}`, or nested `{system: {language: {metric: value}}}`, or `{system: {metric: {language: value}}}`. Each can sit at the top level or under `results` / `metrics` / `systems`. Every numeric metric found becomes a column. `ndcg@10`, `recall@10`, `mrr`, `constraint_sat@5`, `latency_p50_ms`, `latency_p95_ms` and `cost_per_1k_usd` get friendly labels and sit first. Lower is better for latency and cost.
- `python -m pipeline.query "<text>"` should print JSON: `{"intent": {...}, "results": {"A": <run row or ranked list>, "B": ..., "C": ...}}`. A JSON array of run rows, or JSONL with one row per system, also works.

### Typed queries (`POST /api/search`, `POST /api/agent`)
1. If the text exactly matches a precomputed query, the stored results are used.
2. Otherwise, if `pipeline/query.py` exists, `python -m pipeline.query` runs (argv array, no shell) and its results are shown as **live**.
3. If not, `python -m intent.parse` parses the intent live and the precomputed results of the **nearest** benchmark query are shown, with a note saying so.

## Safety
`/api/cart` can only lead to `create_cart`. Nothing in the UI or the API calls `create_checkout`, `complete_checkout` or any payment tool. `shop/client.py` blocks them too.
