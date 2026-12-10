"""Allow-listed tool functions and their JSON-schema declarations."""

from __future__ import annotations

from typing import Any, Callable

from core.logger import run_logged_action
from tools.apps import open_app, open_path
from tools.gmail_tool import (
    draft_mail,
    open_gmail,
    read_unread,
    search_mail,
    send_mail,
)
from tools.screen_access import VisualToolResult
from tools.vscode_control import control_vscode
from tools.web import (
    control_youtube,
    google_search,
    open_site,
    open_url,
    play_youtube,
    view_youtube_player,
    youtube_search,
)

Tool = dict[str, Any]

TOOLS: dict[str, Tool] = {
    "open_app": {
        "function": open_app,
        "name": "open_app",
        "description": "Open a supported application by name.",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Supported app name."}},
            "required": ["name"],
        },
    },
    "open_path": {
        "function": open_path,
        "name": "open_path",
        "description": "Open an existing file or folder by path.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File or folder path."}},
            "required": ["path"],
        },
    },
    "open_url": {
        "function": open_url,
        "name": "open_url",
        "description": "Open an HTTP or HTTPS website address.",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "HTTP or HTTPS URL."}},
            "required": ["url"],
        },
    },
    "google_search": {
        "function": google_search,
        "name": "google_search",
        "description": "Search Google for a query.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Search terms."}},
            "required": ["query"],
        },
    },
    "youtube_search": {
        "function": youtube_search,
        "name": "youtube_search",
        "description": "Search YouTube for a query.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Search terms."}},
            "required": ["query"],
        },
    },
    "play_youtube": {
        "function": play_youtube,
        "name": "play_youtube",
        "description": (
            "Play the first YouTube search result for a song or video request "
            "in a visible Chrome window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Song or video to play."},
            },
            "required": ["query"],
        },
    },
    "control_youtube": {
        "function": control_youtube,
        "name": "control_youtube",
        "description": (
            "Control the current YouTube player: skip an ad, seek, pause/resume, "
            "adjust volume, toggle fullscreen or captions, change speed, or move "
            "to the next/previous playlist video."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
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
                    ],
                    "description": "YouTube action to perform.",
                },
                "seconds": {
                    "type": "integer",
                    "description": "Seek duration in seconds (1 to 600; defaults to 10).",
                    "minimum": 1,
                    "maximum": 600,
                },
                "volume": {
                    "type": "integer",
                    "description": "Volume percentage for set_volume (0 to 100).",
                    "minimum": 0,
                    "maximum": 100,
                },
                "speed": {
                    "type": "number",
                    "description": "Playback speed for set_speed (0.25x to 2x).",
                    "minimum": 0.25,
                    "maximum": 2,
                },
            },
            "required": ["action"],
        },
    },
    "view_youtube_player": {
        "function": view_youtube_player,
        "name": "view_youtube_player",
        "description": (
            "Only when the user explicitly asks, capture and send one frame from "
            "the current YouTube video player to Gemini. No browser chrome or "
            "desktop content is captured, and the frame is not saved."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "control_vscode": {
        "function": control_vscode,
        "name": "control_vscode",
        "description": (
            "Control only the VS Code integrated terminal: focus it, switch to "
            "the next or previous terminal, or request confirmation before "
            "reloading the VS Code window. Never read or transmit terminal content."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "focus_terminal",
                        "next_terminal",
                        "previous_terminal",
                        "reload_window",
                    ],
                    "description": "Allow-listed VS Code terminal action.",
                },
            },
            "required": ["action"],
        },
    },
    "open_site": {
        "function": open_site,
        "name": "open_site",
        "description": "Open a supported known website by name.",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Known website name."}},
            "required": ["name"],
        },
    },
    "open_gmail": {
        "function": open_gmail,
        "name": "open_gmail",
        "description": "Open Gmail for the specified account.",
        "parameters": {
            "type": "object",
            "properties": {"account": {"type": "string", "description": "Gmail account email."}},
            "required": [],
        },
    },
    "read_unread": {
        "function": read_unread,
        "name": "read_unread",
        "description": "Read brief summaries of recent unread Gmail messages.",
        "parameters": {
            "type": "object",
            "properties": {
                "n": {
                    "type": "integer",
                    "description": "Number of messages to read, from 1 to 20.",
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": [],
        },
    },
    "search_mail": {
        "function": search_mail,
        "name": "search_mail",
        "description": "Search Gmail using a query and return brief message summaries.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Gmail search query."},
                "n": {
                    "type": "integer",
                    "description": "Number of messages to return, from 1 to 20.",
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["query"],
        },
    },
    "draft_mail": {
        "function": draft_mail,
        "name": "draft_mail",
        "description": "Create a Gmail draft; use a full email address for the recipient.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address."},
                "subject": {"type": "string", "description": "Email subject."},
                "body": {"type": "string", "description": "Email body."},
            },
            "required": ["to", "subject", "body"],
        },
    },
    "send_mail": {
        "function": send_mail,
        "name": "send_mail",
        "description": (
            "Stage a Gmail draft for sending. It will only send after the user "
            "explicitly confirms by voice."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "draft_id": {"type": "string", "description": "ID of the Gmail draft."},
            },
            "required": ["draft_id"],
        },
    },
}


def get_tool_schemas() -> list[dict[str, Any]]:
    """Return tool declarations without their Python implementations."""
    return [
        {key: value for key, value in tool.items() if key != "function"}
        for tool in TOOLS.values()
    ]


def execute_tool(name: str, arguments: dict[str, Any]) -> str | VisualToolResult:
    """Execute a registered tool, refusing unknown names and invalid arguments."""
    tool = TOOLS.get(name)
    if tool is None:
        message = f"That tool is not available: {name}."
        return run_logged_action(name, arguments, lambda: message)
    function: Callable[..., str | VisualToolResult] = tool["function"]
    try:
        return function(**arguments)
    except Exception as exc:
        message = f"Could not complete {name}: {type(exc).__name__}: {exc}"
        return run_logged_action(name, arguments, lambda: message)
