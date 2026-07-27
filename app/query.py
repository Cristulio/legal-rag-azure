"""Hybrid retrieval against Azure AI Search with query-time ACL trimming.

Vector (embedded server-side by the index's query vectorizer) + BM25 keyword,
fused with RRF, then the semantic ranker (L2). The caller's Microsoft Entra token
is passed as ``x-ms-query-source-authorization`` so the service trims results to
documents the caller is authorized to read.

Nothing here touches the network at import time - see ``if __name__ == '__main__'``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional, Sequence

from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery


@dataclass
class Hit:
    chunk_id: str
    parent_id: str
    content: str
    source_path: str
    score: float
    reranker_score: Optional[float] = None


def make_client() -> SearchClient:
    """SearchClient authenticated with the app's managed identity / dev credential."""
    return SearchClient(
        endpoint=os.environ["SEARCH_ENDPOINT"],
        index_name=os.environ.get("SEARCH_INDEX", "legal-rag-index"),
        credential=DefaultAzureCredential(),
    )


def search(
    client: SearchClient,
    query: str,
    user_token: str,
    *,
    top: int = 10,
    knn: int = 50,
    filter_expr: Optional[str] = None,
) -> list[Hit]:
    """Hybrid + semantic + ACL-trimmed search.

    Args:
        user_token: caller's Entra access token (audience ``https://search.azure.com``).
        filter_expr: optional OData ``$filter`` such as ``"jurisdiction eq 'US-NY'"``.
        top: final results after semantic reranking.
        knn: vector candidates to pull before fusion (retrieve wide, narrow later).
    """
    vector_q = VectorizableTextQuery(
        text=query, k_nearest_neighbors=knn, fields="content_vector"
    )
    results = client.search(
        search_text=query,               # BM25 keyword half of the hybrid
        vector_queries=[vector_q],       # vector half (vectorizer embeds server-side)
        query_type="semantic",           # L2 semantic ranker
        semantic_configuration_name="legal-semantic",
        filter=filter_expr,
        top=top,
        # Preview SDK forwards the ACL token header on this request. If your SDK
        # build lacks this kwarg, set it via client._client per-request headers.
        x_ms_query_source_authorization=user_token,
    )
    hits: list[Hit] = []
    for r in results:
        hits.append(
            Hit(
                chunk_id=r["chunk_id"],
                parent_id=r.get("parent_id", ""),
                content=r.get("content", ""),
                source_path=r.get("source_path", ""),
                score=r["@search.score"],
                reranker_score=r.get("@search.reranker_score"),
            )
        )
    return hits


def dedupe_to_parents(hits: Sequence[Hit]) -> list[str]:
    """Chunk hits -> ordered unique parent document ids (for eval / citation)."""
    seen: set[str] = set()
    parents: list[str] = []
    for h in hits:
        if h.parent_id and h.parent_id not in seen:
            seen.add(h.parent_id)
            parents.append(h.parent_id)
    return parents


if __name__ == "__main__":
    import sys

    token = os.environ.get("USER_ENTRA_TOKEN", "")
    if not token:
        sys.exit("Set USER_ENTRA_TOKEN to a caller access token to run a live query.")
    client = make_client()
    for h in search(client, "termination for convenience clause", token, top=5):
        rank = h.reranker_score if h.reranker_score is not None else h.score
        print(f"{rank:.3f}  {h.source_path}  {h.content[:80]}")
