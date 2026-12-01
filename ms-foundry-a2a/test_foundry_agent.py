import contextlib
import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("foundry_agent", ROOT / "foundry_agent.py")
assert spec is not None and spec.loader is not None
agent = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {
    "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/test",
    "FOUNDRY_AGENT_NAME": "english-agent",
}):
    spec.loader.exec_module(agent)


class AgentSelectionTests(unittest.TestCase):
    def test_default_create_keeps_english_agent(self):
        with patch.object(agent, "_post", return_value={"name": "english-agent", "version": "1"}) as post:
            with contextlib.redirect_stdout(io.StringIO()):
                agent.create()
        self.assertIn("/agents/english-agent/versions?", post.call_args.args[0])
        self.assertEqual(post.call_args.args[1], json.loads((ROOT / "agent.json").read_text(encoding="utf-8")))

    def test_create_cli_selects_japanese_definition_and_agent(self):
        argv = ["foundry_agent.py", "create", "--agent-name", "japanese-agent",
                "--definition", str(ROOT / "agent-ja.json")]
        with patch.object(sys, "argv", argv), patch.object(agent, "_post", return_value={
            "name": "japanese-agent", "version": "1",
        }) as post, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(agent.main(), 0)
        self.assertIn("/agents/japanese-agent/versions?", post.call_args.args[0])
        self.assertEqual(post.call_args.args[1], json.loads((ROOT / "agent-ja.json").read_text(encoding="utf-8")))
        self.assertIn("私はエージェントです。", post.call_args.args[1]["definition"]["instructions"])

    def test_ask_cli_targets_selected_agent_and_prints_unicode(self):
        argv = ["foundry_agent.py", "ask", "hello", "--agent-name", "japanese-agent"]
        response = {"output": [{"type": "message", "content": [{"text": "私はエージェントです。"}]}]}
        output = io.StringIO()
        with patch.object(sys, "argv", argv), patch.object(agent, "_post", return_value=response) as post:
            with contextlib.redirect_stdout(output):
                self.assertEqual(agent.main(), 0)
        self.assertEqual(post.call_args.args[1]["agent_reference"]["name"], "japanese-agent")
        self.assertEqual(output.getvalue(), "私はエージェントです。\n")

    def test_create_resolves_workiq_connection(self):
        response = {"name": "workiq-agent", "version": "1"}
        with patch.dict(os.environ, {"FOUNDRY_WORKIQ_CONNECTION_ID": "demo-word-connection"}):
            with patch.object(agent, "_post", return_value=response) as post, contextlib.redirect_stdout(io.StringIO()):
                agent.create("workiq-agent", ROOT / "agent-workiq.json")
        tool = post.call_args.args[1]["definition"]["tools"][0]
        self.assertEqual(tool["project_connection_id"], "demo-word-connection")
        self.assertEqual(tool["allowed_tools"], ["GetDocumentContent"])

    def test_create_rejects_missing_workiq_connection_before_posting(self):
        with patch.dict(os.environ, {"FOUNDRY_WORKIQ_CONNECTION_ID": ""}), patch.object(agent, "_post") as post:
            with self.assertRaisesRegex(ValueError, "FOUNDRY_WORKIQ_CONNECTION_ID"):
                agent.create("workiq-agent", ROOT / "agent-workiq.json")
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
