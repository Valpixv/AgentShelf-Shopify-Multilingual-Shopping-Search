"""Async client for Shopify's official Shop MCP server (https://mcp.shop.com/).

Transport: the official ``mcp`` Python SDK (>= 2.x) over Streamable HTTP. The
server only speaks MCP spec ``2026-07-28`` (stateless: no ``initialize``
handshake; protocol version and client capabilities travel in each request's
``_meta`` plus ``MCP-Protocol-Version`` / ``Mcp-Method`` headers). The SDK's
high-level ``mcp.client.client.Client`` handles that via ``server/discover``.
The legacy ``ClientSession.initialize()`` path fails with
``-32022 Unsupported protocol version``.

No API key or agent profile is needed for catalog search: per shop.dev, Shop
MCP attaches its own agent profile when it calls the Catalog and merchants.

Argument shapes (from the live ``tools/list``, see ``tools_snapshot.json``)::

    search_catalog  {catalog: {query?, like?, context?, filters?, pagination?, catalog_id?, signals?}}
    get_product     {catalog: {id, selected?, preferences?, context?, filters?}}
    lookup_catalog  {catalog: {ids: [...], context?, filters?}}
    create_cart     {shop, cart: {line_items: [{item: {id: variant_gid}, quantity}], context?, buyer?}}

Amounts (``filters.price``, every returned ``price.amount``) are ISO 4217
*minor units* (CAD 80.00 -> 8000).

This module never calls checkout tools (create/update/complete_checkout).
"""

from __future__ import annotations

import json
from contextlib import AsyncExitStack
from dataclasses import asdict, dataclass, field
from typing import Any

from .cache import DiskCache, RateLimiter

SHOP_MCP_URL = "https://mcp.shop.com/"
SHOP_MCP_PROTOCOL = "2026-07-28"

# Tools this client is allowed to call. Checkout / payment / account tools are
# deliberately excluded so an eval run can never place or prepare an order.
_ALLOWED_TOOLS = {"search_catalog", "lookup_catalog", "get_product", "create_cart", "get_cart"}
# Tools whose responses are safe to cache (read-only per the server's annotations).
_CACHEABLE_TOOLS = {"search_catalog", "lookup_catalog", "get_product"}

# ISO 4217 exponents that differ from 2.
_CURRENCY_EXPONENT = {"JPY": 0, "KRW": 0, "VND": 0, "CLP": 0, "ISK": 0, "HUF": 2,
                      "KWD": 3, "BHD": 3, "JOD": 3, "OMR": 3, "TND": 3}


def to_minor(amount: float, currency: str) -> int:
    return int(round(amount * 10 ** _CURRENCY_EXPONENT.get(currency.upper(), 2)))


def from_minor(amount: int | None, currency: str | None) -> float | None:
    if amount is None:
        return None
    return amount / 10 ** _CURRENCY_EXPONENT.get((currency or "").upper(), 2)


class ShopToolError(RuntimeError):
    """The server returned ``isError: true``. ``.result`` holds the full result."""

    def __init__(self, tool: str, result: dict[str, Any]):
        self.tool = tool
        self.result = result
        text = " ".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        super().__init__(f"{tool} failed: {text[:500] or result}")


@dataclass
class Product:
    """Normalized view of one Catalog product (fields taken from its featured variant)."""

    id: str
    title: str
    description: str
    vendor: str | None          # seller (shop) name
    shop: str | None            # seller.domain, the `shop` arg for cart tools
    price: float | None         # major units, e.g. 110.0
    currency: str | None
    url: str | None
    image_url: str | None
    available: bool | None
    variant_id: str | None = None
    rating: float | None = None
    rating_count: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_ucp(cls, p: dict[str, Any]) -> "Product":
        variants = p.get("variants") or []
        v = variants[0] if variants else {}
        price = v.get("price") or (p.get("price_range") or {}).get("min") or {}
        seller = v.get("seller") or {}
        media = v.get("media") or p.get("media") or []
        image = next((m.get("url") for m in media if m.get("type") == "image"), None)
        desc = p.get("description") or {}
        if isinstance(desc, dict):
            desc = desc.get("plain") or desc.get("html") or ""
        rating = v.get("rating") or {}
        return cls(
            id=p.get("id", ""),
            title=p.get("title", ""),
            description=desc,
            vendor=seller.get("name"),
            shop=seller.get("domain"),
            price=from_minor(price.get("amount"), price.get("currency")),
            currency=price.get("currency"),
            url=v.get("url"),
            image_url=image,
            available=(v.get("availability") or {}).get("available"),
            variant_id=v.get("id"),
            rating=rating.get("value"),
            rating_count=rating.get("count"),
            raw=p,
        )

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        d = asdict(self)
        if not include_raw:
            d.pop("raw")
        return d


