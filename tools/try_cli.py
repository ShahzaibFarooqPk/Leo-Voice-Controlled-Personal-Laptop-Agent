"""Small manual smoke-test interface for Phase 1 tools."""

from __future__ import annotations

import sys
import re

from tools.apps import is_supported_app, open_app, open_path
from tools.chrome import chrome_new_tab, chrome_open
from tools.web import SITES, open_site


def main() -> int:
    command = " ".join(sys.argv[1:]).strip()
    chrome_chain = re.fullmatch(
        r"chrome\s+open\s+(.+?)\s+then\s+new\s+tab\s+(.+)",
        command,
        flags=re.IGNORECASE,
    )
    if chrome_chain:
        profile, site = chrome_chain.groups()
        url = SITES.get(site.strip().casefold(), site.strip())
        first_result = chrome_open(profile.strip(), "https://mail.google.com")
        if not (
            first_result.startswith("Opened Chrome with profile ")
            or "opened Gmail in the default profile" in first_result
        ):
            print(first_result)
            return 1
        second_result = chrome_new_tab(url=url, profile=profile.strip())
        print(f"{first_result} {second_result}")
        succeeded = second_result.startswith("Opened ") or (
            "opened the new tab in the default Chrome profile" in second_result
        )
        return 0 if succeeded else 1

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
