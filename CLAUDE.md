# CLAUDE.md - Legal RAG pipeline (Azure AI Search + Foundry `text-embedding-3-large`)

You are being hooked into a **scaffolded, not-yet-deployed** legal-document RAG
pipeline. This file is your onboarding. Read it fully before acting.

## What this project is

Retrieval-augmented Q&A over a firm's legal documents. **Azure AI Search** is the
platform; **`text-embedding-3-large`** (Microsoft Foundry) is the embedder;
**Claude `claude-opus-5`** synthesizes cited answers. Because the corpus is
legal, **per-document access control is a first-class requirement**, implemented
with native Microsoft Entra ACL/RBAC.

The rationale for choosing this stack over alternatives (incl. Voyage AI) is in
`docs/stack-choice.md`. Short version: build on Azure,
use hybrid + semantic ranker, add an external reranker only if evaluation shows
it earns its place, and keep the embedder swappable.

## Current state - IMPORTANT

**Nothing is provisioned. Nothing has been executed. No Azure calls have been made.**
Every file here is a parameterized scaffold with `REPLACE-*` placeholders. This was
built abstractly on a machine with no Azure access. Your job is to help the operator
fill in real values and stand it up **only when they ask** - do not deploy or run
pipelines unprompted.

## File map

| Path | What it is |
|---|---|
| `infra/main.bicep` + `.bicepparam` | Search service, Foundry account, 2 embedding deployments, ADLS Gen2, role assignments |
| `infra/roles.md` | RBAC cheat-sheet + the ACL two-check explained |
| `search/index.json` | Chunked index: vector (dims 1024) + BM25 + semantic + permission fields |
| `search/skillset.json` | Text Split + AzureOpenAIEmbeddingSkill + index projections (ACL onto each chunk) |
| `search/datasource.json` / `indexer.json` | ADLS Gen2 pull-model ingestion with native ACL capture |
| `search/api-version.txt` | Pins `2026-05-01-preview` (ACL); GA fallback noted |
| `app/query.py` | Hybrid + semantic + ACL-trimmed search |
| `app/rerank.py` | Pluggable reranker (none/voyage/cohere) |
| `app/generate.py` | Claude answer synthesis |
| `app/pipeline.py` | End-to-end wiring |
| `app/ingest_push.py` | Optional push-model ingestion (non-ADLS sources) |
| `app/enrich.py` | Optional contextual chunk enrichment |
| `eval/` | recall@k / nDCG@k / MRR harness + ground-truth guide |
| `docs/legal-rag-pipeline-plan.pdf` | The design/runbook deliverable |

## Build order (the runbook)

Do these in order, on a machine authenticated to the target Azure subscription:

1. **Provision.** Fill `infra/main.bicepparam`, then `az deployment group create -g <rg> -f infra/main.bicep -p infra/main.bicepparam`. Note the outputs (endpoints).
2. **Confirm two embedding deployments** exist on the Foundry account: `embed-index`, `embed-query`.
3. **Replace placeholders** in `search/*.json` (`REPLACE-foundry`, storage ResourceId) and `app/config.example.env` → `.env`.
4. **Create the search objects** (in this order): datasource → index → skillset → indexer, using the API version in `search/api-version.txt` and a **prerelease** `azure-search-documents`.
5. **Load data.** Put legal docs in the ADLS Gen2 `legal-docs` container with ACLs mirroring your matter/practice-group structure. Run the indexer.
6. **Query.** `app/pipeline.py` with a real caller Entra token (audience `https://search.azure.com`).
7. **Evaluate.** Build `eval/eval_set.jsonl` from real questions; run `eval/evaluate.py`. Tune from there.

## Decisions already made (don't silently reverse)

- **Native Entra ACL/RBAC** is the primary access-control path; security-filter strings are the documented fallback (see `infra/roles.md`, `search/api-version.txt`).
- **Bicep** for infra, **Python** for app code.
- **Embedding dims = 1024** (Matryoshka) for storage efficiency. To switch to 3072, change it in **three** places together: `infra/main.bicepparam`, `search/index.json` (`content_vector.dimensions`), `search/skillset.json` (`embed.dimensions`).
- **Two embedding deployments** (index vs query) per Microsoft best practice.
- **Answer model `claude-opus-5`**, adaptive thinking, streaming (see `app/generate.py`).

## Gotchas that will bite you

- **ACL is preview.** `2026-05-01-preview` + a prerelease SDK. Expect surface drift; verify the exact `x-ms-query-source-authorization` kwarg name in the SDK build you install (`app/query.py` notes the fallback).
- **Dims must match** across skill, vector field, and Bicep param, or indexing fails.
- **ACL fields ride index projections**, not indexer field mappings, because the skillset chunks documents. This is already wired in `search/skillset.json` - keep it that way.
- **Semantic ranker is billed by usage** and requires SKU `standard`+.
- **Foundry embedding TPM** limits throttle indexing; raise quota for large corpora.
- **The embedder is a seam.** To trial Voyage later, swap the query vectorizer for a custom Web API vectorizer and embed via the push path - localized change, everything else stays.

## Verify a change end-to-end (when live)

Provision → run indexer on a few sample docs → query with **two** different users' tokens and confirm each sees only their authorized documents → run `eval/evaluate.py`. Don't declare it working off a single happy-path query - the ACL trimming is the part most likely to be silently wrong.
