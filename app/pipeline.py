"""End-to-end retrieval pipeline: query -> hybrid+ACL search -> optional rerank -> Claude answer.

This is the seam a web backend or agent calls per request. Pass the signed-in
user's Entra token so ACL trimming is enforced for THAT user. No network at import.
"""
from __future__ import annotations

import os

from generate import answer
from query import make_client, search
from rerank import get_reranker


def run(
    question: str,
    user_token: str,
    *,
    filter_expr: str | None = None,
    top: int = 10,
    candidates: int = 50,
) -> str:
    client = make_client()
    # Retrieve wide (ACL-trimmed), then narrow with the reranker.
    hits = search(client, question, user_token, top=candidates, filter_expr=filter_expr)
    hits = get_reranker().rerank(question, hits, top)
    return answer(question, hits)


if __name__ == "__main__":
    import sys

    token = os.environ.get("USER_ENTRA_TOKEN", "")
    if not token:
        sys.exit("Set USER_ENTRA_TOKEN to run the live pipeline.")
    print(run("termination for convenience notice period", token))
