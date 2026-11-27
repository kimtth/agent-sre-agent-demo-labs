# Microsoft Foundry agent demo

Shows that a client can talk to an agent hosted in Microsoft Foundry. The agent is intentionally trivial: it always answers `I am agent in ms foundry.`

## Prerequisites
- `az login` with access to the Foundry project
- Python 3.10+ (no extra packages)

## Run
```powershell
cd ms-foundry-a2a
python foundry_agent.py create          # once; publishes agent.json as `sre-a2a-foundry-agent`
python foundry_agent.py ask "hello"     # -> I am agent in ms foundry.
```

## Connect `sre-agt-run` to the Foundry agent (Agent to Agent)
```powershell
pwsh .\sre-agent\connect.ps1
```
This (1) enables incoming A2A and an agent card on the Foundry agent, (2) grants the SRE agent identity `Foundry User` on the Foundry account, and (3) creates an **Outgoing Connection** `sre-a2a-foundry-agent` on `sre-agt-run` (managed identity, token scope `https://ai.azure.com/.default`) and runs its connection check. The connection appears under **Agent to Agent → Outgoing Connections** in https://sre.azure.com.

Demo: in a `sre-agt-run` chat, ask `Ask sre-a2a-foundry-agent who it is`. The agent uses its `RemoteAgent` tool; expect `I am agent in ms foundry.`. If it can't reach remote agents, enable `RemoteAgent` under Tools.

Verified: the connection check reads the Foundry agent card. The chat round trip has not been run.
## Configuration
Values come from the repo-root `.env` (copy `.env.example`): `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_AGENT_NAME`, `FOUNDRY_ACCOUNT_ID`, `SRE_AGENT_NAME`, `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`. Environment variables already set take precedence.

The agent uses the project's `gpt-5-mini` deployment. Calls go through the project Responses API with an `agent_reference`.
