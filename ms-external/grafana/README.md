# Azure Managed Grafana demo setup

Azure SRE Agent can query **Azure Managed Grafana** through a connector. The separate **Azure SRE Agent (Preview)** integration adds a chat pane inside Grafana dashboards. Set up the connector first. Neither path requires a Foundry agent or an A2A connection. The endpoint and preview steps below are for Azure Managed Grafana, not Grafana Cloud or self-hosted Grafana.

## Connect Grafana to the SRE agent

1. Use a **Standard** Azure Managed Grafana workspace. In the repo-root `.env`, set `GRAFANA_ENDPOINT` to the workspace's **Endpoint** URL without a trailing slash. Create or reuse a demo dashboard and set `GRAFANA_DASHBOARD_NAME` to its title. Add an **Azure Monitor** metrics panel for requests to the lab's Grubify Container App, or use an existing panel with known data. If Azure Monitor access is missing, give the data source identity **Monitoring Reader** at the narrowest scope that covers the demo resources.
2. As an **SRE Agent Administrator**, open the agent named by `SRE_AGENT_NAME` and go to **Build + setup → Extensions → Connectors → Add connector**. Choose **Azure Managed Grafana** if listed. Otherwise, add an **MCP Server** (Model Context Protocol) connector:

   | Field | Value |
   |---|---|
   | Name | `grafana-demo` |
   | Transport | Streamable HTTP |
   | URL | `<GRAFANA_ENDPOINT>/api/azure-mcp` |
   | Authentication | **Bearer token**, using a Grafana service account with the **Viewer** role. Create the token in Grafana under **Administration → Service accounts** and enter it only in the connector's secure input. |

   For the MCP path, select only `amgmcp_dashboard_search` and `amgmcp_dashboard_inspect` for this demo. Don't enable dashboard or alert write tools. Keep existing workspace network restrictions; the agent needs a permitted network path to the endpoint.
3. After the connector shows **Connected**, open **New chat** in SRE. Replace `<GRAFANA_DASHBOARD_NAME>` with its `.env` value and ask:

   > Grafana コネクタを使って `<GRAFANA_DASHBOARD_NAME>` ダッシュボードを探し、パネル名とダッシュボードの URL を教えてください。変更は行わないでください。

   Check for a completed Grafana tool call and compare the panel names and URL with the dashboard. An Azure Monitor response alone does not prove the Grafana connection works.

## Optional: open SRE chat from a Grafana dashboard

1. In the **Azure portal**, open the Grafana workspace and select **Integrations → Azure SRE Agent (Preview)**. Select the agent named by `SRE_AGENT_NAME`. When the portal confirms the agent is connected to that workspace, select **Save**.
2. Give the presenter **Grafana Viewer** on the workspace and **SRE Agent Standard User** on that agent if they lack access. Enabling the preview does not grant these roles or create the connector.
3. In the **Grafana UI**, open the dashboard and select **Azure SRE Agent** in the toolbar. Ask: `このダッシュボードを要約し、どのパネルを確認すべきか教えてください。変更は行わないでください。` Verify that the answer refers to the open dashboard.

If the preview is unavailable, run the connector demo in the SRE portal. After the demo, revoke any token created for it if you no longer need the connector.

Microsoft Learn: [Azure Managed Grafana MCP endpoint](https://learn.microsoft.com/en-us/azure/managed-grafana/grafana-mcp-server), [SRE MCP connector setup](https://learn.microsoft.com/en-us/azure/sre-agent/mcp-connector), [Grafana dashboard integration (preview)](https://learn.microsoft.com/en-us/azure/managed-grafana/how-to-integrate-with-sre-agent), [Azure Monitor data source permissions](https://learn.microsoft.com/en-us/azure/managed-grafana/how-to-permissions).
