"""Allow-listed keyboard controls for the VS Code integrated terminal."""

from __future__ import annotations

import time

import pyautogui
import pygetwindow

from core.logger import run_logged_action
from core.safety import safety_gate

_ACTIONS = {
    "focus_terminal",
    "next_terminal",
    "previous_terminal",
    "reload_window",
}


def _activate_vscode_window() -> None:
    windows = [
        window
        for window in pygetwindow.getAllWindows()
        if "visual studio code" in window.title.casefold()
    ]
    active_window = pygetwindow.getActiveWindow()
    active_handle = getattr(active_window, "_hWnd", None)
    if active_handle is not None and any(
        getattr(window, "_hWnd", None) == active_handle for window in windows
    ):
        target = next(
            window
            for window in windows
            if getattr(window, "_hWnd", None) == active_handle
        )
    elif len(windows) == 1:
        target = windows[0]
    elif not windows:
        raise RuntimeError("No open VS Code window was found.")
    else:
        raise RuntimeError(
            "More than one VS Code window is open. Focus the one Leo should control."
        )

    if target.isMinimized:
        target.restore()
    target.activate()
    time.sleep(0.15)


def _run_command(command: str) -> None:
    pyautogui.hotkey("ctrl", "shift", "p")
    pyautogui.write(command, interval=0.01)
    pyautogui.press("enter")


def _perform_action(action: str) -> str:
    _activate_vscode_window()
    if action == "focus_terminal":
        _run_command("Terminal: Focus Terminal")
        return "Focused the VS Code integrated terminal."
    if action in {"next_terminal", "previous_terminal"}:
        _run_command("Terminal: Focus Terminal")
        key = "pagedown" if action == "next_terminal" else "pageup"
        pyautogui.hotkey("ctrl", key)
        direction = "next" if action == "next_terminal" else "previous"
        return f"Switched to the {direction} VS Code terminal."
    if action == "reload_window":
        _run_command("Developer: Reload Window")
        return "Reloaded the VS Code window."
    raise ValueError("Unsupported VS Code action.")


def control_vscode(action: str) -> str:
    """Focus or switch integrated terminals, or confirm before reloading VS Code."""
    args = {"action": action}
    if action not in _ACTIONS:
        return run_logged_action(
            "control_vscode",
            args,
            lambda: "That VS Code action is not supported.",
        )
    if action == "reload_window":
        return safety_gate.request_confirmation(
            "control_vscode",
            args,
            "Reload the VS Code window; this may interrupt running terminal tasks",
            lambda: _perform_action(action),
        )
    return run_logged_action(
        "control_vscode",
        args,
        lambda: _perform_action(action),
    )
