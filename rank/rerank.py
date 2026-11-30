"""Cross-encoder re-ranking (system C, stage 2).

Planned model: ``BAAI/bge-reranker-v2-m3`` (multilingual XLM-RoBERTa-large cross-encoder,
568M params). It installs and runs on Python 3.14 / torch 2.15 CPU, but on the dev
laptop (Ryzen 7 5850U, no GPU, CPU shared with other jobs) it measured ~2.2 s per
(query, doc) pair on real candidates (mean 183 tokens): ~4.6 h for 300 x 25 pairs.

Model actually used for the committed runs (``DEFAULT_MODEL``):
``cross-encoder/mmarco-mMiniLMv2-L12-H384-v1``, a multilingual MiniLM-v2 cross-encoder
(12 layers, H=384, ~118M params) trained on mMARCO (14 languages incl. Chinese);
~0.5 s/pair on the same loaded CPU; ``max_length=256``.

Scores are what ``CrossEncoder.predict`` returns with the model's default activation
(raw logit for mMiniLM; sigmoid for bge-reranker). Higher = more relevant. Every
(model, query, doc) score is cached in ``.cache/rank/`` so re-runs only score new pairs.
Use bge with ``python -m pipeline.run_all --reranker BAAI/bge-reranker-v2-m3`` or env
``AGENTSHELF_RERANKER``.
"""

from __future__ import annotations

import os
import time

from .cache import ScoreCache, key

PREFERRED_MODEL = "BAAI/bge-reranker-v2-m3"
FALLBACK_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
DEFAULT_MODEL = os.environ.get("AGENTSHELF_RERANKER", FALLBACK_MODEL)
MAX_LENGTH = 256


class Reranker:
    def __init__(self, model_name: str = DEFAULT_MODEL, max_length: int = MAX_LENGTH, batch_size: int = 16) -> None:
        self.model_name = model_name
        self.max_length = max_length
        self.batch_size = batch_size
        self.cache = ScoreCache(f"rerank-{model_name}-L{max_length}")
        self._model = None
        self.load_ms: float | None = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            t0 = time.perf_counter()
            self._model = CrossEncoder(self.model_name, max_length=self.max_length, device="cpu")
            self._model.predict([("warm up", "warm up the model")], show_progress_bar=False)  # first call is slow
            self.load_ms = (time.perf_counter() - t0) * 1000
        return self._model

    def score(self, query: str, docs: list[str]) -> tuple[list[float], dict]:
        """Scores for (query, doc) pairs. Returns (scores, info) with info = {cached, computed, model_ms}."""
        keys = [key(self.model_name, query, d) for d in docs]
        missing = [i for i, k in enumerate(keys) if self.cache.get(k) is None]
        model_ms = 0.0
        if missing:
            model = self.model  # load outside the timed block
            t0 = time.perf_counter()
            raw = model.predict([(query, docs[i]) for i in missing], batch_size=self.batch_size,
                                     show_progress_bar=False)
            model_ms = (time.perf_counter() - t0) * 1000
            self.cache.put_many({keys[i]: float(s) for i, s in zip(missing, raw)})
        scores = [float(self.cache.get(k)) for k in keys]
        return scores, {"cached": len(docs) - len(missing), "computed": len(missing), "model_ms": round(model_ms, 1)}
