@description('Name of the environment')
param environmentName string

@description('Location for all resources')
param location string

@description('Resource ID of the shared Log Analytics workspace that receives the Grubify logs.')
param logAnalyticsWorkspaceId string

// ============================================================
// Variables: every resource carries the stl- (starter lab) prefix
// ============================================================
var uniqueSuffix = uniqueString(resourceGroup().id, environmentName)
var containerAppEnvName = 'stl-cae-${uniqueSuffix}'
var containerAppName = 'stl-ca-grubify-${uniqueSuffix}'
var registryName = 'stlacr${uniqueSuffix}'
var tags = {
  workload: 'starterlab'
  'azd-env-name': environmentName
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: last(split(logAnalyticsWorkspaceId, '/'))
  scope: resourceGroup(split(logAnalyticsWorkspaceId, '/')[2], split(logAnalyticsWorkspaceId, '/')[4])
}

// ============================================================
// Module: Container App (Grubify API)
// ============================================================
module containerApp 'modules/container-app.bicep' = {
  name: 'container-app'
  params: {
    location: location
    containerAppEnvName: containerAppEnvName
    containerAppName: containerAppName
    registryName: registryName
    tags: tags
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    logAnalyticsWorkspaceKey: workspace.listKeys().primarySharedKey
  }
}

// ============================================================
// Module: Alert Rules
// ============================================================
module alertRules 'modules/alert-rules.bicep' = {
  name: 'alert-rules'
  params: {
    containerAppId: containerApp.outputs.containerAppId
    environmentName: environmentName
    tags: tags
  }
}

// ============================================================
// Outputs
// ============================================================
output containerAppUrl string = containerApp.outputs.containerAppUrl
output containerAppName string = containerApp.outputs.containerAppName
output containerAppEnvName string = containerApp.outputs.containerAppEnvName
output containerAppEnvId string = containerApp.outputs.containerAppEnvId
output acrName string = containerApp.outputs.acrName
output acrLoginServer string = containerApp.outputs.acrLoginServer
