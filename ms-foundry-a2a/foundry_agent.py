"""Create and call a minimal Microsoft Foundry prompt agent (stdlib only; uses `az` for tokens).

    python foundry_agent.py create            # publish ./agent.json as a new agent version
    python foundry_agent.py ask "hello"       # send a message and print the reply
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path


def _load_dotenv() -> None:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        key = key.strip()
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key, value.strip().strip('"'))


_load_dotenv()

PROJECT = os.environ["FOUNDRY_PROJECT_ENDPOINT"].rstrip("/")
AGENT = os.environ["FOUNDRY_AGENT_NAME"]


def _token() -> str:
    out = subprocess.run(
        "az account get-access-token --resource https://ai.azure.com --query accessToken -o tsv",
        capture_output=True, text=True, check=True, shell=True,
    )
    return out.stdout.strip()


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


def create() -> None:
    body = json.loads((Path(__file__).parent / "agent.json").read_text(encoding="utf-8"))
    result = _post(f"{PROJECT}/agents/{AGENT}/versions?api-version=v1", body)
    print(f"created {result['name']} version {result['version']}")


def ask(message: str) -> str:
    result = _post(
        f"{PROJECT}/openai/v1/responses",
        {"input": message, "agent_reference": {"type": "agent_reference", "name": AGENT}},
    )
    for item in result["output"]:
        if item["type"] == "message":
            return "".join(c.get("text", "") for c in item["content"])
    raise RuntimeError("no message in response")


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create")
    ask_p = sub.add_parser("ask")
    ask_p.add_argument("message", nargs="?", default="Who are you?")
    args = parser.parse_args()
    if args.cmd == "create":
        create()
    else:
        print(ask(args.message))
    return 0


if __name__ == "__main__":
    sys.exit(main())
