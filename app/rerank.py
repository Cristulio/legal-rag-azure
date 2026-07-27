"""Pluggable second-stage reranker.

Default is a no-op: Azure's semantic ranker already provides L2 reranking. Swap in
Cohere / Voyage / a local cross-encoder to A/B a second stage. Select via the
``RERANKER`` env var (``none`` | ``voyage`` | ``cohere``).

See ``../docs/stack-choice.md`` for why reranking is the highest
leverage-per-effort add-on, and why it lives outside the index (no integration
friction). No network at import time.
"""
from __future__ import annotations

import os
from typing import Protocol, Sequence

from query import Hit


class Reranker(Protocol):
    def rerank(self, query: str, hits: Sequence[Hit], top: int) -> list[Hit]: ...


class NoOpReranker:
    """Pass-through - trust Azure's semantic ranker order."""

    def rerank(self, query: str, hits: Sequence[Hit], top: int) -> list[Hit]:
        return list(hits)[:top]


class VoyageReranker:
    """Voyage rerank-2.5. Requires VOYAGE_API_KEY and ``voyageai`` installed."""

    model = "rerank-2.5"

    def rerank(self, query: str, hits: Sequence[Hit], top: int) -> list[Hit]:
        import voyageai

        client = voyageai.Client(api_key=os.environ["VOYAGE_API_KEY"])
        docs = [h.content for h in hits]
        res = client.rerank(query, docs, model=self.model, top_k=top)
        return [hits[r.index] for r in res.results]


class CohereReranker:
    """Cohere rerank (API or Azure-hosted). Requires COHERE_API_KEY and ``cohere``."""

    model = "rerank-v3.5"

    def rerank(self, query: str, hits: Sequence[Hit], top: int) -> list[Hit]:
        import cohere

        client = cohere.Client(os.environ["COHERE_API_KEY"])
        docs = [h.content for h in hits]
        res = client.rerank(query=query, documents=docs, model=self.model, top_n=top)
        return [hits[r.index] for r in res.results]


_REGISTRY = {"none": NoOpReranker, "voyage": VoyageReranker, "cohere": CohereReranker}


def get_reranker() -> Reranker:
    return _REGISTRY.get(os.environ.get("RERANKER", "none").lower(), NoOpReranker)()


if __name__ == "__main__":
    print(f"Active reranker: {type(get_reranker()).__name__}")
