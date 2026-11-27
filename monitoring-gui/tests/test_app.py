"""Offline checks for settings, the worker entry point, and the window."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from monitoring_gui import app, common
from monitoring_gui.common import GuiError, OperationLock
from monitoring_gui.onboarding import OnboardingLab
from monitoring_gui.settings import load_labs, load_labs_lenient, save_lab
from monitoring_gui.starter import StarterLab

ONBOARDING = {
    "subscription": "00000000-0000-0000-0000-000000000001",
    "resourceGroup": "rg-gui-test",
    "agentName": "gui-test-agent",
    "environment": "gui-test",
    "location": "eastus2",
    "healthUrl": "https://example.invalid/healthz",
}
STARTER = {
    "subscription": "00000000-0000-0000-0000-000000000001",
    "resourceGroup": "rg-gui-test",
    "location": "eastus2",
    "environment": "starter-test",
    "agentName": "sre-agt-test",
    "logAnalyticsWorkspaceId": (
        "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-gui-test"
        "/providers/Microsoft.OperationalInsights/workspaces/sre-law-test"
    ),
}


class SettingsFile:
    def __init__(self, test, content):
        temporary = tempfile.TemporaryDirectory()
        test.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "settings.json"
        self.path.write_text(json.dumps(content), encoding="utf-8")


class SettingsTests(unittest.TestCase):
    def test_both_labs_load_in_file_order(self):
        labs = load_labs(SettingsFile(self, {"labs": {"starter": STARTER, "onboarding": ONBOARDING}}).path)
        self.assertEqual(list(labs), ["starter", "onboarding"])
        self.assertIsInstance(labs["starter"], StarterLab)
        self.assertIsInstance(labs["onboarding"], OnboardingLab)

    def test_the_worker_reads_only_the_requested_lab(self):
        bad_other = {"labs": {"onboarding": {**ONBOARDING, "subscription": "bad"}, "starter": STARTER}}
        path = SettingsFile(self, bad_other).path
        self.assertEqual(list(load_labs(path, only="starter")), ["starter"])
        with self.assertRaisesRegex(GuiError, "Invalid Azure target"):
            load_labs(path)
        with self.assertRaisesRegex(GuiError, "'onboarding' is not configured"):
            load_labs(SettingsFile(self, {"labs": {"starter": STARTER}}).path, only="onboarding")

    def test_the_window_starts_with_no_settings_or_with_a_bad_entry(self):
        missing = Path(tempfile.mkdtemp()) / "none.json"
        self.assertEqual(load_labs_lenient(missing), ({}, []))
        labs, problems = load_labs_lenient(
            SettingsFile(self, {"labs": {"onboarding": {**ONBOARDING, "subscription": "bad"}, "starter": STARTER}}).path
        )
        self.assertEqual(list(labs), ["starter"])
        self.assertEqual(len(problems), 1)
        self.assertIn("Invalid Azure target", problems[0])
        broken = SettingsFile(self, {})
        broken.path.write_text("{not json", encoding="utf-8")
        labs, problems = load_labs_lenient(broken.path)
        self.assertEqual(labs, {})
        self.assertIn("Could not read", problems[0])

    def test_saving_keeps_other_labs_and_creates_the_file(self):
        path = Path(tempfile.mkdtemp()) / "nested" / "settings.json"
        save_lab(path, "starter", STARTER)
        save_lab(path, "onboarding", ONBOARDING)
        changed = save_lab(path, "starter", {**STARTER, "environment": "other-env", "resourceGroup": " rg-new "})
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(data["labs"]), {"starter", "onboarding"})
        self.assertEqual(data["labs"]["starter"]["environment"], "other-env")
        self.assertEqual(data["labs"]["starter"]["resourceGroup"], "rg-new")
        self.assertEqual(data["labs"]["onboarding"], ONBOARDING)
        self.assertEqual(changed.environment, "other-env")
        self.assertFalse([p for p in path.parent.iterdir() if p.name.endswith(".tmp")])

    def test_saving_an_invalid_lab_writes_nothing_and_never_clobbers_a_broken_file(self):
        path = SettingsFile(self, {"labs": {"starter": STARTER}}).path
        before = path.read_text(encoding="utf-8")
        with self.assertRaisesRegex(GuiError, "Invalid Azure target"):
            save_lab(path, "starter", {**STARTER, "subscription": "bad"})
        with self.assertRaisesRegex(GuiError, "Unknown lab"):
            save_lab(path, "nope", STARTER)
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(GuiError, "Could not read"):
            save_lab(path, "starter", STARTER)
        self.assertEqual(path.read_text(encoding="utf-8"), "{not json")

    def test_a_saved_lab_round_trips(self):
        path = Path(tempfile.mkdtemp()) / "settings.json"
        for key, values in (("onboarding", ONBOARDING), ("starter", STARTER)):
            self.assertEqual(save_lab(path, key, values).to_settings(), values)
        self.assertEqual(
            {key: lab.to_settings() for key, lab in load_labs(path).items()},
            {"onboarding": ONBOARDING, "starter": STARTER},
        )

    def test_flat_file_is_still_the_onboarding_lab(self):
        labs = load_labs(SettingsFile(self, ONBOARDING).path)
        self.assertEqual(list(labs), ["onboarding"])

    def test_bad_files_are_rejected(self):
        for content, message in (
            ({"labs": {"unknown": {}}}, "Unknown lab"),
            ({"labs": {}}, "at least one lab"),
            ({"labs": {"starter": []}}, "must be a JSON object"),
            ({"labs": {"starter": {**STARTER, "subscription": "bad"}}}, "Invalid Azure target"),
            ([], "must be a JSON object"),
        ):
            with self.subTest(content=content):
                with self.assertRaisesRegex(GuiError, message):
                    load_labs(SettingsFile(self, content).path)
        with self.assertRaisesRegex(GuiError, "Could not read"):
            load_labs(Path("does-not-exist.json"))

    def test_settings_dialog_defaults_come_from_the_root_env(self):
        env = {"AZURE_SUBSCRIPTION_ID": "sub", "AZURE_RESOURCE_GROUP": "rg", "SRE_AGENT_NAME": "agent",
               "TICKETING_APP_URL": "https://app.example.invalid/", "SHARED_LOG_ANALYTICS_ID": "law-id"}
        self.assertEqual(
            OnboardingLab.env_defaults(env),
            {"subscription": "sub", "resourceGroup": "rg", "agentName": "agent",
             "healthUrl": "https://app.example.invalid/healthz"},
        )
        self.assertEqual(
            StarterLab.env_defaults(env),
            {"subscription": "sub", "resourceGroup": "rg", "agentName": "agent", "logAnalyticsWorkspaceId": "law-id"},
        )
        self.assertEqual(StarterLab.env_defaults({}), {})


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.labs = load_labs(SettingsFile(self, {"labs": {"onboarding": ONBOARDING, "starter": STARTER}}).path)

    def test_a_changed_target_is_rejected_before_any_azure_call(self):
        with self.assertRaisesRegex(GuiError, "target changed"):
            app.run_worker(self.labs, "starter", "Delete", self.labs["onboarding"].target_id)
        with self.assertRaisesRegex(GuiError, "not configured"):
            app.run_worker({"onboarding": self.labs["onboarding"]}, "starter", "Healthy", "x")

    def test_each_lab_has_its_own_lock(self):
        with OperationLock(self.labs["starter"].target_id):
            with self.assertRaisesRegex(GuiError, "already running"):
                with OperationLock(self.labs["starter"].target_id):
                    pass
            with OperationLock(self.labs["onboarding"].target_id):
                pass

    def test_status_text(self):
        for operation, code, text in (
            ("Setup", 0, "Completed"),
            ("Setup", 3, "Failed (exit 3)"),
            ("Healthy", 0, "Deployed"),
            ("Healthy", 2, "Not deployed"),
            ("Healthy", 3, "Not ready"),
            ("Healthy", 1, "Check failed (exit 1)"),
        ):
            with self.subTest(operation=operation, code=code):
                self.assertEqual(common.status_for(operation, code), text)
        self.assertEqual(common.status_for("Setup", 0, log_failed=True), "Failed to read the full log")

    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, str(app.SCRIPT_PATH), *arguments], capture_output=True, text=True, check=False
        )

    def test_command_line_rejects_a_changed_target_and_a_missing_lab(self):
        both = SettingsFile(self, {"labs": {"onboarding": ONBOARDING, "starter": STARTER}}).path
        result = self.run_cli("--config", str(both), "--lab", "starter", "--action", "Delete",
                              "--expected-target-id", "wrong-id")
        self.assertEqual(result.returncode, 1)
        self.assertIn("target changed", result.stderr)
        result = self.run_cli("--config", str(both), "--action", "Healthy", "--expected-target-id", "x")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Specify --lab", result.stderr)


def tk_root():
    try:
        import tkinter
        root = tkinter.Tk()
    except Exception as error:  # noqa: BLE001 - no tkinter or no display
        raise unittest.SkipTest(f"tkinter is unavailable: {error}")
    root.withdraw()
    return root


class WindowTests(unittest.TestCase):
    def setUp(self):
        settings = SettingsFile(self, {"labs": {"onboarding": ONBOARDING, "starter": STARTER}})
        self.root = tk_root()
        self.addCleanup(self.root.destroy)
        self.window = app.LabWindow(self.root, load_labs(settings.path), settings.path)

    def run_child(self, operation, exit_code):
        script = (
            "import sys, time\n"
            "print('stdout marker', flush=True)\n"
            "time.sleep(0.3)\n"
            "print('stderr marker', file=sys.stderr, flush=True)\n"
            f"sys.exit({exit_code})\n"
        )
        process = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.window.attach(process, operation)
        deadline = app.time.monotonic() + 15
        while self.window.process and app.time.monotonic() < deadline:
            self.root.update()
            app.time.sleep(0.02)
        self.assertIsNone(self.window.process, "The progress poller did not finish.")

    def test_window_offers_both_labs_three_buttons_and_a_read_only_log(self):
        self.assertEqual(list(self.window.lab_titles), ["Onboarding Lab", "Starter Lab"])
        self.assertEqual(list(self.window.buttons), ["Setup", "Delete", "Healthy"])
        self.assertEqual(str(self.window.log.cget("state")), "disabled")

    def test_selecting_a_lab_changes_the_target_shown_and_operated_on(self):
        self.assertEqual(self.window.lab.key, "onboarding")
        self.assertIn("Agent: gui-test-agent", self.window.info.get())
        self.window.picker.set("Starter Lab")
        self.window.show_lab()
        self.assertEqual(self.window.lab.key, "starter")
        self.assertIn("Environment: starter-test", self.window.info.get())
        self.assertIn("never deleted", self.window.notice.get())

    def test_live_log_status_and_controls_for_each_result(self):
        for operation, code, status in (
            ("Setup", 0, "Completed"),
            ("Setup", 3, "Failed (exit 3)"),
            ("Healthy", 0, "Deployed"),
            ("Healthy", 2, "Not deployed"),
            ("Healthy", 3, "Not ready"),
            ("Healthy", 1, "Check failed (exit 1)"),
        ):
            with self.subTest(operation=operation, code=code):
                self.run_child(operation, code)
                log = self.window.log.get("1.0", "end")
                self.assertIn("stdout marker", log)
                self.assertIn("[stderr] stderr marker", log)
                self.assertEqual(self.window.status.get(), status)
                self.assertFalse(any(b.instate(["disabled"]) for b in self.window.buttons.values()))
                self.assertEqual(str(self.window.picker.cget("state")), "readonly")

    def test_controls_are_locked_while_an_operation_runs(self):
        process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(5)"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.addCleanup(lambda: (process.stdout.close(), process.stderr.close()))
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.window.attach(process, "Healthy")
        self.assertTrue(all(b.instate(["disabled"]) for b in self.window.buttons.values()))
        self.assertTrue(self.window.settings_button.instate(["disabled"]))
        self.assertEqual(str(self.window.picker.cget("state")), "disabled")
        with self.assertRaisesRegex(GuiError, "already running"):
            self.window.start(self.window.lab, "Healthy")


class InAppSettingsTests(unittest.TestCase):
    """The target is chosen in the window; no settings file has to exist at startup."""

    def setUp(self):
        patcher = mock.patch.object(common, "load_env_values", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.path = Path(tempfile.mkdtemp()) / "local" / "settings.json"
        self.root = tk_root()
        self.addCleanup(self.root.destroy)
        self.window = app.LabWindow(self.root, {}, self.path)

    def dialog(self, key):
        dialog = app.SettingsDialog(self.window, key)
        self.addCleanup(lambda: dialog.top.winfo_exists() and dialog.top.destroy())
        return dialog

    def fill(self, dialog, values):
        for name, value in values.items():
            dialog.variables[name].set(value)

    def test_it_starts_unconfigured_with_operations_disabled(self):
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.window.lab)
        self.assertIn("Not configured", self.window.info.get())
        self.assertTrue(all(b.instate(["disabled"]) for b in self.window.buttons.values()))
        self.assertFalse(self.window.settings_button.instate(["disabled"]))
        self.window.on_click("Healthy")
        self.assertIsNone(self.window.process)

    def test_saving_in_the_dialog_creates_the_file_and_switches_to_the_lab(self):
        self.window.picker.set("Starter Lab")
        self.window.show_lab()
        dialog = self.dialog("starter")
        self.assertEqual(dialog.variables["location"].get(), "eastus2")
        self.assertEqual(dialog.variables["environment"].get(), "starter-lab")
        self.fill(dialog, {**STARTER, "resourceGroup": "rg-picked"})
        self.assertTrue(dialog.save())
        self.assertEqual(self.window.lab.key, "starter")
        self.assertEqual(self.window.lab.resource_group, "rg-picked")
        self.assertIn("Resource group: rg-picked", self.window.info.get())
        self.assertFalse(any(b.instate(["disabled"]) for b in self.window.buttons.values()))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["labs"]["starter"]["resourceGroup"], "rg-picked")
        self.assertFalse(dialog.top.winfo_exists())

    def test_the_target_can_be_changed_and_both_labs_can_be_switched_between(self):
        for key, values in (("starter", STARTER), ("onboarding", ONBOARDING)):
            dialog = self.dialog(key)
            self.fill(dialog, values)
            self.assertTrue(dialog.save())
        self.assertEqual(self.window.lab.key, "onboarding")
        self.window.picker.set("Starter Lab")
        self.window.show_lab()
        self.assertEqual(self.window.lab.environment, "starter-test")
        second = self.dialog("starter")
        self.assertEqual(second.variables["resourceGroup"].get(), "rg-gui-test")
        self.fill(second, {"resourceGroup": "rg-moved"})
        self.assertTrue(second.save())
        self.assertEqual(self.window.lab.resource_group, "rg-moved")
        self.assertIn("rg-gui-test", json.loads(self.path.read_text(encoding="utf-8"))["labs"]["onboarding"]["resourceGroup"])

    def test_an_invalid_entry_is_explained_and_nothing_is_saved(self):
        dialog = self.dialog("onboarding")
        self.fill(dialog, {**ONBOARDING, "healthUrl": "http://example.invalid/healthz"})
        self.assertFalse(dialog.save())
        self.assertIn("HTTPS URL", dialog.message.get())
        self.assertTrue(dialog.top.winfo_exists())
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.window.lab)

    def test_names_picked_from_azure_are_saved_as_ids(self):
        dialog = self.dialog("starter")
        self.fill(dialog, {
            **STARTER,
            "subscription": f"My subscription{app.CHOICE_SEPARATOR}{STARTER['subscription']}",
            "resourceGroup": f"rg-from-azure{app.CHOICE_SEPARATOR}rg-from-azure",
        })
        self.assertTrue(dialog.save())
        self.assertEqual(self.window.lab.subscription, STARTER["subscription"])
        self.assertEqual(self.window.lab.resource_group, "rg-from-azure")

    def wait_for_discovery(self, dialog):
        deadline = app.time.monotonic() + 10
        while dialog.load_button.instate(["disabled"]) and app.time.monotonic() < deadline:
            self.root.update()
            app.time.sleep(0.02)
        self.assertFalse(dialog.load_button.instate(["disabled"]), "Loading from Azure never finished.")

    def test_azure_choices_load_without_blocking_and_fill_the_lists(self):
        dialog = self.dialog("starter")
        with mock.patch.object(common, "list_subscriptions", return_value=[(STARTER["subscription"], "Demo")]), \
             mock.patch.object(common, "list_resource_groups", return_value=[("rg-a", "eastus"), ("rg-b", "eastus2")]):
            dialog.load_subscriptions()
            self.assertEqual(dialog.message.get(), "Loading from Azure...")
            self.wait_for_discovery(dialog)
            self.assertEqual(dialog.variables["subscription"].get(), STARTER["subscription"])
            self.wait_for_discovery(dialog)
            for _ in range(20):
                self.root.update()
                app.time.sleep(0.02)
        self.assertEqual(list(dialog.boxes["subscription"]["values"]), [f"Demo{app.CHOICE_SEPARATOR}{STARTER['subscription']}"])
        self.assertEqual([choice for choice in dialog.boxes["resourceGroup"]["values"]], [
            f"rg-a{app.CHOICE_SEPARATOR}rg-a", f"rg-b{app.CHOICE_SEPARATOR}rg-b"])
        self.assertEqual(dialog.message.get(), "")

    def test_an_azure_failure_is_shown_in_the_dialog(self):
        dialog = self.dialog("starter")
        with mock.patch.object(common, "list_subscriptions", side_effect=GuiError("Please run 'az login'.")):
            dialog.load_subscriptions()
            self.wait_for_discovery(dialog)
        self.assertIn("az login", dialog.message.get())
        self.assertFalse(dialog.load_button.instate(["disabled"]))

    def test_settings_are_unavailable_while_an_operation_runs(self):
        self.window.process = object()
        with mock.patch.object(app, "SettingsDialog") as dialog:
            self.window.on_settings()
        dialog.assert_not_called()
        self.window.process = None


class AzureListingTests(unittest.TestCase):
    def test_subscription_and_group_queries_are_read_only_and_validated(self):
        with mock.patch.object(common, "azure_query", return_value=[{"id": "b", "name": "Beta"}, {"id": "a", "name": "alpha"}]) as query:
            self.assertEqual(common.list_subscriptions(), [("a", "alpha"), ("b", "Beta")])
        self.assertEqual(query.call_args.args[0][:3], ["az", "account", "list"])
        with mock.patch.object(common, "azure_query", return_value=[{"name": "Z", "location": "x"}, {"name": "a", "location": "y"}]) as query:
            self.assertEqual(common.list_resource_groups(STARTER["subscription"]), [("a", "y"), ("Z", "x")])
        self.assertEqual(query.call_args.args[0][:3], ["az", "group", "list"])
        self.assertFalse({"create", "delete", "update"} & set(query.call_args.args[0]))
        with self.assertRaisesRegex(GuiError, "valid subscription"):
            common.list_resource_groups("not-a-guid")

    def test_the_choice_value_helper(self):
        self.assertEqual(app.choice_value(f"Name{app.CHOICE_SEPARATOR}the-id"), "the-id")
        self.assertEqual(app.choice_value("  plain-id  "), "plain-id")


if __name__ == "__main__":
    unittest.main()
