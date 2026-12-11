"""Allow-listed tool functions and their JSON-schema declarations."""

from __future__ import annotations

from typing import Any, Callable

from core.logger import run_logged_action
from core.routines import (
    create_routine,
    delete_routine,
    list_routines,
    run_routine,
)
from tools.apps import open_app, open_path
from tools.chrome import (
    chrome_back,
    chrome_close_tab,
    chrome_find,
    chrome_forward,
    chrome_go,
    chrome_incognito,
    chrome_new_tab,
    chrome_next_tab,
    chrome_open,
    chrome_prev_tab,
    chrome_reload,
    chrome_reopen_tab,
    chrome_switch_tab,
    list_chrome_profiles,
    remember_chrome_profile,
)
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
    "list_chrome_profiles": {
        "function": list_chrome_profiles,
        "name": "list_chrome_profiles",
        "description": "List Chrome profile names and signed-in email addresses.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_open": {
        "function": chrome_open,
        "name": "chrome_open",
        "description": (
            "Open Chrome using a matching local profile, optionally at a URL. "
            "If an email has no profile, open Gmail with that account selected."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "Profile name, email, or alias."},
                "url": {"type": "string", "description": "Optional HTTP or HTTPS URL."},
                "new_window": {"type": "boolean", "description": "Open a new Chrome window."},
            },
            "required": ["profile"],
        },
    },
    "chrome_new_tab": {
        "function": chrome_new_tab,
        "name": "chrome_new_tab",
        "description": "Open a new tab in Chrome, optionally in a selected profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Optional HTTP or HTTPS URL."},
                "profile": {"type": "string", "description": "Optional profile name, email, or alias."},
            },
            "required": [],
        },
    },
    "chrome_incognito": {
        "function": chrome_incognito,
        "name": "chrome_incognito",
        "description": "Open an incognito Chrome window.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Optional HTTP or HTTPS URL."},
                "profile": {"type": "string", "description": "Optional local Chrome profile."},
            },
            "required": [],
        },
    },
    "chrome_close_tab": {
        "function": chrome_close_tab,
        "name": "chrome_close_tab",
        "description": "Ask for confirmation, then close the current Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_reopen_tab": {
        "function": chrome_reopen_tab,
        "name": "chrome_reopen_tab",
        "description": "Reopen the most recently closed Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_next_tab": {
        "function": chrome_next_tab,
        "name": "chrome_next_tab",
        "description": "Switch to the next Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_prev_tab": {
        "function": chrome_prev_tab,
        "name": "chrome_prev_tab",
        "description": "Switch to the previous Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_switch_tab": {
        "function": chrome_switch_tab,
        "name": "chrome_switch_tab",
        "description": "Switch to Chrome tab 1 through 8.",
        "parameters": {
            "type": "object",
            "properties": {
                "n": {
                    "type": "integer",
                    "description": "Chrome tab number, from 1 to 8.",
                    "minimum": 1,
                    "maximum": 8,
                },
            },
            "required": ["n"],
        },
    },
    "chrome_reload": {
        "function": chrome_reload,
        "name": "chrome_reload",
        "description": "Reload the current Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_back": {
        "function": chrome_back,
        "name": "chrome_back",
        "description": "Navigate back in the current Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_forward": {
        "function": chrome_forward,
        "name": "chrome_forward",
        "description": "Navigate forward in the current Chrome tab.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "chrome_go": {
        "function": chrome_go,
        "name": "chrome_go",
        "description": "Navigate the current Chrome tab to a URL.",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "HTTP or HTTPS URL."}},
            "required": ["url"],
        },
    },
    "chrome_find": {
        "function": chrome_find,
        "name": "chrome_find",
        "description": "Find ASCII text on the current Chrome page.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Text to find."}},
            "required": ["text"],
        },
    },
    "remember_chrome_profile": {
        "function": remember_chrome_profile,
        "name": "remember_chrome_profile",
        "description": "Save a spoken alias for an existing Chrome profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "alias": {"type": "string", "description": "Spoken alias to remember."},
                "profile": {"type": "string", "description": "Existing profile name, email, or folder."},
            },
            "required": ["alias", "profile"],
        },
    },
    "create_routine": {
        "function": create_routine,
        "name": "create_routine",
        "description": (
            "Save an explicitly user-requested routine as ordered registered tool "
            "steps. Confirmation gates still apply when it runs."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Routine name."},
                "steps": {
                    "type": "array",
                    "description": "Ordered tool calls; each step has tool and args.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tool": {"type": "string"},
                            "args": {
                                "type": "object",
                                "additionalProperties": {},
                            },
                        },
                        "required": ["tool", "args"],
                    },
                },
            },
            "required": ["name", "steps"],
        },
    },
    "run_routine": {
        "function": run_routine,
        "name": "run_routine",
        "description": "Run a saved routine in order, stopping at the first failure or confirmation.",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Routine name."}},
            "required": ["name"],
        },
    },
    "list_routines": {
        "function": list_routines,
        "name": "list_routines",
        "description": "List saved routine names.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "delete_routine": {
        "function": delete_routine,
        "name": "delete_routine",
        "description": "Delete a saved routine by name.",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Routine name."}},
            "required": ["name"],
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
