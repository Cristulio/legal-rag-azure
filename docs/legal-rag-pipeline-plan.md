---
title: "Legal Document RAG Pipeline"
subtitle: "Azure AI Search + Microsoft Foundry text-embedding-3-large - design & runbook"
date: "20 July 2026"
---

::: callout
**What this is.** A build plan and runbook for a retrieval-augmented Q&A pipeline
over legal documents, on Azure AI Search with `text-embedding-3-large` (Foundry)
for embeddings and Claude `claude-opus-5` for answer synthesis. It ships as
parameterized scaffolds (Bicep, index/skillset JSON, Python) plus this document.
**Nothing is provisioned or executed** - the scaffolds carry `REPLACE-*`
placeholders you fill on an Azure-connected machine. The one decision that gates
the whole design is access control, and it is built in from the start.
:::

## 1. Executive summary

Legal retrieval has two hard requirements that a generic RAG demo ignores:
**exact-term matching** (statute citations, defined terms, party names) and
**per-document access control**. This design meets both. It uses Azure AI Search
as the platform (hybrid keyword+vector search, semantic ranker, native
document-level ACLs) and `text-embedding-3-large` as the embedder, wired through
Foundry's integrated vectorization so Azure does the chunking and embedding.

The embedder is deliberately isolated behind the skill and query vectorizer, so a
later trial of a domain model (e.g. Voyage `voyage-law-2`) is a localized change -
see the assessment in `stack-choice.md` for that trade-off. The
recommendation there holds: build on Azure, lean on hybrid + semantic ranker,
and add an external reranker only if evaluation shows it earns its place.

## 2. Architecture

![Pipeline architecture](architecture.svg)

Index time flows top-down: documents and their ACLs in ADLS Gen2 → the indexer
runs a skillset that chunks (Text Split) and embeds (`text-embedding-3-large`) →
**index projections** write one row per chunk with the ACL fields projected onto
each. Query time: `query.py` runs a hybrid search reranked by the semantic ranker,
passing the caller's Entra token so results are ACL-trimmed → an optional reranker
→ `generate.py` synthesizes a cited answer with Claude.

## 3. Component inventory

| Component | Azure resource / file | Purpose |
|---|---|---|
| Search platform | `Microsoft.Search/searchServices` · `infra/main.bicep` | Index, hybrid query engine, semantic ranker, ACL enforcement |
| Embedder | Foundry `text-embedding-3-large`, 2 deployments · `infra/main.bicep` | Index-time + query-time embeddings (separate deployments) |
| Document store | ADLS Gen2 `Microsoft.Storage` · `infra/main.bicep` | Source docs + POSIX ACLs / RBAC scopes |
| Index schema | `search/index.json` | Vector (1024-d) + BM25 + semantic + permission fields + legal metadata |
| Ingestion | `search/{skillset,datasource,indexer}.json` | Chunk, embed, project chunks + ACLs into the index |
| Query | `app/query.py` | Hybrid + semantic + ACL-trimmed retrieval |
| Rerank | `app/rerank.py` | Optional pluggable second stage |
| Generation | `app/generate.py` | Claude `claude-opus-5`, grounded + cited |
| Orchestration | `app/pipeline.py` | Per-request end-to-end wiring |
| Evaluation | `eval/evaluate.py` | recall@k / nDCG@k / MRR |

## 4. Build sequence

1. **Provision** - fill `infra/main.bicepparam`; `az deployment group create -g <rg> -f infra/main.bicep -p infra/main.bicepparam`.
2. **Verify deployments** - `embed-index` and `embed-query` exist on the Foundry account.
3. **Replace placeholders** - Foundry endpoint + storage ResourceId in `search/*.json`; `app/config.example.env` → `.env`.
4. **Create search objects** - datasource → index → skillset → indexer, on the API version in `search/api-version.txt`, with a prerelease `azure-search-documents`.
5. **Load & index** - upload docs to the ADLS Gen2 `legal-docs` container with ACLs; run the indexer.
6. **Query** - `app/pipeline.py` with a caller Entra token.
7. **Evaluate & tune** - build `eval/eval_set.jsonl`; run `eval/evaluate.py`.

