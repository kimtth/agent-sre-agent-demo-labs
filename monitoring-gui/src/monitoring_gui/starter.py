"""Starter lab: Grubify on Container Apps, monitored by the shared SRE Agent.

The resource group, the Log Analytics workspace, and the agent are shared with the other
lab, so this lab never deletes them. Delete removes only the resources whose names and
types match what the lab's Bicep creates (all carry the stl- prefix).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from monitoring_gui import common
from monitoring_gui.common import (
    API_VERSION, EXIT_DEPLOYED, EXIT_NOT_DEPLOYED, EXIT_NOT_READY, LABS_PATH, GuiError, Lab,
)

LAB_PATH = LABS_PATH / "starter-lab"
APP_PATTERN = re.compile(r"stl-ca-grubify-([a-z0-9]{13})")
WORKSPACE_PATTERN = re.compile(
    r"/subscriptions/[0-9a-fA-F-]{36}/resourceGroups/[A-Za-z0-9._()-]{1,90}"
    r"/providers/Microsoft\.OperationalInsights/workspaces/[A-Za-z0-9-]{4,63}",
    re.IGNORECASE,
)

APP = "microsoft.app/containerapps"
ENVIRONMENT = "microsoft.app/managedenvironments"
REGISTRY = "microsoft.containerregistry/registries"
ACTION_GROUP = "microsoft.insights/actiongroups"
METRIC_ALERT = "microsoft.insights/metricalerts"


@dataclass(frozen=True)
class StarterLab(Lab):
    subscription: str
    resource_group: str
    location: str
    environment: str
    agent_name: str
    log_analytics_workspace_id: str

    key = "starter"
    title = "Starter Lab"
    scope_notice = (
        "Only the stl- resources this lab creates are touched; the resource group, shared workspace, "
        "and agent are never deleted."
    )
    settings_fields = (
        ("subscription", "Subscription"),
        ("resourceGroup", "Resource group"),
        ("location", "Region"),
        ("environment", "azd environment"),
        ("agentName", "Shared SRE agent"),
        ("logAnalyticsWorkspaceId", "Shared Log Analytics ID"),
    )
    settings_defaults = {"location": "eastus2", "environment": "starter-lab"}

    @classmethod
    def env_defaults(cls, env: Mapping[str, str]) -> dict[str, str]:
        found = {
            "subscription": env.get("AZURE_SUBSCRIPTION_ID", ""),
            "resourceGroup": env.get("AZURE_RESOURCE_GROUP", ""),
            "agentName": env.get("SRE_AGENT_NAME", ""),
            "logAnalyticsWorkspaceId": env.get("SHARED_LOG_ANALYTICS_ID", ""),
        }
        return {name: value for name, value in found.items() if value}

    @classmethod
    def from_settings(cls, values: Mapping[str, Any], source: Path | str) -> "StarterLab":
        fields = {
            key: common.read_settings_value(values, key, source)
            for key in (
                "subscription", "resourceGroup", "location", "environment", "agentName", "logAnalyticsWorkspaceId",
            )
        }
        if not (
            common.is_guid(fields["subscription"])
            and re.fullmatch(r"[A-Za-z0-9._()-]{1,90}", fields["resourceGroup"])
            and re.fullmatch(r"[a-z0-9]+", fields["location"])
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", fields["environment"])
            and re.fullmatch(r"[a-z][a-z0-9-]{2,47}", fields["agentName"])
            and WORKSPACE_PATTERN.fullmatch(fields["logAnalyticsWorkspaceId"])
        ):
            raise GuiError(f"Invalid Azure target in {source}.")
        return cls(
            subscription=fields["subscription"],
            resource_group=fields["resourceGroup"],
            location=fields["location"],
            environment=fields["environment"],
            agent_name=fields["agentName"],
            log_analytics_workspace_id=fields["logAnalyticsWorkspaceId"],
        )

    def to_settings(self) -> dict[str, str]:
        return {
            "subscription": self.subscription,
            "resourceGroup": self.resource_group,
            "location": self.location,
            "environment": self.environment,
            "agentName": self.agent_name,
            "logAnalyticsWorkspaceId": self.log_analytics_workspace_id,
        }

    @property
    def target_id(self) -> str:
        return (
            f"/subscriptions/{self.subscription}/resourceGroups/{self.resource_group}"
            f"/labs/starter/{self.environment}"
        )

    @property
    def agent_id(self) -> str:
        return (
            f"/subscriptions/{self.subscription}/resourceGroups/{self.resource_group}"
            f"/providers/Microsoft.App/agents/{self.agent_name}"
        )

    def description(self) -> str:
        return (
            f"Environment: {self.environment}\n"
            f"Resource group: {self.resource_group}    Region: {self.location}\n"
            f"Shared agent: {self.agent_name}\n"
            f"Subscription: {self.subscription}"
        )

    def confirmation(self, operation: str) -> str:
        if operation == "Delete":
            return (
                "Delete ONLY the resources this lab created (Grubify API, container environment,\n"
                "registry, and alert)?\nThe resource group, shared workspace, and agent will remain."
            )
        return (
            "Deploy the Starter Lab into the existing resource group?\n"
            "It creates the Grubify API, a container environment, a registry, and an alert, and configures\n"
            "the shared agent to investigate it. Charges continue until the resources are deleted."
        )

    # -- helpers -----------------------------------------------------------------

    def _azd(self, *arguments: str, environment: bool = True) -> list[str]:
        command = ["azd", *arguments, "-C", str(LAB_PATH)]
        return [*command, "-e", self.environment] if environment else command

    def _env_value(self, key: str) -> str:
        return common.run_command(self._azd("env", "get-value", key), capture=True, allow_failure=True).strip()

    def _app_name(self) -> str | None:
        name = self._env_value("CONTAINER_APP_NAME")
        return name if APP_PATTERN.fullmatch(name) else None

    def _expected(self, app_name: str) -> dict[str, str]:
        suffix = APP_PATTERN.fullmatch(app_name).group(1)
        return {
            f"stl-alert-http-5xx-{self.environment}": METRIC_ALERT,
            f"stl-ag-{self.environment}": ACTION_GROUP,
            app_name: APP,
            f"stl-cae-{suffix}": ENVIRONMENT,
            f"stlacr{suffix}": REGISTRY,
        }

    def _find(self, app_name: str) -> dict[str, dict]:
        """Return the lab's resources that exist, matched by exact name and type."""
        listed = common.azure_json([
            "az", "resource", "list", "--subscription", self.subscription,
            "--resource-group", self.resource_group,
            "--query", "[].{id:id,name:name,type:type}", "--output", "json", "--only-show-errors",
        ]) or []
        expected = self._expected(app_name)
        return {
            item["name"]: item
            for item in listed
            if expected.get(item["name"]) == item.get("type", "").lower()
        }

    def _agent_endpoint(self) -> str:
        endpoint = common.run_command([
            "az", "resource", "show", "--ids", self.agent_id, "--api-version", API_VERSION,
            "--query", "properties.agentEndpoint", "--output", "tsv", "--only-show-errors",
        ], capture=True).strip()
        if not endpoint.startswith("https://"):
            raise GuiError(f"The shared agent {self.agent_name} has no endpoint. No deployment attempted.")
        return endpoint

    def _ensure_environment(self) -> None:
        listed = json.loads(
            common.run_command(self._azd("env", "list", "--output", "json", "--no-prompt", environment=False), capture=True)
            or "[]"
        )
        endpoint = self._agent_endpoint()
        wanted = {
            "STARTER_RESOURCE_GROUP": self.resource_group,
            "STARTER_LOG_ANALYTICS_ID": self.log_analytics_workspace_id,
            "SRE_AGENT_NAME": self.agent_name,
            "SRE_AGENT_ENDPOINT": endpoint,
        }
        if self.environment not in {entry.get("Name") for entry in listed}:
            common.run_command(self._azd(
                "env", "new", self.environment, "--subscription", self.subscription,
                "--location", self.location, "--no-prompt", environment=False,
            ))
            for key, value in wanted.items():
                common.run_command(self._azd("env", "set", key, value))
            return
        expected = {"AZURE_SUBSCRIPTION_ID": self.subscription, "AZURE_LOCATION": self.location, **wanted}
        for key, value in expected.items():
            if self._env_value(key).lower() != value.lower():
                raise GuiError(f"Saved environment does not match {key}. No deployment attempted.")

    # -- operations --------------------------------------------------------------

    def check(self) -> int:
        app_name = self._app_name()
        if not app_name:
            print("Not deployed: the azd environment records no Starter Lab app.", flush=True)
            return EXIT_NOT_DEPLOYED
        found = self._find(app_name)
        if not found:
            print("Not deployed: none of the lab's resources exist.", flush=True)
            return EXIT_NOT_DEPLOYED
        missing = [name for name in self._expected(app_name) if name not in found]
        ready = not missing
        if missing:
            print(f"Missing resources: {', '.join(missing)}", flush=True)
        if app_name in found:
            app = common.azure_json([
                "az", "resource", "show", "--ids", found[app_name]["id"],
                "--query", "{state:properties.provisioningState,fqdn:properties.configuration.ingress.fqdn}",
                "--output", "json", "--only-show-errors",
            ])
            address = f"https://{app.get('fqdn')}" if app.get("fqdn") else "(no ingress address)"
            print(f"API: {app.get('state')} {address}", flush=True)
            if app.get("state") != "Succeeded" or not app.get("fqdn"):
                ready = False
        if not ready:
            print("Not ready: deployment is incomplete or has not succeeded.", flush=True)
            return EXIT_NOT_READY
        print("Deployed. This checks deployment only, not application behavior.", flush=True)
        return EXIT_DEPLOYED

    def setup(self) -> None:
        self._ensure_environment()
        common.run_command(self._azd("provision", "--preview", "--no-prompt"))
        common.run_command(self._azd("provision", "--no-prompt"))
        if self.check() != EXIT_DEPLOYED:
            raise GuiError("Provisioning finished but the lab is not ready. Inspect the log above.")
        print("Setup verified. Charges continue until the lab's resources are deleted.", flush=True)

    def delete(self) -> None:
        app_name = self._app_name()
        if not app_name:
            print("Nothing to delete: the azd environment records no Starter Lab app.", flush=True)
            return
        found = self._find(app_name)
        if not found:
            print("The lab's resources are already absent.", flush=True)
            return
        for name in self._expected(app_name):
            item = found.get(name)
            if item is not None:
                common.run_command(["az", "resource", "delete", "--ids", item["id"], "--only-show-errors"])
        remaining = self._find(app_name)
        if remaining:
            raise GuiError(f"Some Starter Lab resources still exist: {', '.join(sorted(remaining))}")
        print("Starter Lab deletion verified. The resource group, workspace, and agent were not touched.", flush=True)
