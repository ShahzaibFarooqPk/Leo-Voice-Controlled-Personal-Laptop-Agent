"""Tests for Chrome profile discovery and keyboard-tier controls."""

import asyncio
import json

import pytest

from brain import tool_registry
from core import logger
from core.safety import SafetyGate
from tools import chrome


def test_list_chrome_profiles_reads_local_state(monkeypatch, tmp_path) -> None:
    (tmp_path / "Local State").write_text(
        json.dumps(
            {
                "profile": {
                    "info_cache": {
                        "Profile 1": {
                            "name": "Work",
                            "user_name": "work@example.com",
                        },
                        "Default": {"name": "Personal", "user_name": "home@example.com"},
                        "Guest Profile": {"name": "Guest"},
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(chrome, "_user_data_directory", lambda: tmp_path)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = chrome.list_chrome_profiles()

    assert result == (
        "Chrome profiles: Personal (home@example.com); Work (work@example.com)"
    )


def test_chrome_open_launches_the_matching_profile(monkeypatch, tmp_path) -> None:
    profiles = [chrome.ChromeProfile("Profile 2", "Work", "work@example.com")]
    calls = []
    monkeypatch.setattr(chrome, "_read_chrome_profiles", lambda: profiles)
    monkeypatch.setattr(chrome, "resolve_chrome_profile_alias", lambda alias: None)
    monkeypatch.setattr(chrome, "_chrome_executable", lambda: tmp_path / "chrome.exe")
    monkeypatch.setattr(chrome.subprocess, "Popen", lambda command: calls.append(command))
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = tool_registry.execute_tool(
        "chrome_open",
        {"profile": "work@example.com", "url": "https://mail.google.com"},
    )

    assert result == "Opened Chrome with profile Work (work@example.com)."
    assert calls == [
        [
            str(tmp_path / "chrome.exe"),
            "--profile-directory=Profile 2",
            "https://mail.google.com",
        ]
    ]


def test_missing_email_profile_falls_back_to_gmail_with_authuser(
    monkeypatch, tmp_path
) -> None:
    calls = []
    monkeypatch.setattr(chrome, "_read_chrome_profiles", lambda: [])
    monkeypatch.setattr(chrome, "resolve_chrome_profile_alias", lambda alias: None)
    monkeypatch.setattr(chrome, "_chrome_executable", lambda: tmp_path / "chrome.exe")
    monkeypatch.setattr(chrome.subprocess, "Popen", lambda command: calls.append(command))
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = chrome.chrome_open("person@example.com", "https://mail.google.com")

    assert result == (
        "No Chrome profile exists for person@example.com; opened Gmail in "
        "the default profile for that account."
    )
    assert calls[0][-1] == (
        "https://mail.google.com/mail/?authuser=person%40example.com"
    )


def test_ambiguous_chrome_profile_does_not_launch(monkeypatch, tmp_path) -> None:
    profiles = [
        chrome.ChromeProfile("Profile 1", "Work Mail", "work1@example.com"),
        chrome.ChromeProfile("Profile 2", "Work Mail 2", "work2@example.com"),
    ]
    monkeypatch.setattr(chrome, "_read_chrome_profiles", lambda: profiles)
    monkeypatch.setattr(chrome, "resolve_chrome_profile_alias", lambda alias: None)
    monkeypatch.setattr(
        chrome.subprocess,
        "Popen",
        lambda command: pytest.fail("ambiguous profile must not launch"),
    )
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = chrome.chrome_open("work")

    assert result.startswith("That profile name is ambiguous.")


def test_chrome_rejects_non_http_urls(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(
        chrome.subprocess,
        "Popen",
        lambda command: pytest.fail("invalid URL must not launch"),
    )

    result = chrome.chrome_open("Profile 1", "javascript:alert(1)")

    assert result.startswith("Could not complete chrome_open: ValueError:")


def test_chrome_tab_shortcuts_are_allow_listed(monkeypatch, tmp_path) -> None:
    calls = []
    monkeypatch.setattr(chrome, "_activate_chrome_window", lambda: None)
    monkeypatch.setattr(
        chrome.pyautogui,
        "hotkey",
        lambda *keys: calls.append(keys),
    )
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = chrome.chrome_switch_tab(2)

    assert result == "Switched to Chrome tab 2."
    assert calls == [("ctrl", "2")]
    assert chrome._run_keyboard_action("reopen_tab") == (
        "Reopened the last closed Chrome tab."
    )
    assert calls[-1] == ("ctrl", "shift", "t")


def test_close_chrome_tab_waits_for_voice_confirmation(monkeypatch, tmp_path) -> None:
    gate = SafetyGate()
    calls = []
    monkeypatch.setattr(chrome, "safety_gate", gate)
    monkeypatch.setattr(
        chrome,
        "_run_keyboard_action",
        lambda action: calls.append(action) or "Closed the current Chrome tab.",
    )
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    pending = chrome.chrome_close_tab()

    assert pending.startswith("Pending confirmation: Close the current Chrome tab")
    assert calls == []
    outcome = asyncio.run(gate.process_transcription("confirm"))

    assert outcome is not None
    assert outcome.status == "completed"
    assert calls == ["close_tab"]