## 5. Index & schema design

One row per **chunk** (via index projections), keyed by `chunk_id`, grouped by
`parent_id` for citation and evaluation.

| Field group | Fields | Notes |
|---|---|---|
| Content | `content` (searchable), `content_vector` (1024-d, HNSW) | BM25 + vector on the same text |
| Citation | `title`, `source_path`, `section` | Surfaced back to the user |
| Legal metadata | `jurisdiction`, `court`, `matter_id`, `doc_type`, `practice_group`, `effective_date` | Filterable / facetable; drives `$filter` |
| Access control | `group_ids`, `user_ids`, `rbac_scope` | `permissionFilter` fields; `permissionFilterOption: enabled` at index level |

Vector search: HNSW, cosine. A **query-time vectorizer** (`aoai-query-vectorizer`,
bound to `embed-query`) embeds the query server-side, so callers send text, not
vectors. Semantic configuration `legal-semantic` prioritizes `title` / `content`.

**Dimensions = 1024** (Matryoshka reduction of 3-large) for storage efficiency;
switch to 3072 by changing it in three places together - `infra/main.bicepparam`,
`index.json` (`content_vector.dimensions`), `skillset.json` (`embed.dimensions`).

## 6. Ingestion & chunking

**Primary path - ADLS Gen2 pull-model indexer.** The indexer natively captures
POSIX ACLs and RBAC scopes during ingestion (`indexerPermissionOptions`). The
skillset chunks with **Text Split** (8,000-token model cap makes chunking
mandatory) then embeds with the **AzureOpenAIEmbedding** skill. Because documents
are chunked, ACL fields are carried through **index projections** onto each chunk
row - not indexer field mappings.

**Alternative - push model** (`app/ingest_push.py`) for sources not in ADLS Gen2:
chunk and embed locally, push chunk rows with `group_ids`. API-agnostic but you
own the ACL metadata.

**Enhancements** (measure before adopting): clause/section-aware chunking via a
custom Web API skill; contextual chunk headers (`app/enrich.py`) that prepend a
one-line document-context sentence before embedding.

## 7. Query pipeline

`query.py` issues a single hybrid request: BM25 keyword (essential for legal -
citations and defined terms are lexical) **and** a vector query, fused with
Reciprocal Rank Fusion, then reranked by the **semantic ranker** (L2).
Metadata pre-filters (`jurisdiction`, `effective_date`) apply as `$filter`. The
caller's Entra token rides the `x-ms-query-source-authorization` header for ACL
trimming. Results flow to an optional reranker (`rerank.py`) and then to
`generate.py`, which answers only from the retrieved chunks and cites each claim.

## 8. Access control (the gating requirement)

**Native Microsoft Entra ACL/RBAC** (`2026-05-01-preview`). Two checks at query time:

1. The **app** may read the index - *Search Index Data Reader* on the search service.
2. The **caller** may read each document - their Entra token's user/group/scope claims are compared to per-document permission metadata; unauthorized docs are trimmed.

Prefer **group** permissions over per-user (Microsoft guidance). Permission changes
in the source are reflected after the next indexer run (or push update) synchronizes
metadata to the index.

**Fallback - security-filter strings** (GA, API-agnostic) for custom or
non-Microsoft identity systems: store identities in a string field and pass the
caller identity as a `$filter`. Documented in `infra/roles.md` and
`search/api-version.txt`; switch by dropping the permission fields and the token
header.

## 9. Evaluation

Retrieval quality is what you are actually deciding, and no vendor benchmark
answers it for your corpus. `eval/evaluate.py` scores **recall@k** (did the
answer make it into context?), **nDCG@k** (ranking quality), and **MRR** against
a hand-labelled query set. Build 40-60 real legal questions with the documents
that answer them (`eval/README.md`), then change one variable at a time -
reranker on/off, dims 1024 vs 3072, chunk size, contextual enrichment - and
compare. Recall@k is the headline for RAG.

## 10. Cost & scaling

