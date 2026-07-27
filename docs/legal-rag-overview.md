---
title: "Legal RAG on Azure - Architecture & Value"
subtitle: "The system at a glance: how documents become secure, cited answers"
date: "20 July 2026"
---

::: callout
**Read this in one look.** Where the documents live, how they are indexed and
secured, and how a lawyer's question becomes a grounded, cited answer - plus what
the design actually delivers. The companion `legal-rag-pipeline-plan.pdf` has the
build detail; this is the picture.
:::

## The architecture

![Legal RAG architecture on Azure AI Search + Foundry](architecture-overview.svg)

::: legend
**1 · Documents + permissions** - Legal files sit in ADLS Gen2 with their existing POSIX ACLs / RBAC scopes. Permissions are the source of truth, not an afterthought.

**2 · Index & embed** - The indexer chunks each document and embeds it with `text-embedding-3-large`. Index projections write one row per chunk and copy the ACLs onto each.

**3 · The search index** - One place holding vector embeddings, keyword (BM25), the semantic ranker, and per-document permission metadata.

**4 · Secure retrieval** - `query.py` runs hybrid search reranked by the semantic ranker, and passes the caller's Entra token so results are trimmed to what that user may read.

**5 · Grounded answer** - Claude `claude-opus-5` answers only from the retrieved chunks and cites each claim. An optional reranker can sharpen the shortlist first.
:::

## Implementation at a glance

::: split
::: half
### What's built

::: layers
**infra/** - Bicep: the search service, Foundry account with two embedding deployments, ADLS Gen2 storage, and keyless managed-identity role assignments.

**search/** - the index, skillset, data source, and indexer definitions - the whole ingest-and-store layer as JSON.

**app/** - `query` (hybrid + ACL), `rerank` (pluggable), `generate` (Claude), `pipeline` (wiring); optional push-ingest and contextual enrichment.

**eval/** - a recall@k / nDCG@k / MRR harness and a guide to building legal ground truth - the instrument for every tuning decision.
:::
:::

::: half
### How it flows

**Index time**

::: flow
ADLS Gen2 · chunk · embed (3-large) · index (+ ACLs)
:::

**Query time**

::: flow
question + token · hybrid + ACL trim · rerank (opt.) · Claude · cited answer
:::

Documents flow in once and stay indexed; each question makes the short round trip on the right, trimmed to the asker's permissions.
:::
:::

### Design defaults

::: stats
::: stat
**1024-d**

vectors - 3× smaller than full 3-large (3072-d available)
:::
::: stat
**2**

embedding deployments - index and query, isolated
:::
::: stat
**hybrid + L2**

keyword + vector, semantic-ranked
:::
::: stat
**recall@k**

plus nDCG@k, MRR - the tuning metrics
:::
:::

## What we get out of it

::: tiles
::: tile
**Answers you can trust**
Grounded strictly in your documents, every claim cited, and an explicit "not in the sources" when unsupported - no invented law.
:::
::: tile
**Security built in**
Per-document access enforced at query time against the caller's Entra identity. A user only ever sees what they are cleared to see.
:::
::: tile
**Legal-grade retrieval**
Hybrid keyword + vector catches exact citations and defined terms *and* meaning - the semantic ranker orders the best to the top.
:::
::: tile
**No lock-in on the model**
The embedder sits behind a seam. Trialling a domain model (e.g. Voyage `voyage-law-2`) later is a localized swap, not a rebuild.
:::
::: tile
**Decisions by measurement**
recall@k / nDCG@k / MRR on your own questions decide chunking, dimensions, and reranking - not vendor benchmarks.
:::
::: tile
**Managed & keyless**
Azure runs the platform; system-managed identities mean no keys in code or config. Lower ops burden, smaller attack surface.
:::
:::

**How we'll know it's working** - a held-out set of 40-60 real legal questions with the documents that answer them. Recall@k tells us the right material reached the model; MRR tells us it ranked near the top. We tune against that, one variable at a time.

::: caveat
**Honest framing.** Native document-level access control is currently a **preview** Azure capability (`2026-05-01-preview`, prerelease SDK) - production-ready soon, but pin versions and expect change. `text-embedding-3-large` is a January-2024 model; the design isolates it precisely so it can be upgraded without disruption. The semantic ranker is billed by usage - modelled in the plan's cost section.
:::
