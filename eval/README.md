# Evaluation - building legal ground truth

Retrieval quality is the thing you are actually deciding. Benchmarks published by
model vendors will not tell you how the pipeline does on *your* documents and
*your* questions - a small hand-labelled set will. This is the instrument.

## The format

`eval_set.example.jsonl` - one JSON object per line:

```json
{"query": "<a real question a lawyer would ask>", "relevant_parent_ids": ["<doc id>", "..."], "jurisdiction": "<optional>"}
```

- `relevant_parent_ids` are the **parent document** ids (the `parent_id` field in the
  index), not chunk ids. `evaluate.py` dedupes chunk hits to parents before scoring.
- Aim for **40-60 queries** that mirror real usage: a mix of citation lookups
  (statute/section numbers), defined-term questions, cross-document comparisons,
  and natural-language questions phrased nothing like the source text.

## Building it

1. Pull real questions from matter intake, research logs, or by interviewing 2-3 lawyers.
2. For each, have someone who knows the corpus mark the documents that actually answer it.
3. Keep jurisdiction/date on each row so you can test `$filter` behaviour too.
4. Store the real set as `eval_set.jsonl` (git-ignored if it reveals matter names).

## Running

```bash
export USER_ENTRA_TOKEN=<caller token, audience https://search.azure.com>
python evaluate.py eval_set.jsonl
# n=52  recall@10=0.83  nDCG@10=0.71  MRR=0.68
```

## Using it to decide

Run before/after each change and compare the three numbers:

| Change | What you're testing |
|---|---|
| Baseline (dims 1024, no external rerank) | The starting point |
| `RERANKER=voyage` or `cohere` | Does a second-stage rerank beat semantic ranker alone? |
| dims 3072 (rebuild index) | Is full-fidelity embedding worth 3x the vector storage? |
| chunk size / overlap in `skillset.json` | Chunking is usually the biggest lever |
| `enrich.py` contextual headers | Does per-chunk context lift recall on clause-level questions? |

Change one variable at a time. Recall@k is the headline for RAG (did the answer
make it into the context?); MRR tells you if it ranked near the top.
