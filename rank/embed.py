"""Dense product/query embeddings for session personalization.

Default: ``sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`` (384-d, 50+
languages incl. zh), the multilingual MiniLM family of the cross-encoder actually used in
system C (``cross-encoder/mmarco-mMiniLMv2-L12-H384-v1``); fast enough on CPU for a UI.
For the planned BGE stack (bge-reranker-v2-m3) use ``BAAI/bge-m3`` dense vectors via env
``AGENTSHELF_EMBEDDER=BAAI/bge-m3``. Vectors are L2-normalized and cached (rounded to 5
decimals) in ``.cache/rank/embed-<model>.jsonl``.
"""

from __future__ import annotations

import os

import numpy as np

from .cache import ScoreCache, key

DEFAULT_MODEL = os.environ.get("AGENTSHELF_EMBEDDER", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


class Embedder:
    def __init__(self, model_name: str = DEFAULT_MODEL, max_length: int = 512, batch_size: int = 16) -> None:
        self.model_name = model_name
        self.max_length = max_length
        self.batch_size = batch_size
        self.cache = ScoreCache(f"embed-{model_name}-L{max_length}")
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device="cpu")
            self._model.max_seq_length = self.max_length
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        keys = [key(self.model_name, t) for t in texts]
        missing = [i for i, k in enumerate(keys) if self.cache.get(k) is None]
        if missing:
            vecs = self.model.encode([texts[i] for i in missing], batch_size=self.batch_size,
                                     normalize_embeddings=True, show_progress_bar=False)
            self.cache.put_many({keys[i]: [round(float(x), 5) for x in v] for i, v in zip(missing, vecs)})
        return np.asarray([self.cache.get(k) for k in keys], dtype=np.float32)
