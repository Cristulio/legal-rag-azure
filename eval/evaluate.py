"""Retrieval evaluation: recall@k, nDCG@k, MRR against the live index.

Reads a JSONL ground-truth set (query -> relevant parent-doc ids), runs the
pipeline's search step, dedupes chunk hits to parent documents, and scores
whether the right documents were retrieved.

This is the decision instrument: use it to choose chunk size, dims (1024 vs 3072),
and whether an external reranker earns its place. Run it BEFORE and AFTER each
change and compare. No network at import time.

Usage:
    python evaluate.py eval_set.example.jsonl          # needs USER_ENTRA_TOKEN
"""
from __future__ import annotations

import json
import math
import os
import sys
from statistics import mean

# Import from the sibling app package (add ../app to path when run directly).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from query import dedupe_to_parents, make_client, search  # noqa: E402


def _dcg(rels: list[int]) -> float:
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(rels))


def score_one(parents: list[str], relevant: set[str], k: int) -> dict[str, float]:
    topk = parents[:k]
    rels = [1 if p in relevant else 0 for p in topk]
    recall = len(set(topk) & relevant) / max(len(relevant), 1)
    idcg = _dcg(sorted(rels, reverse=True)) or 1.0
    ndcg = _dcg(rels) / idcg
    rr = next((1 / (i + 1) for i, rel in enumerate(rels) if rel), 0.0)
    return {"recall": recall, "ndcg": ndcg, "rr": rr}


def run(path: str, token: str, k: int = 10, candidates: int = 50) -> None:
    client = make_client()
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    scores: list[dict[str, float]] = []
    for row in rows:
        hits = search(client, row["query"], token, top=candidates)
        parents = dedupe_to_parents(hits)
        scores.append(score_one(parents, set(row["relevant_parent_ids"]), k))
    print(
        f"n={len(scores)}  "
        f"recall@{k}={mean(s['recall'] for s in scores):.3f}  "
        f"nDCG@{k}={mean(s['ndcg'] for s in scores):.3f}  "
        f"MRR={mean(s['rr'] for s in scores):.3f}"
    )


if __name__ == "__main__":
    token = os.environ.get("USER_ENTRA_TOKEN", "")
    if not token:
        sys.exit("Set USER_ENTRA_TOKEN to evaluate against the live index.")
    path = sys.argv[1] if len(sys.argv) > 1 else "eval_set.example.jsonl"
    run(path, token)
