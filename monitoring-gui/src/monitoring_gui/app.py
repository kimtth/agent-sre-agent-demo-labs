#!/usr/bin/env python3
"""Desktop controller for the SRE Agent labs.

Run without arguments to open the window. Choose a lab and set its target in the
window's Settings dialog; the choice is saved and takes effect immediately. The
window starts this same file as a worker (`--action`) so each operation runs in
its own process.
"""

from __future__ import annotations

import argparse
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from monitoring_gui import common
from monitoring_gui.common import ANSI_PATTERN, GuiError, Lab, OperationLock, status_for
from monitoring_gui.settings import DEFAULT_CONFIG, LAB_TYPES, load_labs, load_labs_lenient, save_lab

SCRIPT_PATH = Path(__file__).resolve()
OPERATIONS = ("Setup", "Delete", "Healthy")
CHOICE_SEPARATOR = "  |  "


def worker_python() -> str:
    """Return a console interpreter so worker output can be captured."""
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        console = executable.with_name("python.exe")
        if console.is_file():
            return str(console)
    return str(executable)


def choice_value(text: str) -> str:
    """A combobox entry such as 'name  |  id' stores the part after the separator."""
    return text.rsplit(CHOICE_SEPARATOR, 1)[-1].strip() if CHOICE_SEPARATOR in text else text.strip()


class SettingsDialog:
    """Edit one lab's target. Saving validates it, writes the settings file, and switches to it."""

    def __init__(self, window: "LabWindow", key: str) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.window = window
        self.key = key
        self.lab_type = LAB_TYPES[key]
        self.current = window.labs.get(key)
        self.discovery: queue.Queue = queue.Queue()
        self.top = tk.Toplevel(window.root)
        self.top.title(f"Settings: {self.lab_type.title}")
        self.top.transient(window.root)
        self.top.columnconfigure(1, weight=1)

        values = {
            **self.lab_type.settings_defaults,
            **self.lab_type.env_defaults(common.load_env_values()),
            **(self.current.to_settings() if self.current else {}),
        }
        self.variables: dict[str, tk.StringVar] = {}
        self.boxes: dict[str, ttk.Combobox] = {}
        for row, (name, label) in enumerate(self.lab_type.settings_fields):
            ttk.Label(self.top, text=label).grid(row=row, column=0, sticky="w", padx=(12, 8), pady=4)
            variable = tk.StringVar(value=values.get(name, ""))
            self.variables[name] = variable
            if name in ("subscription", "resourceGroup"):
                box = ttk.Combobox(self.top, textvariable=variable, width=62)
                self.boxes[name] = box
                widget = box
            else:
                widget = ttk.Entry(self.top, textvariable=variable, width=64)
            widget.grid(row=row, column=1, sticky="we", padx=(0, 12), pady=4)
        if "subscription" in self.boxes:
            self.boxes["subscription"].bind("<<ComboboxSelected>>", lambda _event: self.load_groups())

        self.message = tk.StringVar()
        ttk.Label(self.top, textvariable=self.message, foreground="#b00020", wraplength=520, justify="left").grid(
            row=len(self.lab_type.settings_fields), column=0, columnspan=2, sticky="we", padx=12, pady=(4, 0)
        )
        bar = ttk.Frame(self.top)
        bar.grid(row=len(self.lab_type.settings_fields) + 1, column=0, columnspan=2, sticky="e", padx=12, pady=12)
        self.load_button = ttk.Button(bar, text="Load from Azure", command=self.load_subscriptions)
        self.load_button.grid(row=0, column=0, padx=(0, 24))
        ttk.Button(bar, text="Save", command=self.save).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(bar, text="Cancel", command=self.top.destroy).grid(row=0, column=2)
        self.top.bind("<Escape>", lambda _event: self.top.destroy())

    def show(self) -> None:
        self.top.grab_set()
        self.top.wait_window()

    # -- reading choices from Azure, off the UI thread ---------------------------------

    def _discover(self, task: Callable[[], object], apply: Callable[[object], None]) -> None:
        self.message.set("Loading from Azure...")
        self.load_button.state(["disabled"])

        def work() -> None:
            try:
                self.discovery.put((apply, task(), None))
            except Exception as error:  # noqa: BLE001 - shown in the dialog
                self.discovery.put((apply, None, error))

        threading.Thread(target=work, daemon=True).start()
        self.top.after(100, self._finish_discovery)

    def _finish_discovery(self) -> None:
        try:
            apply, result, error = self.discovery.get_nowait()
        except queue.Empty:
            if self.top.winfo_exists():
                self.top.after(100, self._finish_discovery)
            return
        if not self.top.winfo_exists():
            return
        self.load_button.state(["!disabled"])
        if error:
            self.message.set(f"Could not load from Azure: {error}")
            return
        self.message.set("")
        apply(result)

    def load_subscriptions(self) -> None:
        def apply(items) -> None:
            self.boxes["subscription"]["values"] = [f"{name}{CHOICE_SEPARATOR}{ident}" for ident, name in items]
            if not self.variables["subscription"].get().strip() and len(items) == 1:
                self.variables["subscription"].set(items[0][0])
            if common.is_guid(self.variables["subscription"].get().strip()):
                self.load_groups()
        self._discover(common.list_subscriptions, apply)

    def load_groups(self) -> None:
        subscription = choice_value(self.variables["subscription"].get())
        if not common.is_guid(subscription):
            return
        self.variables["subscription"].set(subscription)

        def apply(items) -> None:
            self.boxes["resourceGroup"]["values"] = [f"{name}{CHOICE_SEPARATOR}{name}" for name, _location in items]
        self._discover(lambda: common.list_resource_groups(subscription), apply)

    # -- saving ------------------------------------------------------------------------

    def save(self) -> bool:
        values = {name: choice_value(variable.get()) for name, variable in self.variables.items()}
        try:
            lab = save_lab(self.window.config_path, self.key, values)
        except GuiError as error:
            self.message.set(str(error))
            return False
        self.window.apply_lab(lab)
        self.top.destroy()
        return True


