"""Answer synthesis with Claude (claude-opus-5) over retrieved legal chunks.

Provider-correct Anthropic SDK usage: adaptive thinking, streaming for timeout
headroom, and ``get_final_message()`` to collect the result. Grounded, cited,
refuses when unsupported. No network at import time.
"""
from __future__ import annotations

from typing import Sequence

import anthropic

from query import Hit

MODEL = "claude-opus-5"

SYSTEM = (
    "You are a legal research assistant. Answer ONLY from the provided sources. "
    "Cite every factual claim with its bracketed source number, e.g. [1]. If the "
    "sources do not support an answer, say so plainly - never speculate or rely on "
    "prior knowledge. Summarize what the documents say; do not give legal advice."
)


def _format_sources(hits: Sequence[Hit]) -> str:
    return "\n\n".join(
        f"[{i + 1}] ({h.source_path})\n{h.content}" for i, h in enumerate(hits)
    )


def answer(query: str, hits: Sequence[Hit], *, max_tokens: int = 4096) -> str:
    client = anthropic.Anthropic()
    prompt = f"Sources:\n{_format_sources(hits)}\n\nQuestion: {query}"
    with client.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "adaptive"},
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        msg = stream.get_final_message()
    return "".join(b.text for b in msg.content if b.type == "text")


if __name__ == "__main__":
    demo = [
        Hit(
            chunk_id="c1",
            parent_id="msa-demo",
            content="Either party may terminate this Agreement for convenience upon 30 days written notice.",
            source_path="/legal/msa-demo.pdf",
            score=1.0,
        )
    ]
    print(answer("What notice is required to terminate for convenience?", demo))
