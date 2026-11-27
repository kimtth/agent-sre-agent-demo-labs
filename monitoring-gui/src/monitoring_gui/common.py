"""Shared helpers for the lab lifecycle controllers."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from urllib.request import urlopen

MODULE_PATH = Path(__file__).resolve()
# src/monitoring_gui/common.py -> monitoring-gui/ -> repository root
PROJECT_ROOT = MODULE_PATH.parents[2]
REPO_ROOT = Path(os.environ.get("SRE_AGENT_REPO_ROOT") or MODULE_PATH.parents[3]).resolve()
LABS_PATH = REPO_ROOT / "labs"
API_VERSION = "2025-05-01-preview"
ANSI_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

EXIT_DEPLOYED = 0
EXIT_NOT_DEPLOYED = 2
EXIT_NOT_READY = 3


def load_env_values() -> dict[str, str]:
    """Values from the repository-root .env, overridden by the process environment."""
    values: dict[str, str] = {}
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            key = key.strip()
            if separator and key and not key.startswith("#"):
                values[key] = value.strip().strip('"')
    values.update({key: os.environ[key] for key in values if key in os.environ})
    return values


class GuiError(Exception):
    """An expected failure that is reported without a traceback."""


def run_command(command: list[str], capture: bool = False, allow_failure: bool = False) -> str:
    """Run a command; return its output when captured, otherwise stream it to the log.

    A failure raises unless `allow_failure` is set, in which case it returns ''.
    """
    print(f"\n> {' '.join(command)}", flush=True)
    resolved = [shutil.which(command[0]) or command[0], *command[1:]]
    quiet = capture or allow_failure
    completed = subprocess.run(
        resolved,
        stdout=subprocess.PIPE if quiet else None,
        stderr=subprocess.DEVNULL if allow_failure else None,
        text=quiet,
        encoding="utf-8" if quiet else None,
        errors="replace" if quiet else None,
        check=False,
    )
    if completed.returncode != 0:
        if allow_failure:
            return ""
        raise GuiError(f"{command[0]} failed (exit {completed.returncode}). Inspect the log before retrying.")
    return completed.stdout if quiet else ""


def azure_json(command: list[str]) -> Any:
    return json.loads(run_command(command, capture=True) or "null")


def azure_query(command: list[str]) -> Any:
    """Run a read-only Azure CLI query for the settings dialog; nothing is written to the log."""
    resolved = [shutil.which(command[0]) or command[0], *command[1:]]
    completed = subprocess.run(
        resolved, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=120,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip().splitlines()
        raise GuiError(detail[-1] if detail else f"{command[0]} failed (exit {completed.returncode}).")
    return json.loads(completed.stdout or "null")


def list_subscriptions() -> list[tuple[str, str]]:
    rows = azure_query([
        "az", "account", "list", "--query", "[?state=='Enabled'].{id:id,name:name}",
        "--output", "json", "--only-show-errors",
    ]) or []
    return sorted(((row["id"], row["name"]) for row in rows), key=lambda item: item[1].lower())


def list_resource_groups(subscription: str) -> list[tuple[str, str]]:
    if not is_guid(subscription):
        raise GuiError("Choose a valid subscription first.")
    rows = azure_query([
        "az", "group", "list", "--subscription", subscription,
        "--query", "[].{name:name,location:location}", "--output", "json", "--only-show-errors",
    ]) or []
    return sorted(((row["name"], row["location"]) for row in rows), key=lambda item: item[0].lower())


def powershell(script: Path | str, *arguments: str) -> list[str]:
    return ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(script), *arguments]


def fetch_health(url: str) -> dict:
    with urlopen(url, timeout=30) as response:  # noqa: S310 - HTTPS is enforced when settings load
        return json.loads(response.read().decode("utf-8"))


def read_settings_value(values: Mapping[str, Any], key: str, source: Path | str) -> str:
    value = values.get(key)
    if not isinstance(value, str) or not value.strip():
        raise GuiError(f"Missing or invalid '{key}' in {source}.")
    return value


def is_guid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def check_https_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or "@" in parsed.netloc:
        raise GuiError("healthUrl must be an absolute HTTPS URL without credentials.")


class Lab:
    """One lab whose Azure resources the window can create, check, and delete."""

    key = ""
    title = ""
    scope_notice = ""
    # (settings key, label) pairs shown in the Settings dialog, and their starting values.
    settings_fields: tuple[tuple[str, str], ...] = ()
    settings_defaults: Mapping[str, str] = {}

    @classmethod
    def env_defaults(cls, env: Mapping[str, str]) -> dict[str, str]:
        """Starting values for the Settings dialog taken from the root .env (empty ones are skipped)."""
        return {}

    def to_settings(self) -> dict[str, str]:
        """The values that `from_settings` accepts, as written to the settings file."""
        raise NotImplementedError

    @property
    def target_id(self) -> str:
        """Identifies the exact target; it is the confirmation token and lock key."""
        raise NotImplementedError

    def description(self) -> str:
        raise NotImplementedError

    def confirmation(self, operation: str) -> str:
        raise NotImplementedError

    def check(self) -> int:
        raise NotImplementedError

    def setup(self) -> None:
        raise NotImplementedError

    def delete(self) -> None:
        raise NotImplementedError

    def run(self, operation: str) -> int:
        print(f"{operation} {self.title}: {self.target_id}", flush=True)
        print(self.scope_notice, flush=True)
        if operation == "Healthy":
            return self.check()
        if operation == "Delete":
            self.delete()
        elif operation == "Setup":
            self.setup()
        else:
            raise GuiError(f"Unknown operation: {operation}")
        return 0


class OperationLock:
    """Allows one operation per target; the OS releases it if the worker dies."""

    def __init__(self, target_id: str) -> None:
        digest = hashlib.sha256(target_id.lower().encode("utf-8")).hexdigest()
        self.path = Path(tempfile.gettempdir()) / f"sre-lab-lifecycle-{digest}.lock"
        self._file = None

    def __enter__(self) -> "OperationLock":
        self._file = open(self.path, "a+b")
        try:
            self._file.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._file.close()
            raise GuiError("Another operation is already running for this lab.") from None
        return self

    def __exit__(self, *exc_info) -> None:
        try:
            self._file.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
        finally:
            self._file.close()


def status_for(operation: str, exit_code: int, log_failed: bool = False) -> str:
    if log_failed:
        return "Failed to read the full log"
    if operation == "Healthy":
        return {EXIT_DEPLOYED: "Deployed", EXIT_NOT_DEPLOYED: "Not deployed", EXIT_NOT_READY: "Not ready"}.get(
            exit_code, f"Check failed (exit {exit_code})"
        )
    return "Completed" if exit_code == 0 else f"Failed (exit {exit_code})"
