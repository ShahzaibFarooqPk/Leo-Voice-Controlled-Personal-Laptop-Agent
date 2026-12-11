"""Focused tests for the Phase 1 tool layer."""

import asyncio
import json
import os
import sys
import webbrowser

import pytest

from brain import tool_registry
from core import logger
from core.safety import SafetyGate
from tools import apps, gmail_tool, vscode_control, web
from tools.screen_access import VisualToolResult
from tools import try_cli


def test_open_app_uses_allow_list_and_logs(monkeypatch, tmp_path) -> None:
    calls = []
    monkeypatch.setattr(os, "startfile", lambda target: calls.append(target), raising=False)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = apps.open_app("notepad")

    assert result == "Opened notepad."
    assert calls == ["notepad.exe"]
    log_entry = json.loads(next((tmp_path / "logs").glob("*.jsonl")).read_text(encoding="utf-8"))
    assert log_entry["tool"] == "open_app"
    assert log_entry["result"] == result


def test_unknown_app_does_not_launch(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(os, "startfile", lambda *args: pytest.fail("must not launch"), raising=False)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = apps.open_app("unknown application")

    assert result.startswith("I don't recognize that app.")


def test_open_path_rejects_missing_path(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = apps.open_path(str(tmp_path / "missing.txt"))

    assert result.startswith("I couldn't find that file or folder:")


def test_open_path_uses_windows_handler(monkeypatch, tmp_path) -> None:
    target = tmp_path / "notes.txt"
    target.write_text("test", encoding="utf-8")
    opened = []
    monkeypatch.setattr(os, "startfile", lambda path: opened.append(path), raising=False)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = apps.open_path(str(target))

    assert result == "Opened notes.txt."
    assert opened == [str(target.resolve())]


def test_search_encodes_query_and_opens_browser(monkeypatch, tmp_path) -> None:
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url, new=0: opened.append((url, new)) or True)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = web.google_search("lo-fi music & study")

    assert result.startswith("Opened https://www.google.com/search?")
    assert opened == [("https://www.google.com/search?q=lo-fi+music+%26+study", 2)]


def test_open_url_rejects_non_http_scheme(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(webbrowser, "open", lambda *args, **kwargs: pytest.fail("must not open"))

    result = web.open_url("javascript:alert(1)")

    assert result == "Please provide a valid HTTP or HTTPS website address."


def test_open_url_youtube_search_and_site_use_browser(monkeypatch, tmp_path) -> None:
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url, new=0: opened.append((url, new)) or True)
    youtube_urls = []

    class FakePlayer:
        def show(self, url):
            youtube_urls.append(url)
            return "Opened YouTube search results."

    monkeypatch.setattr(web, "get_youtube_player", FakePlayer)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    assert web.open_url("https://example.com") == "Opened https://example.com."
    assert web.youtube_search("lo-fi & focus") == "Opened YouTube search results."
    assert web.open_site("GitHub") == "Opened https://github.com."
    assert opened == [
        ("https://example.com", 2),
        ("https://github.com", 2),
    ]
    assert youtube_urls == [
        "https://www.youtube.com/results?search_query=lo-fi+%26+focus",
    ]


def test_open_youtube_uses_visible_player(monkeypatch, tmp_path) -> None:
    opened = []

    class FakePlayer:
        def show(self, url):
            opened.append(url)
            return "Opened YouTube."

    monkeypatch.setattr(web, "get_youtube_player", FakePlayer)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    assert web.open_site("YouTube") == "Opened YouTube."
    assert opened == ["https://www.youtube.com"]


def test_play_youtube_uses_player_and_logs(monkeypatch, tmp_path) -> None:
    calls = []

    class FakePlayer:
        def play(self, query):
            calls.append(query)
            return f"Started playing the first YouTube result for {query}."

    monkeypatch.setattr(web, "get_youtube_player", FakePlayer)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = web.play_youtube("lo-fi music")

    assert result == "Started playing the first YouTube result for lo-fi music."
    assert calls == ["lo-fi music"]


def test_view_youtube_player_returns_one_frame_without_logging_image_data(
    monkeypatch, tmp_path
) -> None:
    class FakePlayer:
        def capture_video_frame(self):
            return b"private-video-frame"

    monkeypatch.setattr(web, "get_youtube_player", FakePlayer)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = web.view_youtube_player()

    assert isinstance(result, VisualToolResult)
    assert result.image_data == b"private-video-frame"
    log_entry = json.loads(next((tmp_path / "logs").glob("*.jsonl")).read_text())
    assert log_entry["tool"] == "view_youtube_player"
    assert "private-video-frame" not in log_entry["result"]


def test_control_vscode_reload_waits_for_voice_confirmation(
    monkeypatch, tmp_path
) -> None:
    gate = SafetyGate()
    calls = []
    monkeypatch.setattr(vscode_control, "safety_gate", gate)
    monkeypatch.setattr(
        vscode_control,
        "_perform_action",
        lambda action: calls.append(action) or "Reloaded the VS Code window.",
    )
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    pending = vscode_control.control_vscode("reload_window")

    assert pending.startswith("Pending confirmation: Reload the VS Code window")
    assert calls == []
    outcome = asyncio.run(gate.process_transcription("confirm"))

    assert outcome is not None
    assert outcome.status == "completed"
    assert calls == ["reload_window"]


def test_control_vscode_rejects_unregistered_actions(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = tool_registry.execute_tool(
        "control_vscode",
        {"action": "run_terminal_command"},
    )

    assert result == "That VS Code action is not supported."


def test_vscode_terminal_switch_uses_only_registered_shortcuts(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(vscode_control, "_activate_vscode_window", lambda: None)
    monkeypatch.setattr(
        vscode_control,
        "_run_command",
        lambda command: calls.append(("command", command)),
    )
    monkeypatch.setattr(
        vscode_control.pyautogui,
        "hotkey",
        lambda *keys: calls.append(("hotkey", keys)),
    )

    result = vscode_control._perform_action("next_terminal")

    assert result == "Switched to the next VS Code terminal."
    assert calls == [
        ("command", "Terminal: Focus Terminal"),
        ("hotkey", ("ctrl", "pagedown")),
    ]


def test_vscode_window_selection_prefers_focused_allowed_window(monkeypatch) -> None:
    class FakeWindow:
        def __init__(self, title, handle):
            self.title = title
            self._hWnd = handle
            self.isMinimized = False
            self.activated = False

        def activate(self):
            self.activated = True

        def restore(self):
            pytest.fail("a non-minimized window should not be restored")

    first = FakeWindow("Project A - Visual Studio Code", 1)
    second = FakeWindow("Project B - Visual Studio Code", 2)
    active = FakeWindow(second.title, second._hWnd)
    monkeypatch.setattr(vscode_control.pygetwindow, "getAllWindows", lambda: [first, second])
    monkeypatch.setattr(vscode_control.pygetwindow, "getActiveWindow", lambda: active)
    monkeypatch.setattr(vscode_control.time, "sleep", lambda _: None)

    vscode_control._activate_vscode_window()

    assert second.activated
    assert not first.activated


def test_youtube_control_validates_and_dispatches(monkeypatch, tmp_path) -> None:
    calls = []

    class FakePlayer:
        def control(self, action, seconds, volume, speed):
            calls.append((action, seconds, volume, speed))
            return f"Skipped forward {seconds} seconds."

    monkeypatch.setattr(web, "get_youtube_player", FakePlayer)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    assert tool_registry.execute_tool(
        "control_youtube",
        {"action": "seek_forward", "seconds": 10},
    ) == "Skipped forward 10 seconds."
    assert calls == [("seek_forward", 10, 50, 1.0)]
    assert web.control_youtube("seek_backward", 0) == (
        "Seek duration must be a whole number from 1 to 600 seconds."
    )
    assert web.control_youtube("set_volume", volume=101) == (
        "Volume must be a whole number from 0 to 100 percent."
    )
    assert web.control_youtube("set_speed", speed=1.3) == (
        "Playback speed must be from 0.25x to 2x in 0.25x steps."
    )
    control_schema = next(
        schema
        for schema in tool_registry.get_tool_schemas()
        if schema["name"] == "control_youtube"
    )
    assert control_schema["parameters"]["properties"]["action"]["enum"] == [
        "skip_ad",
        "reload_page",
        "switch_next_tab",
        "switch_previous_tab",
        "seek_forward",
        "seek_backward",
        "pause",
        "resume",
        "volume_up",
        "volume_down",
        "set_volume",
        "fullscreen",
        "exit_fullscreen",
        "captions_on",
        "captions_off",
        "speed_up",
        "speed_down",
        "set_speed",
        "next_video",
        "previous_video",
    ]
    vscode_schema = next(
        schema
        for schema in tool_registry.get_tool_schemas()
        if schema["name"] == "control_vscode"
    )
    assert vscode_schema["parameters"]["properties"]["action"]["enum"] == [
        "focus_terminal",
        "next_terminal",
        "previous_terminal",
        "reload_window",
    ]


def test_gmail_uses_default_account(monkeypatch, tmp_path) -> None:
    opened = []
    monkeypatch.setattr(gmail_tool, "env", lambda key: "person@example.com")
    monkeypatch.setattr(webbrowser, "open", lambda url, new=0: opened.append((url, new)) or True)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = gmail_tool.open_gmail()

    assert result == "Opened Gmail for person@example.com."
    assert opened == [("https://mail.google.com/mail/u/0/?authuser=person@example.com", 2)]


def test_registry_executes_only_registered_tools(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    assert tool_registry.execute_tool("not_registered", {}) == (
        "That tool is not available: not_registered."
    )
    assert len(tool_registry.get_tool_schemas()) == len(tool_registry.TOOLS)


def test_cli_open_app_uses_mocked_os_call(monkeypatch, tmp_path, capsys) -> None:
    calls = []
    monkeypatch.setattr(os, "startfile", lambda target: calls.append(target), raising=False)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(sys, "argv", ["tools.try_cli", "open notepad"])

    assert try_cli.main() == 0
    assert calls == ["notepad.exe"]
    assert capsys.readouterr().out.strip() == "Opened notepad."


def test_cli_chrome_email_chain_stops_if_first_step_fails(
    monkeypatch, capsys
) -> None:
    calls = []
    monkeypatch.setattr(sys, "argv", ["tools.try_cli", "chrome open work@example.com then new tab youtube"])
    monkeypatch.setattr(
        try_cli,
        "chrome_open",
        lambda profile, url: calls.append(("open", profile, url)) or "Profile not found.",
    )
    monkeypatch.setattr(
        try_cli,
        "chrome_new_tab",
        lambda **kwargs: pytest.fail("the second step must not run"),
    )

    assert try_cli.main() == 1
    assert calls == [
        ("open", "work@example.com", "https://mail.google.com"),
    ]
    assert capsys.readouterr().out.strip() == "Profile not found."


def test_cli_chrome_email_chain_runs_steps_in_order(monkeypatch, capsys) -> None:
    calls = []
    monkeypatch.setattr(sys, "argv", ["tools.try_cli", "chrome open work@example.com then new tab youtube"])
    monkeypatch.setattr(
        try_cli,
        "chrome_open",
        lambda profile, url: calls.append(("open", profile, url))
        or "Opened Chrome with profile Work.",
    )
    monkeypatch.setattr(
        try_cli,
        "chrome_new_tab",
        lambda **kwargs: calls.append(("new_tab", kwargs)) or "Opened a new Chrome tab.",
    )

    assert try_cli.main() == 0
    assert calls == [
        ("open", "work@example.com", "https://mail.google.com"),
        (
            "new_tab",
            {"url": "https://www.youtube.com", "profile": "work@example.com"},
        ),
    ]
    assert "Opened a new Chrome tab." in capsys.readouterr().out
