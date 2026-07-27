"""OPTIONAL push-model ingestion for sources NOT in ADLS Gen2.

Chunk locally, embed via Foundry, and push chunk rows (with ACL metadata) to the
index. Prefer the pull-model indexer (search/indexer.json) when documents live in
ADLS Gen2 - it captures ACLs natively. Requires a PRERELEASE azure-search-documents
that supports permission fields. No network at import time.
"""
from __future__ import annotations

import os
from typing import Iterable

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient


def _token_provider():
    return get_bearer_token_provider(
        DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
    )


def embed(texts: list[str], *, dimensions: int = 1024) -> list[list[float]]:
    """Embed with text-embedding-3-large via Foundry (managed identity)."""
    from openai import AzureOpenAI

    client = AzureOpenAI(
        azure_endpoint=os.environ["OPENAI_ENDPOINT"],
        azure_ad_token_provider=_token_provider(),
        api_version="2024-10-21",
    )
    resp = client.embeddings.create(
        model=os.environ.get("EMBED_DEPLOYMENT", "embed-index"),
        input=texts,
        dimensions=dimensions,
    )
    return [d.embedding for d in resp.data]


def chunk(text: str, size: int = 2000, overlap: int = 200) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(text):
        out.append(text[i : i + size])
        i += max(size - overlap, 1)
    return out


def build_rows(
    parent_id: str,
    title: str,
    text: str,
    *,
    group_ids: list[str],
    metadata: dict,
    dimensions: int = 1024,
) -> list[dict]:
    """One index row per chunk, carrying ACL group_ids and legal metadata."""
    chunks = chunk(text)
    vectors = embed(chunks, dimensions=dimensions)
    rows = []
    for n, (c, v) in enumerate(zip(chunks, vectors)):
        rows.append(
            {
                "chunk_id": f"{parent_id}-{n}",
                "parent_id": parent_id,
                "content": c,
                "content_vector": v,
                "title": title,
                "group_ids": group_ids,  # ACL: caller must belong to one of these
                **metadata,               # jurisdiction, doc_type, effective_date, ...
            }
        )
    return rows


def push(rows: Iterable[dict]) -> None:
    client = SearchClient(
        os.environ["SEARCH_ENDPOINT"],
        os.environ.get("SEARCH_INDEX", "legal-rag-index"),
        DefaultAzureCredential(),
    )
    client.upload_documents(list(rows))


if __name__ == "__main__":
    print("Push-model scaffold - wire your document source, then build_rows(...) + push(...). See README.")
