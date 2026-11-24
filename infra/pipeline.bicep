// Orchestrated, validated rebuild of the bank early-warning study.
//   Azure Data Factory owns the flow (pipelines ews_rebuild -> ews_run_step: order, polling, quality-gate failures,
//   email alert); a Container Apps job owns the Python (pipeline/run_step.py <step>, one step per execution).
// All values come from config/dev.yaml via infra/config.py (tags, sizes, schedule, budget); the pipeline bodies come
// from pipeline/adf/*.json (exported by pipeline/adf.py). Deployed into the shared dev resource group.
// FinOps: every resource carries the shared tags + component=pipeline; a monthly budget filtered on
// project=bank-early-warning alerts through the existing action group.
//   ~cost: ACR Basic ~$0.17/day; Container Apps consumption (monthly free grant covers a few runs);
//   ADF ~$1 per 1,000 activity runs (a full run is ~100 incl. polling).
param location string = resourceGroup().location
@description('Shared FinOps tags from config/<env>.yaml (shared/TAGGING.md)')
param tags object
param logWorkspaceName string
param storageAccountName string          // the chat app's storage account (container 'pipeline' added here)
param keyVaultName string
param sqlServerFqdn string
param sqlDatabase string
param actionGroupName string
@description('Container image; empty on the first deploy (the registry must exist before the image is pushed)')
param image string = ''
param chatUrl string = ''
param jobCpu string = '2.0'
param jobMemory string = '4Gi'
param replicaTimeout int = 3600
param replicaRetryLimit int = 1
@allowed([ 'none', 'monthly' ])
param schedule string = 'none'
param budgetName string
param budgetAmount int
param budgetThresholds array
param budgetStartDate string

var suffix = take(uniqueString(resourceGroup().id, 'ews-pipe'), 6)
var pipeTags = union(tags, { component: 'pipeline' })
var finopsTags = union(tags, { component: 'finops' })
var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  blobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  kvSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logWorkspaceName
}
resource st 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}
resource blob 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' existing = {
  parent: st
  name: 'default'
}
resource pipeContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blob
  name: 'pipeline'
}
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}
resource ag 'Microsoft.Insights/actionGroups@2023-01-01' existing = {
  name: actionGroupName
}

// ---------------------------------------------------------------- image registry + job identity
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'acrews${suffix}'
  location: location
  tags: pipeTags
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource uami 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-ews-pipeline-${suffix}'
  location: location
  tags: pipeTags
}

resource pullRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, uami.id, roles.acrPull)
  scope: acr
  properties: { principalId: uami.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull) }
}
resource blobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(st.id, uami.id, roles.blobDataContributor)
  scope: st
  properties: { principalId: uami.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.blobDataContributor) }
}
resource kvRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, uami.id, roles.kvSecretsUser)
  scope: kv
  properties: { principalId: uami.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.kvSecretsUser) }
}

// ---------------------------------------------------------------- Container Apps job (the Python steps)
resource cae 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-ews-${suffix}'
  location: location
  tags: pipeTags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
    workloadProfiles: [ { name: 'Consumption', workloadProfileType: 'Consumption' } ]
  }
}

var env = [
  { name: 'AZURE_CLIENT_ID', value: uami.properties.clientId }
  { name: 'PIPELINE_STORAGE', value: st.name }
  { name: 'KEY_VAULT_URI', value: kv.properties.vaultUri }
  { name: 'SQL_SERVER', value: sqlServerFqdn }
  { name: 'SQL_DATABASE', value: sqlDatabase }
  { name: 'PBI_USE_MANAGED_IDENTITY', value: '1' }
  { name: 'EWS_APP_URL', value: chatUrl }
]

resource job 'Microsoft.App/jobs@2024-03-01' = if (!empty(image)) {
  name: 'job-ews-${suffix}'
  location: location
  tags: pipeTags
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${uami.id}': {} } }
  properties: {
    environmentId: cae.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: replicaTimeout
      replicaRetryLimit: replicaRetryLimit
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
      registries: [ { server: acr.properties.loginServer, identity: uami.id } ]
    }
    template: {
      containers: [ {
        name: 'pipeline'
        image: image
        args: [ 'validate_raw' ]
        env: env
        resources: { cpu: json(jobCpu), memory: jobMemory }
      } ]
    }
  }
  dependsOn: [ pullRole ]
}

