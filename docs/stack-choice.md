---
title: "Voyage AI vs. Microsoft Foundry AI Search"
subtitle: "Retrieval options for RAG over internal documents"
date: "20 July 2026"
---

> **Bottom line.** These are not competing products. Voyage AI sells retrieval
> *models*; Azure AI Search is a retrieval *platform*. If you are on Azure and your
> documents carry per-user permissions, build on Azure AI Search and treat Voyage
> as an optional model upgrade inside it. Adopt Voyage's reranker first - it is the
> cheapest change with the largest expected gain. Treat the embedding-model swap as
> a later, measured decision, because the published quality claims are
> vendor-reported and not independently verified.

## 1. The layering point

Framing these as alternatives is the main risk in this evaluation.

| | Voyage AI | Azure AI Search (Foundry IQ) |
|---|---|---|
| What it is | Embedding + reranking **models**, via API | A **retrieval platform**: index, query engine, ingestion |
| Gives you | Vectors and relevance scores | Storage, hybrid search, filters, security trimming, scaling |
| Does not give you | Any index, storage, filtering, or ingestion | Best-in-class embedding quality (it ships defaults) |

Voyage's vectors still need somewhere to live - a vector store such as MongoDB
Atlas or pgvector, or Azure AI Search itself. Azure AI Search will happily store
vectors generated elsewhere.

So there are three real options, not two:

1. **Azure end-to-end** - Azure AI Search with built-in Azure OpenAI embeddings and semantic ranker.
2. **Voyage + non-Azure store** - MongoDB Atlas is the natural fit, since Voyage is MongoDB-owned.
3. **Azure as platform, Voyage as model layer** - push Voyage vectors into the index, call Voyage rerank over the results.

Option 3 is underrated and is the right starting point if you are already on Azure.

## 2. Head-to-head: the embedding models

Comparing the two flagship embedders, with the platform fixed as Azure AI Search.

| | `text-embedding-3-large` | `voyage-4-large` |
|---|---|---|
| Price per 1M tokens | $0.13 | $0.12 |
| Output dimensions | 3,072 (reducible to 1,536 / 1,024 / 256) | 1,024 default (2,048 / 512 / 256 also) |
| Max input tokens | 8,192 | 32,000 |
| Quantization | float32 | float32, int8, uint8, binary |
| Training data cutoff | September 2021 | not published |
| Public MTEB average | 64.6 (OpenAI-reported) | not on the public leaderboard |
| Azure AI Search integration | Native integrated vectorization | Custom vectorizer or pre-computed push |

Two observations that matter more than the headline quality question:

**Price is effectively a tie at the top end.** $0.12 vs $0.13 is noise. Voyage only
becomes materially cheaper if you drop to `voyage-4` ($0.06) or `voyage-4-lite`
($0.02) - which is a different quality comparison than the one above.

**Storage strongly favours Voyage.** 3,072 dimensions against 1,024 is 3x the vector
footprint in Azure AI Search, which bills against tier storage limits. Voyage's
int8 and binary quantization can compound that advantage substantially. The
counter is that `text-embedding-3-large` supports Matryoshka truncation, and
Microsoft reports quality holds up well when reduced - so much of this gap closes
if you request fewer dimensions. Worth measuring rather than assuming.

`text-embedding-3-large` is confirmed as the newest and most capable embedding
model available in Azure OpenAI. It shipped in January 2024, so this compares a
roughly two-and-a-half-year-old model against Voyage's current generation.

## 3. How much better is Voyage, really?

This is the weakest-evidence part of the analysis, and it deserves to be stated
plainly rather than buried.

Voyage's own announcement claims `voyage-4-large` beats OpenAI v3 Large by an
average of **14.05%** on general-purpose retrieval. That figure comes with three
caveats:

- It is measured on **RTEB**, Voyage's own 29-dataset retrieval benchmark, not the neutral MTEB.
- The evaluation is **self-run and self-reported**, though the full results are published.
- Voyage 4 results have **not been independently verified** on the public MTEB leaderboard; third-party submissions are pending.

Meanwhile OpenAI self-reports an MTEB average of 64.6 for `text-embedding-3-large`.

The honest conclusion is that **the true gap is unknown**. A 14% retrieval
improvement would be substantial and well worth the integration work; a
vendor-favourable benchmark margin might vanish on your corpus. Neither the
optimistic nor the dismissive reading is currently supported by neutral evidence.
This is precisely the situation where an internal bake-off on real queries beats
any published number.

Domain-specialised models (`voyage-code-3`, `voyage-law-2`, `voyage-finance-2`)
are the more defensible claim, since general-purpose models are not trained for
that vocabulary at all. If your corpus is code, legal, or financial, treat this
as the strongest argument for Voyage.

## 4. Where each side genuinely wins

### Voyage

