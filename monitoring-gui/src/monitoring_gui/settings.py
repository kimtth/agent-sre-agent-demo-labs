"""Read and save the labs the window controls.

The settings file is {"labs": {"onboarding": {...}, "starter": {...}}}. A file with the
onboarding settings at the top level is still accepted. The window edits this file from
its Settings dialog, so nothing has to be prepared before the app starts.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from monitoring_gui.common import PROJECT_ROOT, GuiError, Lab
from monitoring_gui.onboarding import OnboardingLab
from monitoring_gui.starter import StarterLab

DEFAULT_CONFIG = PROJECT_ROOT / "local" / "sre-agent-gui.json"
LAB_TYPES: dict[str, type[Lab]] = {OnboardingLab.key: OnboardingLab, StarterLab.key: StarterLab}


def _read_entries(path: Path) -> dict[str, Any]:
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise GuiError(f"Could not read settings from {path}: {error}") from error
    if not isinstance(settings, dict):
        raise GuiError(f"Settings in {path} must be a JSON object.")
    entries = settings.get("labs", {"onboarding": settings})
    if not isinstance(entries, dict):
        raise GuiError(f"Settings in {path} must define labs as a JSON object.")
    return entries


def _build(key: str, values: Any, path: Path) -> Lab:
    if key not in LAB_TYPES:
        raise GuiError(f"Unknown lab '{key}' in {path}. Use: {', '.join(LAB_TYPES)}.")
    if not isinstance(values, dict):
        raise GuiError(f"Lab '{key}' in {path} must be a JSON object.")
    return LAB_TYPES[key].from_settings(values, path)


def load_labs(path: Path | str, only: str | None = None) -> dict[str, Lab]:
    """Return the configured labs in file order, failing on the first invalid entry.

    With `only`, just that lab is read, so an unrelated bad entry cannot block it.
    """
    path = Path(path)
    entries = _read_entries(path)
    if only is not None:
        if only not in entries:
            raise GuiError(f"Lab '{only}' is not configured in {path}.")
        return {only: _build(only, entries[only], path)}
    if not entries:
        raise GuiError(f"Settings in {path} must define at least one lab.")
    return {key: _build(key, values, path) for key, values in entries.items()}


def load_labs_lenient(path: Path | str) -> tuple[dict[str, Lab], list[str]]:
    """For the window: a missing file is an empty setup, and a bad entry is reported, not fatal."""
    path = Path(path)
    if not path.exists():
        return {}, []
    try:
        entries = _read_entries(path)
    except GuiError as error:
        return {}, [str(error)]
    labs: dict[str, Lab] = {}
    problems: list[str] = []
    for key, values in entries.items():
        try:
            labs[key] = _build(key, values, path)
        except GuiError as error:
            problems.append(str(error))
    return labs, problems


def save_lab(path: Path | str, key: str, values: dict[str, str]) -> Lab:
    """Validate and store one lab's settings, keeping the other labs in the file."""
    path = Path(path)
    if key not in LAB_TYPES:
        raise GuiError(f"Unknown lab '{key}'.")
    lab = _build(key, {name: str(value).strip() for name, value in values.items()}, path)
    entries = _read_entries(path) if path.exists() else {}
    entries[key] = lab.to_settings()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"labs": entries}, handle, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return lab