// ---------------------------------------------------------------- Data Factory (the flow)
resource adf 'Microsoft.DataFactory/factories@2018-06-01' = {
  name: 'adf-ews-${suffix}'
  location: location
  tags: pipeTags
  identity: { type: 'SystemAssigned' }
  properties: {}
}

// Data Factory may start the job and read its executions (scoped to the job only)
resource adfOnJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(image)) {
  name: guid(resourceGroup().id, 'job-ews', adf.id, roles.contributor)
  scope: job
  properties: { principalId: adf.identity.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor) }
}

var childDef = loadJsonContent('../pipeline/adf/ews_run_step.json').properties
var parentDef = loadJsonContent('../pipeline/adf/ews_rebuild.json').properties

resource runStep 'Microsoft.DataFactory/factories/pipelines@2018-06-01' = if (!empty(image)) {
  parent: adf
  name: 'ews_run_step'
  properties: {
    description: childDef.description
    variables: childDef.variables
    activities: childDef.activities
    // deployment-specific defaults filled here; everything else comes from the exported definition
    parameters: union(childDef.parameters, {
      job_id: { type: 'String', defaultValue: empty(image) ? '' : job.id }
      image: { type: 'String', defaultValue: image }
      env_json: { type: 'String', defaultValue: string(concat(env, [ { name: 'PIPELINE_RUN_ID', value: '__RUN_ID__' } ])) }
      cpu: { type: 'String', defaultValue: jobCpu }
      memory: { type: 'String', defaultValue: jobMemory }
    })
  }
}

resource rebuild 'Microsoft.DataFactory/factories/pipelines@2018-06-01' = if (!empty(image)) {
  parent: adf
  name: 'ews_rebuild'
  properties: parentDef
  dependsOn: [ runStep ]
}

// optional: monthly re-pull (FDIC revises failure-cost estimates). Triggers deploy stopped; start one with
//   az datafactory trigger start --factory-name <adf> -g <rg> -n ews_monthly
resource monthly 'Microsoft.DataFactory/factories/triggers@2018-06-01' = if (!empty(image) && schedule == 'monthly') {
  parent: adf
  name: 'ews_monthly'
  properties: {
    type: 'ScheduleTrigger'
    typeProperties: {
      recurrence: {
        frequency: 'Month'
        interval: 1
        startTime: '2026-12-01T06:00:00Z'
        timeZone: 'UTC'
        schedule: { monthDays: [ 2 ], hours: [ 6 ], minutes: [ 0 ] }
      }
    }
    pipelines: [ { pipelineReference: { referenceName: 'ews_rebuild', type: 'PipelineReference' }, parameters: {} } ]
  }
  dependsOn: [ rebuild ]
}

// email when a rebuild fails (existing action group)
resource failedAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-ews-pipeline-failed'
  location: 'global'
  tags: pipeTags
  properties: {
    description: 'Bank early-warning rebuild failed in Data Factory (a quality gate or a step error). See ews.pipeline_log.'
    severity: 2
    enabled: true
    scopes: [ adf.id ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [ { name: 'failed', metricName: 'PipelineFailedRuns', operator: 'GreaterThan', threshold: 0, timeAggregation: 'Total', criterionType: 'StaticThresholdCriterion' } ]
    }
    actions: [ { actionGroupId: ag.id } ]
  }
}

// ---------------------------------------------------------------- FinOps: monthly budget on this project's tag
resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: budgetName
  properties: {
    category: 'Cost'
    amount: budgetAmount
    timeGrain: 'Monthly'
    timePeriod: { startDate: budgetStartDate }
    filter: { tags: { name: 'project', operator: 'In', values: [ tags.project ] } }
    notifications: union(toObject(budgetThresholds, t => 'actual_${t}', t => { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: t, thresholdType: 'Actual', contactGroups: [ ag.id ] }), { forecast_100: { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: 100, thresholdType: 'Forecasted', contactGroups: [ ag.id ] } })
  }
}

output acrLoginServer string = acr.properties.loginServer
output acrName string = acr.name
output jobId string = empty(image) ? '' : job.id
output jobName string = empty(image) ? '' : job.name
output factoryName string = adf.name
output identityName string = uami.name
output budgetId string = budget.id
output finopsTags object = finopsTags
