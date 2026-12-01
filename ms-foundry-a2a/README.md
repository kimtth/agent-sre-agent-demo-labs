# Microsoft Foundry agent demo

Shows that a client can talk to agents hosted in Microsoft Foundry. The English agent always answers `I am agent in ms foundry.` The Japanese agent always answers `私はエージェントです。`

## Prerequisites
- `az login` with access to the Foundry project
- Python 3.10+ (no extra packages)

## Run
```powershell
cd ms-foundry-a2a
. ..\scripts\load-env.ps1
python foundry_agent.py create          # once; publishes agent.json under FOUNDRY_AGENT_NAME
python foundry_agent.py ask "hello"     # -> I am agent in ms foundry.
```

## Connect the SRE agent to the Foundry agent (Agent to Agent)
```powershell
pwsh .\sre-agent\connect.ps1
```
This (1) enables incoming A2A and an agent card on the Foundry agent, (2) grants the SRE agent identity `Foundry User` on the Foundry account, and (3) creates an outgoing connection named by `FOUNDRY_AGENT_NAME` on the agent named by `SRE_AGENT_NAME` (managed identity, token scope `https://ai.azure.com/.default`) and runs its connection check. The connection appears under **Agent to Agent → Outgoing Connections** in https://sre.azure.com.

Demo: in an SRE chat, ask `Ask <FOUNDRY_AGENT_NAME> who it is`, using the actual name from `.env`. Expect `I am agent in ms foundry.`. If it can't reach remote agents, enable `RemoteAgent` under Tools.

Verified: the connection check reads the Foundry agent card. The chat round trip has not been run.

## Add the Japanese agent

Run from `ms-foundry-a2a` after loading `.env` as shown above. These commands create a separate agent and outgoing connection without changing the English agent.

```powershell
python foundry_agent.py create --agent-name $env:FOUNDRY_AGENT_NAME_JA --definition .\agent-ja.json
python foundry_agent.py ask "hello" --agent-name $env:FOUNDRY_AGENT_NAME_JA
pwsh .\sre-agent\connect.ps1 -FoundryAgent $env:FOUNDRY_AGENT_NAME_JA -AgentReply '私はエージェントです。'
```

In an SRE chat, ask `Ask <FOUNDRY_AGENT_NAME_JA> who it is`, using the actual name from `.env`. The expected remote reply is `私はエージェントです。`

Rerunning `connect.ps1` reuses the connection with the matching agent name. Azure content filters can reject a request before the agent replies.

## Add the read-only WorkIQ Word agent

Set `FOUNDRY_WORKIQ_CONNECTION_ID` in `.env` to the project's Word MCP connection ID (a short connection name is accepted). `agent-workiq.json` uses that connection and allows only `GetDocumentContent`. This is the connector-backed Word integration, not the general Work IQ MCP endpoint. It cannot search for files, edit documents, or add comments.

Run from `ms-foundry-a2a` after loading `.env`:

```powershell
python foundry_agent.py create --agent-name $env:FOUNDRY_AGENT_NAME_WORKIQ --definition .\agent-workiq.json
pwsh .\sre-agent\connect.ps1 -FoundryAgent $env:FOUNDRY_AGENT_NAME_WORKIQ -AgentCardFile .\agent-workiq-card.json
```

`-AgentCardFile` supplies the agent's real capabilities instead of a fixed-reply description. It does not change the default cards for the English and Japanese agents.

See [scenario 3](../SCENARIO.md) for Japanese routing instructions and a demo that needs no file or upload. Ask the remote agent what it needs to read a Word document. Check that SRE calls the WorkIQ agent, not a language-specific agent. Append the scenario rules to the SRE agent's existing instructions; repository edits do not update its portal configuration.

To test document retrieval, use an existing, non-sensitive Word document that you can already read in OneDrive or SharePoint. Ask a question with a known answer and verify the successful `GetDocumentContent` call. If you have upload access, you can also use the fictional [`test-data/workiq-word-test.docx`](test-data/workiq-word-test.docx) fixture. Keep existing access controls. Word MCP cannot read a local path.

**Authentication limitation:** The Word MCP connection uses `UserEntraToken`. The SRE A2A connection uses a managed identity, so its successful card check does not prove access to user-owned documents. Test a signed-in user call in Foundry first, then the SRE route separately. Do not copy tokens into prompts, change the existing connection's authentication, or publish the document to work around an access failure.

Agent creation, discovery of the single read-only MCP tool, the missing-URL clarification, and the A2A card check succeeded. A direct A2A call as a signed-in user completed. Through SRE, routing selects the WorkIQ agent, but the call fails with `delivery_unknown`, while the Japanese agent succeeds in the same chat. The likely cause, not yet confirmed, is that SRE's managed identity cannot supply the user token that Word MCP needs. Document retrieval has not been verified.

References: [Word MCP tools](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-word-tools), [Foundry user delegation](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/configure-user-delegation).

## Add the Microsoft Learn agent

The agent searches public Microsoft documentation using [Microsoft Learn MCP](https://github.com/MicrosoftDocs/mcp). It needs no MCP credentials or Foundry project connection. The SRE-to-Foundry A2A connection still uses the SRE managed identity.

Run from `ms-foundry-a2a` after loading `.env`:

```powershell
python foundry_agent.py create --agent-name $env:FOUNDRY_AGENT_NAME_LEARN --definition .\agent-learn.json
pwsh .\sre-agent\connect.ps1 -FoundryAgent $env:FOUNDRY_AGENT_NAME_LEARN -AgentCardFile .\agent-learn-card.json
```

Use the prompt in [scenario 3](../SCENARIO.md). Check that `RemoteAgent` completes and returns `/api/azure-mcp` with a Microsoft Learn source link. To verify the search tool itself, run the same question in Foundry and inspect the `microsoft_docs_search` result. Both checks passed separately. Do not send private incident data or credentials.

## Configuration
Set the Foundry and SRE values in the repo-root `.env`. See [`.env.example`](../.env.example) for the full list. Environment variables already set take precedence.

The agent uses the project's `gpt-5-mini` deployment. Calls go through the project Responses API with an `agent_reference`.
