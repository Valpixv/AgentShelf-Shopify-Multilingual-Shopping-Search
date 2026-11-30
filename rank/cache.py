"""Tiny append-only JSONL score cache (one file per model), keyed by sha256 of the inputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "rank"


def key(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


class ScoreCache:
    def __init__(self, name: str, directory: Path | None = None) -> None:
        d = directory or CACHE_DIR
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / (name.replace("/", "__") + ".jsonl")
        self.data: dict[str, Any] = {}
        if self.path.exists():
            with self.path.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                        self.data[r["k"]] = r["v"]
                    except (json.JSONDecodeError, KeyError):
                        continue  # tolerate a torn last line

    def get(self, k: str) -> Any:
        return self.data.get(k)

    def put_many(self, items: dict[str, Any]) -> None:
        if not items:
            return
        self.data.update(items)
        with self.path.open("a", encoding="utf-8") as f:
            for k, v in items.items():
                f.write(json.dumps({"k": k, "v": v}) + "\n")
