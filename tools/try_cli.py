"""Small manual smoke-test interface for Phase 1 tools."""

from __future__ import annotations

import sys

from tools.apps import is_supported_app, open_app, open_path
from tools.web import SITES, open_site


def main() -> int:
    command = " ".join(sys.argv[1:]).strip()
    verb, separator, target = command.partition(" ")
    if not separator or verb.casefold() != "open" or not target.strip():
        print('Usage: python -m tools.try_cli "open notepad"')
        return 2

    target = target.strip()
    normalized = target.casefold()
    if normalized in SITES:
        result = open_site(target)
    elif is_supported_app(target):
        result = open_app(target)
    else:
        result = open_path(target)
    print(result)
    return 0 if result.startswith("Opened ") else 1


if __name__ == "__main__":
    raise SystemExit(main())
