"""Click-based session re-ranking.

    score = alpha * relevance + (1 - alpha) * cos(product_embedding, mean(clicked_embeddings))

Both terms are min-max normalized to [0, 1] over the current result list first, so
``alpha`` means the same thing whatever the scale of the relevance scores (cross-encoder
logits, BM25, Catalog rank). Embeddings come from ``rank.embed.Embedder`` (multilingual
MiniLM by default, matching the cross-encoder family used in C; BGE-M3 optional) or any
dict of vectors.
With no clicks the relevance order is returned unchanged.
"""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np


def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = float(np.min(x)), float(np.max(x))
    if hi - lo < 1e-12:
        return np.zeros_like(x) if hi == lo == 0 else np.ones_like(x)
    return (x - lo) / (hi - lo)


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n == 0, 1.0, n)


def session_vector(clicked: Sequence[str], embeddings: Mapping[str, Sequence[float]]) -> np.ndarray | None:
    """Mean of the clicked products' (unit) embeddings, or None if none are known."""
    vecs = [np.asarray(embeddings[c], dtype=np.float64) for c in clicked if c in embeddings]
    if not vecs:
        return None
    return _unit(np.mean(_unit(np.stack(vecs)), axis=0))


def session_rerank(items: Sequence[dict], embeddings: Mapping[str, Sequence[float]], clicked: Sequence[str],
                   alpha: float = 0.7, *, id_key: str = "product_id", score_key: str = "score",
                   exclude_clicked: bool = False) -> list[dict]:
    """Re-rank ``items`` (dicts with an id and a relevance score) given clicked ids.

    Returns new dicts sorted by the blended score, each with ``relevance`` (original
    score), ``session_sim`` (raw cosine, None if no embedding) and ``score`` (blended).
    Items without an embedding get the lowest similarity in the list.
    """
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be in [0, 1]")
    items = [i for i in items if not (exclude_clicked and i.get(id_key) in set(clicked))]
    if not items:
        return []
    rel = np.asarray([float(i.get(score_key) or 0.0) for i in items])
    sv = session_vector(clicked, embeddings)
    if sv is None:
        return [dict(i, relevance=i.get(score_key), session_sim=None) for i in items]
    sims: list[float | None] = []
    for i in items:
        e = embeddings.get(i.get(id_key))
        sims.append(None if e is None else float(_unit(np.asarray(e, dtype=np.float64)) @ sv))
    known = [s for s in sims if s is not None]
    floor = min(known) if known else 0.0
    sim_arr = np.asarray([floor if s is None else s for s in sims])
    blended = alpha * _minmax(rel) + (1 - alpha) * _minmax(sim_arr)
    order = sorted(range(len(items)), key=lambda k: (-blended[k], k))
    return [dict(items[k], relevance=items[k].get(score_key), session_sim=sims[k],
                 score=round(float(blended[k]), 6)) for k in order]


def session_rerank_texts(items: Sequence[dict], texts: Mapping[str, str], clicked: Sequence[str],
                         alpha: float = 0.7, embedder=None, **kw) -> list[dict]:
    """Convenience wrapper: embed ``texts`` ({product_id: text}) with ``Embedder``, then re-rank."""
    if embedder is None:
        from .embed import Embedder
        embedder = Embedder()
    ids = list(texts)
    vecs = embedder.encode([texts[i] for i in ids])
    return session_rerank(items, dict(zip(ids, vecs)), clicked, alpha, **kw)
