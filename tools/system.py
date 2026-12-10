"""Windows keyboard-state helpers used by the push-to-talk interface."""

from __future__ import annotations

import ctypes
import os


def hotkey_virtual_key(key: str) -> int:
    """Convert a supported single key name to its Windows virtual-key code."""
    normalized = key.strip().upper()
    if normalized in {"SPACE", "SPACEBAR"}:
        return 0x20
    if len(normalized) == 1 and normalized.isascii() and normalized.isalnum():
        return ord(normalized)
    if normalized.startswith("F") and normalized[1:].isdigit():
        number = int(normalized[1:])
        if 1 <= number <= 12:
            return 0x70 + number - 1
    raise ValueError("Use a single letter, digit, SPACE, or function key F1 through F12.")


def is_hotkey_pressed(key: str) -> bool:
    """Return whether the configured key is currently held on Windows."""
    if os.name != "nt":
        raise OSError("Push-to-talk hotkeys are currently supported on Windows only.")
    virtual_key = hotkey_virtual_key(key)
    return bool(ctypes.windll.user32.GetAsyncKeyState(virtual_key) & 0x8000)

