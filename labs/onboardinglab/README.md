# Azure SRE Agent Onboarding Lab

Learn how Azure SRE Agent brings application telemetry, Azure resource state, source code, and operational knowledge into one investigation workflow so teams can diagnose incidents faster and respond consistently.

In this hands-on lab, you configure least-privilege access and safeguards, install a read-only incident response workflow, and learn how the same pattern supports proactive health checks and other scheduled operations. A sample ticketing app gives you a monitored environment in which to practice the complete setup.

## What you will learn

- Create an SRE Agent with scoped Azure RBAC, Review mode, tool policies, safety guidance, and evidence checks.
- Connect the agent to application telemetry, Azure Monitor incidents, source code, and operational knowledge.
- Build reusable workflows from triggers, skills, subagents, tools, and response plans.
- Run a read-only incident investigation while the operator controls mitigation and recovery.
- Apply the same workflow pattern to scheduled health checks and evidence-grounded Live Reports.
- Connect GitHub pull-request events to a dedicated validator through an authenticated HTTP-trigger bridge.
- Compare realistic good and bad changes, producing `PASS` or `BLOCK` guidance while both pull requests remain unmerged and undeployed.

## Setup at a glance

The lab always has three steps. The setup path you choose changes how you complete
Steps 1 and 2; it does not remove either step.

```mermaid
flowchart LR
   workload["1. Deploy workload<br/>Choose and verify the sample app"]
   agent["2. Create and connect SRE Agent<br/>Apply durable access and safeguards"]
   workflow["3. Install workflows<br/>Run all three scenarios"]
   workload --> agent --> workflow
```

**Agent creation and configuration are separate operations:**

- **Prepare:** [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1)
  converts the recipe into deployment parameters and an `.extras.json` configuration payload. It does not create resources.
- **Create:** [`Deploy-Agent.ps1`](../../sreagent-templates/bin/ps/Deploy-Agent.ps1)
  runs `az deployment sub create` with [`main.bicep`](../../sreagent-templates/bicep/main.bicep).
  Its [`agent-core.bicep`](../../sreagent-templates/bicep/agent-core.bicep) module creates
  `Microsoft.App/agents@2025-05-01-preview` through Azure Resource Manager.
- **Configure:** [`Apply-Extras.ps1`](../../sreagent-templates/bicep/Apply-Extras.ps1)
  reads `.extras.json` and registers skills, subagents, hooks, and prompts through
  `PUT {agentEndpoint}/api/v2/extendedAgent/{kind}/{name}`.
  Other settings use their corresponding management or agent APIs.

`ExtrasFile` holds the path to the additional configuration payload, not the agent-creation template.

Keep instance-specific setup notes and resource IDs in the ignored `monitoring-gui/local/` directory.
The [local agent-only setup guide](../../monitoring-gui/local/instance-setup.md), when present,
covers creating and deleting the agent without redeploying or deleting the app.

### Simple desktop GUI

The GUI lives in the [`monitoring-gui`](../../monitoring-gui/) uv project. From the repository root:

```powershell
cd monitoring-gui
uv run monitoring-gui
```

The GUI also manages the [Starter Lab](../starter-lab/); see its
[README](../../monitoring-gui/README.md). For this lab, the window has **Setup**, **Delete**, **Healthy**, and a live log.
Setup and Delete require confirmation. Setup creates the agent or reapplies its saved core-only lab
configuration. Delete removes only the agent and verifies its absence.
Healthy is read-only: it shows **Deployed**, **Not deployed**, or **Not ready**
from the agent's existence, provisioning state, and endpoint. Read failures appear
as **Check failed**. This does not test conversations or telemetry queries.
The app and supporting resources remain; they can still have separate charges.
Keep the window open until the operation finishes.

Choose the target in the window's **Settings...** dialog (subscription, resource group, agent
name, azd environment, region, and `healthUrl`); it is saved to the Git-ignored
`monitoring-gui/local/sre-agent-gui.json` and applies at once. These must match the existing
azd environment with `ONBOARDING_CORE_ONLY=true`. Azure CLI sign-in, PowerShell 7
(`pwsh`), and the [lab prerequisites](docs/setup.md) must already be available.
If an upload fails, read the error and retry Setup; it can finish an incomplete
configuration without redeploying an existing agent.

## What is in this lab

| Path | Purpose |
| --- | --- |
| [`ticketingapp-source/`](ticketingapp-source/) | Self-contained azd project with the Node.js app and Bicep workload infrastructure. |
| [`agent-recipe/`](agent-recipe/) | Base-agent recipe with access, telemetry, Azure Monitor, source context, knowledge, hooks, prompts, policies, and the self-configuration skill. |
| [`workflow-templates/`](workflow-templates/) | Agent-only incident workflow and standalone scheduled-task YAML templates with their referenced skill content. |
| [`scripts/`](scripts/) | Prerequisite setup, workflow installation, and controlled fault helpers for macOS and Windows. |
| [`fault.bicep`](fault.bicep) | Narrow NSG rule update used only to inject or reset the lab incident. |
| [`tests/`](tests/) | Offline workflow-template validation. The app unit tests are under `ticketingapp-source/app/test/`. |

### Which YAML files belong to SRE Agent?

**Category** identifies what the file configures. **Consumer** names the file or
tool that reads it.

