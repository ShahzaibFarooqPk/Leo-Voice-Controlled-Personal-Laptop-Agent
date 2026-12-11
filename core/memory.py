"""Small local memory store for Chrome profile aliases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DATA_DIR

MEMORY_PATH = DATA_DIR / "memory.json"


def _read_memory(path: Path | None = None) -> dict[str, Any]:
    target = path or MEMORY_PATH
    if not target.exists():
        return {"chrome_profile_aliases": {}}
    memory = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(memory, dict):
        raise ValueError("The local memory file must contain a JSON object.")
    aliases = memory.setdefault("chrome_profile_aliases", {})
    if not isinstance(aliases, dict):
        raise ValueError("Chrome profile aliases in local memory must be an object.")
    return memory


def resolve_chrome_profile_alias(alias: str) -> str | None:
    """Return the Chrome profile directory saved for an alias, if any."""
    aliases = _read_memory()["chrome_profile_aliases"]
    profile_dir = aliases.get(alias.strip().casefold())
    return profile_dir if isinstance(profile_dir, str) else None


def remember_chrome_profile_alias(
    alias: str,
    profile_dir: str,
    path: Path | None = None,
) -> None:
    """Persist a user-chosen alias for a discovered Chrome profile."""
    normalized_alias = alias.strip().casefold()
    if not normalized_alias:
        raise ValueError("A Chrome profile alias cannot be empty.")
    if not profile_dir.strip():
        raise ValueError("A Chrome profile directory cannot be empty.")

    target = path or MEMORY_PATH
    memory = _read_memory(target)
    memory["chrome_profile_aliases"][normalized_alias] = profile_dir
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = target.with_suffix(target.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(memory, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(target)
