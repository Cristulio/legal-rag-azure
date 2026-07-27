# RBAC roles cheat-sheet

Managed-identity, keyless design. `main.bicep` assigns the first three; the query
app's role must be granted to whatever principal your application runs as.

| Principal | Role | Scope | Why | Assigned by |
|---|---|---|---|---|
| Search service identity | Cognitive Services OpenAI User | Foundry/OpenAI account | Call the embedding model during indexing + query vectorization | `main.bicep` |
| Search service identity | Storage Blob Data Reader | Storage account | Read source docs **and their ACLs** from ADLS Gen2 | `main.bicep` |
| Query app principal | Search Index Data Reader | Search service | Baseline half of the ACL two-check (app may read the index) | `main.bicep` (if `queryClientPrincipalId` set) |
| You (operator) | Search Service Contributor | Search service | Create index / skillset / indexer via REST or SDK | Grant manually |
| You (operator) | Cognitive Services Contributor | Foundry/OpenAI account | Create the model deployments if not via Bicep | Grant manually |

## The ACL two-check (query time)

1. **App is authorized to read the index** - via *Search Index Data Reader* on the search service.
2. **Caller is authorized to read the document** - the caller's Entra token is passed in the
   `x-ms-query-source-authorization` header; the service compares its user/group/scope claims to the
   per-document permission metadata and trims the rest.

Both must hold. Prefer **group** permissions over per-user for manageability (Microsoft guidance).

## Get the caller token (audience matters)

The query token audience must be the search service, e.g. request a token for
`https://search.azure.com/.default`. In app code this comes from the signed-in
user's context (OBO flow / delegated token), never a hardcoded value.
