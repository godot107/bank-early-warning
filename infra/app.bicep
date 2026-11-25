// Bank Risk Analyst chat page: a Function App (Flex Consumption, scales to zero) in front of the bank-risk-analyst
// Foundry agent. Deployed into the sibling project's dev resource group, reusing its Foundry account/project, Azure
// SQL server and Log Analytics workspace (docs/AZURE.md). ~$0 while nobody asks; model tokens are pay-per-use.
param location string = resourceGroup().location
param foundryName string
param foundryProject string = 'loan-desk'
param logWorkspaceName string
param sqlServerFqdn string
param sqlDatabase string
@description('Entra app registration for sign-in (infra/auth.sh)')
param appClientId string
@description('Agent id (empty on the first deploy; src/agent.py create writes EWS_AGENT_ID)')
param agentId string = ''
@description('Power BI report URL (https://app.powerbi.com/groups/<ws>/reports/<id>): the chat links banks to its detail page')
param reportUrl string = ''
@description('Shared FinOps tags from config/<env>.yaml (shared/TAGGING.md)')
param tags object
@description('Questions per signed-in user per day (cost cap; config/<env>.yaml app.daily_questions_per_user)')
param dailyQuestions int

var suffix = take(uniqueString(resourceGroup().id, 'ews'), 6)
var appTags = union(tags, { component: 'app' })
var roles = {
  azureAIUser: '53ca6127-db72-4b80-b1b0-d745d6d5456d'
  cognitiveServicesOpenAIUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  blobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  tableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
}

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: foundryName
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logWorkspaceName
}

resource st 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stews${suffix}'
  location: location
  tags: appTags
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: { allowSharedKeyAccess: false, allowBlobPublicAccess: false, minimumTlsVersion: 'TLS1_2', supportsHttpsTrafficOnly: true }
}

resource blob 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: st
  name: 'default'
}

resource deployments 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blob
  name: 'deployments'
}

resource tableService 'Microsoft.Storage/storageAccounts/tableServices@2023-05-01' = {
  parent: st
  name: 'default'
}

resource usage 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tableService
  name: 'usage'
}

// chat turns kept server-side so a client can't forge the analyst's earlier answers (app/conversation.py)
resource conversations 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tableService
  name: 'conversations'
}

resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-ews-${suffix}'
  location: location
  tags: appTags
  kind: 'web'
  properties: { Application_Type: 'web', WorkspaceResourceId: logs.id, RetentionInDays: 30 }
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: 'asp-ews-${suffix}'
  location: location
  tags: appTags
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true }
}

resource app 'Microsoft.Web/sites@2024-04-01' = {
  name: 'func-ews-${suffix}'
  location: location
  tags: appTags
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: { storage: { type: 'blobContainer', value: '${st.properties.primaryEndpoints.blob}deployments', authentication: { type: 'SystemAssignedIdentity' } } }
      scaleAndConcurrency: { maximumInstanceCount: 2, instanceMemoryMB: 2048, triggers: { http: { perInstanceConcurrency: 4 } } }
      runtime: { name: 'python', version: '3.12' }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      http20Enabled: true
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: st.name }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appi.properties.ConnectionString }
        { name: 'PYTHON_THREADPOOL_THREAD_COUNT', value: '4' }
        { name: 'AzureWebJobsDisableHomepage', value: 'true' }
        { name: 'FOUNDRY_PROJECT_ENDPOINT', value: 'https://${foundry.name}.services.ai.azure.com/api/projects/${foundryProject}' }
        { name: 'SQL_SERVER', value: sqlServerFqdn }
        { name: 'SQL_DATABASE', value: sqlDatabase }
        { name: 'EWS_AGENT_ID', value: agentId }
        { name: 'EWS_REPORT_URL', value: reportUrl }
        { name: 'APP_STORAGE_ACCOUNT', value: st.name }
        { name: 'ASK_DAILY_QUESTIONS', value: string(dailyQuestions) }
        { name: 'ASK_LOG_SALT', value: uniqueString(subscription().id, resourceGroup().id, 'ews-log-pseudonym') }
      ]
    }
  }
}

resource appNoFtp 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: app
  name: 'ftp'
  properties: { allow: false }
}

resource appNoScmBasic 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: app
  name: 'scm'
  properties: { allow: false }
}

resource auth 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: app
  name: 'authsettingsV2'
  properties: {
    platform: { enabled: true }
    globalValidation: { requireAuthentication: true, unauthenticatedClientAction: 'RedirectToLoginPage', redirectToProvider: 'azureactivedirectory' }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: { clientId: appClientId, openIdIssuer: '${environment().authentication.loginEndpoint}${tenant().tenantId}/v2.0' }
        validation: { allowedAudiences: [ 'api://${appClientId}', appClientId ] }
      }
    }
    login: { tokenStore: { enabled: false } }
  }
}

// least privilege: run the agent (Azure AI User) + call the model; app storage; SQL access is granted in SQL
resource appOnFoundry 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for r in [roles.azureAIUser, roles.cognitiveServicesOpenAIUser]: {
  name: guid(foundry.id, app.id, r)
  scope: foundry
  properties: { principalId: app.identity.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r) }
}]

resource appOnStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for r in [roles.blobDataOwner, roles.tableDataContributor]: {
  name: guid(st.id, app.id, r)
  scope: st
  properties: { principalId: app.identity.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r) }
}]

output appName string = app.name
output appUrl string = 'https://${app.properties.defaultHostName}'
output appStorageAccount string = st.name
