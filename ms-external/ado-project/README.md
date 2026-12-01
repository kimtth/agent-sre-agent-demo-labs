# Azure DevOps demo setup

Connect `SRE_AGENT_NAME` to Azure DevOps and verify that it can read a private Azure Repos repository. Fill in the `ADO_` settings in the repo-root `.env` and substitute their values for the placeholders below. This demo does not create work items or change code through the agent.

1. Open `https://dev.azure.com/<ADO_ORGANIZATION>/<ADO_PROJECT>`. In **Repos → Files**, create or select a private demo repository and record its name as `ADO_REPOSITORY`. Add this line to its `README.md` and commit it to the default branch:

   ```text
   Demo monitoring endpoint: /api/restaurants
   ```

2. As an **SRE Agent Administrator**, open the agent named by `SRE_AGENT_NAME` in the [SRE Agent portal](https://sre.azure.com). Go to **Build + setup → Extensions → Connectors → Add connector → Azure DevOps OAuth connector**.
3. Use `ADO_CONNECTOR_NAME` and `ADO_ORGANIZATION` for the connector name and organization. Reuse an existing connector for that organization if available. Otherwise, select **User account**, sign in with an account that can read the demo repository, review the consent, and add the connector. OAuth consent includes write access and covers the organization, so use a demo account with limited permissions.
4. Confirm the connector shows **Connected**. In **New chat**, ask:

   > Azure DevOps の `<ADO_ORGANIZATION>/<ADO_PROJECT>/<ADO_REPOSITORY>` で、既定ブランチの `README.md` を読み、`Demo monitoring endpoint` の値とファイルへのリンクを教えてください。変更は行わないでください。

   Expect `/api/restaurants` and a link to the correct repository file. Confirm an Azure DevOps tool call completed; the answer alone does not prove connector access.

If the connector is missing from the picker, ask your administrator whether it is enabled. If the read fails, check the signed-in account's access to the organization and repository. No Foundry agent or personal access token is needed for this setup.

[Microsoft Learn: Azure DevOps connector setup](https://learn.microsoft.com/en-us/azure/sre-agent/azure-devops-connector)
