"""Rerank retrieved passages with a local question-passage model."""

from collections.abc import Sequence
from math import isfinite

from sentence_transformers import CrossEncoder

from teachme.vector_search import SearchHit

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANK_CANDIDATES = 20


def rerank_passages(
    question: str, passages: Sequence[SearchHit], model: CrossEncoder
) -> list[SearchHit]:
    """Score each question-passage pair and sort by descending relevance."""
    if not passages:
        return []

    pairs = [(question, passage["text"]) for passage in passages]
    scores = model.predict(pairs, show_progress_bar=False)
    reranked: list[SearchHit] = []
    for passage, score in zip(passages, scores, strict=True):
        relevance = float(score)
        if not isfinite(relevance):
            raise RuntimeError("The reranker returned a non-finite relevance score.")
        reranked.append({**passage, "score": relevance})
    return sorted(reranked, key=lambda hit: hit["score"], reverse=True)