def parse_products(response: dict[str, Any]) -> list[Product]:
    """Products from a search_catalog / lookup_catalog response (get_product: wrap in [ ])."""
    if "products" in response:
        return [Product.from_ucp(p) for p in response["products"]]
    if "product" in response:
        return [Product.from_ucp(response["product"])]
    return []


def build_search_filters(currency: str, **filters: Any) -> dict[str, Any]:
    """Map friendly kwargs onto the Catalog ``filters`` object.

    Recognised: price_min / price_max (major units, in ``currency``), color, size,
    target_gender (str or list -> ``attributes``), ships_to (country code or dict),
    shops, categories, condition, available, rating_min. Anything else is passed
    through unchanged, so any field from the live schema can be used directly.
    """
    out: dict[str, Any] = {}
    attrs: list[dict[str, Any]] = []
    for key, name in (("color", "Color"), ("size", "Size"), ("target_gender", "Target gender")):
        val = filters.pop(key, None)
        if val:
            attrs.append({"name": name, "values": [val] if isinstance(val, str) else list(val)})
    if attrs:
        out["attributes"] = attrs
    pmin, pmax = filters.pop("price_min", None), filters.pop("price_max", None)
    if pmin is not None or pmax is not None:
        out["price"] = {k: to_minor(v, currency) for k, v in (("min", pmin), ("max", pmax)) if v is not None}
    ships_to = filters.pop("ships_to", None)
    if ships_to:
        out["ships_to"] = {"country": ships_to} if isinstance(ships_to, str) else ships_to
    rating_min = filters.pop("rating_min", None)
    if rating_min is not None:
        out["rating"] = {"variant": {"min": rating_min}}
    for key in ("shops", "categories", "condition"):
        val = filters.pop(key, None)
        if val:
            out[key] = [val] if isinstance(val, str) else list(val)
    out.update({k: v for k, v in filters.items() if v is not None})  # passthrough
    return out


