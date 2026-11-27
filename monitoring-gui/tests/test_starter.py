"""Offline checks for the starter lab; no Azure or network requests are made."""

import fnmatch
import json
import unittest
from unittest import mock

from monitoring_gui import common
from monitoring_gui.common import GuiError
from monitoring_gui.starter import StarterLab

SUBSCRIPTION = "00000000-0000-0000-0000-000000000001"
SETTINGS = {
    "subscription": SUBSCRIPTION,
    "resourceGroup": "rg-shared",
    "location": "eastus2",
    "environment": "starter-test",
    "agentName": "sre-agt-test",
    "logAnalyticsWorkspaceId": (
        f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-shared"
        "/providers/Microsoft.OperationalInsights/workspaces/sre-law-shared"
    ),
}
SUFFIX = "abcdefghijklm"
APP = f"stl-ca-grubify-{SUFFIX}"
GROUP = f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-shared"
ENDPOINT = "https://agent.example.invalid"


def resource(name, kind):
    return {"id": f"{GROUP}/providers/{kind}/{name}", "name": name, "type": kind}


def lab_resources(environment="starter-test"):
    return [
        resource(f"stl-alert-http-5xx-{environment}", "Microsoft.Insights/metricAlerts"),
        resource(f"stl-ag-{environment}", "Microsoft.Insights/actionGroups"),
        resource(APP, "Microsoft.App/containerApps"),
        resource(f"stl-cae-{SUFFIX}", "Microsoft.App/managedEnvironments"),
        resource(f"stlacr{SUFFIX}", "Microsoft.ContainerRegistry/registries"),
    ]


# Resources that share the group but are not this lab's, or only look similar.
BYSTANDERS = [
    resource("sre-agt-test", "Microsoft.App/agents"),
    resource("sre-law-shared", "Microsoft.OperationalInsights/workspaces"),
    resource("obd-other-checkout", "Microsoft.Web/sites"),
    resource("stl-ca-grubify-zzzzzzzzzzzzz", "Microsoft.App/containerApps"),
    resource("stl-ag-another", "Microsoft.Insights/actionGroups"),
    resource(f"stl-cae-{SUFFIX}", "Microsoft.Storage/storageAccounts"),
]


class Fixture:
    """Fake azd/Azure boundary with an inventory that responds to deletes."""

    def __init__(self, lab):
        self.lab = lab
        self.calls = []
        self.inventory = lab_resources() + BYSTANDERS
        self.environments = ["starter-test"]
        self.fail_pattern = ""
        self.app_state = "Succeeded"
        self.app_fqdn = "app.example.invalid"
        self.endpoint = ENDPOINT
        self.undeletable = ""
        self.values = {
            "CONTAINER_APP_NAME": APP,
            "AZURE_SUBSCRIPTION_ID": lab.subscription,
            "AZURE_LOCATION": lab.location,
            "STARTER_RESOURCE_GROUP": lab.resource_group,
            "STARTER_LOG_ANALYTICS_ID": lab.log_analytics_workspace_id,
            "SRE_AGENT_NAME": lab.agent_name,
            "SRE_AGENT_ENDPOINT": ENDPOINT,
        }

    def run(self, command, capture=False, allow_failure=False):
        self.calls.append(command)
        if self.fail_pattern and fnmatch.fnmatch(" ".join(command), self.fail_pattern):
            raise GuiError("Mock command failure.")
        if command[0] == "azd":
            if command[1:3] == ["env", "get-value"]:
                return self.values.get(command[3], "")
            if command[1:3] == ["env", "list"]:
                return json.dumps([{"Name": name} for name in self.environments])
            return ""
        if command[0] != "az":
            raise AssertionError(f"Unexpected command: {command}")
        if command[1:3] == ["resource", "list"]:
            return json.dumps(self.inventory)
        if command[1:3] == ["resource", "show"]:
            identifier = command[command.index("--ids") + 1]
            if "/agents/" in identifier:
                return self.endpoint + "\n"
            return json.dumps({"state": self.app_state, "fqdn": self.app_fqdn})
        if command[1:3] == ["resource", "delete"]:
            identifier = command[command.index("--ids") + 1]
            if self.undeletable and self.undeletable in identifier:
                return ""
            self.inventory = [item for item in self.inventory if item["id"] != identifier]
            return ""
        raise AssertionError(f"Unexpected Azure command: {command}")

    def deleted_ids(self):
        return [c[c.index("--ids") + 1] for c in self.calls if c[1:3] == ["resource", "delete"]]

    def verbs(self):
        return [" ".join(c[:3]) for c in self.calls]


