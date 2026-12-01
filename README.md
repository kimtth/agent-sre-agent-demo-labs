# Azure SRE Agent — Demo Labs

Hands-on demo environment for [Azure SRE Agent](https://aka.ms/sreagent). One shared SRE agent (`SRE_AGENT_NAME`) watches two sample workloads, and a desktop GUI and a Microsoft Foundry agent-to-agent (A2A) demo sit alongside them.

Derived from [microsoft/sre-agent](https://github.com/microsoft/sre-agent) (see [LICENSE](LICENSE)).

## What's inside

| Path | Purpose |
|---|---|
| [`labs/onboardinglab/`](labs/onboardinglab/) | **Onboarding Lab** — Ticketing App (App Service, optional PostgreSQL) monitored through Application Insights |
| [`labs/starter-lab/`](labs/starter-lab/) | **Starter Lab** — Grubify API (Container Apps) with an HTTP 5xx alert, runbooks, subagents, and optional GitHub integration |
| [`sreagent-templates/`](sreagent-templates/) | Shared Bicep/Terraform and scripts used to deploy and configure the SRE agent |
| [`monitoring-gui/`](monitoring-gui/) | Python desktop GUI (tkinter) to set up, check, and tear down both labs |
| [`ms-foundry-a2a/`](ms-foundry-a2a/) | Demo agent in Microsoft Foundry and the A2A connection from the SRE agent |
| [`SCENARIO.md`](SCENARIO.md) | Four demo scenarios, run from the SRE Agent portal (Japanese) |
| [`.env.example`](.env.example) | Template for environment-specific settings |

## Architecture

```mermaid
flowchart LR
  subgraph rg["Resource group (AZURE_RESOURCE_GROUP)"]
    agent["SRE_AGENT_NAME<br/>SRE Agent (Review mode)"]
    law["sre-law-*<br/>Log Analytics"]
    obd["obd-*<br/>Ticketing App"]
    stl["stl-*<br/>Grubify API"]
  end
  obd -- telemetry --> law
  stl -- logs/metrics --> law
  obd -- alert --> agent
  stl -- alert --> agent
  agent -- query --> law
  agent -- A2A --> foundry["Microsoft Foundry<br/>FOUNDRY_AGENT_NAME"]
  agent -. code analysis .-> gh["GitHub (Grubify fork)"]
```

Resources are grouped by name prefix so you can tell them apart at a glance:

| Prefix | Owner |
|---|---|
| `sre-` | Shared agent, Log Analytics workspace, Application Insights, managed identity |
| `obd-` | Onboarding Lab (Ticketing App) |
| `stl-` | Starter Lab (Grubify) |

## Quick start

Prerequisites: Azure CLI (`az`), Azure Developer CLI (`azd`), PowerShell 7, Git Bash (for the Starter Lab `.sh` scripts), Python 3.10+ (and [`uv`](https://docs.astral.sh/uv/) for the GUI).

1. **Configure** — copy `.env.example` to `.env` and fill it in. `.env` is git-ignored; never commit it.
   ```powershell
   Copy-Item .env.example .env
   . .\scripts\load-env.ps1     # load it into the current PowerShell session
   ```
2. **Deploy the shared agent** — see [`sreagent-templates/`](sreagent-templates/) (Bicep entry point: `bicep/main.bicep`). It creates the shared agent, workspace, and identity. Set `SRE_AGENT_NAME` to the deployed agent's name.
3. **Deploy the labs** into the same resource group:
   - Onboarding Lab — [`labs/onboardinglab/docs/setup.md`](labs/onboardinglab/docs/setup.md)
   - Starter Lab — [`labs/starter-lab/README.md`](labs/starter-lab/README.md) (needs `STARTER_RESOURCE_GROUP`, `STARTER_LOG_ANALYTICS_ID`, `SRE_AGENT_NAME`, `SRE_AGENT_ENDPOINT` in the azd environment)
4. **Or use the GUI** — `cd monitoring-gui; uv run monitoring-gui` (see [`monitoring-gui/README.md`](monitoring-gui/README.md)).
5. **Optional: Foundry A2A** — `python ms-foundry-a2a/foundry_agent.py create`, then `pwsh ms-foundry-a2a/sre-agent/connect.ps1` ([details](ms-foundry-a2a/README.md)).

## Demo scenarios

[`SCENARIO.md`](SCENARIO.md) walks through four demos, all driven from https://sre.azure.com:

1. **Grubify 5xx incident** — alert → response plan → `incident-handler` investigates with runbooks.
2. **Checkout failure** — healthy `/healthz` but failing `POST /checkout`; root cause found via Application Insights and an app setting.
3. **Agent to Agent** — the SRE agent consults an agent hosted in Microsoft Foundry.
4. **GitHub code repository integration** — root cause traced to source code, with a GitHub issue created.

## Configuration and secrets

All environment-specific values (subscription, resource names, URLs, Foundry project) live in the root `.env`. Local state is also git-ignored: `monitoring-gui/local/` and the azd `.azure/` folders. Access tokens are fetched at run time with `az account get-access-token` and are never written to disk.

## Tests

| Area | Command |
|---|---|
| GUI | `cd monitoring-gui; uv run python -m unittest discover -s tests` |
| Starter Lab scripts | `bash labs/starter-lab/tests/setup.tests.sh` |
| Onboarding Lab | see [`labs/onboardinglab/README.md`](labs/onboardinglab/README.md) |

## Learn more

- [Azure SRE Agent documentation](https://aka.ms/sreagent/newdocs) · [Portal](https://aka.ms/sreagent) · [Pricing](https://aka.ms/sreagent/pricing) · [Blog](https://aka.ms/sreagent/blog)
- [Official lab and community hub](https://aka.ms/sreagent/github) · [Official plugins](https://github.com/Azure/sre-agent-plugins)
- Report product issues at [microsoft/sre-agent](https://github.com/microsoft/sre-agent/issues). Security: see [SECURITY.md](SECURITY.md).
