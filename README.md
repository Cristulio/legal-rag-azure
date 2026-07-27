# Legal RAG pipeline - Azure AI Search + Foundry `text-embedding-3-large`

A reference architecture for retrieval-augmented Q&A over a law firm's documents,
built around the constraint most legal RAG demos skip: **per-document access
control is a gating requirement, not a feature**. Native Microsoft Entra ACL/RBAC
trims every result to what the asking user is cleared to see, and the answer model
cites each claim or declines to answer.

Everything is parameterized, so it stands up against any tenant: fill in the
`REPLACE-*` placeholders, deploy the Bicep, create the search objects, index.

- **Architecture & value (visual overview):** `docs/legal-rag-overview.pdf`
- **Design & rationale (runbook):** `docs/legal-rag-pipeline-plan.pdf`
- **Stack choice write-up:** `docs/stack-choice.md`
- **Agent onboarding (read if you hook Claude into this folder):** `CLAUDE.md`

## Prerequisites

- Azure subscription with a resource group; rights to create Search + Cognitive Services + Storage and to assign roles.
- Region offering `text-embedding-3-large`.
- Azure CLI (`az`) with Bicep, and Python 3.11+.
- Access to the **preview** REST API (`2026-05-01-preview`) and a **prerelease** `azure-search-documents` for native ACL.

## Layout

```
infra/    Bicep (search, Foundry + 2 embedding deployments, ADLS Gen2, roles)
search/   index / skillset / datasource / indexer JSON  + api-version.txt
app/      query, rerank, generate, pipeline (+ optional ingest_push, enrich)
eval/     recall@k / nDCG@k / MRR harness + ground-truth guide
docs/     the plan PDF + its markdown source + reproducible build assets
```

## Build order

1. `cp app/config.example.env app/.env` and fill it in (never commit `.env`).
2. Fill `infra/main.bicepparam`, then deploy:
   ```bash
   az deployment group create -g <rg> -f infra/main.bicep -p infra/main.bicepparam
   ```
3. Replace `REPLACE-*` placeholders in `search/*.json` (Foundry endpoint, storage ResourceId).
4. Create search objects (datasource → index → skillset → indexer) with the pinned API version and a prerelease SDK.
5. Upload legal docs to the ADLS Gen2 `legal-docs` container **with ACLs**; run the indexer.
6. Query: `python app/pipeline.py` (needs a caller Entra token).
7. Build `eval/eval_set.jsonl` and run `python eval/evaluate.py` to tune.

## Deferred verification checklist (do this on the Azure box)

- [ ] Bicep deploys; both `embed-index` and `embed-query` deployments exist
- [ ] Index/skillset/indexer create without error on the preview API
- [ ] Indexer runs on sample docs; chunk rows appear with populated `group_ids` / `rbac_scope`
- [ ] A query with user A's token returns only A's authorized docs; user B's token differs
- [ ] `evaluate.py` produces recall/nDCG/MRR on a small labelled set
- [ ] Dims are identical across `main.bicepparam`, `index.json`, `skillset.json`

## Regenerating the PDFs

Both rendered PDFs are included. To rebuild after editing their markdown sources
(needs pandoc + Chrome/Edge):

- Runbook:  `pwsh docs/build/build.ps1`
- Overview: `pwsh docs/build/build-overview.ps1`

## Status

Scaffold, not a deployment. It was built on a machine without Azure access, so no
resources exist and nothing here has run against a live subscription. The deferred
verification checklist above is what to work through first on an Azure box.
`CLAUDE.md` holds the decisions, gotchas, and "you are here" state for whoever
(human or Claude) picks this up.