- **Domain-specific models.** No Azure equivalent for code, legal, or financial corpora.
- **Reranking.** `rerank-2.5` ($0.05/M) - retrieve 50, rerank to 10. Usually a bigger accuracy gain than swapping embedders, and it sits outside the index, so integration friction is minimal.
- **Contextualised chunk embeddings.** `voyage-context-4` embeds chunks with surrounding document context, targeting the classic RAG failure where a chunk loses its meaning in isolation. No Azure equivalent.
- **Multimodal.** `voyage-multimodal-3.5` handles screenshots, slides, tables, and figures - relevant if "internal docs" means PowerPoint and scanned PDFs.
- **Storage efficiency.** Lower default dimensions plus aggressive quantization options.

### Azure AI Search

- **Security trimming.** Per-document ACLs and permission-aware retrieval. For internal corporate documents this is usually the hard requirement that decides the architecture, and Voyage has nothing to say about it.
- **Everything that is not the model.** Ingestion, incremental indexing, hybrid keyword-plus-vector search, faceting, filtering.
- **Integration cost.** Native integrated vectorization means configuring a vectorizer and being done, including automatic query-time embedding. Voyage requires a custom Web API vectorizer sitting in the query hot path, or pushing pre-computed vectors and hand-rolling query-time embedding. That is real engineering, an added latency hop, and a component that can page you at 3am.
- **Foundry IQ integration.** Knowledge bases wire directly into Foundry agents.
- **Procurement and compliance.** One vendor, existing agreement, data residency, private endpoints. Adding Voyage means a second vendor review and egress to a third-party API.

## 5. Cost shape

Voyage is transparent and cheap: $0.02-$0.18 per million tokens for embeddings,
$0.02-$0.05 for reranking, with the first 200M tokens free on current models.

Azure AI Search is the larger and less predictable line item. It bills on
provisioned Search Units per hour (dedicated) or Compute Units (serverless,
billing expected to begin late 2026), **plus** separate usage charges for semantic
ranker, agentic retrieval, and AI enrichment. Vector index storage counts toward
tier limits.

Exact Azure per-tier figures are not reproduced here - model them in the Azure
pricing calculator against your document volume. The platform cost will dominate
the model cost by roughly an order of magnitude either way, which is itself an
argument that Voyage's pricing should not drive this decision.

## 6. Recommendation

If you are already on Azure and the requirement is internal documents with access
control, do **not** replace Azure AI Search with Voyage. That trade gives up
security trimming and ingestion to gain uncertain embedding quality. Instead:

1. **Build on Azure AI Search** as the platform.
2. **Baseline with `text-embedding-3-large`** and integrated vectorization. It is the boring choice, and boring is correct - the embedding model is rarely the bottleneck in a RAG system that is underperforming. Measure retrieval quality properly.
3. **Add `rerank-2.5` over the top-N results.** Smallest change, largest expected gain, easy to A/B, no index changes.
4. **Only then consider the embedder swap**, and decide it with a bake-off: 50 or so real queries with human-judged relevance, both models, your actual corpus. Given the unverified benchmark claims, this is the only trustworthy evidence available.

Reverse this if you are **not** committed to Azure. Voyage plus MongoDB Atlas is a
cleaner and cheaper stack than buying into Azure AI Search purely for retrieval.

**Decide access control first.** If documents carry per-user permissions, that
constraint eliminates most non-Azure architectures before model quality ever
enters the discussion.

## 7. Open items

- Azure AI Search per-tier pricing and semantic ranker cost per 1,000 queries - verify in the Azure pricing calculator.
- Voyage's documentation is internally inconsistent: the model reference lists `voyage-context-4`, while the pricing page still lists `voyage-context-3` at $0.18/M. Confirm which is billable before designing around it.
- Independent MTEB verification of Voyage 4 was still pending at the time of writing. Re-check before treating the 14% claim as settled.

## Sources

**Vendor documentation (authoritative for specs and pricing)**

- [Voyage AI models overview](https://www.mongodb.com/docs/voyageai/models/)
- [Voyage AI pricing](https://docs.voyageai.com/docs/pricing)
- [Voyage 4 announcement - RTEB results](https://blog.voyageai.com/2026/01/15/voyage-4/)
- [Azure OpenAI model specs - dimensions, context, MTEB](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure)
- [OpenAI text-embedding-3-large pricing](https://developers.openai.com/api/docs/models/text-embedding-3-large)
- [Azure AI Search / Foundry IQ pricing](https://azure.microsoft.com/en-us/pricing/details/search/)
- [Azure AI Search semantic ranking overview](https://learn.microsoft.com/en-us/azure/search/semantic-search-overview)
- [Azure AI Search - generate embeddings and bring your own vectors](https://learn.microsoft.com/en-us/azure/search/vector-search-how-to-generate-embeddings)
- [Integrated vectorization with Microsoft Foundry models](https://learn.microsoft.com/en-us/azure/search/vector-search-integrated-vectorization-ai-studio)

**Secondary, treat with caution**

- [MTEB embedding leaderboard, March 2026](https://awesomeagents.ai/leaderboards/embedding-model-leaderboard-mteb-march-2026/) - third-party aggregation, predates Voyage 4
