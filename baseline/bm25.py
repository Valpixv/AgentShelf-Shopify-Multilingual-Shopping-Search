"""System A: keyword baseline. BM25 (``bm25s``) over a per-query candidate pool.

The pool is the union of the B and C Catalog candidates for that query (we have no
offline catalog of our own for live Shop results), the query is the raw text, and
documents are title + description + top features. Chinese runs are segmented with
``jieba`` (search mode); Latin runs are lower-cased word tokens. So A answers: "if
you only had keyword matching over the same products, how would you order them?"
"""

from __future__ import annotations

import logging
import re

import bm25s
import jieba

jieba.setLogLevel(logging.WARNING)

_CJK = re.compile(r"[㐀-鿿豈-﫿]+")
_TOKEN = re.compile(r"[㐀-鿿豈-﫿]+|[a-z0-9]+(?:['\-][a-z0-9]+)*")
_STOP = {"a", "an", "the", "for", "and", "or", "of", "with", "in", "on", "to", "under", "below", "less", "than",
         "my", "i", "want", "need", "some", "is", "are", "be", "that", "this", "it", "s",
         "的", "嘅", "我", "想", "要", "买", "買", "啲", "一", "个", "個", "件", "對", "对", "條", "条", "以下", "唔"}


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for tok in _TOKEN.findall((text or "").lower()):
        if _CJK.fullmatch(tok):
            out.extend(t for t in jieba.lcut_for_search(tok) if t.strip())
        else:
            out.append(tok)
    return [t for t in out if t not in _STOP]


def bm25_scores(query: str, docs: list[str], k1: float = 1.2, b: float = 0.75) -> list[float]:
    """BM25 score of ``query`` against each doc (the pool is its own corpus for IDF)."""
    if not docs:
        return []
    corpus = [tokenize(d) or ["<empty>"] for d in docs]
    q = tokenize(query)
    retriever = bm25s.BM25(k1=k1, b=b)
    retriever.index(corpus, show_progress=False)
    vocab = retriever.vocab_dict
    q_ids = [t for t in q if t in vocab]
    if not q_ids:
        return [0.0] * len(docs)
    return [float(x) for x in retriever.get_scores(q_ids)]
