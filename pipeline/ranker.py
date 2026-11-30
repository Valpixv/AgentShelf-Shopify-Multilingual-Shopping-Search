"""Catalog+ v3 ranker (Phases 1-4): Shopify Catalog results, merged and re-scored.

Inputs per request (all from Shopify's Catalog via Shop MCP):
  B  search for the shopper's exact words
  I  search for AgentShelf's short intent query, with the CAD price filter
  R  search for the full English rewrite (non-English requests only; intent/translate.py)
Signals over the merged pool:
  T  BM25 of the English rewrite against each listing (lets Chinese requests match English text)
  E  multilingual-e5-small cosine between the original request and each listing (meaning,
     across languages)
Score = weighted reciprocal-rank fusion of the B / I / R / T / E orderings (k = 60), then a
constraint penalty from the parsed intent: verified failures (over budget, another colour
named, excluded material present) lose `fail_penalty` (inf = move below every non-failure).
Weights differ for English vs non-English requests and were chosen on the dev queries only.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from baseline.bm25 import bm25_scores
from rank.constraints import constraint_partition

from .common import rerank_text

K = 60
EMB_MODEL = "intfloat/multilingual-e5-small"
EMB_CACHE = Path(__file__).resolve().parents[1] / ".cache" / "emb"


@dataclass
class Weights:
    B: float = 1.0
    I: float = 0.6
    R: float = 0.0
    T: float = 0.4
    E: float = 0.0
    fail_penalty: float = math.inf

    def as_dict(self) -> dict:
        return {k: (None if v == math.inf else v) for k, v in self.__dict__.items()}


@dataclass
class RankerConfig:
    en: Weights = field(default_factory=Weights)
    non_en: Weights = field(default_factory=lambda: Weights(B=0.6, I=1.0, R=0.0, T=0.4, E=0.0))


# --------------------------------------------------------------------------- embeddings


class Embedder:
    """multilingual-e5-small with an on-disk cache of passage vectors keyed by product id."""

    def __init__(self) -> None:
        self._model = None
        EMB_CACHE.mkdir(parents=True, exist_ok=True)
        self.ids_path, self.vec_path = EMB_CACHE / "e5s_ids.json", EMB_CACHE / "e5s_vecs.npy"
        self.index: dict[str, int] = {}
        self.vecs = np.zeros((0, 384), dtype=np.float32)
        if self.ids_path.exists() and self.vec_path.exists():
            ids = json.loads(self.ids_path.read_text())
            self.vecs = np.load(self.vec_path)
            self.index = {p: i for i, p in enumerate(ids)}

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(EMB_MODEL, device="cpu")
        return self._model

    def passages(self, cands: list[dict], save: bool = True) -> np.ndarray:
        missing = [c for c in cands if c["product_id"] not in self.index]
        if missing:
            v = self.model.encode(["passage: " + rerank_text(c, 400) for c in missing], batch_size=64,
                                  normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
            start = len(self.index)
            for j, c in enumerate(missing):
                self.index[c["product_id"]] = start + j
            self.vecs = np.vstack([self.vecs, v]) if len(self.vecs) else v
            if save:
                self.save()
        return self.vecs[[self.index[c["product_id"]] for c in cands]]

    def query(self, text: str) -> np.ndarray:
        return self.model.encode(["query: " + text], normalize_embeddings=True, show_progress_bar=False)[0]

    def save(self) -> None:
        ids = sorted(self.index, key=self.index.get)
        self.ids_path.write_text(json.dumps(ids))
        np.save(self.vec_path, self.vecs)


# --------------------------------------------------------------------------- ranking


def merge_pool(*lists: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for lst in lists:
        for c in lst:
            seen.setdefault(c["product_id"], c)
    return list(seen.values())


def rank(text: str, rewrite: str, lists: dict[str, list[dict]], intent: dict | None, w: Weights,
         embedder: Embedder | None = None, qvec: np.ndarray | None = None) -> tuple[list[dict], list[str]]:
    """Returns (ranked candidates, constraint status per candidate in that order)."""
    pool = merge_pool(*(lists.get(k, []) for k in ("B", "I", "R")))
    if not pool:
        return [], []
    orders: dict[str, list[str]] = {k: [c["product_id"] for c in lists.get(k, [])] for k in ("B", "I", "R")}
    docs = [rerank_text(c) for c in pool]
    if w.T:
        sc = bm25_scores(rewrite, docs)
        orders["T"] = [pool[i]["product_id"] for i in sorted(range(len(pool)), key=lambda i: (-sc[i], i)) if sc[i] > 0]
    if w.E and embedder is not None:
        qv = qvec if qvec is not None else embedder.query(text)
        sims = embedder.passages(pool) @ qv
        orders["E"] = [pool[i]["product_id"] for i in np.argsort(-sims, kind="stable")]
    score: dict[str, float] = {c["product_id"]: 0.0 for c in pool}
    for name, ids in orders.items():
        wt = getattr(w, name)
        if wt:
            for r, pid in enumerate(ids, 1):
                score[pid] += wt / (K + r)
    by_id = {c["product_id"]: c for c in pool}
    order = sorted(score, key=lambda p: (-score[p], p))
    status = {p: "pass" for p in order}
    if intent is not None and w.fail_penalty:
        _, st = constraint_partition([by_id[p] for p in order], intent)
        status = dict(zip(order, st))
        if w.fail_penalty == math.inf:
            order = [p for p in order if status[p] != "fail"] + [p for p in order if status[p] == "fail"]
        else:
            order = sorted(order, key=lambda p: (-(score[p] - (w.fail_penalty / K if status[p] == "fail" else 0.0)), p))
    return [by_id[p] | {"_score": score[p]} for p in order], [status[p] for p in order]
