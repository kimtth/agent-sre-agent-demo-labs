using './main.bicep'

param environmentName = readEnvironmentVariable('AZURE_ENV_NAME', 'srelab')
param location = readEnvironmentVariable('AZURE_LOCATION', 'eastus2')
param existingResourceGroupName = readEnvironmentVariable('STARTER_RESOURCE_GROUP', '')
param logAnalyticsWorkspaceId = readEnvironmentVariable('STARTER_LOG_ANALYTICS_ID')
