"""Offline checks for the onboarding lab; no Azure or network requests are made."""

import fnmatch
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from monitoring_gui import common
from monitoring_gui.common import GuiError
from monitoring_gui.onboarding import OnboardingLab

SETTINGS = {
    "subscription": "00000000-0000-0000-0000-000000000001",
    "resourceGroup": "rg-gui-test",
    "agentName": "gui-test-agent",
    "environment": "gui-test",
    "location": "eastus2",
    "healthUrl": "https://example.invalid/healthz",
}


class Fixture:
    """Fake Azure/azd/PowerShell boundary used by the lifecycle methods."""

    def __init__(self, lab):
        self.lab = lab
        self.calls = []
        self.present = True
        self.returned_id = lab.target_id
        self.fail_pattern = ""
        self.health = "healthy"
        self.state = "Succeeded"
        self.endpoint = "https://agent.example.invalid"
        self.environment = {
            "AZURE_SUBSCRIPTION_ID": lab.subscription,
            "AZURE_RESOURCE_GROUP": lab.resource_group,
            "AZURE_LOCATION": lab.location,
            "ONBOARDING_CORE_ONLY": "true",
        }

    def run(self, command, capture=False, allow_failure=False):
        self.calls.append(command)
        if self.fail_pattern and fnmatch.fnmatch(" ".join(command), self.fail_pattern):
            raise GuiError("Mock command failure.")
        if command[0] == "azd":
            return self.environment[command[3]] if command[1:3] == ["env", "get-value"] else ""
        if command[0] == "az":
            verb = command[2]
            if verb == "list":
                if not self.present:
                    return "[]"
                return json.dumps([{"id": self.returned_id, "name": self.lab.agent_name, "type": "Microsoft.App/agents"}])
            if verb == "show":
                return json.dumps({
                    "id": self.returned_id, "type": "Microsoft.App/agents",
                    "state": self.state, "endpoint": self.endpoint,
                })
            if verb == "delete":
                self.present = False
                return ""
            if verb == "wait":
                return ""
            raise AssertionError(f"Unexpected Azure command: {command}")
        if command[0] == "pwsh":
            return ""
        raise AssertionError(f"Unexpected command: {command}")

    def scripts(self):
        return [Path(c[c.index("-File") + 1]).name for c in self.calls if c[0] == "pwsh"]


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "settings with spaces.json"
        self.lab = OnboardingLab.from_settings(SETTINGS, self.source)
        self.fixture = Fixture(self.lab)
        for name, replacement in (
            ("run_command", self.fixture.run),
            ("fetch_health", self.fetch_health),
        ):
            patcher = mock.patch.object(common, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch_health(self, url):
        self.assertEqual(url, self.lab.health_url)
        return {"status": self.fixture.health}

    def azure_verbs(self):
        return [c[2] for c in self.fixture.calls if c[0] == "az"]

    def test_settings_are_validated(self):
        for change, message in (
            ({"agentName": "wrong'name"}, "Invalid Azure target"),
            ({"healthUrl": "http://example.invalid/healthz"}, "HTTPS URL"),
            ({"healthUrl": "https://user:secret@example.invalid/healthz"}, "HTTPS URL"),
            ({"subscription": "not-a-guid"}, "Invalid Azure target"),
            ({"location": ""}, "Missing or invalid 'location'"),
        ):
            with self.subTest(change=change):
                with self.assertRaisesRegex(GuiError, message):
                    OnboardingLab.from_settings({**SETTINGS, **change}, self.source)

    def test_healthy_reads_only_the_exact_agent(self):
        self.assertEqual(self.lab.run("Healthy"), 0)
        self.assertEqual(self.azure_verbs(), ["list", "show"])
        self.assertIn(self.lab.target_id, self.fixture.calls[1])

    def test_healthy_reports_absent_and_unready_agents(self):
        self.fixture.present = False
        self.assertEqual(self.lab.run("Healthy"), 2)
        self.assertEqual(len(self.fixture.calls), 1)
        for state in ("InProgress", "Failed", "Deleting"):
            with self.subTest(state=state):
                self.fixture.present = True
                self.fixture.state = state
                self.assertEqual(self.lab.run("Healthy"), 3)
        self.fixture.state = "Succeeded"
        self.fixture.endpoint = ""
        self.assertEqual(self.lab.run("Healthy"), 3)

    def test_healthy_failures_are_not_reported_as_status(self):
        self.fixture.state = ""
        with self.assertRaisesRegex(GuiError, "provisioning state"):
            self.lab.run("Healthy")
        for pattern in ("az resource list*", "az resource show*"):
            with self.subTest(pattern=pattern):
                self.fixture.state = "Succeeded"
                self.fixture.fail_pattern = pattern
                with self.assertRaisesRegex(GuiError, "Mock command failure"):
                    self.lab.run("Healthy")

    def test_delete_removes_only_the_exact_agent_and_verifies(self):
        self.assertEqual(self.lab.run("Delete"), 0)
        deletes = [c for c in self.fixture.calls if c[:3] == ["az", "resource", "delete"]]
        self.assertEqual(len(deletes), 1)
        self.assertIn(self.lab.target_id, deletes[0])
        self.assertFalse(self.fixture.present)
        self.assertFalse([c for c in self.fixture.calls if c[0] == "azd"])

    def test_delete_is_safe_when_absent_mismatched_or_failing(self):
        self.fixture.present = False
        self.lab.run("Delete")
        self.assertNotIn("delete", self.azure_verbs())

        self.fixture.present = True
        self.fixture.calls.clear()
        self.fixture.returned_id = self.lab.target_id.replace("gui-test-agent", "another-agent")
        with self.assertRaisesRegex(GuiError, "different resource"):
            self.lab.run("Delete")
        self.assertNotIn("delete", self.azure_verbs())

        self.fixture.returned_id = self.lab.target_id
        self.fixture.fail_pattern = "az resource delete*"
        with self.assertRaisesRegex(GuiError, "Mock command failure"):
            self.lab.run("Delete")
        self.assertTrue(self.fixture.present)

        self.fixture.fail_pattern = ""
        self.fixture.present = True
        self.fixture.health = "unhealthy"
        with self.assertRaisesRegex(GuiError, "did not report healthy"):
            self.lab.run("Delete")

    def test_setup_previews_repairs_then_verifies_an_existing_agent(self):
        self.lab.run("Setup")
        self.assertEqual(
            self.fixture.scripts(),
            ["setup.ps1", "Deploy-Agent.ps1", "Apply-Extras.ps1", "install-workflow-template.ps1", "setup.ps1"],
        )
        powershell = [c for c in self.fixture.calls if c[0] == "pwsh"]
        self.assertIn("-WhatIf_", powershell[1])
        self.assertIn("-CoreOnly", powershell[0])
        self.assertIn("-CoreOnly", powershell[-1])
        flat = {argument for call in self.fixture.calls for argument in call}
        self.assertFalse(flat & {"-Force", "provision", "up"})

    def test_setup_for_a_new_agent_uses_the_setup_helper_only(self):
        self.fixture.present = False
        self.lab.run("Setup")
        self.assertNotIn("Apply-Extras.ps1", self.fixture.scripts())

    def test_setup_stops_before_any_helper_on_environment_mismatch_or_preview_failure(self):
        self.fixture.environment["AZURE_SUBSCRIPTION_ID"] = "another-subscription"
        with self.assertRaisesRegex(GuiError, "AZURE_SUBSCRIPTION_ID"):
            self.lab.run("Setup")
        self.assertEqual(self.fixture.scripts(), [])

        self.fixture.environment["AZURE_SUBSCRIPTION_ID"] = self.lab.subscription
        self.fixture.fail_pattern = "*Deploy-Agent.ps1*"
        with self.assertRaisesRegex(GuiError, "Mock command failure"):
            self.lab.run("Setup")
        self.assertNotIn("Apply-Extras.ps1", self.fixture.scripts())


if __name__ == "__main__":
    unittest.main()
