"""Disk cache + rate limiter for Shop MCP calls.

Every tool response is stored as JSON under ``agentshelf/.cache/shop/`` keyed by
``sha256(tool + canonical-JSON(args))``. Re-running an eval therefore hits the
network only for new (tool, args) pairs: results are reproducible and we stay
polite to a free, unauthenticated endpoint.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

# agentshelf/.cache/shop  (this file lives in agentshelf/shop/)
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "shop"


def cache_key(tool: str, args: dict[str, Any]) -> str:
    """Stable key: sha256 over the tool name and canonical (sorted, compact) JSON args."""
    payload = json.dumps({"tool": tool, "args": args}, sort_keys=True,
                         separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class DiskCache:
    """One JSON file per (tool, args): ``<dir>/<key[:2]>/<key>.json``."""

    def __init__(self, directory: str | os.PathLike[str] | None = None) -> None:
        self.dir = Path(directory) if directory else DEFAULT_CACHE_DIR

    def _path(self, key: str) -> Path:
        return self.dir / key[:2] / f"{key}.json"

    def get(self, tool: str, args: dict[str, Any]) -> Any | None:
        path = self._path(cache_key(tool, args))
        try:
            with path.open(encoding="utf-8") as f:
                return json.load(f)["response"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            return None

    def set(self, tool: str, args: dict[str, Any], response: Any) -> Path:
        key = cache_key(tool, args)
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"tool": tool, "args": args, "fetched_at": time.time(), "response": response}
        # Atomic write so an interrupted run never leaves a half-written entry.
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
        os.replace(tmp, path)
        return path


class RateLimiter:
    """Async limiter: at most one call per ``min_interval`` seconds (default 1 req/s)."""

    def __init__(self, min_interval: float = 1.0) -> None:
        self.min_interval = min_interval
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._last = time.monotonic()