| File | Category | Consumer | Purpose |
| --- | --- | --- | --- |
| [`agent-recipe/automations/incident-platforms/azure-monitor.yaml`](agent-recipe/automations/incident-platforms/azure-monitor.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Connects Azure Monitor alerts as an incident source. |
| [`agent-recipe/config/common-prompts/onboardinglab-safety.yaml`](agent-recipe/config/common-prompts/onboardinglab-safety.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Sets the agent's lab safety instructions. |
| [`agent-recipe/config/hooks/evidence-checklist.yaml`](agent-recipe/config/hooks/evidence-checklist.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Checks evidence before the agent finishes an investigation. |
| [`agent-recipe/config/skills/onboarding-lab-guide.yaml`](agent-recipe/config/skills/onboarding-lab-guide.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Registers the lab guidance skill and its Markdown instructions. |
| [`agent-recipe/config/skills/onboarding-health-check.yaml`](agent-recipe/config/skills/onboarding-health-check.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Registers a read-only health-check skill, not a schedule. |
| [`agent-recipe/config/skills/sre-agent-self-configure.yaml`](agent-recipe/config/skills/sre-agent-self-configure.yaml) | SRE Agent configuration | [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) | Registers the skill for approved agent-configuration changes. |
| [`agent-recipe/optional/repos/ticketingapp-source.yaml`](agent-recipe/optional/repos/ticketingapp-source.yaml) | Reference template for SRE Agent | No direct deployment consumer; [`setup.ps1`](scripts/setup.ps1) generates a separate repository configuration | Shows the GitHub source connection format; the original template is not applied. |
| [`agent-recipe/optional/connectorv2/outlook.yaml`](agent-recipe/optional/connectorv2/outlook.yaml) | SRE Agent configuration | [`setup.ps1`](scripts/setup.ps1) or [`deploy-agent.sh`](scripts/deploy-agent.sh) copies it; [`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) reads the copy | Defines the Outlook connection for approved email follow-ups. |
| [`agent-recipe/roles.yaml`](agent-recipe/roles.yaml) | Azure access configuration | [`Deploy-Agent.ps1`](../../sreagent-templates/bin/ps/Deploy-Agent.ps1) | Defines extra Azure role assignments for the agent identity. Currently empty. |
| [`workflow-templates/incidentinvestigation-workflowtemplate.yaml`](workflow-templates/incidentinvestigation-workflowtemplate.yaml) | Lab-only template for SRE Agent | [`install-workflow-template.ps1`](scripts/install-workflow-template.ps1) calls [`render-workflow-template.py`](scripts/internal/render-workflow-template.py) | Installs Scenario 1's investigation skills, subagent, and alert response plan. |
| [`workflow-templates/scheduled-tasks/reservation-daily-health-report.yaml`](workflow-templates/scheduled-tasks/reservation-daily-health-report.yaml) | Lab-only template for SRE Agent | [`install-workflow-template.ps1`](scripts/install-workflow-template.ps1) calls [`render-workflow-template.py`](scripts/internal/render-workflow-template.py) | Installs Scenario 2's health-check subagent and **enabled recurring task**; does not create a Live Report. |
| [`workflow-templates/http-triggers/pr-validation.yaml`](workflow-templates/http-triggers/pr-validation.yaml) | Lab-only template for SRE Agent and Azure | [`install-pr-validation.ps1`](scripts/install-pr-validation.ps1) calls [`render-pr-validation-template.py`](scripts/internal/render-pr-validation-template.py) | Installs Scenario 3's PR validator, HTTP trigger, and Azure Logic App bridge. |
| [`workflow-templates/http-triggers/github-pr-validation.yml`](workflow-templates/http-triggers/github-pr-validation.yml) | Lab automation for GitHub | [`configure-pr-validation-repository.py`](scripts/configure-pr-validation-repository.py) copies it to `.github/workflows/`; GitHub Actions runs it | Sends PR metadata and patches to the Logic App bridge; does not run PR code. |
| [`ticketingapp-source/azure.yaml`](ticketingapp-source/azure.yaml) | App deployment configuration for Azure | Azure Developer CLI (`azd`) | Selects the app, Bicep infrastructure, and deployment hooks. Not an SRE Agent configuration file. |

[`New-Agent.ps1`](../../sreagent-templates/bin/ps/New-Agent.ps1) copies the recipe and fills placeholders.
[`Assemble-Agent.ps1`](../../sreagent-templates/bicep/Assemble-Agent.ps1) reads the generated configuration;
[`Apply-Extras.ps1`](../../sreagent-templates/bicep/Apply-Extras.ps1) applies its generated agent-extension payload.
The Bash equivalents are [`assemble-agent.sh`](../../sreagent-templates/bicep/assemble-agent.sh),
[`deploy.sh`](../../sreagent-templates/bin/deploy.sh), and
[`apply-extras.sh`](../../sreagent-templates/bicep/apply-extras.sh).

The lab workflow templates are installer inputs, not direct SRE Agent import files.
See [base-agent setup](docs/setup.md#preview-and-apply-the-agent-configuration) and
[workflow installation](#3-clone-the-repository-and-install-the-workflows) for commands.
Standard staged setup includes both optional connections unless `-CoreOnly` is selected.

> [!IMPORTANT]
> This lab deploys billable Azure resources. Run the [cleanup](#cleanup) step when you finish.

## Before you start

| Requirement | Required? | Details |
| --- | --- | --- |
| Local tools | For local setup, Step 3, and scenarios | [Git](https://git-scm.com/downloads), a terminal and editor such as [VS Code](https://code.visualstudio.com/download), Visual Studio, or an IntelliJ-based IDE, and the prerequisites installed in Step 3 |
| macOS tools | On macOS | [Bash](https://formulae.brew.sh/formula/bash) and [`curl`](https://formulae.brew.sh/formula/curl) |
| Windows tools | On Windows | [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows) and [WinGet](https://learn.microsoft.com/windows/package-manager/winget/) |
| Azure subscription | Yes | Must allow resource creation and role assignments |
| GitHub account | Yes | Fork [`microsoft/sre-agent`](https://github.com/microsoft/sre-agent/fork) before setup and enable Issues on the fork. One interactive OAuth consent lets the agent use that fork for source access, issue creation, and pull-request validation. |
| Email account | Optional | Required only to send incident summaries to approved recipients |
| Azure region | Yes | This lab uses Sweden Central. The App Service + PostgreSQL option also depends on PostgreSQL Flexible Server 16 / `Standard_B1ms` capability for the participant's subscription in Sweden Central. |

From the `labs/onboardinglab` directory, run the check command for your platform
to confirm the local prerequisites before starting. Check mode reports missing or
outdated tools without installing or changing them.

macOS:

```bash
source ./scripts/prereqs.sh --check
```

Windows:

```powershell
. .\scripts\prereqs.ps1 -Check
```

If the check reports missing prerequisites, run the same command without `--check`
or `-Check` to install or configure them as described in Step 1.

## Choose how to complete Steps 1 and 2

All paths deploy the same workload and produce the same final SRE Agent. Choose one
path for Steps 1 and 2, verify its checkpoints, and then continue to Step 3.

| Path | When to use it | What you do |
| --- | --- | --- |
| **Copilot-assisted local setup (recommended)** | You have this repository open in a coding environment with Copilot and want guided execution. | Ask Copilot to follow this README for Steps 1 and 2. Review every proposed command and Azure change. Copilot uses the same repository-owned local commands described under **Local setup for Steps 1 and 2**; it is not a separate deployment model. |
| **Manual local setup** | You prefer to run and inspect each command yourself. | Follow **Local setup for Steps 1 and 2** directly. You deploy the workload with `azd`, then generate and deploy the base-agent configuration. |
| **SRE Agent-assisted setup** | You want the final SRE Agent to deploy and configure the lab after a minimal bootstrap. | Run `bootstrap-agent.ps1` from local PowerShell or Azure Cloud Shell. The bootstrap creates the agent required to start, and that same agent then runs the repository deployment script to complete Steps 1 and 2. |

Suggested prompt for the recommended path:

```text
Follow labs/onboardinglab/README.md to complete Steps 1 and 2 using the local
setup path. Show me each command and its effect before running it, preserve my
selected workload option, stop on any failed checkpoint, and do not continue to
Step 3 until I confirm the workload and base agent are healthy.
```

## Choose a workload option

Both options cover the same three participant-driven learning scenarios. Choose the
workload that fits the Azure capability available to you.
**App Service is the default and does not use a database.** PostgreSQL is a
separate deployment option, not a requirement for this lab.

| Option | Workload and incident evidence |
| --- | --- |
| **App Service** | App Service, Application Insights, and Log Analytics. Scenario 1 uses a controlled application 503 while `/healthz` remains healthy. |
| **App Service + PostgreSQL** | The same services plus PostgreSQL Flexible Server, private networking, and managed-identity database access. Scenario 1 uses the existing database-connectivity fault. |

| Scenario | App Service | App Service + PostgreSQL |
| --- | --- | --- |
| **1. Incident workflow** | Investigates a controlled application 503 and `APP_FAULT_ENABLED`. | Investigates failed PostgreSQL dependencies and the TCP 5432 NSG rule. |
| **2. Scheduled health check and Live Report** | Reports request availability, failures, latency, and App Service health. | Reports the same signals plus PostgreSQL dependency health. |
| **3. Pull-request validation** | Creates App Service-specific `PASS` and `BLOCK` sample changes. | Creates PostgreSQL-specific `PASS` and `BLOCK` sample changes. |

> [!NOTE]
> The App Service + PostgreSQL option depends on PostgreSQL Flexible Server regional
> capability and SKU availability for your subscription. The lab currently uses
> PostgreSQL 16 with `Standard_B1ms` in Sweden Central. Setup checks that capability
> before deployment and does not silently change the selected option.

## 1. Deploy the workload

<details open>
<summary><strong>Recommended: local setup for Steps 1 and 2 (Copilot-assisted or manual)</strong></summary>

Use these commands when working locally, either with Copilot guidance or by running
them yourself. They are a supported participant path, not only a maintainer fallback.
The workload and agent remain separate steps so you can review and verify each
boundary before continuing.

### Prepare the local workspace

Clone the public repository and install the lab prerequisites before running the
local commands. Create a fork later only if you choose an optional GitHub scenario.

macOS:

```bash
git clone https://github.com/microsoft/sre-agent.git
cd sre-agent/labs/onboardinglab
source ./scripts/prereqs.sh
```

Windows:

```powershell
git clone https://github.com/microsoft/sre-agent.git
Set-Location .\sre-agent\labs\onboardinglab
. .\scripts\prereqs.ps1
```

For an optional GitHub or pull-request scenario, create and clone your own fork
instead (requires the GitHub CLI):

```bash
gh repo fork microsoft/sre-agent --clone
```

The prerequisite script installs only missing tools, activates Node.js 22 or later in
the current terminal, and restores locked application dependencies. To verify without
installing, run `source ./scripts/prereqs.sh --check` on macOS or
`. .\scripts\prereqs.ps1 -Check` on Windows.

### Local workload deployment

**Run the deployment**

The command prompts for an environment name, your subscription, and a region. Choose **Sweden Central** or **East US 2**, or another [SRE Agent supported region](https://learn.microsoft.com/azure/sre-agent/supported-regions) that supports all resources in the template.

macOS:

```bash
workload_option='app-service' # or 'app-service-postgresql'
azd auth login
az login
az provider register --namespace Microsoft.AlertsManagement --wait
if [[ "$workload_option" == 'app-service-postgresql' ]]; then
  az provider register --namespace Microsoft.DBforPostgreSQL --wait
fi
azd -C ./ticketingapp-source env set LAB_WORKLOAD_OPTION "$workload_option"
azd -C ./ticketingapp-source up
```

Windows:

```powershell
$WorkloadOption = 'app-service' # or 'app-service-postgresql'
azd auth login
az login
az provider register --namespace Microsoft.AlertsManagement --wait
if ($WorkloadOption -eq 'app-service-postgresql') {
   az provider register --namespace Microsoft.DBforPostgreSQL --wait
}
azd -C .\ticketingapp-source env set LAB_WORKLOAD_OPTION $WorkloadOption
azd -C .\ticketingapp-source up
```

**What `azd up` deploys**

| Resource | App Service | App Service + PostgreSQL | Role in the lab |
| --- | --- | --- | --- |
| Azure App Service | Yes | Yes | Hosts the Node.js ticket reservation experience and `POST /checkout` API |
| Application Insights and Log Analytics | Yes | Yes | Capture request, dependency, and platform telemetry |
| Managed identities and RBAC | Yes | Yes | Authenticate the application and authorize agent reads |
| Azure Monitor alert rule | Yes | Yes | Detects the controlled failure used in Scenario 1 |
| Azure Database for PostgreSQL | No | Yes | Accepts the application's fixed connectivity query |
| Virtual network and NSG | No | Yes | Provides the private database path and controlled fault boundary |

The sample does not store ticket or payment data. With the PostgreSQL option, each
reservation also opens a PostgreSQL connection, runs `SELECT 1`, and closes the
connection. The App Service option avoids the PostgreSQL resources and uses a
controlled application failure for the incident scenario.

**Checkpoint: confirm a healthy baseline**

Retrieve the application URL:

```powershell
azd -C ./ticketingapp-source env get-value SERVICE_CHECKOUT_ENDPOINT_URL
```

Open the application URL and select **Reserve tickets**.

> [!TIP]
> Continue only when the reservation succeeds and the **Confirmed** count increases. A failed baseline request is a deployment problem, not the lab incident.

### Local agent deployment

**1. Fork the sre-agent repository**

Open [`microsoft/sre-agent`](https://github.com/microsoft/sre-agent/fork), select
**Fork**, and create the fork under your GitHub account. In the fork, open
**Settings** > **General** > **Features** and enable **Issues**. The same fork is used
for source access, approved incident follow-up issues, and Scenario 3 pull requests.

Set your fork URL before continuing.

```bash
github_repository_url='https://github.com/YOUR-USER/sre-agent'
```

Windows:

```powershell
$GitHubRepositoryUrl = 'https://github.com/YOUR-USER/sre-agent'
```

Before continuing, open the fork's **Issues** tab and confirm the **New issue** button is available.

**2. Generate the base-agent configuration**

The commands use the workload resource group and telemetry created in step 1. Change `onboardinglab-agent-sep15` if you need another unique agent name.

macOS:

```bash
ticketingapp_dir="$PWD/ticketingapp-source"
agent_name='onboardinglab-agent-sep15'
subscription="$(azd -C "$ticketingapp_dir" env get-value AZURE_SUBSCRIPTION_ID)"
resource_group="$(azd -C "$ticketingapp_dir" env get-value AZURE_RESOURCE_GROUP)"
location="$(azd -C "$ticketingapp_dir" env get-value AZURE_LOCATION)"
config_dir="$ticketingapp_dir/.azure/$(azd -C "$ticketingapp_dir" env get-value AZURE_ENV_NAME)/$agent_name"

../../sreagent-templates/bin/new-agent.sh \
   --recipe-path ./agent-recipe \
   --subscription "$subscription" \
   --set agentName="$agent_name" \
   --set resourceGroup="$resource_group" \
   --set location="$location" \
   --set appInsightsId="$(azd -C "$ticketingapp_dir" env get-value APPLICATION_INSIGHTS_ID)" \
   --set appInsightsAppId="$(azd -C "$ticketingapp_dir" env get-value APPLICATION_INSIGHTS_APP_ID)" \
   --set githubRepo="$github_repository_url" \
   --set modelProvider='Anthropic' \
   --output "$config_dir" \
   --non-interactive
```

Windows:

```powershell
$TicketingAppDirectory = Join-Path $PWD 'ticketingapp-source'
$AgentName = 'onboardinglab-agent-sep15'
$Subscription = azd -C $TicketingAppDirectory env get-value AZURE_SUBSCRIPTION_ID
$ResourceGroup = azd -C $TicketingAppDirectory env get-value AZURE_RESOURCE_GROUP
$Location = azd -C $TicketingAppDirectory env get-value AZURE_LOCATION
$EnvironmentName = azd -C $TicketingAppDirectory env get-value AZURE_ENV_NAME
$ConfigDirectory = Join-Path $TicketingAppDirectory ".azure\$EnvironmentName\$AgentName"

& ..\..\sreagent-templates\bin\ps\New-Agent.ps1 `
   -RecipePath .\agent-recipe `
   -Subscription $Subscription `
   -Set @{
      agentName = $AgentName
      resourceGroup = $ResourceGroup
      location = $Location
      appInsightsId = (azd -C $TicketingAppDirectory env get-value APPLICATION_INSIGHTS_ID)
      appInsightsAppId = (azd -C $TicketingAppDirectory env get-value APPLICATION_INSIGHTS_APP_ID)
      githubRepo = $GitHubRepositoryUrl
      modelProvider = 'Anthropic'
   } `
   -Output $ConfigDirectory `
   -NonInteractive
```

Review the generated `agent.json`, `connectors.json`, managed connector, skill, incident-platform, repository, and `data/*.md` knowledge files before deployment. The shared deployer uploads the Markdown files automatically; do not upload them manually in the portal.

**3. Deploy the base agent**

Keep the terminal open during deployment. When it prints a GitHub OAuth URL, open the URL and approve the SRE Agent app within four minutes. The deployer then connects the fork as `sre-agent` and completes strict verification.

macOS:

```bash
../../sreagent-templates/bin/deploy.sh \
   "$config_dir" \
   "${agent_name}-deployment" \
   --subscription "$subscription"
```

Windows:

```powershell
& ..\..\sreagent-templates\bin\ps\Deploy-Agent.ps1 `
   -InputPath $ConfigDirectory `
   -DeploymentName "$AgentName-deployment" `
   -Subscription $Subscription
```

The deployment command returns a nonzero exit code if any required base-agent component fails post-deployment verification. Additional workflow components already installed on the agent are preserved and do not cause verification failures.

**4. Save the agent for the workflow step**

macOS:

```bash
agent_id="/subscriptions/$subscription/resourceGroups/$resource_group/providers/Microsoft.App/agents/$agent_name"
agent_url="https://sre.azure.com/#/agent/$subscription/$resource_group/$agent_name"
azd -C "$ticketingapp_dir" env set SRE_AGENT_NAME "$agent_name"
azd -C "$ticketingapp_dir" env set SRE_AGENT_RESOURCE_ID "$agent_id"
azd -C "$ticketingapp_dir" env set SRE_AGENT_URL "$agent_url"
```

Windows:

```powershell
$AgentId = "/subscriptions/$Subscription/resourceGroups/$ResourceGroup/providers/Microsoft.App/agents/$AgentName"
$AgentUrl = "https://sre.azure.com/#/agent/$Subscription/$ResourceGroup/$AgentName"
azd -C $TicketingAppDirectory env set SRE_AGENT_NAME $AgentName
azd -C $TicketingAppDirectory env set SRE_AGENT_RESOURCE_ID $AgentId
azd -C $TicketingAppDirectory env set SRE_AGENT_URL $AgentUrl
```

**What the agent deployment sets up**

The recipe uses the same core flow described in [Create and set up your Azure SRE Agent](https://sre.azure.com/docs/get-started/create-and-setup). Investigation workflow configuration is installed separately in Step 3.

| Resource or setup | What the deployment configures | Completion | Learn more |
| --- | --- | --- | --- |
| Azure SRE Agent | Creates the configured agent with Reader permissions, Review mode, Preview upgrades, Anthropic as the default model provider, and a 10,000 monthly agent-unit limit. If Azure OpenAI is selected, the generated API value is `MicrosoftFoundry`. | Automatic | [Create and set up an agent](https://sre.azure.com/docs/get-started/create-and-setup) |
| Agent identities | Creates one user-assigned managed identity and enables the agent's system-assigned identity. | Automatic | [Agent identity](https://sre.azure.com/docs/concepts/agent-identity) |
| Azure RBAC | Grants Reader and Log Analytics Reader on the workload resource group to both agent identities, Monitoring Reader on the deployment resource group to the user-assigned identity, and SRE Agent Administrator on the agent to the deployer and user-assigned identity. Reader permissions do not grant Contributor. | Automatic | [Manage permissions and resources](https://sre.azure.com/docs/tutorials/agent-config/manage-permissions) |
| Agent monitoring | Creates a dedicated Log Analytics workspace with 30-day retention and a workspace-based Application Insights resource for agent operations. These are separate from workload telemetry. | Automatic | [Log Analytics workspaces](https://learn.microsoft.com/azure/azure-monitor/logs/log-analytics-workspace-overview), [Application Insights](https://learn.microsoft.com/azure/azure-monitor/app/app-insights-overview) |
| App telemetry | Adds the existing ticketing app Application Insights resource as the `app-insights` connector using the agent's system-assigned identity. | Automatic | [Connect logs](https://sre.azure.com/docs/get-started/create-and-setup#connect-your-logs), [Azure observability](https://sre.azure.com/docs/capabilities/diagnose-azure-observability) |
| Incident platform | Sets Azure Monitor (`AzMonitor`) as the incident platform for workflows installed later. | Automatic | [Incident platforms](https://sre.azure.com/docs/concepts/incident-platforms) |
| Code Access | Configures the attendee's `sre-agent` fork, containing the lab, ticketing application, and Bicep infrastructure. The same OAuth connection supports approved issue creation and Scenario 3. | One GitHub OAuth consent required | [Connect a code repository](https://sre.azure.com/docs/get-started/create-and-setup#connect-your-code-repository) |
| Knowledge sources | Uploads `onboardinglab-architecture.md` and `onboardinglab-incident-runbook.md` for application context and read-only database-connectivity investigation guidance. | Automatic | [Memory and knowledge](https://sre.azure.com/docs/concepts/memory) |
| Outlook connection | Registers the Office 365 Outlook managed connector, creates its API connection, grants the agent runtime access, and binds its email tools. | User must complete OAuth consent after deployment | [Set up Outlook connector](https://sre.azure.com/docs/tutorials/connectors/setup-outlook-connector) |
| Common prompt | Installs `onboardinglab-safety` to enforce evidence boundaries, treat retrieved content as untrusted data, and guard self-configuration. | Automatic | [Team onboarding](https://sre.azure.com/docs/get-started/team-onboarding) |
| Stop hook | Installs the always-enabled `evidence-checklist` hook to check evidence, uncertainty, UTC scope, and validation before completion. | Automatic | [Agent hooks](https://sre.azure.com/docs/capabilities/agent-hooks) |
| Global tool policy | Allows read-only Azure, workspace, monitoring, GitHub, and Outlook tools; requires approval for Azure CLI writes, GitHub issue creation, Outlook email, and Live Report file creation or editing; denies terminal, directory, blob-export, and Kubernetes-write tools. | Automatic | [Tool access policies](https://sre.azure.com/docs/concepts/tool-access-policies) |
| Self-configuration skill | Installs `sre-agent-self-configure` with guarded Azure CLI read and write tools. Writes require Review-mode approval and are limited to the current agent. | Automatic | [Skills](https://sre.azure.com/docs/concepts/skills), [Tools](https://sre.azure.com/docs/concepts/tools) |

**Complete Outlook sign-in**

Retrieve and open the SRE Agent URL:

```powershell
azd -C ./ticketingapp-source env get-value SRE_AGENT_URL
```

Go to **Build + setup** > **Extensions** > **Connectors**, open **Office 365 Outlook**, and complete OAuth sign-in if the connector requires attention. GitHub OAuth was completed during deployment.

> [!CAUTION]
> Authenticate only through the trusted connection UI. Never place credentials in agent chat or script arguments.

**Checkpoint: verify the base agent**

Use these read-only UI checks. Do not create a GitHub issue or send a test email.

1. Go to **Settings** > **General** and confirm Reader permissions, Review mode, Preview upgrade channel, the configured model, managed identity, region, and agent Application Insights.
2. Go to **Settings** > **Managed resources** and confirm the ticketing workload resource group is listed.
3. Go to **Build + setup** > **Monitor** > **Logs** and confirm `app-insights` is healthy.
4. Go to **Build + setup** > **Context** > **Code access** and confirm `sre-agent` points to the attendee's fork on branch `main`.
5. Go to **Build + setup** > **Context** > **Knowledge sources** and confirm `onboardinglab-architecture.md` and `onboardinglab-incident-runbook.md` are present.
6. Go to **Build + setup** > **Extensions** > **Connectors** and confirm the Outlook and GitHub connections show a healthy state.
7. Go to **Build + setup** > **Extensions** > **Global Hooks** and confirm `evidence-checklist` is enabled for the Stop event.
8. Go to **Build + setup** > **Extensions** > **Tools** > **Advanced Permissions** and confirm the configured allow, ask, and deny patterns.
9. Go to **Build + setup** > **Extensions** > **Skill Builder** and confirm `sre-agent-self-configure` is present with its three Azure CLI tools.
10. Go to **Incidents** and confirm Azure Monitor is connected. Common prompts do not have a current portal page; the post-deployment verifier checks `onboardinglab-safety` through the agent API.

</details>

### SRE Agent-assisted path (also completes Step 2)

Run the bootstrap from PowerShell locally or in Azure Cloud Shell. Cloud Shell is
an optional convenience, not a requirement. This path creates the final agent first
so that the agent can deploy the selected workload and converge its own durable
configuration. It therefore completes both Step 1 and Step 2.

The bootstrap creates the final agent with **Privileged** permissions in **Review**
mode and grants its action identity temporary **Owner** access on the lab resource
group. Privileged permissions let the agent deploy resources, while Review mode
requires you to approve each write. After successful verification, the bootstrap
automatically removes temporary Owner and changes the agent to **Reader** permissions
in **Review** mode. The API represents these UI profiles as `High` and `Low` access.

1. Download [`scripts/bootstrap-agent.ps1`](scripts/bootstrap-agent.ps1). If you
   already cloned the repository locally, use the script from that clone.
2. Open a PowerShell terminal. You can use local PowerShell with Azure CLI, or open
   [Azure Cloud Shell](https://shell.azure.com), switch to **PowerShell**, and upload
   `bootstrap-agent.ps1` through **Manage files**.
3. Run the script:

   ```powershell
   ./bootstrap-agent.ps1
   ```

   If your account has access to multiple subscriptions, choose the subscription for
   the lab from the numbered list. With one enabled subscription, setup selects it
   automatically. A fresh run uses the first available resource group name in the
   sequence `SreAgentOnboardingLabRG`, `SreAgentOnboardingLabRG-2`,
   `SreAgentOnboardingLabRG-3`, and so on. The agent name remains
   `onboardinglab-agent`; agent names can be reused in different resource groups.
4. Enter the HTTPS URL of your `sre-agent` fork, then choose **App Service** or
   **App Service + PostgreSQL** when prompted.
5. Ensure the branch you pass with `-GitHubRepositoryBranch` is the fork's default
   branch. Code Access currently clones the default branch. Open the GitHub OAuth URL
   printed by the bootstrap. One interactive OAuth consent authorizes the fork. The
   script verifies the exact cloned commit before it starts deployment. The same
   connection is used for source inspection, approved issue creation, and pull-request
   validation; you do not select repositories manually.
6. If the bootstrap cannot create the deployment thread, open the printed agent link,
    start a new chat, and paste the request below after replacing every `<...>` value
    with the value printed by the script:

    ```text
    Deploy the Azure SRE Agent Onboarding Lab.

    First find the local workspace directory for the Code Access clone of the sre-agent
    repository. Confirm that it contains labs/onboardinglab/agent-deploy-runbook.md.
    Repository setup can still be in progress when this chat starts, so if the path is
    not available yet, wait and retry periodically instead of failing or cloning another
    copy. Change to that repository root, then follow
    labs/onboardinglab/agent-deploy-runbook.md. Launch its deployment script once with
    the exact inputs below, keep the operator informed with the script's status messages,
    and wait for the script to finish.

    Inputs:
    - SUBSCRIPTION: <SUBSCRIPTION-ID>
    - LAB_RG: <LAB-RESOURCE-GROUP>
    - LOCATION: swedencentral
    - NAME_PREFIX: flu-lab01
    - AGENT_NAME: <AGENT-NAME>
    - AGENT_IDENTITY_NAME: <AGENT-IDENTITY-NAME>
    - AGENT_IDENTITY_CLIENT_ID: <AGENT-IDENTITY-CLIENT-ID>
    - WORKLOAD_OPTION: <app-service OR app-service-postgresql>

    You are the final lab agent. The resource group already exists and your action
    identity has temporary Owner on it.
    * Find the local sre-agent repository root, then follow
       labs/onboardinglab/agent-deploy-runbook.md and launch its deployment script with
       the exact inputs above.
    * Let that script deploy the workload and converge your durable configuration. Do
       not create another SRE Agent or managed identity, and do not duplicate the script's
       commands separately.
    * Leave the selected workload fault off.
    * Do not modify anything outside <LAB-RESOURCE-GROUP>.
    * Report when external finalization is safe.
    ```
7. Keep the PowerShell session open while you review the agent's proposed writes. After the agent
   records successful end-to-end verification, the bootstrap finalizes access
   automatically. If the wait times out or the terminal disconnects, rerun the command
   under [Finalize deployment access](#finalize-deployment-access).
8. In the agent portal, go to **Build + setup** > **Extensions** > **Connectors**, open
   **Office 365 Outlook**, and complete OAuth consent. The bootstrap registers and
   configures the connection, but Outlook authentication remains interactive. Skip
   this consent only when you do not intend to send the optional email follow-ups.

The final agent deploys the selected workload, publishes the application, configures
its telemetry connection and durable safeguards, and records the selected option on
the resource group. The script and deployment are re-entrant. Rerun the bootstrap
after an interrupted terminal session; reuse an existing deployment chat rather
than starting a second one. To keep an existing environment as a fallback and start
a separate test, run `./bootstrap-agent.ps1 -Reset`; the script selects the next
available versioned resource group and leaves the existing environment unchanged.

**Checkpoint: confirm a healthy baseline**

Open the checkout URL reported by the deployment and select **Reserve tickets**.
Continue only when the request succeeds and the **Confirmed** count increases. A
failed baseline request is a deployment problem, not the lab incident.

### Finalize deployment access

The bootstrap normally performs finalization automatically. Use this recovery command
only if the terminal disconnected or timed out after the agent completed verification:

```powershell
./bootstrap-agent.ps1 -LabResourceGroup SreAgentOnboardingLabRG -Finalize
```

Pass `-AgentName` if you changed its default. Finalization verifies the workload,
permanent read-only roles, telemetry connector, agent configuration, and completion
marker before removing temporary Owner and switching from Privileged to Reader
permissions. It refuses to finalize a failed or incomplete deployment.


## 2. Create and connect the SRE Agent

This step creates or selects the base agent and connects it to the workload from
Step 1. It does not install the scenario workflows.

### Simple portal setup

Use this path when participants created the workload with `azd up` and want to
configure the agent manually:

1. Open [Azure SRE Agent](https://sre.azure.com), create an agent with a unique
   name, and select the same subscription and region used by the workload.
2. Under **Settings** > **Managed resources**, add the resource group created by
   `azd up`.
3. Under **Build + setup** > **Extensions** > **Connectors**, connect the
   Application Insights resource created by `azd up` and wait for it to report a
   healthy state.
4. Connect **Azure Monitor** as the incident platform.
5. Confirm that the agent identities have **Reader** access to the workload
   resource group.

GitHub and Outlook connections are optional for the core incident exercise. Missing
optional connectors must not block workflow installation or investigation.

Participants who prefer an automated base-agent configuration can use one of the
existing setup paths:

- **SRE Agent-assisted path:** the bootstrap and agent deployment in Step 1 already
  completed this step. Confirm the base-agent checkpoint and finalized access before
  continuing.
- **Copilot-assisted or manual local path:** complete **Local agent deployment**
  under the local setup section above, then confirm its base-agent
  checkpoint.

Do not continue until the agent is healthy, the workload resource group and
Application Insights are connected, and Azure Monitor is configured. For the SRE
Agent-assisted path, also confirm that temporary deployment access was removed.

## 3. Clone the repository and install the workflows

> [!TIP]
> Already have an SRE Agent, an Azure resource group, and Application Insights?
> You can skip Steps 1 and 2 and begin at Step 3. Connect the resource group as a
> managed resource, connect its Application Insights resource, and connect Azure
> Monitor as the incident platform before installing an incident scenario. The
> resources do not need to use the lab's names or resource group. They should
> represent the workload you want the agent to investigate.

The workflow installers and scenario helpers run from a local clone:

- **Copilot-assisted or manual local path:** continue in the existing
  `sre-agent/labs/onboardinglab` directory. Do not clone a second copy.
- **SRE Agent-assisted path:** clone the repository now and install the local prerequisites
  with the commands below.

Run the prerequisite script before installing any Step 3 scenario, including when
you skipped Steps 1 and 2. It checks the local command-line tools required by the
scenario installers; it does not deploy or modify Azure resources.

If you do not already have a local clone, clone the public repository first:

```bash
git clone https://github.com/microsoft/sre-agent.git
```

macOS:

```bash
cd sre-agent/labs/onboardinglab
source ./scripts/prereqs.sh
```

Windows:

```powershell
Set-Location .\sre-agent\labs\onboardinglab
. .\scripts\prereqs.ps1
```

### Install the incident workflow

The setup helper installs Scenario 1 only. Scenarios 2 and 3 need
[one-time optional setup](docs/setup.md#optional-scenarios-one-time-setup):
Scenario 2 enables recurring agent work; Scenario 3 needs approved GitHub access
and a webhook bridge. Do not reinstall them before each demo.

Each workflow template represents one scenario. The installer reads the selected
template's trigger type and installs only that scenario's skills, subagent, and
trigger. It discovers the agent resource group, validates the prerequisites
declared by the template, and does not read or mutate agent-level tool policies.

Set the subscription and agent name produced by your selected setup path before
running the installer:

macOS:

```bash
subscription='YOUR-SUBSCRIPTION-ID'
agent_name='YOUR-AGENT-NAME'
```

Windows:

```powershell
$Subscription = 'YOUR-SUBSCRIPTION-ID'
$AgentName = 'YOUR-AGENT-NAME'
```

macOS:

```bash
./scripts/install-workflow-template.sh \
   --subscription "$subscription" \
   --agent-name "$agent_name" \
   --template ./workflow-templates/incidentinvestigation-workflowtemplate.yaml
```

Windows:

```powershell
./scripts/install-workflow-template.ps1 `
   -Subscription $Subscription `
   -AgentName $AgentName `
   -Template .\workflow-templates\incidentinvestigation-workflowtemplate.yaml
```

**What the workflow template installs**

| Type | Installed component | Purpose | Learn more |
| --- | --- | --- | --- |
| Skill | `azure-monitor-rca` | Guides evidence-based Azure Monitor investigation. | [Skills](https://sre.azure.com/docs/concepts/skills) |
| Skill | `github-issue-followup` | Prepares a deduplicated GitHub incident follow-up when that optional capability is available and approved. | [Connectors](https://sre.azure.com/docs/concepts/connectors) |
| Skill | `email-incident-followup` | Prepares an Outlook incident summary when that optional capability is available and approved. | [Send notifications](https://sre.azure.com/docs/capabilities/send-notifications) |
| Subagent | `alert-investigator` | Correlates telemetry, Azure state, and source evidence without Azure write tools, adding time-series or comparison charts when they clarify measured evidence. | [Custom agents](https://sre.azure.com/docs/concepts/subagents) |
| Response plan | `alert-investigation` | Routes Azure Monitor Sev1 and Sev2 incidents to the `alert-investigator` subagent in Review mode and merges related incidents for three hours. | [Incident response plans](https://sre.azure.com/docs/capabilities/incident-response-plans) |

**Checkpoint: verify the workflow**

1. Go to **Build + setup** > **Extensions** > **Skill Builder** and confirm the three incident workflow skills are present.
2. Go to **Build + setup** > **Workflows** and confirm the `alert-investigator` subagent is present. It must include the discovered telemetry query tool, `PlotAreaChartWithCorrelation`, and `PlotBarChart`.
3. In **Workflows**, confirm the `alert-investigation` response plan routes Azure Monitor Sev1 and Sev2 incidents to the `alert-investigator` subagent in Review mode.

## Architecture and responsibilities

The diagram combines the shared deployment with all three participant scenarios. Both
workload options use the same App Service and observability path; PostgreSQL and its
private network path apply only to the App Service + PostgreSQL option.

<p align="center">
   <img src="assets/architecture.svg" alt="Onboarding lab architecture and all three participant scenarios" width="960"/>
</p>

[Open the architecture diagram full size](assets/architecture.svg).

| You operate | SRE Agent operates |
| --- | --- |
| Generate reservation demand | Detect and investigate the incident |
| Inject and reset the controlled fault for the selected option | Run application, Azure, source-code, and available dependency checks |
| Decide and execute recovery | Correlate evidence and recommend the reset |
| Verify service recovery | Propose optional GitHub and Outlook follow-ups for review |

The agent identities use Azure RBAC for resource and telemetry access. The agent permission policy separately prevents Azure writes, shell execution, and workspace mutation.

## Scenario 1: Incident workflow

> [!NOTE]
> **Current demo target: the existing Azure-deployed App Service app, with `WORKLOAD_OPTION=app-service`. It does not use PostgreSQL.**
> These steps do not target a locally running app. PostgreSQL instructions apply only to a separate `app-service-postgresql` deployment.

**Demo:** reservations fail with HTTP 503 while `/healthz` stays healthy.
Complete agent and incident-workflow setup first; the GUI's Healthy check verifies deployment only.

> [!IMPORTANT]
> **App Service prerequisite: set `APP_FAULT_ENABLED=true` in the existing app before generating failure traffic.**
> The default is `false`; Step 2 enables this built-in fault switch. **No code redeployment is needed**, but changing app settings restarts the app.
> This switch applies only to App Service-only mode; the PostgreSQL option uses an NSG fault instead.

1. **Baseline:** select **Launch on-sale simulation** and confirm successful checkouts.
2. **Enable the fault (required):** get the app owner's approval, then run the helper below. For App Service, it sets **`APP_FAULT_ENABLED=true`**. Confirm that value in the app settings before continuing.

   Windows:
   ```powershell
   ./scripts/fault.ps1 inject -Subscription $Subscription -ResourceGroup 'YOUR-LAB-RESOURCE-GROUP'
   ```
   macOS:
   ```bash
   ./scripts/fault.sh inject --subscription "$subscription" --resource-group 'YOUR-LAB-RESOURCE-GROUP'
   ```

3. **Generate failures and track:** launch the simulation again and confirm checkout returns HTTP 503. Find the checkout-failures alert in Azure Monitor and record its ID and UTC time. It checks every minute over a five-minute window; allow for ingestion and agent polling.
4. **Investigate:** open the agent incident thread and ask the [Incident diagnosis question](#sample-questions-to-verify-the-lab). Expect failed requests, customer impact, a UTC timeline, and configuration evidence: `APP_FAULT_ENABLED=true` for App Service, or the TCP 5432 NSG deny rule for PostgreSQL. The agent recommends recovery without executing it.
5. **Reset:** the operator runs the helper to disable the fault (**`APP_FAULT_ENABLED=false`** for App Service):

   Windows:
   ```powershell
   ./scripts/fault.ps1 reset -Subscription $Subscription -ResourceGroup 'YOUR-LAB-RESOURCE-GROUP'
   ```
   macOS:
   ```bash
   ./scripts/fault.sh reset --subscription "$subscription" --resource-group 'YOUR-LAB-RESOURCE-GROUP'
   ```

6. **Verify:** generate new reservations, then ask the [Recovery question](#sample-questions-to-verify-the-lab). Require fresh successful checkouts and an alert monitor condition of `Resolved`; `/healthz` or missing data alone proves nothing.

If no thread appears, check the incident source and response-plan filters: Sev1 or Sev2, title containing `obd`.
If telemetry tools are unavailable, report the investigation as blocked.
Core-only mode skips GitHub and email; otherwise both require separate approval.

**Without app changes:** skip injection and traffic generation. Investigate an existing alert using its ID, resource, and UTC window. This tests investigation, not a new automatic trigger; report missing evidence.

## Scenario 2: Scheduled health check and Live Report

**Prerequisite:** complete [one-time setup](docs/setup.md#scenario-2-scheduled-health-and-live-report).
Reuse the installed task and saved report; no reinstall is needed.

1. Open **Build + setup > Scheduled tasks > reservation-daily-health-report** and select **Run task now**.
2. Review the last 24 hours of checkout availability, failures, latency, and evidence gaps in the task thread.
3. Open **Live Reports > Ticket Reservation Health** to view the saved report.

The task and report are separate; task output is not copied automatically.
Neither changes workload resources. Email needs configured recipients and separate approval.

## Scenario 3: Pull-request validation

**Prerequisite:** complete [one-time GitHub and bridge setup](docs/setup.md#scenario-3-pull-request-validation).
Skip in core-only mode. Reuse the sample PRs created during setup.

1. Open the safe PR and regression PR in your fork.
2. Confirm **SRE Agent PR validation** succeeds in GitHub Actions.
3. Open each resulting agent thread and compare:

| Sample | Expected finding |
| --- | --- |
| `pass` | `PASS` for a bounded processing budget or shorter database deadline. |
| `block` | `BLOCK` for an unbounded request delay or client close, with a proposed fix. |

Verify the repository, PR, and head SHA in the findings. The workflow never executes PR code.
A new commit pushed to either PR triggers another review; installation is not repeated.
Leave both PRs open and undeployed. The agent must not change Azure or GitHub, generate traffic,
send email, or post a PR comment; its recommendation stays in the thread.

## Sample questions to verify the lab

Ask these in the **deployed SRE Agent**, not the local coding assistant.
Target the existing **Azure-deployed app**. Confirm its workload option from Azure
app settings, not local code defaults. The questions below use the current
App Service-only demo; it has no database.
Use only your assigned lab resources. Request read-only checks; do not approve
configuration changes, fault injection, issue creation, or email for these checks.
Run scenario questions only after completing the corresponding exercise.

| Check | Sample question (English) | Sample question (Japanese) | Evidence to look for |
| --- | --- | --- | --- |
| Base configuration | "Which resource group, workload option, and Application Insights resource are connected to this lab? Check Review mode and the Azure Monitor incident source. Report anything you cannot verify." | このラボに接続されているリソースグループ、ワークロードの種類、Application Insights リソースを確認してください。Review モードと Azure Monitor のインシデントソースも確認し、確認できない項目を報告してください。 | Actual resource IDs and settings, not assumed defaults. |
| Fresh telemetry | "Check the Azure-deployed App Service-only app's checkout health over the last 15 minutes. Show request count, failures, latency, and the UTC window. This app does not use a database; do not run database checks." | Azure にデプロイされた App Service 単体のアプリについて、過去15分間のチェックアウトの稼働状況を確認してください。リクエスト数、失敗数、レイテンシ、対象期間を UTC で示してください。このアプリはデータベースを使用しないため、データベースの確認は行わないでください。 | Queried Azure app telemetry, not local execution. No traffic or missing data must not be reported as healthy. |
| Source access | "Find the connected app's checkout handler. Explain whether a successful health check proves reservations work. Cite the source file." | 接続されているアプリのチェックアウト処理を探してください。ヘルスチェックの成功だけで予約が正常に動作すると判断できるか、ソースファイルを示して説明してください。 | A real repository path and the distinction between `/healthz` and `POST /checkout`. |
| Incident diagnosis | "In this incident thread, explain why reservations failed. Cite telemetry and Azure configuration, separate facts from hypotheses, and propose recovery without executing it." | このインシデントスレッドで、予約が失敗した原因を説明してください。テレメトリと Azure の設定を根拠として示し、事実と仮説を区別してください。復旧手順は提案だけにとどめ、実行しないでください。 | Evidence for the selected workload's fault, customer impact, and an operator-owned recovery plan. |
| Recovery | "After the operator's reset, check new checkout telemetry from the last 10 minutes. Is recovery confirmed? State the evidence and any gaps." | オペレーターによるリセット後、過去10分間の新しいチェックアウトのテレメトリを確認してください。復旧を確認できましたか。根拠と不足している情報を示してください。 | Fresh successful checkout requests. Database checks apply only to the optional PostgreSQL deployment, not the current demo. |
| Scheduled check | "Inspect the latest reservation-daily-health-report execution without changing its schedule. Show its run time, result, and current enabled state." | スケジュールを変更せずに、reservation-daily-health-report の最新の実行を確認してください。実行時刻、結果、現在の有効・無効の状態を示してください。 | An actual execution and its findings. A configured task alone does not prove a run. |
| PR validation | "In this validation thread, identify the repository, PR number, and head SHA. Explain the PASS, WARN, or BLOCK result using changed-file evidence. Do not modify the PR." | この検証スレッドで、リポジトリ、PR 番号、head SHA を示してください。変更ファイルを根拠として、PASS、WARN、BLOCK の判定を説明してください。PR は変更しないでください。 | The delivered PR and commit match the review; findings cite the diff. |

A chat answer alone does not prove setup succeeded. Compare resource settings,
scheduled executions, and PR details with the portal or GitHub.
Report unavailable tools and missing evidence as blockers, not successful checks.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `azd` login has expired | Run `azd auth logout`, then `azd auth login` and retry. |
| Workload choice is preselected or you want a completely fresh run | `-Reset` clears saved choices only. For a blank environment, delete the lab resource group, wait for deletion, remove `$HOME/.onboardinglab-agent-bootstrap.json`, then rerun the current bootstrap with `-Reset`. |
| PostgreSQL 16 or `Standard_B1ms` is unavailable in Sweden Central | Start a new environment with the App Service option, or use a subscription with the required PostgreSQL capability. Setup never silently changes the selected option. |
| App reservation fails before fault injection | Stop and fix the baseline deployment first. |
| Fault injection says an alert is still firing | Reset the fault, generate successful reservations, and wait for the alert to resolve. |
| Alert fires but no incident appears | Check that its state is **New** and condition is **Fired**, then allow for the next agent scan. |
| GitHub issue or email is missing | Verify the connection supports the required write and inspect the incident thread for its receipt or error. Do not blindly retry an unknown write outcome. |

## Cleanup

Stop the on-sale simulation. After the resource owner approves deletion, confirm
the exact subscription and resource group, then delete the agent-driven environment:

```powershell
az group delete --subscription YOUR-SUBSCRIPTION-ID --name YOUR-LAB-RESOURCE-GROUP
```

The final agent and workload share the resource group, so this removes both options.
Confirm deletion completed. GitHub issues and sent email are external artifacts and
are not removed with the resource group.