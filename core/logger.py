"""Append tool activity to a local, date-partitioned JSONL log."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from config import DATA_DIR

LOG_DIR = DATA_DIR / "logs"


def log_action(tool: str, args: dict[str, Any], result: str) -> None:
    """Write one tool call to the daily action log."""
    now = datetime.now().astimezone()
    entry = {
        "time": now.isoformat(timespec="seconds"),
        "tool": tool,
        "args": args,
        "result": result,
    }
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / f"{now:%Y-%m-%d}.jsonl").open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_logged_action(
    tool: str,
    args: dict[str, Any],
    action: Callable[[], str],
) -> str:
    """Run a tool action, return speakable errors, and log its outcome."""
    try:
        result = action()
    except Exception as exc:
        result = f"Could not complete {tool}: {type(exc).__name__}: {exc}"

    try:
        log_action(tool, args, result)
    except Exception as exc:
        return (
            f"{result} The action log could not be written "
            f"({type(exc).__name__}: {exc})."
        )
    return result
