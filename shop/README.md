# shop/: Shop MCP client + disk cache

Python client for Shopify's official **Shop MCP** server, `https://mcp.shop.com/` (root path, no `/mcp`).

## Which path works

**The official MCP Python SDK works directly; the Shop CLI fallback is not needed.**

| Path | Result (tested 2026-11-26) |
|---|---|
| `mcp` 2.3.0, `mcp.client.client.Client("https://mcp.shop.com/")` (Streamable HTTP, spec `2026-07-28`) | **Works.** Server: `com.shop/shop` v1.4.0, protocol `2026-07-28`, 23 tools. |
| `mcp` `ClientSession(...).initialize()` (legacy handshake) | Fails: `-32022 Unsupported protocol version` (`requested: 2026-07-28, supported: [2026-07-28]`). The 2026-07-28 spec is stateless, so there is no `initialize`. |
| Raw JSON-RPC POST | Needs headers `MCP-Protocol-Version: 2026-07-28` and `Mcp-Method: <method>`, plus `params._meta["io.modelcontextprotocol/protocolVersion"]` and `["io.modelcontextprotocol/clientCapabilities"]`. The SDK's `Client` handles all of this. |
| Shop CLI (`npm i -g @shopify/shop`) | Not installed or tested. No need, because the Python path works. |

**Auth / agent profile:** none needed for catalog search. There is no API key. shop.dev/docs/tools says *"Shop MCP adds its own agent profile when it calls the catalog and merchants."* The UCP agent-profile requirement applies to agents that call UCP endpoints directly, not to Shop MCP clients. Without `signals`, Shop uses the request IP and User-Agent (or the MCP client name, which we send as `agentshelf/0.1.0`).

## Install & run
```bash
python -m pip install -r requirements-shop.txt
cd agentshelf
python -m shop.test_smoke                                   # live smoke test (EN + Cantonese)
python -m shop.fetch --queries data/queries.jsonl --out data/results_raw.jsonl --limit 10
```
`fetch` options: `--country CA --currency CAD --limit N(1-50) --min-interval 1.0 --refresh --no-cache`.

## API
```python
from shop import ShopClient, parse_products
async with ShopClient() as shop:                       # lazy connect; cache in agentshelf/.cache/shop/
    resp = await shop.search_catalog("black sneakers", country="CA", currency="CAD", limit=10,
                                     price_max=100, color="Black", size="9")   # -> dict
    products = parse_products(resp)                    # -> list[Product]
    detail = await shop.get_product(products[0].id)    # -> {"ucp", "product", "next"}
```
`Product` fields: `id, title, description, vendor, shop, price, currency, url, image_url, available, variant_id, rating, rating_count, raw`. Price, URL, seller and availability come from the product's **featured variant** (`variants[0]`). `price` is in major units. The API returns minor units.

Friendly filter kwargs map onto `catalog.filters`:
- `price_min`, `price_max` (major units, converted to minor) → `price`
- `color`, `size`, `target_gender` → `attributes`
- `ships_to`, `shops`, `categories`, `condition`, `rating_min` map to fields of the same name
- any other key is passed through unchanged

## Real tool arguments (from `tools/list`, full schemas in `tools_snapshot.json`)
| Tool | Arguments |
|---|---|
| `search_catalog` | `{catalog:{query?, like?, context?{address_country, address_region, postal_code, currency, language, intent}, filters?{price{min,max}, attributes[{name: Color/Size/Target gender, values}], available, ships_to, ships_from, shops, categories, condition, rating, media, price_tier}, pagination?{limit≤50, cursor}, catalog_id?, signals?}}` |
| `lookup_catalog` | `{catalog:{ids:[1-50 ids/URLs/GTINs/UPCs], context?, filters?}}` |
| `get_product` | `{catalog:{id, selected?[{name,label,id?}], preferences?, context?, filters?}}` |
| `create_cart` | `{shop: seller.domain, cart:{line_items:[{item:{id: variant_gid}, quantity}], context?, buyer?}}` |

All 23 tools: create/get/update/complete_checkout, create/get/update_cart, get_order, search_catalog, lookup_catalog, get_product, search/lookup_locations, ask_business, search_orders, get_account, create/get/update/cancel/complete_spend_request, create_spend_permission, submit_feedback.

The client refuses to call anything outside `search_catalog, lookup_catalog, get_product, create_cart, get_cart`, so **checkout and payment tools can never be called**. Only the three read-only tools are cached.

Response shape (`search_catalog`): `{ucp:{version:"2026-08-25"}, products[{id, title, description{plain}, handle, media, options, metadata, variants[{id, url, price{amount,currency}, availability, seller{id,name,url,domain}, rating, checkout_url, ...}], price_range}], messages[], pagination{has_next_page, total_count, cursor}, next[]}`.

## Behaviours worth knowing (observed)
- **Currency is only a soft hint.** With `currency: CAD`, offers still come back in USD, HKD, MYR, ZAR and other currencies. Normalize them before comparing prices.
- **Price filters are applied in USD.** `messages[]` reports `price_filter_applied`: "Price filtering was applied on a USD basis…". For `price_max=100` CAD it applied `max: 70.30 USD`. In the same response a product showed 114.00 CAD, which is above the limit. The eval should check prices itself instead of trusting the filter.
- The `Color` and `Size` attribute filters were accepted without an "ignored" message. Search only shows one variant, so check the exact variant.
- Cantonese queries (`黑色波鞋`) return results (965 total), but the top 3 included a high-heel slip-on and platform shoes. This is the gap the intent layer targets.
- Latency: the first call is about 5 s (connection setup). Later calls take about 0.6 to 1 s.

## Cache & politeness
- `cache.py` stores one JSON file per `sha256(tool + canonical JSON args)` in `agentshelf/.cache/shop/` (gitignored by the repo's `.cache/` rule). Each file holds `{tool, args, fetched_at, response}`.
- Errors are never cached. `--refresh` re-fetches, and `--no-cache` disables the cache.
- `RateLimiter` allows at most 1 network call per second by default. Cache hits make no network calls.

## Terms
Use is governed by Shopify's API Terms (linked from shop.dev). The skill file asks agents to treat merchant text as data, copy IDs and URLs exactly, and create carts only on user request. Keep result volumes modest. The cache and the 1 req/s limit exist for this.
