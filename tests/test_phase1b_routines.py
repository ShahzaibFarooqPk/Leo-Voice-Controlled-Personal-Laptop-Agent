"""Tests for local routine storage, validation, and ordered execution."""

import json

import pytest

from brain import tool_registry
from core import logger, memory, routines


def test_routine_crud_persists_names_and_executes_steps_in_order(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(routines, "ROUTINES_PATH", tmp_path / "routines.json")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    calls = []

    def execute(tool, args):
        calls.append((tool, args))
        return f"Completed {tool}."

    monkeypatch.setattr(tool_registry, "execute_tool", execute)
    steps = [
        {"tool": "open_site", "args": {"name": "github"}},
        {"tool": "chrome_new_tab", "args": {"url": "https://www.youtube.com"}},
    ]

    assert routines.create_routine("Work mode", steps) == (
        "Saved routine Work mode with 2 steps."
    )
    saved = json.loads((tmp_path / "routines.json").read_text(encoding="utf-8"))
    assert saved["work mode"]["steps"] == steps
    assert routines.list_routines() == "Saved routines: Work mode"
    assert routines.run_routine("WORK MODE") == (
        "Ran routine Work mode: Completed open_site. Completed chrome_new_tab."
    )
    assert calls == [
        ("open_site", {"name": "github"}),
        ("chrome_new_tab", {"url": "https://www.youtube.com"}),
    ]
    assert routines.delete_routine("work mode") == "Deleted routine Work mode."
    assert routines.list_routines() == "No saved routines."


def test_routine_stops_on_first_failed_step(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(routines, "ROUTINES_PATH", tmp_path / "routines.json")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    calls = []

    def execute(tool, args):
        calls.append(tool)
        if tool == "chrome_new_tab":
            return "Could not complete chrome_new_tab: browser error."
        return "Opened the requested app."

    monkeypatch.setattr(tool_registry, "execute_tool", execute)
    routines.create_routine(
        "stop early",
        [
            {"tool": "open_app", "args": {"name": "notepad"}},
            {"tool": "chrome_new_tab", "args": {"url": "https://www.youtube.com"}},
            {"tool": "open_app", "args": {"name": "calculator"}},
        ],
    )

    result = routines.run_routine("stop early")

    assert result.startswith("Routine stop early stopped at step 2")
    assert calls == ["open_app", "chrome_new_tab"]


def test_routine_stops_when_a_tool_is_blocked_by_an_existing_confirmation(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(routines, "ROUTINES_PATH", tmp_path / "routines.json")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    calls = []

    def execute(tool, args):
        calls.append(tool)
        if tool == "chrome_close_tab":
            return "Another action is already awaiting confirmation."
        return "Completed."

    monkeypatch.setattr(tool_registry, "execute_tool", execute)
    routines.create_routine(
        "blocked",
        [
            {"tool": "chrome_close_tab", "args": {}},
            {"tool": "chrome_reopen_tab", "args": {}},
        ],
    )

    result = routines.run_routine("blocked")

    assert result.startswith("Routine blocked stopped at step 1")
    assert calls == ["chrome_close_tab"]


def test_routine_pauses_at_confirmation_and_does_not_run_later_steps(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(routines, "ROUTINES_PATH", tmp_path / "routines.json")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    calls = []

    def execute(tool, args):
        calls.append(tool)
        if tool == "chrome_close_tab":
            return "Pending confirmation: Close the current Chrome tab."
        return "Completed."

    monkeypatch.setattr(tool_registry, "execute_tool", execute)
    routines.create_routine(
        "close safely",
        [
            {"tool": "open_app", "args": {"name": "notepad"}},
            {"tool": "chrome_close_tab", "args": {}},
            {"tool": "chrome_reopen_tab", "args": {}},
        ],
    )

    result = routines.run_routine("close safely")

    assert result.startswith("Routine close safely paused at step 2")
    assert calls == ["open_app", "chrome_close_tab"]


def test_routine_args_schema_allows_registered_tools_argument_shapes() -> None:
    args_schema = tool_registry.TOOLS["create_routine"]["parameters"]["properties"][
        "steps"
    ]["items"]["properties"]["args"]

    assert args_schema["type"] == "object"
    assert args_schema["additionalProperties"] == {}


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        ([{"tool": "unknown_tool", "args": {}}], "unregistered tool"),
        ([{"tool": "view_youtube_player", "args": {}}], "cannot call"),
        ([{"tool": "open_site", "args": {}}], "missing required arguments"),
        ([{"tool": "open_site", "args": {"name": "github", "extra": True}}], "unsupported arguments"),
    ],
)
def test_routine_rejects_invalid_or_disallowed_steps(
    monkeypatch, tmp_path, steps, expected
) -> None:
    monkeypatch.setattr(routines, "ROUTINES_PATH", tmp_path / "routines.json")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = routines.create_routine("invalid", steps)

    assert expected in result
    assert not (tmp_path / "routines.json").exists()


def test_chrome_profile_alias_memory_is_persisted_atomically(
    monkeypatch, tmp_path
) -> None:
    memory_path = tmp_path / "memory.json"
    monkeypatch.setattr(memory, "MEMORY_PATH", memory_path)

    memory.remember_chrome_profile_alias("Work mail", "Profile 2")

    assert memory.resolve_chrome_profile_alias("WORK MAIL") == "Profile 2"
    assert json.loads(memory_path.read_text(encoding="utf-8")) == {
        "chrome_profile_aliases": {"work mail": "Profile 2"}
    }
