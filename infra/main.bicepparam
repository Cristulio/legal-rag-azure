using './main.bicep'

param location = 'eastus2'                  // TODO: your region (must offer text-embedding-3-large)
param searchServiceName = 'REPLACE-search'  // TODO: globally unique
param searchSku = 'standard'
param openAiAccountName = 'REPLACE-foundry'  // TODO: globally unique; becomes the custom subdomain
param storageAccountName = 'replacestorage'  // TODO: 3-24 lowercase alphanumeric, globally unique
param docsContainerName = 'legal-docs'
param embeddingDimensions = 1024             // 1024 storage-efficient | 3072 full fidelity - keep in sync with search/index.json + skillset.json
param queryClientPrincipalId = ''            // TODO: object ID of the app principal that queries the index
