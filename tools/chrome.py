"""Profile-aware Chrome launching and allow-listed tab controls for Windows."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

import pyautogui
import pygetwindow

from core.logger import run_logged_action
from core.memory import remember_chrome_profile_alias, resolve_chrome_profile_alias
from core.safety import safety_gate

_PROFILE_DIRECTORY = re.compile(r"^(?:Default|Profile \d+)$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_KEY_ACTIONS: dict[str, tuple[str, ...]] = {
    "reopen_tab": ("ctrl", "shift", "t"),
    "next_tab": ("ctrl", "tab"),
    "previous_tab": ("ctrl", "shift", "tab"),
    "reload": ("ctrl", "r"),
    "back": ("alt", "left"),
    "forward": ("alt", "right"),
}


@dataclass(frozen=True)
class ChromeProfile:
    directory: str
    name: str
    email: str

    @property
    def label(self) -> str:
        details = f" ({self.email})" if self.email else ""
        return f"{self.name or self.directory}{details}"


class ProfileNotFoundError(ValueError):
    """The requested profile does not match an installed Chrome profile."""


class AmbiguousProfileError(ValueError):
    """The requested profile matches multiple installed Chrome profiles."""


class ChromeWindowNotFoundError(RuntimeError):
    """No open Chrome window could be focused."""


def _user_data_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("The Windows LOCALAPPDATA path is not available.")
    return Path(local_app_data) / "Google" / "Chrome" / "User Data"


def _read_chrome_profiles() -> list[ChromeProfile]:
    state_path = _user_data_directory() / "Local State"
    if not state_path.is_file():
        raise FileNotFoundError(f"Chrome profile data was not found at {state_path}.")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    info_cache = state.get("profile", {}).get("info_cache", {})
    if not isinstance(info_cache, dict):
        raise ValueError("Chrome's profile information has an invalid format.")

    profiles = []
    for directory, details in info_cache.items():
        if not isinstance(directory, str) or not _PROFILE_DIRECTORY.fullmatch(directory):
            continue
        if not isinstance(details, dict):
            continue
        name = details.get("name", "")
        email = details.get("user_name", "")
        profiles.append(
            ChromeProfile(
                directory=directory,
                name=name if isinstance(name, str) else "",
                email=email if isinstance(email, str) else "",
            )
        )
    return sorted(profiles, key=lambda profile: profile.directory.casefold())


def _resolve_profile(query: str) -> ChromeProfile:
    normalized = query.strip().casefold()
    if not normalized:
        raise ProfileNotFoundError("Tell me which Chrome profile to use.")

    profiles = _read_chrome_profiles()
    alias_directory = resolve_chrome_profile_alias(normalized)
    if alias_directory:
        for profile in profiles:
            if profile.directory.casefold() == alias_directory.casefold():
                return profile

    exact_matches = [
        profile
        for profile in profiles
        if normalized
        in {
            profile.directory.casefold(),
            profile.name.casefold(),
            profile.email.casefold(),
        }
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise AmbiguousProfileError(_ambiguous_profile_message(exact_matches))

    if len(normalized) >= 3:
        partial_matches = [
            profile
            for profile in profiles
            if any(
                normalized in value.casefold()
                for value in (profile.directory, profile.name, profile.email)
                if value
            )
        ]
        if len(partial_matches) == 1:
            return partial_matches[0]
        if len(partial_matches) > 1:
            raise AmbiguousProfileError(_ambiguous_profile_message(partial_matches))
    raise ProfileNotFoundError(f"I couldn't find a Chrome profile matching {query.strip()}.")


def _ambiguous_profile_message(profiles: list[ChromeProfile]) -> str:
    choices = "; ".join(profile.label for profile in profiles)
    return f"That profile name is ambiguous. Choose one of: {choices}."


def _chrome_executable() -> Path:
    candidates = []
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base:
            candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    candidates.extend(
        Path(found)
        for found in [shutil.which("chrome.exe"), shutil.which("chrome")]
        if found
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Google Chrome could not be found on this computer.")


def _validate_url(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    candidate = url.strip()
    original_scheme = urlsplit(candidate).scheme.casefold()
    if original_scheme and (
        original_scheme not in {"http", "https"} or "://" not in candidate
    ):
        raise ValueError("Only valid HTTP or HTTPS addresses can be opened in Chrome.")
    if "://" not in candidate:
        candidate = "https://" + candidate
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only valid HTTP or HTTPS addresses can be opened in Chrome.")
    if parsed.username or parsed.password:
        raise ValueError("Chrome URLs containing embedded credentials are not allowed.")
    return candidate


def _launch_chrome(
    profile_directory: str | None,
    url: str | None,
    *,
    new_window: bool = False,
    incognito: bool = False,
) -> None:
    command = [str(_chrome_executable())]
    if profile_directory:
        if not _PROFILE_DIRECTORY.fullmatch(profile_directory):
            raise ValueError("The Chrome profile directory is not valid.")
        command.append(f"--profile-directory={profile_directory}")
    if incognito:
        command.append("--incognito")
    if new_window:
        command.append("--new-window")
    if url:
        command.append(url)
    subprocess.Popen(command)


def _resolve_launch_profile(
    profile: str,
    url: str | None,
) -> tuple[ChromeProfile | None, str | None, str | None]:
    try:
        return _resolve_profile(profile), url, None
    except ProfileNotFoundError:
        if not _EMAIL.fullmatch(profile.strip()):
            raise
        fallback_url = _gmail_account_url(profile)
        return None, fallback_url, profile.strip()


def _gmail_account_url(email: str) -> str:
    return f"https://mail.google.com/mail/?authuser={quote(email.strip(), safe='')}"


def list_chrome_profiles() -> str:
    """List Chrome profile folders, display names, and signed-in email addresses."""
    def action() -> str:
        profiles = _read_chrome_profiles()
        if not profiles:
            return "No Chrome profiles were found."
        return "Chrome profiles: " + "; ".join(profile.label for profile in profiles)

    return run_logged_action("list_chrome_profiles", {}, action)


def chrome_open(
    profile: str,
    url: str | None = None,
    new_window: bool = False,
) -> str:
    """Open a URL in a discovered Chrome profile, falling back to Gmail by email."""
    args = {"profile": profile, "url": url, "new_window": new_window}

    def action() -> str:
        candidate_url = _validate_url(url)
        try:
            selected_profile, candidate_url, fallback_email = _resolve_launch_profile(
                profile, candidate_url
            )
        except AmbiguousProfileError as exc:
            return str(exc)
        except ProfileNotFoundError as exc:
            return str(exc)

        _launch_chrome(
            selected_profile.directory if selected_profile else None,
            candidate_url,
            new_window=new_window,
        )
        if fallback_email:
            return (
                f"No Chrome profile exists for {fallback_email}; opened Gmail in "
                "the default profile for that account."
            )
        return f"Opened Chrome with profile {selected_profile.label}."

    return run_logged_action("chrome_open", args, action)


def chrome_new_tab(url: str | None = None, profile: str | None = None) -> str:
    """Open a new tab in Chrome or launch a selected profile with the URL."""
    args = {"url": url, "profile": profile}

    def action() -> str:
        candidate_url = _validate_url(url)
        if profile:
            try:
                selected_profile = _resolve_profile(profile)
            except AmbiguousProfileError as exc:
                return str(exc)
            except ProfileNotFoundError as exc:
                if not _EMAIL.fullmatch(profile.strip()):
                    return str(exc)
                _launch_chrome(
                    None,
                    candidate_url or _gmail_account_url(profile),
                )
                if candidate_url:
                    return (
                        f"No Chrome profile exists for {profile.strip()}; opened "
                        "the new tab in the default Chrome profile."
                    )
                return (
                    f"No Chrome profile exists for {profile.strip()}; opened Gmail in "
                    "the default profile for that account."
                )
            _launch_chrome(
                selected_profile.directory,
                candidate_url,
            )
            return f"Opened a new Chrome tab in {selected_profile.label}."

        try:
            _activate_chrome_window()
        except ChromeWindowNotFoundError:
            _launch_chrome(None, candidate_url)
            return "Opened Chrome with a new tab."
        pyautogui.hotkey("ctrl", "t")
        if candidate_url:
            pyautogui.write(candidate_url, interval=0.01)
            pyautogui.press("enter")
        return "Opened a new Chrome tab."

    return run_logged_action("chrome_new_tab", args, action)


def chrome_incognito(url: str | None = None, profile: str | None = None) -> str:
    """Open an incognito Chrome window, optionally using a selected profile."""
    args = {"url": url, "profile": profile}

    def action() -> str:
        candidate_url = _validate_url(url)
        profile_directory = None
        if profile:
            try:
                selected_profile = _resolve_profile(profile)
            except (AmbiguousProfileError, ProfileNotFoundError) as exc:
                return str(exc)
            profile_directory = selected_profile.directory
        _launch_chrome(
            profile_directory,
            candidate_url,
            new_window=True,
            incognito=True,
        )
        return "Opened an incognito Chrome window."

    return run_logged_action("chrome_incognito", args, action)


def _activate_chrome_window() -> None:
    windows = [
        window
        for window in pygetwindow.getAllWindows()
        if "chrome" in window.title.casefold()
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
        raise ChromeWindowNotFoundError("No open Chrome window was found.")
    else:
        raise RuntimeError("More than one Chrome window is open. Focus the one to control.")

    if target.isMinimized:
        target.restore()
    target.activate()
    time.sleep(0.15)


def _run_keyboard_action(action: str, number: int | None = None) -> str:
    if action == "switch_tab" and (type(number) is not int or not 1 <= number <= 8):
        raise ValueError("Chrome tab number must be from 1 to 8.")
    if action not in {*_KEY_ACTIONS, "new_tab", "close_tab", "switch_tab"}:
        raise ValueError("Unsupported Chrome keyboard action.")
    _activate_chrome_window()
    if action == "new_tab":
        pyautogui.hotkey("ctrl", "t")
        return "Opened a new Chrome tab."
    if action == "close_tab":
        pyautogui.hotkey("ctrl", "w")
        return "Closed the current Chrome tab."
    if action in _KEY_ACTIONS:
        pyautogui.hotkey(*_KEY_ACTIONS[action])
        messages = {
            "reopen_tab": "Reopened the last closed Chrome tab.",
            "next_tab": "Switched to the next Chrome tab.",
            "previous_tab": "Switched to the previous Chrome tab.",
            "reload": "Reloaded the current Chrome tab.",
            "back": "Went back one page in Chrome.",
            "forward": "Went forward one page in Chrome.",
        }
        return messages[action]
    if action == "switch_tab":
        pyautogui.hotkey("ctrl", str(number))
        return f"Switched to Chrome tab {number}."
    raise ValueError("Unsupported Chrome keyboard action.")


def chrome_close_tab() -> str:
    """Ask for confirmation before closing the current Chrome tab."""
    return safety_gate.request_confirmation(
        "chrome_close_tab",
        {},
        "Close the current Chrome tab; unsaved page data may be lost",
        lambda: _run_keyboard_action("close_tab"),
    )


def _logged_keyboard_action(tool: str, action: str, number: int | None = None) -> str:
    return run_logged_action(
        tool,
        {"number": number} if number is not None else {},
        lambda: _run_keyboard_action(action, number),
    )


def chrome_reopen_tab() -> str:
    """Reopen the most recently closed Chrome tab."""
    return _logged_keyboard_action("chrome_reopen_tab", "reopen_tab")


def chrome_next_tab() -> str:
    """Switch to the next Chrome tab."""
    return _logged_keyboard_action("chrome_next_tab", "next_tab")


def chrome_prev_tab() -> str:
    """Switch to the previous Chrome tab."""
    return _logged_keyboard_action("chrome_prev_tab", "previous_tab")


def chrome_switch_tab(n: int) -> str:
    """Switch to Chrome tab 1 through 8."""
    return _logged_keyboard_action("chrome_switch_tab", "switch_tab", n)


def chrome_reload() -> str:
    """Reload the current Chrome tab."""
    return _logged_keyboard_action("chrome_reload", "reload")


def chrome_back() -> str:
    """Navigate back in the current Chrome tab."""
    return _logged_keyboard_action("chrome_back", "back")


def chrome_forward() -> str:
    """Navigate forward in the current Chrome tab."""
    return _logged_keyboard_action("chrome_forward", "forward")


def chrome_go(url: str) -> str:
    """Navigate the active Chrome tab to a validated HTTP or HTTPS URL."""
    args = {"url": url}

    def action() -> str:
        candidate_url = _validate_url(url)
        if candidate_url is None:
            return "Tell me which website to open in Chrome."
        if not candidate_url.isascii():
            return "Chrome URL entry currently accepts ASCII addresses only."
        _activate_chrome_window()
        pyautogui.hotkey("ctrl", "l")
        pyautogui.write(candidate_url, interval=0.01)
        pyautogui.press("enter")
        return f"Opened {candidate_url} in the current Chrome tab."

    return run_logged_action("chrome_go", args, action)


def chrome_find(text: str) -> str:
    """Search the current Chrome page using the browser's built-in find bar."""
    args = {"text": text}

    def action() -> str:
        if not text.strip():
            return "Tell me what text to find on the page."
        if not text.isascii():
            return "Chrome find currently accepts ASCII search text only."
        _activate_chrome_window()
        pyautogui.hotkey("ctrl", "f")
        pyautogui.write(text, interval=0.01)
        return f"Searched the current Chrome page for {text.strip()}."

    return run_logged_action("chrome_find", args, action)


def remember_chrome_profile(alias: str, profile: str) -> str:
    """Save a spoken alias for a discovered Chrome profile."""
    args = {"alias": alias, "profile": profile}

    def action() -> str:
        try:
            selected_profile = _resolve_profile(profile)
        except (AmbiguousProfileError, ProfileNotFoundError) as exc:
            return str(exc)
        remember_chrome_profile_alias(alias, selected_profile.directory)
        return f"Remembered {alias.strip()} as {selected_profile.label}."

    return run_logged_action("remember_chrome_profile", args, action)
