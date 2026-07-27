"""OPTIONAL: contextual chunk enrichment ("contextual retrieval").

Prepend an LLM-generated one-line context header to each chunk before embedding,
so a clause carries the meaning it had inside its document. Improves recall on
legal text for the cost of one cheap LLM call per chunk.

Apply BEFORE embedding in the push model (ingest_push.build_rows), or via a custom
Web API skill in the pull model. No network at import time.
"""
from __future__ import annotations

import anthropic

MODEL = "claude-haiku-4-5"  # enrichment is high-volume, low-stakes - use the cheap model

_PROMPT = (
    "Document title: {title}\n\nChunk:\n{chunk}\n\n"
    "Write ONE sentence situating this chunk within the document (which section, "
    "what it governs). No preamble, no quotes."
)


def context_header(title: str, chunk: str) -> str:
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": _PROMPT.format(title=title, chunk=chunk)}],
    )
    return next((b.text for b in msg.content if b.type == "text"), "").strip()


def enrich(title: str, chunk: str) -> str:
    return f"{context_header(title, chunk)}\n\n{chunk}"


if __name__ == "__main__":
    print(
        enrich(
            "Master Services Agreement",
            "Either party may terminate for convenience upon 30 days notice.",
        )
    )
