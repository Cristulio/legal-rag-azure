// Legal-document RAG pipeline - infrastructure (ABSTRACT SCAFFOLD, not yet deployed)
//
// Provisions: Azure AI Search, Foundry (Azure OpenAI) account + two embedding
// deployments, ADLS Gen2 storage, and role assignments using the search
// service's system-assigned managed identity. Fill main.bicepparam, then:
//   az deployment group create -g <rg> -f infra/main.bicep -p infra/main.bicepparam
//
// Everything here is designed for a keyless, managed-identity design. No secrets.

targetScope = 'resourceGroup'

@description('Azure region. Must offer text-embedding-3-large.')
param location string = resourceGroup().location

@description('Globally-unique Azure AI Search service name.')
param searchServiceName string

@description('Search SKU. "standard" (S1) is the practical floor for semantic ranker + vector at scale.')
@allowed([ 'basic', 'standard', 'standard2', 'standard3' ])
param searchSku string = 'standard'

@description('Foundry / Azure OpenAI account name (yields the custom subdomain used as resourceUri).')
param openAiAccountName string

@description('ADLS Gen2 storage account name (3-24 lowercase alphanumeric, globally unique).')
param storageAccountName string

@description('Blob container holding the legal documents.')
param docsContainerName string = 'legal-docs'

@description('Embedding dimensions. 1024 = storage-efficient Matryoshka; 3072 = full fidelity. Keep in sync with search/*.json.')
@allowed([ 256, 512, 1024, 3072 ])
param embeddingDimensions int = 1024

@description('Object ID of the app/service principal that QUERIES the index (granted Search Index Data Reader). Leave empty to skip.')
param queryClientPrincipalId string = ''

// Built-in role definition IDs
var openAiUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd') // Cognitive Services OpenAI User
var blobReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1') // Storage Blob Data Reader
var indexReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '1407120a-92aa-4202-b7e9-c0e197c71c8f') // Search Index Data Reader

resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: searchServiceName
  location: location
  sku: { name: searchSku }
  identity: { type: 'SystemAssigned' }
  properties: {
    replicaCount: 1
    partitionCount: 1
    semanticSearch: 'standard' // enables the semantic ranker (billed by usage)
    disableLocalAuth: true     // RBAC-only; no admin/query keys
  }
}

resource openAi 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: openAiAccountName
  location: location
  kind: 'AIServices'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: openAiAccountName // required: resourceUri = https://<name>.openai.azure.com
    publicNetworkAccess: 'Enabled'         // tighten to 'Disabled' + private endpoint for production
    disableLocalAuth: true
  }
}

// Two deployments (indexer vs query vectorizer) per Microsoft best practice.
resource embedIndex 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: openAi
  name: 'embed-index'
  sku: { name: 'Standard', capacity: 120 } // capacity ~ TPM in thousands; raise per corpus size
  properties: {
    model: { format: 'OpenAI', name: 'text-embedding-3-large', version: '1' }
  }
}

resource embedQuery 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: openAi
  name: 'embed-query'
  dependsOn: [ embedIndex ] // deployments serialize under one account
  sku: { name: 'Standard', capacity: 30 }
  properties: {
    model: { format: 'OpenAI', name: 'text-embedding-3-large', version: '1' }
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2024-01-01' = {
  name: storageAccountName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true // ADLS Gen2 - required for native ACL / RBAC-scope capture
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
  }
}

resource docsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2024-01-01' = {
  name: '${storage.name}/default/${docsContainerName}'
}

// Search identity -> read embeddings on the Foundry account
resource searchToOpenAi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openAi.id, search.id, openAiUserRole)
  scope: openAi
  properties: {
    principalId: search.identity.principalId
    roleDefinitionId: openAiUserRole
    principalType: 'ServicePrincipal'
  }
}

// Search identity -> read source docs + ACLs from ADLS Gen2
resource searchToStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, search.id, blobReaderRole)
  scope: storage
  properties: {
    principalId: search.identity.principalId
    roleDefinitionId: blobReaderRole
    principalType: 'ServicePrincipal'
  }
}

// Query app -> read the index (baseline half of the ACL two-check)
resource clientToIndex 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(queryClientPrincipalId)) {
  name: guid(search.id, queryClientPrincipalId, indexReaderRole)
  scope: search
  properties: {
    principalId: queryClientPrincipalId
    roleDefinitionId: indexReaderRole
    principalType: 'ServicePrincipal'
  }
}

output searchEndpoint string = 'https://${search.name}.search.windows.net'
output openAiEndpoint string = 'https://${openAi.name}.openai.azure.com'
output storageAccountId string = storage.id
output embeddingDimensions int = embeddingDimensions