| Driver | Notes |
|---|---|
| Search Units (SU/hr) | Dedicated tier billing; `standard` (S1) is the floor for semantic ranker + vector at scale |
| Semantic ranker | Billed by usage (per 1,000 queries) above the free allowance |
| Embedding TPM | Foundry Standard-price per token; TPM quota throttles indexing - raise for large corpora |
| Vector storage | Counts toward tier limits; 1024-d is 3x smaller than 3072-d - the reason for the default |
| Answer synthesis | Claude `claude-opus-5` per-token; adaptive thinking + streaming |

Model exact figures in the Azure pricing calculator against your document volume;
the platform cost dominates the model cost.

## 11. Decisions & rationale

| Decision | Why |
|---|---|
| Azure end-to-end, not a swap to Voyage | Keeps native ACLs + ingestion; embedder isolated for a later trial (see assessment) |
| Native Entra ACL/RBAC primary | Eliminates custom permission code; enforced inside the search pipeline |
| Hybrid + semantic ranker | Legal is lexical (citations/defined terms) **and** semantic; both, fused, beat either |
| Dims 1024 default | 3x smaller vectors; quality holds via Matryoshka - verify per corpus |
| Two embedding deployments | Isolates index vs query traffic (Microsoft best practice) |
| Reranker pluggable, off by default | Semantic ranker covers baseline; external rerank is an A/B, not a given |
| `claude-opus-5`, cited, refuses on unsupported | Grounded legal answers; no speculation |

## 12. Runbook - on the Azure machine

1. Authenticate `az` to the target subscription; select the resource group.
2. Fill `infra/main.bicepparam`; deploy; record outputs.
3. Grant yourself *Search Service Contributor* (and *Cognitive Services Contributor* if deploying models outside Bicep).
4. Replace `REPLACE-*` in `search/*.json`; create datasource → index → skillset → indexer (prerelease SDK, preview API).
5. Stage documents + ACLs in ADLS Gen2; run the indexer; confirm chunk rows carry permission metadata.
6. `cp app/config.example.env app/.env`; fill it; `pip install -r app/requirements.txt`.
7. Query with a real caller token; confirm ACL trimming with **two** different users.
8. Build the eval set; run `eval/evaluate.py`; tune.

## 13. Open items to fill with company data

- Real resource names, region, resource group, subscription id.
- Document corpus + its ACL/group structure (mirror matter / practice-group boundaries).
- Legal metadata taxonomy (jurisdictions, doc types, practice groups) - adjust index fields to match.
- Embedding TPM quota sized to corpus volume.
- Chunk size / overlap and dims (1024 vs 3072) - decide via evaluation, not by default.
- Whether an external reranker or contextual enrichment earns its place - decide via evaluation.
- The eval ground-truth set (40-60 real, labelled queries).

## 14. Appendix

**File manifest** - `infra/` (Bicep + roles), `search/` (index/skillset/datasource/indexer + api-version), `app/` (query, rerank, generate, pipeline, ingest_push, enrich, config, requirements), `eval/` (evaluate, example set, guide), `docs/` (this plan + source + build assets), `CLAUDE.md`, `README.md`.

**API versions** - search: `2026-05-01-preview` (ACL); GA fallback `2024-07-01`. Foundry embeddings: `2024-10-21`. SDK: prerelease `azure-search-documents` for permission fields.

**Required roles** - Search identity → *Cognitive Services OpenAI User* + *Storage Blob Data Reader*; query app → *Search Index Data Reader*; operator → *Search Service Contributor*. See `infra/roles.md`.

**The Voyage-swap seam** - to trial a domain embedder later: replace the query
vectorizer with a custom Web API vectorizer and embed via the push path
(`app/ingest_push.py`). Index schema, ACLs, hybrid, semantic ranker, generation
and evaluation all stay unchanged.

::: caveat
**Honest caveats.** Native ACL/RBAC is **preview** (`2026-05-01-preview`) and needs
a **prerelease** SDK - pin it and expect surface drift. `text-embedding-3-large` is
a January-2024 model; the pipeline isolates it so a swap is localized. Semantic
ranker and agentic retrieval are separately **billed** - model them before scaling.
:::