class ShopClient:
    """Async Shop MCP client with a disk cache and a 1 req/s rate limit.

    Usage::

        async with ShopClient() as shop:
            resp = await shop.search_catalog("black sneakers", limit=5, price_max=150)
            for p in parse_products(resp): print(p.title, p.price, p.currency)

    The network connection is opened lazily, so a fully cached run makes no requests.
    """

    def __init__(self, url: str = SHOP_MCP_URL, *, cache_dir: str | None = None,
                 use_cache: bool = True, refresh: bool = False, min_interval: float = 1.0,
                 timeout: float = 60.0) -> None:
        self.url = url
        self.cache = DiskCache(cache_dir) if use_cache else None
        self.refresh = refresh
        self.limiter = RateLimiter(min_interval)
        self.timeout = timeout
        self._client: Any = None
        self._stack: AsyncExitStack | None = None
        self.stats = {"cache_hits": 0, "network_calls": 0}

    async def __aenter__(self) -> "ShopClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    async def close(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack, self._client = None, None

    async def _connect(self) -> Any:
        if self._client is None:
            from mcp.client.client import Client  # imported lazily: cache-only runs don't need it
            from mcp.types import Implementation

            self._stack = AsyncExitStack()
            client = Client(self.url, mode=SHOP_MCP_PROTOCOL, read_timeout_seconds=self.timeout,
                            client_info=Implementation(name="agentshelf", version="0.1.0"))
            self._client = await self._stack.enter_async_context(client)
        return self._client

    async def list_tools(self) -> list[dict[str, Any]]:
        client = await self._connect()
        await self.limiter.wait()
        result = await client.list_tools()
        return [t.model_dump(mode="json", exclude_none=True, by_alias=True) for t in result.tools]

    async def call_tool(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Call a tool and return its parsed document (``structuredContent``)."""
        if tool not in _ALLOWED_TOOLS:
            raise ValueError(f"tool {tool!r} is not allowed by this client")
        cacheable = self.cache is not None and tool in _CACHEABLE_TOOLS
        if cacheable and not self.refresh:
            hit = self.cache.get(tool, args)
            if hit is not None:
                self.stats["cache_hits"] += 1
                return hit
        client = await self._connect()
        await self.limiter.wait()
        self.stats["network_calls"] += 1
        result = (await client.call_tool(tool, args)).model_dump(mode="json", exclude_none=True, by_alias=True)
        if result.get("isError"):
            raise ShopToolError(tool, result)  # errors are never cached
        doc = result.get("structuredContent")
        if doc is None:  # fall back to the JSON text block the server also sends
            text = next((c["text"] for c in result.get("content", []) if c.get("type") == "text"), "{}")
            doc = json.loads(text)
        if cacheable:
            self.cache.set(tool, args, doc)
        return doc

    # ---- catalog ---------------------------------------------------------------

    async def search_catalog(self, query: str | None = None, country: str = "CA", currency: str = "CAD",
                             limit: int = 10, *, cursor: str | None = None, language: str | None = None,
                             intent: str | None = None, like: dict[str, Any] | None = None,
                             **filters: Any) -> dict[str, Any]:
        """Search the global Catalog. Returns the raw response dict:
        ``{ucp, products[], messages[], pagination{has_next_page,total_count,cursor}, next[]}``.

        ``country``/``currency`` go into ``context`` (soft hints: offers may still
        come back in another currency, e.g. USD). ``limit`` is 1..50.
        """
        if not query and not like:
            raise ValueError("search_catalog needs a query or a like reference")
        context: dict[str, Any] = {"address_country": country, "currency": currency}
        if language:
            context["language"] = language
        if intent:
            context["intent"] = intent
        catalog: dict[str, Any] = {"context": context,
                                   "pagination": {"limit": max(1, min(50, limit))}}
        if query:
            catalog["query"] = query
        if like:
            catalog["like"] = like
        if cursor:
            catalog["pagination"]["cursor"] = cursor
        f = build_search_filters(currency, **filters)
        if f:
            catalog["filters"] = f
        return await self.call_tool("search_catalog", {"catalog": catalog})

    async def search(self, query: str, **kwargs: Any) -> list[Product]:
        """Convenience: ``search_catalog`` parsed into ``Product`` objects."""
        return parse_products(await self.search_catalog(query, **kwargs))

    async def lookup_catalog(self, ids: list[str], country: str = "CA", currency: str = "CAD") -> dict[str, Any]:
        """Resolve 1-50 product IDs, URLs, GTINs or UPCs."""
        return await self.call_tool("lookup_catalog", {"catalog": {
            "ids": list(ids), "context": {"address_country": country, "currency": currency}}})

    async def get_product(self, id: str, selected: list[dict[str, str]] | None = None,
                          country: str = "CA", currency: str = "CAD") -> dict[str, Any]:
        """Full details for one product/variant GID. ``selected``: [{"name": "Shoe size", "label": "10 US"}]."""
        catalog: dict[str, Any] = {"id": id, "context": {"address_country": country, "currency": currency}}
        if selected:
            catalog["selected"] = selected
        return await self.call_tool("get_product", {"catalog": catalog})

    # ---- cart (thin wrappers; never called by tests or evals) ---------------------

    async def create_cart(self, shop: str, line_items: list[dict[str, Any]],
                          country: str = "CA", currency: str = "CAD") -> dict[str, Any]:
        """Create a cart at one merchant. ``shop`` = a product's ``seller.domain``;
        ``line_items`` = [{"item": {"id": variant_gid}, "quantity": 1}]. Does not order.
        Not cached (a cart is a write)."""
        return await self.call_tool("create_cart", {"shop": shop, "cart": {
            "line_items": line_items, "context": {"address_country": country, "currency": currency}}})

    async def get_cart(self, shop: str, id: str) -> dict[str, Any]:
        return await self.call_tool("get_cart", {"shop": shop, "id": id})
