"""Onboarding lab: one SRE Agent next to an existing Ticketing App."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from monitoring_gui import common
from monitoring_gui.common import (
    API_VERSION, EXIT_DEPLOYED, EXIT_NOT_DEPLOYED, EXIT_NOT_READY, LABS_PATH, REPO_ROOT, GuiError, Lab,
)

LAB_PATH = LABS_PATH / "onboardinglab"


@dataclass(frozen=True)
class OnboardingLab(Lab):
    subscription: str
    resource_group: str
    agent_name: str
    environment: str
    location: str
    health_url: str

    key = "onboarding"
    title = "Onboarding Lab"
    scope_notice = "The app and supporting resources will not be deployed or deleted."
    settings_fields = (
        ("subscription", "Subscription"),
        ("resourceGroup", "Resource group"),
        ("agentName", "Agent name"),
        ("environment", "azd environment"),
        ("location", "Region"),
        ("healthUrl", "App health URL"),
    )
    settings_defaults = {"location": "eastus2"}

    @classmethod
    def env_defaults(cls, env: Mapping[str, str]) -> dict[str, str]:
        app_url = env.get("TICKETING_APP_URL", "").rstrip("/")
        found = {
            "subscription": env.get("AZURE_SUBSCRIPTION_ID", ""),
            "resourceGroup": env.get("AZURE_RESOURCE_GROUP", ""),
            "agentName": env.get("SRE_AGENT_NAME", ""),
            "healthUrl": f"{app_url}/healthz" if app_url else "",
        }
        return {name: value for name, value in found.items() if value}

    def to_settings(self) -> dict[str, str]:
        return {
            "subscription": self.subscription,
            "resourceGroup": self.resource_group,
            "agentName": self.agent_name,
            "environment": self.environment,
            "location": self.location,
            "healthUrl": self.health_url,
        }

    @classmethod
    def from_settings(cls, values: Mapping[str, Any], source: Path | str) -> "OnboardingLab":
        fields = {
            key: common.read_settings_value(values, key, source)
            for key in ("subscription", "resourceGroup", "agentName", "environment", "location", "healthUrl")
        }
        if not (
            common.is_guid(fields["subscription"])
            and re.fullmatch(r"[A-Za-z0-9._()-]{1,90}", fields["resourceGroup"])
            and re.fullmatch(r"[a-z][a-z0-9-]{2,47}", fields["agentName"])
            and re.fullmatch(r"[A-Za-z0-9_-]+", fields["environment"])
            and re.fullmatch(r"[a-z0-9]+", fields["location"])
        ):
            raise GuiError(f"Invalid Azure target in {source}.")
        common.check_https_url(fields["healthUrl"])
        return cls(
            subscription=fields["subscription"],
            resource_group=fields["resourceGroup"],
            agent_name=fields["agentName"],
            environment=fields["environment"],
            location=fields["location"],
            health_url=fields["healthUrl"],
        )

    @property
    def target_id(self) -> str:
        return (
            f"/subscriptions/{self.subscription}/resourceGroups/{self.resource_group}"
            f"/providers/Microsoft.App/agents/{self.agent_name}"
        )

    def description(self) -> str:
        return (
            f"Agent: {self.agent_name}\n"
            f"Resource group: {self.resource_group}    Region: {self.location}\n"
            f"Subscription: {self.subscription}"
        )

    def confirmation(self, operation: str) -> str:
        if operation == "Delete":
            return "Delete ONLY this agent?\nThe app, identity, and monitoring resources will remain."
        return (
            "Create or reapply this agent's saved core-only lab configuration?\n"
            "Agent charges continue until deletion. The app will not be deployed."
        )

    def existing_agent(self) -> list[dict]:
        agents = common.azure_json([
            "az", "resource", "list", "--subscription", self.subscription,
            "--resource-group", self.resource_group, "--resource-type", "Microsoft.App/agents",
            "--query", f"[?name=='{self.agent_name}'].{{id:id,name:name,type:type}}",
            "--output", "json", "--only-show-errors",
        ]) or []
        if len(agents) > 1:
            raise GuiError("More than one matching agent was returned.")
        if agents and (
            agents[0].get("id", "").lower() != self.target_id.lower()
            or agents[0].get("type", "").lower() != "microsoft.app/agents"
        ):
            raise GuiError("Azure returned a different resource. No changes were made.")
        return agents

    def confirm_workload_health(self) -> None:
        print(f"\nChecking existing app health: {self.health_url}", flush=True)
        if common.fetch_health(self.health_url).get("status") != "healthy":
            raise GuiError("The existing app did not report healthy.")
        print("App health: healthy.", flush=True)

    def check(self) -> int:
        if not self.existing_agent():
            print("Not deployed: the agent does not exist.", flush=True)
            return EXIT_NOT_DEPLOYED
        agent = common.azure_json([
            "az", "resource", "show", "--subscription", self.subscription,
            "--ids", self.target_id, "--api-version", API_VERSION,
            "--query", "{id:id,type:type,state:properties.provisioningState,endpoint:properties.agentEndpoint}",
            "--output", "json", "--only-show-errors",
        ])
        if agent.get("id", "").lower() != self.target_id.lower() or agent.get("type", "").lower() != "microsoft.app/agents":
            raise GuiError("Azure returned a different resource. Deployment could not be verified.")
        state = agent.get("state") or ""
        if not state.strip():
            raise GuiError("Azure did not return the agent provisioning state.")
        print(f"Provisioning state: {state}", flush=True)
        endpoint = agent.get("endpoint") or ""
        if state != "Succeeded" or not endpoint.startswith("https://"):
            print("Not ready: deployment has not succeeded or the agent endpoint is unavailable.", flush=True)
            return EXIT_NOT_READY
        print(f"Deployed. Agent endpoint: {endpoint}", flush=True)
        print("This checks deployment only, not conversation or telemetry-query health.", flush=True)
        return EXIT_DEPLOYED

    def delete(self) -> None:
        if self.existing_agent():
            common.run_command([
                "az", "resource", "delete", "--subscription", self.subscription,
                "--ids", self.target_id, "--api-version", API_VERSION, "--only-show-errors",
            ])
            common.run_command([
                "az", "resource", "wait", "--subscription", self.subscription,
                "--deleted", "--ids", self.target_id,
                "--api-version", API_VERSION, "--timeout", "600", "--only-show-errors",
            ])
            if self.existing_agent():
                raise GuiError("Agent still exists after deletion.")
            print("Agent deletion verified.", flush=True)
        else:
            print("Agent is already absent.", flush=True)
        self.confirm_workload_health()
        print("App and supporting resources retained; their separate charges can continue.", flush=True)

    def setup(self) -> None:
        workload = LAB_PATH / "ticketingapp-source"
        common.run_command(["azd", "env", "select", self.environment, "-C", str(workload)])
        expected = {
            "AZURE_SUBSCRIPTION_ID": self.subscription,
            "AZURE_RESOURCE_GROUP": self.resource_group,
            "AZURE_LOCATION": self.location,
            "ONBOARDING_CORE_ONLY": "true",
        }
        for key, value in expected.items():
            actual = common.run_command(["azd", "env", "get-value", key, "-C", str(workload)], capture=True)
            if actual.strip().lower() != value.lower():
                raise GuiError(f"Saved environment does not match {key}. No deployment attempted.")
        setup = LAB_PATH / "scripts" / "setup.ps1"
        shared = REPO_ROOT / "sreagent-templates"
        config = workload / ".azure" / self.environment / self.agent_name
        common.run_command(common.powershell(setup, "-AgentName", self.agent_name, "-Stage", "Preview", "-CoreOnly"))
        common.run_command(common.powershell(
            shared / "bin" / "ps" / "Deploy-Agent.ps1",
            "-InputPath", str(config), "-Subscription", self.subscription, "-WhatIf_", "-NoTelemetry",
        ))
        if self.existing_agent():
            print("Existing agent: reapplying the saved lab configuration, including incomplete uploads.", flush=True)
            common.run_command(common.powershell(
                shared / "bicep" / "Apply-Extras.ps1",
                "-Subscription", self.subscription, "-ResourceGroup", self.resource_group,
                "-AgentName", self.agent_name, "-ExtrasFile", str(config / "preview.extras.json"),
            ))
            common.run_command(common.powershell(
                LAB_PATH / "scripts" / "install-workflow-template.ps1",
                "-Subscription", self.subscription, "-AgentName", self.agent_name,
                "-Template", str(LAB_PATH / "workflow-templates" / "incidentinvestigation-workflowtemplate.yaml"),
            ))
        common.run_command(common.powershell(setup, "-AgentName", self.agent_name, "-Stage", "Apply", "-CoreOnly"))
        self.confirm_workload_health()
        print("Setup verified. Agent charges continue until deletion. No recurring schedule was enabled.", flush=True)