class LabWindow:
    def __init__(self, root, labs: dict[str, Lab], config_path: Path, problems: list[str] | None = None) -> None:
        import tkinter as tk
        from tkinter import font, messagebox, ttk

        self.messagebox = messagebox
        self.root = root
        self.labs = dict(labs)
        self.config_path = Path(config_path)
        self.process: subprocess.Popen | None = None
        self.operation = ""
        self.log_failed = False
        self._lines: queue.Queue = queue.Queue()
        self._open_streams = 0

        root.title("SRE Agent Labs")
        root.geometry("840x580")
        root.minsize(660, 460)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(5, weight=1)

        picker = ttk.Frame(root)
        picker.grid(row=0, column=0, sticky="we", padx=16, pady=(12, 0))
        ttk.Label(picker, text="Lab:").grid(row=0, column=0, padx=(0, 8))
        self.lab_titles = {lab_type.title: key for key, lab_type in LAB_TYPES.items()}
        self.picker = ttk.Combobox(picker, values=list(self.lab_titles), state="readonly", width=28)
        self.picker.current(next((i for i, key in enumerate(self.lab_titles.values()) if key in self.labs), 0))
        self.picker.grid(row=0, column=1)
        self.picker.bind("<<ComboboxSelected>>", lambda _event: self.show_lab())
        self.settings_button = ttk.Button(picker, text="Settings...", command=self.on_settings)
        self.settings_button.grid(row=0, column=2, padx=(12, 0))

        self.info = tk.StringVar()
        ttk.Label(root, textvariable=self.info, justify="left").grid(row=1, column=0, sticky="we", padx=16, pady=(8, 4))

        bar = ttk.Frame(root)
        bar.grid(row=2, column=0, sticky="we", padx=16, pady=4)
        bar.columnconfigure(3, weight=1)
        self.buttons: dict[str, ttk.Button] = {}
        for column, name in enumerate(OPERATIONS):
            button = ttk.Button(bar, text=name, width=12, command=lambda op=name: self.on_click(op))
            button.grid(row=0, column=column, padx=(0, 12))
            self.buttons[name] = button
        self.status = tk.StringVar(value="Ready")
        ttk.Label(bar, textvariable=self.status).grid(row=0, column=3, sticky="we")

        self.notice = tk.StringVar()
        ttk.Label(root, textvariable=self.notice, wraplength=800).grid(row=3, column=0, sticky="we", padx=16, pady=4)

        frame = ttk.Frame(root)
        frame.grid(row=5, column=0, sticky="nsew", padx=16, pady=(4, 16))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log = tk.Text(frame, wrap="none", state="disabled", font=font.Font(family="Consolas", size=10))
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.log.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=self.log.xview)
        self.log.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.log.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="we")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_lab()
        self.add_log("Ready. Choose a lab, then use Settings... to set its target.")
        for problem in problems or []:
            self.add_log(f"Settings problem: {problem}")

    @property
    def key(self) -> str:
        return self.lab_titles[self.picker.get()]

    @property
    def lab(self) -> Lab | None:
        return self.labs.get(self.key)

    def show_lab(self) -> None:
        lab = self.lab
        if lab is None:
            title = LAB_TYPES[self.key].title
            self.info.set(f"{title}\nNot configured. Click Settings... to choose its subscription and resource group.")
            self.notice.set("")
        else:
            self.info.set(f"{lab.title}\n{lab.description()}")
            self.notice.set(
                "Setup creates billable resources. Delete removes only this lab's own resources. "
                f"{lab.scope_notice}"
            )
        self.refresh_controls()

    def refresh_controls(self) -> None:
        busy = self.process is not None
        for button in self.buttons.values():
            button.state(["disabled"] if busy or self.lab is None else ["!disabled"])
        self.settings_button.state(["disabled"] if busy else ["!disabled"])
        self.picker.configure(state="disabled" if busy else "readonly")

    def apply_lab(self, lab: Lab) -> None:
        """Switch to a lab whose settings were just saved."""
        self.labs[lab.key] = lab
        titles = list(self.lab_titles)
        self.picker.current(titles.index(lab.title))
        self.show_lab()
        self.status.set("Ready")
        self.add_log(f"Switched to {lab.title}: {lab.target_id}")

    def on_settings(self) -> None:
        if self.process:
            return
        SettingsDialog(self, self.key).show()

    def add_log(self, message: str) -> None:
        plain = ANSI_PATTERN.sub("", message)
        self.log.configure(state="normal")
        self.log.insert("end", f"[{time.strftime('%H:%M:%S')}] {plain}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def on_click(self, operation: str) -> None:
        lab = self.lab
        if lab is None:
            return
        if operation != "Healthy":
            confirmed = self.messagebox.askyesno(
                f"Confirm {operation}: {lab.title}", f"{lab.confirmation(operation)}\n\n{lab.target_id}",
                icon="warning", default="no", parent=self.root,
            )
            if not confirmed:
                return
        try:
            self.start(lab, operation)
        except Exception as error:  # noqa: BLE001 - surface any launch failure in the log
            self.status.set("Failed to start")
            self.add_log(f"ERROR: {error}")

    def start(self, lab: Lab, operation: str) -> None:
        if self.process:
            raise GuiError("An operation is already running.")
        environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        process = subprocess.Popen(
            [
                worker_python(), "-u", str(SCRIPT_PATH),
                "--config", str(self.config_path),
                "--lab", lab.key,
                "--action", operation,
                "--expected-target-id", lab.target_id,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.attach(process, operation, lab)

    def attach(self, process: subprocess.Popen, operation: str, lab: Lab | None = None) -> None:
        self.process = process
        self.operation = operation
        self.log_failed = False
        self._open_streams = 2
        for name, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
            threading.Thread(target=self._read, args=(name, stream), daemon=True).start()
        self.refresh_controls()
        self.status.set(f"{operation} running...")
        self.add_log(f"Starting {operation} for {(lab or self.lab).title}.")
        self.root.after(100, self.poll)

    def _read(self, name: str, stream) -> None:
        try:
            for raw in iter(stream.readline, b""):
                self._lines.put((name, raw.decode("utf-8", errors="replace").rstrip("\r\n")))
        except Exception as error:  # noqa: BLE001 - reported on the UI thread
            self._lines.put(("failure", f"ERROR reading {name}: {error}"))
        finally:
            self._lines.put((name, None))

    def poll(self) -> None:
        if not self.process:
            return
        for _ in range(100):
            try:
                name, line = self._lines.get_nowait()
            except queue.Empty:
                break
            if name == "failure":
                self.log_failed = True
                self.add_log(line)
            elif line is None:
                self._open_streams -= 1
            else:
                self.add_log(f"[stderr] {line}" if name == "stderr" else line)
        exit_code = self.process.poll()
        if exit_code is not None and self._open_streams <= 0 and self._lines.empty():
            self.process.stdout.close()
            self.process.stderr.close()
            self.process = None
            self.refresh_controls()
            self.status.set(status_for(self.operation, exit_code, self.log_failed))
            self.add_log(self.status.get())
            return
        self.root.after(100, self.poll)

    def on_close(self) -> None:
        if self.process:
            self.messagebox.showinfo(
                "Operation running", "Wait for the running operation to finish before closing.", parent=self.root
            )
            return
        self.root.destroy()


def run_worker(labs: dict[str, Lab], key: str, action: str, expected_target_id: str | None) -> int:
    if key not in labs:
        raise GuiError(f"Lab '{key}' is not configured.")
    lab = labs[key]
    if (expected_target_id or "").lower() != lab.target_id.lower():
        raise GuiError("The target changed before the operation. No changes were made.")
    with OperationLock(lab.target_id):
        return lab.run(action)


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create, check, or delete the SRE Agent labs.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Local settings JSON file.")
    parser.add_argument("--lab", choices=tuple(LAB_TYPES), help="Lab to operate on (with --action).")
    parser.add_argument("--action", choices=OPERATIONS, help="Run one operation without a window.")
    parser.add_argument("--expected-target-id", help="Target ID confirmed by the window.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        if arguments.action:
            labs = load_labs(arguments.config, only=arguments.lab)
            key = arguments.lab or (next(iter(labs)) if len(labs) == 1 else None)
            if not key:
                raise GuiError("Specify --lab when more than one lab is configured.")
            return run_worker(labs, key, arguments.action, arguments.expected_target_id)
        try:
            import tkinter as tk
        except ImportError as error:
            raise GuiError("This GUI requires Python with tkinter.") from error
        labs, problems = load_labs_lenient(arguments.config)
        root = tk.Tk()
        LabWindow(root, labs, arguments.config, problems)
        root.mainloop()
        return 0
    except GuiError as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        return 1
    except Exception as error:  # noqa: BLE001 - keep worker failures readable in the GUI log
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
