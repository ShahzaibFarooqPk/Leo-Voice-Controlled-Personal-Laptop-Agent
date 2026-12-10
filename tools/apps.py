"""Allow-listed Windows applications and path opening."""

from __future__ import annotations

import os
from pathlib import Path

from core.logger import run_logged_action

_APP_COMMANDS: dict[str, list[str] | str] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "vs code": ["code"],
    "visual studio code": ["code"],
    "code": ["code"],
    "word": ["winword.exe"],
    "microsoft word": ["winword.exe"],
    "excel": ["excel.exe"],
    "microsoft excel": ["excel.exe"],
    "settings": "ms-settings:",
    "task manager": ["taskmgr.exe"],
}


def is_supported_app(name: str) -> bool:
    """Return whether a spoken name matches an allow-listed application."""
    return name.strip().casefold() in _APP_COMMANDS


def open_app(name: str) -> str:
    """Open one of the supported applications by its spoken name."""
    args = {"name": name}

    def action() -> str:
        normalized = name.strip().casefold()
        command = _APP_COMMANDS.get(normalized)
        if command is None:
            supported = ", ".join(sorted({
                "Notepad", "Calculator", "Paint", "Explorer", "Chrome", "Edge",
                "VS Code", "Word", "Excel", "Settings", "Task Manager",
            }))
            return f"I don't recognize that app. Supported apps are: {supported}."
        if not hasattr(os, "startfile"):
            return "Opening applications is only supported on Windows."
        executable = command if isinstance(command, str) else command[0]
        os.startfile(executable)  # type: ignore[attr-defined]
        return f"Opened {name.strip()}."

    return run_logged_action("open_app", args, action)


def open_path(path: str) -> str:
    """Open an existing file or folder using its registered Windows handler."""
    args = {"path": path}

    def action() -> str:
        target = Path(path).expanduser()
        if not target.exists():
            return f"I couldn't find that file or folder: {target}."
        if not hasattr(os, "startfile"):
            return "Opening files by path is only supported on Windows."
        os.startfile(str(target.resolve()))  # type: ignore[attr-defined]
        return f"Opened {target.name or str(target)}."

    return run_logged_action("open_path", args, action)
