targetScope = 'subscription'

@description('Name of the environment (auto-populated by azd)')
param environmentName string

@description('Primary location for all resources')
param location string = 'eastus2'

@description('Existing resource group to deploy into. Leave empty to create a dedicated lab group.')
param existingResourceGroupName string = ''

@description('Resource ID of the shared Log Analytics workspace that receives the Grubify logs.')
param logAnalyticsWorkspaceId string

var useExistingGroup = !empty(existingResourceGroupName)
var resourceGroupName = useExistingGroup ? existingResourceGroupName : 'rg-${environmentName}'

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = if (!useExistingGroup) {
  name: resourceGroupName
  location: location
}

// Deploy all resources into the resource group
module resources 'resources.bicep' = {
  name: 'resources-deployment'
  scope: resourceGroup(resourceGroupName)
  params: {
    environmentName: environmentName
    location: location
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
  }
  dependsOn: [
    rg
  ]
}

// Outputs consumed by azd and the post-provision script
output AZURE_RESOURCE_GROUP string = resourceGroupName
output AZURE_LOCATION string = location
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = resources.outputs.acrLoginServer
output AZURE_CONTAINER_REGISTRY_NAME string = resources.outputs.acrName
output AZURE_CONTAINER_APPS_ENVIRONMENT_NAME string = resources.outputs.containerAppEnvName
output AZURE_CONTAINER_APPS_ENVIRONMENT_ID string = resources.outputs.containerAppEnvId
output CONTAINER_APP_URL string = resources.outputs.containerAppUrl
output CONTAINER_APP_NAME string = resources.outputs.containerAppName
output LOG_ANALYTICS_WORKSPACE_ID string = logAnalyticsWorkspaceId
