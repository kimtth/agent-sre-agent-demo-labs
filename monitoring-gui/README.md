# monitoring-gui

Small desktop window to create, check, and delete the SRE Agent labs: the
[Onboarding Lab](../labs/onboardinglab/) and the [Starter Lab](../labs/starter-lab/).
It uses only the Python standard library (tkinter) and is managed with
[uv](https://docs.astral.sh/uv/).

```powershell
cd monitoring-gui
uv run monitoring-gui
```

Pick a lab, set its target in **Settings...**, then:

- **Setup** creates the lab's resources.
- **Delete** removes only what that lab created.
- **Healthy** is read-only and reports **Deployed**, **Not deployed**, or **Not ready**.

Setup and Delete ask for confirmation, and controls are locked while an operation runs.

| Lab | Setup | Delete |
| --- | --- | --- |
| Onboarding | Creates the agent or reapplies its saved core-only configuration next to the existing Ticketing App. | Deletes only the agent. The app and supporting resources remain. |
| Starter | Runs `azd provision` (after a preview) into the resource group you name: the Grubify API, a registry, monitoring, and a Review-mode agent. | Deletes only the nine resources the lab creates, matched by exact name and type, plus the role assignments its identity holds. The resource group is never deleted and `azd down` is never used. |

## Settings

Nothing has to be prepared before the app starts. Pick a lab and click **Settings...** to
choose its target; saving applies it immediately, so you can change the target or switch
between labs without restarting.

- **Load from Azure** fills the subscription list from `az account list` and, once a
  subscription is chosen, the resource-group list from `az group list`. Both are read-only
  and run in the background. You can also type any value.
- **Onboarding** needs a subscription, resource group, agent name, azd environment, region,
  and the app's health URL. These must match the azd environment in
  `labs/onboardinglab/ticketingapp-source` with `ONBOARDING_CORE_ONLY=true`.
- **Starter** needs a subscription, resource group, region, and an azd environment name
  (for example `starter-lab`). Setup creates the azd environment if it is missing and
  stops if an existing one targets a different subscription, region, or group.

When a lab has no saved entry, the dialog starts from the repository-root `.env`
(`AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `SRE_AGENT_NAME`, `SHARED_LOG_ANALYTICS_ID`,
`TICKETING_APP_URL`), so you only confirm and save.

When a lab has no saved entry, the dialog starts from the repository-root `.env`
(`AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `SRE_AGENT_NAME`, `SHARED_LOG_ANALYTICS_ID`,
`TICKETING_APP_URL`), so you only confirm and save.

Entries are checked before they are saved, and a problem is explained in the dialog.
Choices are written to `local/sre-agent-gui.json` in this directory, which Git ignores; the
other lab's entry is kept. The file is optional at startup, and a bad entry is reported in
the log instead of stopping the app. Use `uv run monitoring-gui --config <file>` for another file. To run one
operation without a window: `uv run monitoring-gui --lab starter --action Healthy --expected-target-id <id>`.
Azure CLI and `azd` sign-in, PowerShell 7 (`pwsh`), and the lab prerequisites
([Onboarding](../labs/onboardinglab/docs/setup.md), [Starter](../labs/starter-lab/README.md))
must already be available.

## Tests

```powershell
uv run python -m unittest discover -s tests -v
```

The tests are offline and make no Azure or network requests.