class StarterTests(unittest.TestCase):
    def setUp(self):
        self.lab = StarterLab.from_settings(SETTINGS, "settings.json")
        self.fixture = Fixture(self.lab)
        patcher = mock.patch.object(common, "run_command", self.fixture.run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_settings_are_validated_and_round_trip(self):
        self.assertEqual(self.lab.to_settings(), SETTINGS)
        for change, message in (
            ({"subscription": "not-a-guid"}, "Invalid Azure target"),
            ({"resourceGroup": "bad name!"}, "Invalid Azure target"),
            ({"environment": "-bad"}, "Invalid Azure target"),
            ({"location": "East US"}, "Invalid Azure target"),
            ({"agentName": "Bad Agent"}, "Invalid Azure target"),
            ({"logAnalyticsWorkspaceId": "workspace-name"}, "Invalid Azure target"),
            ({"environment": ""}, "Missing or invalid 'environment'"),
            ({"agentName": ""}, "Missing or invalid 'agentName'"),
        ):
            with self.subTest(change=change):
                with self.assertRaisesRegex(GuiError, message):
                    StarterLab.from_settings({**SETTINGS, **change}, "settings.json")

    def test_healthy_reports_deployed_when_everything_succeeded(self):
        self.assertEqual(self.lab.run("Healthy"), 0)
        self.assertFalse([v for v in self.fixture.verbs() if "delete" in v or "provision" in v])

    def test_healthy_reports_not_deployed_without_a_recorded_app_or_resources(self):
        self.fixture.values["CONTAINER_APP_NAME"] = ""
        self.assertEqual(self.lab.run("Healthy"), 2)
        self.assertFalse([c for c in self.fixture.calls if c[0] == "az"])
        self.fixture.values["CONTAINER_APP_NAME"] = APP
        self.fixture.inventory = list(BYSTANDERS)
        self.assertEqual(self.lab.run("Healthy"), 2)

    def test_healthy_reports_not_ready_for_partial_or_unfinished_deployments(self):
        self.fixture.inventory = [i for i in self.fixture.inventory if not i["name"].startswith("stl-cae-") or i["type"] != "Microsoft.App/managedEnvironments"]
        self.assertEqual(self.lab.run("Healthy"), 3)
        for attribute, value in (("app_state", "Failed"), ("app_fqdn", "")):
            with self.subTest(attribute=attribute):
                fresh = Fixture(self.lab)
                setattr(fresh, attribute, value)
                with mock.patch.object(common, "run_command", fresh.run):
                    self.assertEqual(self.lab.run("Healthy"), 3)

    def test_delete_removes_exactly_the_labs_resources_in_a_safe_order(self):
        self.assertEqual(self.lab.run("Delete"), 0)
        expected_ids = {item["id"] for item in lab_resources()}
        deleted = self.fixture.deleted_ids()
        self.assertEqual(set(deleted), expected_ids)
        self.assertEqual(len(deleted), len(expected_ids))
        self.assertLess(deleted.index(f"{GROUP}/providers/Microsoft.App/containerApps/{APP}"),
                        deleted.index(f"{GROUP}/providers/Microsoft.App/managedEnvironments/stl-cae-{SUFFIX}"))
        self.assertEqual(self.fixture.inventory, BYSTANDERS)

    def test_delete_never_touches_the_group_workspace_or_agent_or_uses_azd_down(self):
        self.lab.run("Delete")
        flat = {argument for call in self.fixture.calls for argument in call}
        self.assertFalse(flat & {"down", "group", "role"})
        self.assertFalse([v for v in self.fixture.verbs() if v.startswith(("az group", "az role", "az identity"))])
        remaining = {item["name"] for item in self.fixture.inventory}
        self.assertTrue({"sre-agt-test", "sre-law-shared"} <= remaining)

    def test_delete_is_a_no_op_when_nothing_is_recorded_or_present(self):
        self.fixture.values["CONTAINER_APP_NAME"] = ""
        self.lab.run("Delete")
        self.assertEqual(self.fixture.deleted_ids(), [])
        self.fixture.values["CONTAINER_APP_NAME"] = APP
        self.fixture.inventory = list(BYSTANDERS)
        self.lab.run("Delete")
        self.assertEqual(self.fixture.deleted_ids(), [])

    def test_delete_fails_loudly_when_a_resource_remains_or_a_command_fails(self):
        self.fixture.undeletable = "stlacr"
        with self.assertRaisesRegex(GuiError, "still exist"):
            self.lab.run("Delete")
        fresh = Fixture(self.lab)
        fresh.fail_pattern = "az resource delete*stl-cae-*"
        with mock.patch.object(common, "run_command", fresh.run):
            with self.assertRaisesRegex(GuiError, "Mock command failure"):
                self.lab.run("Delete")
        remaining = {(i["name"], i["type"]) for i in fresh.inventory}
        self.assertIn((f"stl-cae-{SUFFIX}", "Microsoft.App/managedEnvironments"), remaining)
        self.assertNotIn((APP, "Microsoft.App/containerApps"), remaining)

    def test_setup_creates_the_environment_with_the_shared_agent_and_workspace(self):
        self.fixture.environments = []
        self.lab.run("Setup")
        sequence = [" ".join(c[1:3]) for c in self.fixture.calls if c[0] == "azd" and c[1] in ("env", "provision")]
        self.assertIn("env new", sequence)
        self.assertLess(sequence.index("env new"), sequence.index("provision --preview"))
        self.assertLess(sequence.index("provision --preview"), sequence.index("provision --no-prompt"))
        created = next(c for c in self.fixture.calls if c[1:3] == ["env", "new"])
        self.assertIn("--no-prompt", created)
        values = {c[3]: c[4] for c in self.fixture.calls if c[1:3] == ["env", "set"]}
        self.assertEqual(values, {
            "STARTER_RESOURCE_GROUP": "rg-shared",
            "STARTER_LOG_ANALYTICS_ID": SETTINGS["logAnalyticsWorkspaceId"],
            "SRE_AGENT_NAME": "sre-agt-test",
            "SRE_AGENT_ENDPOINT": ENDPOINT,
        })

    def test_setup_reuses_a_matching_environment_and_rejects_a_mismatch(self):
        self.lab.run("Setup")
        self.assertFalse([c for c in self.fixture.calls if c[1:3] == ["env", "new"]])
        for key in ("STARTER_RESOURCE_GROUP", "SRE_AGENT_NAME", "STARTER_LOG_ANALYTICS_ID"):
            with self.subTest(key=key):
                fresh = Fixture(self.lab)
                fresh.values[key] = "something-else"
                with mock.patch.object(common, "run_command", fresh.run):
                    with self.assertRaisesRegex(GuiError, key):
                        self.lab.run("Setup")
                self.assertFalse([c for c in fresh.calls if c[1] == "provision"])

    def test_setup_stops_without_a_shared_agent_endpoint(self):
        self.fixture.endpoint = "not-a-url"
        with self.assertRaisesRegex(GuiError, "no endpoint"):
            self.lab.run("Setup")
        self.assertFalse([c for c in self.fixture.calls if c[0] == "azd" and c[1] == "provision"])

    def test_setup_stops_when_the_preview_fails_and_flags_an_unready_result(self):
        self.fixture.fail_pattern = "azd provision --preview*"
        with self.assertRaisesRegex(GuiError, "Mock command failure"):
            self.lab.run("Setup")
        self.assertFalse([c for c in self.fixture.calls if c[1:2] == ["provision"] and "--preview" not in c])
        fresh = Fixture(self.lab)
        fresh.app_state = "Failed"
        with mock.patch.object(common, "run_command", fresh.run):
            with self.assertRaisesRegex(GuiError, "not ready"):
                self.lab.run("Setup")


if __name__ == "__main__":
    unittest.main()
