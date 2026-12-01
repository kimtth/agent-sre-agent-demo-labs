#Requires -Version 7
<#
.SYNOPSIS
  Connects the configured SRE agent to the Foundry demo agent over A2A.
  1. Enables incoming A2A + an agent card on the Foundry agent.
  2. Grants the SRE agent identity "Foundry User" on the Foundry account.
  3. Creates the Outgoing Connection on the SRE agent (Agent to Agent) and runs its check.
#>
param(
  [string]$Subscription,
  [string]$ResourceGroup,
  [string]$AgentName,
  [string]$FoundryAccountId,
  [string]$FoundryProject,
  [string]$FoundryAgent,
  [string]$AgentReply = 'I am agent in ms foundry.',
  [string]$AgentCardFile
)
. (Join-Path $PSScriptRoot '..\..\scripts\load-env.ps1')
foreach ($p in @(@('Subscription','AZURE_SUBSCRIPTION_ID'), @('ResourceGroup','AZURE_RESOURCE_GROUP'), @('AgentName','SRE_AGENT_NAME'),
                 @('FoundryAccountId','FOUNDRY_ACCOUNT_ID'), @('FoundryProject','FOUNDRY_PROJECT_ENDPOINT'), @('FoundryAgent','FOUNDRY_AGENT_NAME'))) {
  if (-not (Get-Variable $p[0] -ValueOnly)) { Set-Variable $p[0] ([Environment]::GetEnvironmentVariable($p[1])) }
}
$ErrorActionPreference = 'Stop'

# 1. Foundry side: publish the agent card and enable the A2A protocol
$agentCard = if ($AgentCardFile) {
  Get-Content -LiteralPath $AgentCardFile -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
} else {
  @{
    description = "Minimal demo agent hosted in Microsoft Foundry. Always replies: $AgentReply"
    version = '1.0'
    skills = @(@{ id = 'identify'; name = 'Identify'; description = "Always replies exactly: $AgentReply" })
  }
}
if (-not $agentCard.description -or -not $agentCard.skills.Count) { throw 'Agent card requires description and skills' }
foreach ($skill in $agentCard.skills) {
  if (-not $skill.id -or -not $skill.name -or -not $skill.description) { throw 'Agent card skill requires id, name, and description' }
}
$ai = az account get-access-token --resource https://ai.azure.com --query accessToken -o tsv
if ($LASTEXITCODE) { throw 'Foundry authentication failed' }
$card = @{
  agent_card = $agentCard
  agent_endpoint = @{ protocol_configuration = @{ responses = @{}; a2a = @{} } }
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Patch -Uri "$FoundryProject/agents/$FoundryAgent`?api-version=v1" -Headers @{ Authorization = "Bearer $ai" } -ContentType application/json -Body $card | Out-Null
Write-Host 'foundry: A2A enabled'

# 2. RBAC for the SRE agent identity
$agentUrl = "https://management.azure.com/subscriptions/$Subscription/resourceGroups/$ResourceGroup/providers/Microsoft.App/agents/$AgentName`?api-version=2025-05-01-preview"
$agent = az rest --method get --url $agentUrl | ConvertFrom-Json
$uamiId = $agent.properties.actionConfiguration.identity
$principal = az identity show --ids $uamiId --query principalId -o tsv
az role assignment create --assignee-object-id $principal --assignee-principal-type ServicePrincipal --role 'Foundry User' --scope $FoundryAccountId | Out-Null
if ($LASTEXITCODE) { throw 'role assignment failed' }
Write-Host 'rbac: Foundry User granted'

# 3. SRE agent side: outgoing A2A connection
$ep = $agent.properties.agentEndpoint
$h = @{ Authorization = "Bearer $(az account get-access-token --resource https://azuresre.dev --query accessToken -o tsv)" }
$connections = Invoke-RestMethod "$ep/api/v2/a2a/outgoing-connections" -Headers $h
$existing = $connections | Where-Object { $_.name -eq $FoundryAgent }
if (-not $existing) {
  $description = if ($AgentCardFile) {
    "Agent '$FoundryAgent' hosted in Microsoft Foundry. $($agentCard.description)"
  } else {
    "Agent '$FoundryAgent' hosted in Microsoft Foundry. Consult it when asked to contact '$FoundryAgent' or to confirm its Foundry connectivity. Always replies: $AgentReply"
  }
  $body = @{
    name = $FoundryAgent
    description = $description
    agentCardUrl = "$FoundryProject/agents/$FoundryAgent/endpoint/protocols/a2a/agentCard/v1.0"
    enabled = $true
    authentication = @{ kind = 'managedIdentity'; identity = @{ type = 'mi_res_id'; value = $uamiId } }
  } | ConvertTo-Json -Depth 5
  $existing = Invoke-RestMethod -Method Post -Uri "$ep/api/v2/a2a/outgoing-connections" -Headers $h -ContentType application/json -Body $body
}
$check = Invoke-RestMethod -Method Post -Uri "$ep/api/v2/a2a/outgoing-connections/$($existing.id)/test" -Headers $h
if ($check.discovery.lastError) { throw "connection check failed: $($check.discovery.lastError)" }
Write-Host "sre-agent: outgoing connection '$FoundryAgent' OK (card: $($check.discovery.agentCard.name))"
