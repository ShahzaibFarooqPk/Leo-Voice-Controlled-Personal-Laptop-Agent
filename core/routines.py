"""Persist and safely execute user-defined multi-tool routines."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DATA_DIR
from core.logger import run_logged_action
from tools.screen_access import VisualToolResult

ROUTINES_PATH = DATA_DIR / "routines.json"
_MAX_STEPS = 20
_MANAGEMENT_TOOLS = {
    "create_routine",
    "delete_routine",
    "list_routines",
    "run_routine",
}
_DISALLOWED_ROUTINE_TOOLS = _MANAGEMENT_TOOLS | {"view_youtube_player"}
_FAILURE_PREFIXES = (
    "Could not complete ",
    "That tool is not available:",
    "I couldn't ",
    "I could not ",
    "I don't recognize ",
    "Please ",
    "Tell me ",
    "Another action is already awaiting confirmation.",
    "That profile name is ambiguous.",
    "That YouTube player action is not supported.",
    "That VS Code action is not supported.",
    "That Gmail draft has no recipient,",
    "Seek duration must ",
    "Volume must ",
    "Playback speed must ",
    "No Chrome profiles were found.",
    "No open Chrome window was found.",
    "No YouTube video is open.",
    "There is no other open YouTube tab.",
    "There is no skippable YouTube ad",
    "There is no next video",
    "There is no previous video",
    "No skippable ad button appeared",
)


def _read_routines(path: Path | None = None) -> dict[str, dict[str, Any]]:
    target = path or ROUTINES_PATH
    if not target.exists():
        return {}
    routines = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(routines, dict):
        raise ValueError("The routines file must contain a JSON object.")
    for key, routine in routines.items():
        if (
            not isinstance(key, str)
            or not isinstance(routine, dict)
            or not isinstance(routine.get("name"), str)
            or not isinstance(routine.get("steps"), list)
        ):
            raise ValueError("The routines file has an invalid routine entry.")
    return routines


def _write_routines(routines: dict[str, dict[str, Any]], path: Path | None = None) -> None:
    target = path or ROUTINES_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = target.with_suffix(target.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(routines, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(target)


def _validate_steps(steps: object) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("A routine needs at least one tool step.")
    if len(steps) > _MAX_STEPS:
        raise ValueError(f"A routine can have at most {_MAX_STEPS} steps.")

    from brain.tool_registry import TOOLS

    validated = []
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict) or set(step) != {"tool", "args"}:
            raise ValueError(f"Routine step {index} must contain only tool and args.")
        name = step["tool"]
        arguments = step["args"]
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise ValueError(f"Routine step {index} has invalid tool arguments.")
        if name in _DISALLOWED_ROUTINE_TOOLS:
            raise ValueError(f"Routine step {index} cannot call {name}.")
        tool = TOOLS.get(name)
        if tool is None:
            raise ValueError(f"Routine step {index} names an unregistered tool.")

        schema = tool["parameters"]
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))
        missing = required - arguments.keys()
        unknown = arguments.keys() - properties.keys()
        if missing:
            raise ValueError(
                f"Routine step {index} is missing required arguments: "
                f"{', '.join(sorted(missing))}."
            )
        if unknown:
            raise ValueError(
                f"Routine step {index} has unsupported arguments: "
                f"{', '.join(sorted(unknown))}."
            )
        validated.append({"tool": name, "args": arguments})
    return validated


def create_routine(name: str, steps: list[dict[str, Any]]) -> str:
    """Create or replace a named sequence of registered tool calls."""
    args = {"name": name, "steps": steps}

    def action() -> str:
        normalized = name.strip().casefold()
        if not normalized:
            return "A routine name cannot be empty."
        validated_steps = _validate_steps(steps)
        routines = _read_routines()
        routines[normalized] = {"name": name.strip(), "steps": validated_steps}
        _write_routines(routines)
        return f"Saved routine {name.strip()} with {len(validated_steps)} steps."

    return run_logged_action("create_routine", args, action)


def list_routines() -> str:
    """List saved routine names without exposing stored arguments."""
    def action() -> str:
        routines = _read_routines()
        if not routines:
            return "No saved routines."
        names = sorted(
            (routine["name"] for routine in routines.values()),
            key=str.casefold,
        )
        return "Saved routines: " + ", ".join(names)

    return run_logged_action("list_routines", {}, action)


def delete_routine(name: str) -> str:
    """Delete a saved routine by name."""
    args = {"name": name}

    def action() -> str:
        normalized = name.strip().casefold()
        if not normalized:
            return "Tell me which routine to delete."
        routines = _read_routines()
        routine = routines.pop(normalized, None)
        if routine is None:
            return f"I couldn't find a routine named {name.strip()}."
        _write_routines(routines)
        return f"Deleted routine {routine['name']}."

    return run_logged_action("delete_routine", args, action)


def _is_failure(result: str) -> bool:
    return result.startswith(_FAILURE_PREFIXES) and "opened Gmail" not in result


def run_routine(name: str) -> str:
    """Run routine steps in order, stopping at failures or pending confirmation."""
    args = {"name": name}

    def action() -> str:
        normalized = name.strip().casefold()
        routine = _read_routines().get(normalized)
        if routine is None:
            return f"I couldn't find a routine named {name.strip()}."

        from brain.tool_registry import execute_tool

        completed = []
        for index, step in enumerate(routine["steps"], start=1):
            result = execute_tool(step["tool"], step["args"])
            if isinstance(result, VisualToolResult):
                result = result.text
            if result.startswith("Pending confirmation:"):
                return (
                    f"Routine {routine['name']} paused at step {index}; later "
                    f"steps were not run. {result}"
                )
            if _is_failure(result):
                return (
                    f"Routine {routine['name']} stopped at step {index} "
                    f"({step['tool']}): {result}"
                )
            completed.append(result)
        return f"Ran routine {routine['name']}: " + " ".join(completed)

    return run_logged_action("run_routine", args, action)
